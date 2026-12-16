"""Real phones: pairing, who may reach the server, and the shared route. Run: python -m unittest discover tests

127.0.0.2 stands in for this PC's home network address, so nothing here is reachable from outside.
"""

import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.database import EifelDatabase
from backend.pairing import CODE_SEC, LOCK_SEC, MAX_TRIES, META_KEY, PhoneAccess, is_home_address
from backend.phone_link import PHONE_PORT, PhoneLinkApi
from backend.qr import make_qr
from backend.server import DEFAULT_FALLBACK_PORTS
from backend.shared_route import SharedRoute, job_waypoint
from backend.ws_server import DROP_BYTES, LAGGING_BYTES, LocalAppServer, WebSocketClient, _answers

PC, LAN = "127.0.0.1", "127.0.0.2"
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
PIN = {"x": 100.0, "z": 200.0, "name": "Pin"}


def free_port(address=PC):
    with socket.socket() as s:
        s.bind((address, 0))
        return s.getsockname()[1]


class App(PhoneLinkApi):
    """The companion app with only what real phones touch."""

    def __init__(self, db):
        self.db = db
        self.port = free_port()
        self.lan_port = free_port(LAN)
        self.to_game = []
        self.ingame_nav = SimpleNamespace(set_route=self.to_game.append)
        self.contracts = SimpleNamespace(active=None, latest_live=None)
        self.messages = SimpleNamespace(active_quest=None)
        self.lap_tracker = SimpleNamespace(latest_live={})
        self._phone_link_setup(False, LAN, self.lan_port)
        self.server = LocalAppServer(
            static_dir=FRONTEND, host=PC, port=self.port, on_ws_connect=self._phone_came,
            on_ws_disconnect=self._phone_went, guard=self.phone_access.guard,
        )
        self._phone_link_routes()
        self.server.add_route("GET", "/api/health", self._health)

    async def _health(self, _req, _params):
        return 200, {"ok": True}


class Base(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.db = EifelDatabase(Path(tmp.name) / "c.db", Path(tmp.name) / "pois.json")
        self.addCleanup(self.db.close)


class ServerTests(Base):
    async def asyncSetUp(self):
        self.app = App(self.db)
        await self.app.server.start(fallback_ports=())
        self.addAsyncCleanup(self.app.server.stop)

    def port(self, at):
        return self.app.port if at == PC else self.app.lan_port

    async def ask(self, method, path, body=None, *, at=LAN, **headers):
        reader, writer = await asyncio.open_connection(at, self.port(at))
        data = b"" if body is None else json.dumps(body).encode()
        head = {"Host": f"{at}:{self.port(at)}", "Content-Length": str(len(data)), "Connection": "close"}
        head.update({k.replace("_", "-"): v for k, v in headers.items()})
        lines = [f"{method} {path} HTTP/1.1", *(f"{k}: {v}" for k, v in head.items())]
        writer.write("\r\n".join(lines).encode() + b"\r\n\r\n" + data)
        await writer.drain()
        raw = await asyncio.wait_for(reader.read(), 5)
        writer.close()
        top, _, payload = raw.partition(b"\r\n\r\n")
        status, *rest = top.decode().split("\r\n")
        return int(status.split()[1]), {k.lower(): v for k, v in (r.split(": ", 1) for r in rest)}, payload

    async def open_ws(self, at=LAN, **headers):
        """Returns the status, and the open connection when it was accepted."""
        reader, writer = await asyncio.open_connection(at, self.port(at))
        head = {
            "Host": f"{at}:{self.port(at)}", "Origin": f"http://{at}:{self.port(at)}", "Upgrade": "websocket",
            "Connection": "Upgrade", "Sec-WebSocket-Version": "13",
            "Sec-WebSocket-Key": base64.b64encode(os.urandom(16)).decode(),
        }
        head.update({k.replace("_", "-"): v for k, v in headers.items()})
        lines = ["GET /ws HTTP/1.1", *(f"{k}: {v}" for k, v in head.items() if v is not None)]
        writer.write("\r\n".join(lines).encode() + b"\r\n\r\n")
        top = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
        self.addCleanup(writer.close)
        return int(top.split()[1]), reader

    async def pair(self, name="Test phone"):
        status, _, body = await self.ask("POST", "/api/phones/config", {"enabled": True}, at=PC)
        self.assertEqual(status, 200, body)
        status, _, body = await self.ask("POST", "/api/phones/code", {}, at=PC)
        self.assertEqual(status, 200, body)
        status, head, body = await self.ask("POST", "/api/pair", {"code": json.loads(body)["code"], "name": name})
        self.assertEqual(status, 200, body)
        return head["set-cookie"].split(";")[0]

    async def test_off_by_default(self):
        self.assertIsNone(self.app.phone_access.address())
        await self.app._phones_listen()
        with self.assertRaises(OSError):
            await asyncio.wait_for(asyncio.open_connection(LAN, self.app.lan_port), 3)
        self.assertEqual((await self.ask("GET", "/api/health", at=PC))[0], 200)
        self.assertEqual((await self.ask("GET", "/phone.html", at=PC))[0], 200)
        self.assertEqual((await self.open_ws(PC))[0], 101)

    async def test_unpaired_phone_gets_only_the_pairing_page(self):
        await self.pair()
        for path in ("/api/health", "/api/phones", "/phone.css", "/js/phone.js", "/awake.mp4", "/nope", "/js/../phone.css"):
            self.assertEqual((await self.ask("GET", path))[0], 401, path)
        for path in ("/api/nav/ingame", "/api/phones/code", "/api/phones/config", "/api/pair/forget"):
            self.assertEqual((await self.ask("POST", path, {}))[0], 401, path)
        self.assertEqual((await self.open_ws())[0], 401)
        self.assertEqual((await self.open_ws(Cookie="eifelrp_phone=guess"))[0], 401)
        status, head, _ = await self.ask("GET", "/phone.html")
        self.assertEqual((status, head["location"]), (302, "/pair.html"))
        self.assertEqual((await self.ask("GET", "/pair.html"))[0], 200)

    async def test_paired_phone(self):
        cookie = await self.pair("My <b>phone</b>")
        self.assertEqual((await self.ask("GET", "/api/health", Cookie=cookie))[0], 200)
        status, head, _ = await self.ask("GET", "/phone.html", Cookie=cookie)
        self.assertEqual(status, 200)
        for part in ("HttpOnly", "SameSite=Strict", "Max-Age="):
            self.assertIn(part, head["set-cookie"])
        self.assertNotIn("access-control-allow-origin", head)
        self.assertEqual((await self.open_ws(Cookie=cookie))[0], 101)
        phones = json.loads((await self.ask("GET", "/api/phones", at=PC))[2])["phones"]
        self.assertEqual([(p["name"], p["online"]) for p in phones], [("My <b>phone</b>", True)])
        self.assertNotIn("token_hash", phones[0])
        # Pairing other phones is for the PC
        for path in ("/api/phones/code", "/api/phones/config", "/api/phones/remove"):
            self.assertEqual((await self.ask("POST", path, {}, Cookie=cookie))[0], 403, path)

    async def test_only_a_hash_is_saved_and_it_survives_a_restart(self):
        token = (await self.pair()).split("=", 1)[1]
        saved = json.dumps(self.db.get_meta_json(META_KEY))
        self.assertNotIn(token, saved)
        self.assertIn(hashlib.sha256(token.encode()).hexdigest(), saved)
        again = PhoneAccess(self.db)
        self.assertTrue(again.enabled)
        self.assertEqual(again.phone_for(token)["name"], "Test phone")
        self.assertIsNone(again.phone_for(""))

    async def test_removing_a_phone_cuts_it_off(self):
        cookie, other = await self.pair("A"), await self.pair("B")
        status, reader = await self.open_ws(Cookie=cookie)
        self.assertEqual(status, 101)
        phone_id = next(p["id"] for p in self.app.phone_access.phones if p["name"] == "A")
        self.assertEqual((await self.ask("POST", "/api/phones/remove", {"id": phone_id}, at=PC))[0], 200)
        with self.assertRaises((asyncio.IncompleteReadError, ConnectionError)):
            async with asyncio.timeout(3):
                while True:
                    await reader.readexactly(1)
        self.assertEqual((await self.ask("GET", "/api/health", Cookie=cookie))[0], 401)
        self.assertEqual((await self.open_ws(Cookie=cookie))[0], 401)
        self.assertEqual((await self.ask("GET", "/api/health", Cookie=other))[0], 200)

    async def test_phone_can_forget_itself(self):
        cookie = await self.pair()
        status, head, _ = await self.ask("POST", "/api/pair/forget", {}, Cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("Max-Age=0", head["set-cookie"])
        self.assertEqual((await self.ask("GET", "/api/health", Cookie=cookie))[0], 401)

    async def test_switching_off_closes_the_door(self):
        cookie = await self.pair()
        await self.ask("POST", "/api/phones/config", {"enabled": False}, at=PC)
        with self.assertRaises(OSError):
            await asyncio.wait_for(self.ask("GET", "/api/health", Cookie=cookie), 3)
        await self.ask("POST", "/api/phones/config", {"enabled": True}, at=PC)
        self.assertEqual((await self.ask("GET", "/api/health", Cookie=cookie))[0], 200)

    async def test_phones_have_their_own_fixed_port(self):
        """The PC's pages move when 8765 is taken. The phones' address must not."""
        self.assertNotIn(PHONE_PORT, (8765, *DEFAULT_FALLBACK_PORTS))
        self.app._phone_link_setup(False, LAN)
        self.assertEqual(self.app._lan_port, PHONE_PORT)

    async def test_busy_port_is_reported_and_phones_never_move(self):
        with socket.socket() as other:
            other.bind((LAN, self.app.lan_port))
            other.listen()
            self.assertTrue(await _answers(LAN, self.app.lan_port))
            data = json.loads((await self.ask("POST", "/api/phones/config", {"enabled": True}, at=PC))[2])
            self.assertIsNone(data["address"])
            self.assertIn(f"Port {self.app.lan_port} is used by another program", data["error"])
            status, _, body = await self.ask("POST", "/api/phones/code", {}, at=PC)
            self.assertEqual(status, 400)
            self.assertIn("is used by another program", json.loads(body)["error"])
        self.assertFalse(await _answers(LAN, self.app.lan_port))
        await self.app._phones_listen()  # what the watcher does every 10 seconds
        data = json.loads((await self.ask("GET", "/api/phones", at=PC))[2])
        self.assertEqual((data["address"], data["error"]), (f"http://{LAN}:{self.app.lan_port}", ""))

    async def test_program_on_all_addresses_counts_as_busy(self):
        """Windows would let both have the port, so only the question whether someone answers finds it."""
        with mock.patch("backend.ws_server._answers", return_value=True):
            data = json.loads((await self.ask("POST", "/api/phones/config", {"enabled": True}, at=PC))[2])
        self.assertIsNone(data["address"])
        self.assertIn("is used by another program", data["error"])

    async def test_link_shows_the_address_that_is_really_open(self):
        await self.pair()
        data = json.loads((await self.ask("POST", "/api/phones/code", {}, at=PC))[2])
        self.assertEqual(data["link"], "http://{}:{}/pair.html".format(*self.app.server._lan_server.sockets[0].getsockname()))

    async def test_off_and_on_again_with_a_phone_connected(self):
        cookie = await self.pair()
        self.assertEqual((await self.open_ws(Cookie=cookie))[0], 101)
        await self.ask("POST", "/api/phones/config", {"enabled": False}, at=PC)
        data = json.loads((await self.ask("POST", "/api/phones/config", {"enabled": True}, at=PC))[2])
        self.assertEqual(data["error"], "")
        self.assertEqual((await self.open_ws(Cookie=cookie))[0], 101)

    async def test_other_websites_are_refused(self):
        """Through a domain that points at this PC (Host), or straight from their page (Origin)."""
        cookie = await self.pair()
        for at, auth in ((PC, {}), (LAN, {"Cookie": cookie})):
            port = self.port(at)
            for headers in (
                {"Host": f"evil.example:{port}"},
                {"Host": f"evil.example:{port}", "Origin": f"http://evil.example:{port}"},
                {"Origin": "http://evil.example"},
                {"Origin": "null"},
                {"Origin": f"http://{at}:{port + 1}"},
                {"Sec_Fetch_Site": "cross-site", "Sec_Fetch_Mode": "no-cors"},
            ):
                sent = {**auth, **headers}
                self.assertEqual((await self.ask("GET", "/api/health", at=at, **sent))[0], 403, (at, headers))
                self.assertEqual((await self.ask("POST", "/api/nav/job", {}, at=at, **sent))[0], 403, (at, headers))
            for origin in ("http://evil.example", "null"):
                self.assertEqual((await self.open_ws(at, Origin=origin, **auth))[0], 403)
            self.assertEqual((await self.open_ws(at, Host=f"evil.example:{port}", **auth))[0], 403)
        self.assertEqual((await self.open_ws(Origin=None, Cookie=cookie))[0], 403)
        # The PC's own name for itself is not enough to come in from outside as "this PC"
        self.assertEqual((await self.ask("GET", "/api/health", Host=f"127.0.0.1:{self.app.lan_port}"))[0], 403)

    async def test_guessing_is_limited(self):
        await self.pair()
        code = self.app.phone_access.new_code()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(MAX_TRIES):
            self.assertEqual((await self.ask("POST", "/api/pair", {"code": wrong}))[0], 403)
        self.assertEqual((await self.ask("POST", "/api/pair", {"code": code}))[0], 429)
        self.assertEqual(self.app.phone_access.code_left_sec(), 0)
        self.assertEqual((await self.ask("POST", "/api/pair", {"code": "1" * 5000}))[0], 413)

    async def test_route_reaches_the_game_and_all_pages(self):
        cookie = await self.pair()
        _, reader = await self.open_ws(PC)
        status, _, body = await self.ask("POST", "/api/nav/ingame", {"waypoint": PIN}, Cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["nav"]["waypoint"]["name"], "Pin")
        async with asyncio.timeout(3):
            seen = b""
            while b"nav_updated" not in seen:
                seen += await reader.read(4096)
            while not self.app.to_game:
                await asyncio.sleep(0.01)
        self.assertEqual(self.app.to_game[-1]["name"], "Pin")
        self.assertEqual((await self.ask("POST", "/api/nav/ingame", {"waypoint": {"x": "no"}}, Cookie=cookie))[0], 400)


class PairingTests(Base):
    def setUp(self):
        super().setUp()
        self.now = 1000.0
        self.access = PhoneAccess(self.db, clock=lambda: self.now)

    def test_code_works_once_and_runs_out(self):
        code = self.access.new_code()
        self.assertTrue(self.access.pair(code, "A", "p1"))
        self.assertIsNone(self.access.pair(code, "B", "p1"))
        code = self.access.new_code()
        self.now += CODE_SEC
        self.assertIsNone(self.access.pair(code, "C", "p1"))
        self.assertIsNone(self.access.pair("", "D", "p2"))
        self.assertIsNone(self.access.pair("no code", "E", "p2"))
        self.assertEqual(len(self.access.phones), 1)

    def test_many_addresses_share_the_tries_for_one_code(self):
        code = self.access.new_code()
        for i in range(MAX_TRIES):
            self.assertIsNone(self.access.pair("x", "", f"p{i}"))
        self.assertIsNone(self.access.pair(code, "", "fresh"))

    def test_wait_ends(self):
        for _ in range(MAX_TRIES):
            self.access.pair("x", "", "p1")
        self.assertIsNone(self.access.pair(self.access.new_code(), "", "p1"))
        self.assertGreater(self.access.wait_sec("p1"), 0)
        self.assertEqual(self.access.wait_sec("p2"), 0)
        self.now += LOCK_SEC
        self.assertTrue(self.access.pair(self.access.new_code(), "", "p1"))

    def test_home_network_only(self):
        for address in ("192.168.1.20", "10.0.0.5", "172.16.4.4"):
            self.assertTrue(is_home_address(address))
        for address in ("8.8.8.8", "172.32.0.1", "100.64.0.1", "fe80::1", ""):
            self.assertFalse(is_home_address(address))


class RouteTests(unittest.TestCase):
    JOB = {
        "id": 7, "job_type": "courier", "stage": "to_pickup",
        "pickup": {"x": 1, "z": 2, "name": "Shop"}, "dropoff": {"x": 900, "z": 2, "name": "Home"},
    }

    def job(self, stage="to_pickup"):
        return job_waypoint({**self.JOB, "stage": stage}, None, {}, None)

    def test_follows_the_job(self):
        route = SharedRoute()
        self.assertTrue(route.follow(self.job(), None))
        self.assertEqual(route.waypoint["name"], "Shop")
        self.assertFalse(route.follow(self.job(), None))
        self.assertTrue(route.follow(self.job("to_dropoff"), None))
        self.assertEqual(route.waypoint["name"], "Home")
        self.assertTrue(route.follow(None, None))
        self.assertIsNone(route.waypoint)

    def test_exit_holds_until_the_next_stop(self):
        route = SharedRoute()
        route.follow(self.job(), None)
        route.set(None)
        self.assertFalse(route.follow(self.job(), None))
        self.assertTrue(route.show_job())
        route.set(None)
        self.assertTrue(route.follow(self.job("to_dropoff"), None))

    def test_job_route_returns_after_a_detour(self):
        route = SharedRoute()
        route.follow(self.job(), None)
        route.set(PIN)
        self.assertFalse(route.follow(self.job(), {"x": 500, "z": 500}))
        self.assertTrue(route.follow(self.job(), {"x": 101, "z": 201}))
        self.assertEqual(route.waypoint["name"], "Shop")

    def test_own_route_survives_the_end_of_a_job(self):
        route = SharedRoute()
        route.follow(self.job(), None)
        route.set(PIN)
        self.assertFalse(route.follow(None, {"x": 500, "z": 500}))
        self.assertEqual(route.waypoint["name"], "Pin")

    def test_taxi_goes_to_the_gate_until_the_lap_starts(self):
        job = {**self.JOB, "job_type": "taxi", "stage": "on_lap"}
        self.assertEqual(job_waypoint(job, None, {}, None)["jobStage"], "to_gate")
        self.assertIsNone(job_waypoint(job, None, {"armed": True}, None))


class SleepingPhoneTests(unittest.TestCase):
    def test_a_phone_that_stopped_reading_is_skipped_then_dropped(self):
        waiting, sent, aborted = [0], [], []
        transport = SimpleNamespace(
            is_closing=lambda: False, get_write_buffer_size=lambda: waiting[0], abort=lambda: aborted.append(1)
        )
        client = WebSocketClient(None, SimpleNamespace(transport=transport, write=sent.append))
        client.push(b"t", skippable=True)
        waiting[0] = LAGGING_BYTES + 1
        client.push(b"t", skippable=True)
        client.push(b"event")
        self.assertEqual(sent, [b"t", b"event"])
        waiting[0] = DROP_BYTES + 1
        client.push(b"event")
        self.assertTrue(client.closed and aborted)


class QrTests(unittest.TestCase):
    def test_same_code_as_the_one_a_reader_checked(self):
        """This exact code was read back correctly by an independent QR reader (quirc)."""
        rows = make_qr("http://192.168.1.50:8765/pair.html#123456")
        self.assertEqual({len(r) for r in rows}, {len(rows)})
        self.assertEqual(hashlib.sha256("".join(rows).encode()).hexdigest(), "47acaa9c9b97d7044520e226e3c15e947da930edffb87192ac0fd5db5c08b8ba")


if __name__ == "__main__":
    unittest.main()
