"""
EifelRP — real phones: the endpoints for pairing, the listener on the home network, and the route
all phones share. Mixed into the companion app in `server.py`, like `career_api.py`.
"""

from __future__ import annotations

import asyncio
import errno
from typing import TYPE_CHECKING, Any

from backend.pairing import FORGET_COOKIE, PAIR_PAGE, PhoneAccess, cookie_header
from backend.qr import make_qr
from backend.shared_route import SharedRoute, job_waypoint
from backend.ws_server import HttpRequest, WebSocketClient

if TYPE_CHECKING:
    from backend.server import EifelCompanionApp

LAN_CHECK_SEC = 10.0  # the router may give this PC a new address
# Real phones always use this port, also when the PC's own pages had to move to another one: the icon on
# a phone's home screen, its pairing and the firewall rule all hold on to it.
PHONE_PORT = 18777


class PhoneLinkApi:
    phone_access: PhoneAccess
    shared_route: SharedRoute

    def _phone_link_setup(
        self: EifelCompanionApp, lan: bool, lan_address: str | None, lan_port: int | None = None
    ) -> None:
        self.phone_access = PhoneAccess(self.db, force_on=lan, address=lan_address)
        self.shared_route = SharedRoute()
        self._route_sent = 0
        self._route_writer: asyncio.Task[None] | None = None
        self._lan_port = PHONE_PORT if lan_port is None else lan_port
        self._lan_error = ""
        self._lan_lock = asyncio.Lock()

    def _phone_link_routes(self: EifelCompanionApp) -> None:
        add = self.server.add_route
        add("POST", "/api/nav/ingame", self._api_nav_set)
        add("POST", "/api/nav/job", self._api_nav_job)
        add("POST", "/api/pair", self._api_pair)
        add("POST", "/api/pair/forget", self._api_pair_forget)
        add("GET", "/api/phones", self._api_phones)
        add("POST", "/api/phones/config", self._api_phones_config)
        add("POST", "/api/phones/code", self._api_phones_code)
        add("POST", "/api/phones/remove", self._api_phones_remove)

    # --- The shared route ---
    async def _route_changed(self: EifelCompanionApp) -> None:
        if self._route_writer is None or self._route_writer.done():
            self._route_writer = asyncio.create_task(self._route_to_game())
        await self.server.broadcast_json({"type": "nav_updated", "nav": self.shared_route.snapshot()})

    async def _route_to_game(self: EifelCompanionApp) -> None:
        """Writing waits for the game's rhythm, so only the newest route is sent on."""
        while self._route_sent != self.shared_route.seq:
            self._route_sent = self.shared_route.seq
            await asyncio.to_thread(self.ingame_nav.set_route, self.shared_route.waypoint)

    async def _route_tick(self: EifelCompanionApp, frame: dict[str, Any]) -> None:
        job = job_waypoint(
            self.contracts.active, self.messages.active_quest, self.lap_tracker.latest_live, self.contracts.latest_live
        ) or self.trials.waypoint()
        if self.shared_route.follow(job, frame.get("car") if frame.get("connected") else None):
            await self._route_changed()

    async def _api_nav_set(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        try:
            changed = self.shared_route.set(req.json().get("waypoint"))
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError("waypoint needs numeric x and z, or null.") from exc
        if changed:
            await self._route_changed()
        return 200, {"ok": True, "nav": self.shared_route.snapshot()}

    async def _api_nav_job(self: EifelCompanionApp, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        if self.shared_route.show_job():
            await self._route_changed()
        return 200, {"ok": True, "nav": self.shared_route.snapshot()}

    # --- Listening on the home network ---
    async def _phones_listen(self: EifelCompanionApp) -> None:
        async with self._lan_lock:
            want = self.phone_access.address()
            if want == self.server.lan_address and not self._lan_error:
                return
            error = ""
            try:
                await self.server.open_lan(want, self._lan_port)
            except OSError as exc:
                busy = exc.errno in (errno.EADDRINUSE, errno.EACCES) or getattr(exc, "winerror", None) in (10013, 10048)
                error = (
                    f"Port {self._lan_port} is used by another program, or by a second EifelRP. "
                    "Close that one. Phones connect again by themselves."
                    if busy
                    else f"Can't listen on {want}: {exc}"
                )
            if want and not error:
                print(f"[Real phone] Paired phones can use {self._phone_url('/phone.html')}", flush=True)
            elif error and error != self._lan_error:
                print(f"[Real phone] {error}", flush=True)
            self._lan_error = error
        await self._phones_changed()

    async def _phones_watch(self: EifelCompanionApp) -> None:
        while True:
            await self._phones_listen()
            await asyncio.sleep(LAN_CHECK_SEC)

    def _phone_url(self: EifelCompanionApp, path: str) -> str:
        return f"http://{self.server.lan_address}:{self.server.lan_port}{path}"

    async def _phones_changed(self: EifelCompanionApp) -> None:
        await self.server.broadcast_json({"type": "phones_updated"})

    async def _phone_came(self: EifelCompanionApp, client: WebSocketClient) -> None:
        if client.phone_id:
            self.phone_access.seen(client.phone_id)
            await self._phones_changed()

    async def _phone_went(self: EifelCompanionApp, client: WebSocketClient) -> None:
        if client.phone_id:
            await self._phones_changed()

    # --- Pairing: the phone's side ---
    async def _api_pair(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        if not req.remote:
            return 400, {"error": "This PC needs no pairing."}
        if req.phone_id:
            return 200, {"ok": True}
        wait = self.phone_access.wait_sec(req.peer)
        if wait:
            return 429, {"error": f"Too many wrong codes. Try again in {wait // 60 + 1} min."}
        body = req.json()
        body = body if isinstance(body, dict) else {}
        token = self.phone_access.pair(str(body.get("code") or ""), str(body.get("name") or ""), req.peer)
        await self._phones_changed()
        if token is None:
            return 403, {"error": "That code is wrong or too old. Make a new one on the PC."}
        req.reply_headers["Set-Cookie"] = cookie_header(token)
        print(f"[Real phone] Paired: {self.phone_access.phones[-1]['name']}", flush=True)
        return 200, {"ok": True}

    async def _api_pair_forget(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        """The phone removes itself."""
        if not req.phone_id:
            return 400, {"error": "This is not a paired phone."}
        self.phone_access.remove(req.phone_id)
        self.server.drop_phones(req.phone_id)
        req.reply_headers["Set-Cookie"] = FORGET_COOKIE
        await self._phones_changed()
        return 200, {"ok": True}

    # --- Pairing: the PC's side ---
    def _phones_snapshot(self: EifelCompanionApp) -> dict[str, Any]:
        online = {c.phone_id for c in self.server.clients}
        return {
            "enabled": self.phone_access.enabled,
            "address": self._phone_url("") if self.server.lan_address else None,
            "error": self._lan_error,
            "code_left_sec": self.phone_access.code_left_sec(),
            "phones": [{**p, "online": p["id"] in online} for p in self.phone_access.list_phones()],
        }

    async def _api_phones(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        return _pc_only(req) or (200, self._phones_snapshot())

    async def _api_phones_config(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        if refused := _pc_only(req):
            return refused
        self.phone_access.set_enabled(req.json().get("enabled") is True)
        await self._phones_listen()
        return 200, self._phones_snapshot()

    async def _api_phones_code(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        if refused := _pc_only(req):
            return refused
        if not self.server.lan_address:
            raise ValueError(self._lan_error or "Switch real phones on first. The PC also has to be on your home network.")
        code = self.phone_access.new_code()
        link = self._phone_url(PAIR_PAGE)
        # After the # the code stays in the phone's browser and is never part of a request's address.
        return 200, {**self._phones_snapshot(), "code": code, "link": link, "qr": make_qr(f"{link}#{code}")}

    async def _api_phones_remove(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        if refused := _pc_only(req):
            return refused
        phone_id = str(req.json().get("id") or "")
        if not self.phone_access.remove(phone_id):
            return 404, {"error": "That phone is not in the list."}
        self.server.drop_phones(phone_id)
        await self._phones_changed()
        return 200, self._phones_snapshot()


def _pc_only(req: HttpRequest) -> tuple[int, Any] | None:
    return (403, {"error": "Only on the PC."}) if req.remote else None
