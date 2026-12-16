"""
EifelRP — who may talk to the server: this PC, and real phones that were paired with it.

This PC (127.0.0.1) needs no login. A phone on the home network sees only the pairing page until it
sends the short code shown on the PC. It then gets a long random token in a cookie that page scripts
can't read; the save keeps just a hash of it. Every request is also checked for the address it was
meant for (Host) and the page it came from (Origin), so a website open in a browser can't use the
server, not even with a domain name that points at this PC.
"""

from __future__ import annotations

from collections.abc import Callable
import hashlib
import hmac
import ipaddress
import secrets
import socket
import time
from typing import Any
from urllib.parse import urlsplit

from backend.database import EifelDatabase
from backend.ws_server import HttpRequest

META_KEY = "real_phones"
COOKIE = "eifelrp_phone"
COOKIE_SEC = 400 * 86400  # the longest a browser keeps one; it starts over at every visit
CODE_SEC = 300
MAX_TRIES = 5  # wrong codes before the code is void, and before that phone has to wait
LOCK_SEC = 300
MAX_PHONES = 10

PAIR_PAGE = "/pair.html"
PHONE_PAGE = "/phone.html"
# All that a phone without a pairing can reach: the page, its icon and name, and sending a code.
OPEN_TO_ALL = {
    ("GET", PAIR_PAGE),
    ("POST", "/api/pair"),
    ("GET", "/manifest.webmanifest"),
    ("GET", "/icons/phone-180.png"),
    ("GET", "/icons/phone-192.png"),
    ("GET", "/icons/phone-512.png"),
}
THIS_PC = {"127.0.0.1", "localhost"}
HOME_NETWORKS = [
    ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")
]


def is_home_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.version == 4 and any(ip in net for net in HOME_NETWORKS)


def home_addresses() -> list[str]:
    """This PC's home network addresses, the one that leads to the router first."""
    found: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))  # only asks Windows for the route, sends nothing
            found.append(str(probe.getsockname()[0]))
    except OSError:
        pass
    try:
        found += [str(info[4][0]) for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    return [a for a in dict.fromkeys(found) if is_home_address(a) and not a.startswith("127.")]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _cookie(req: HttpRequest) -> str:
    for part in req.headers.get("cookie", "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            return value
    return ""


class PhoneAccess:
    def __init__(
        self,
        db: EifelDatabase,
        *,
        force_on: bool = False,
        address: str | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.db = db
        self.force_on = force_on  # --lan: on for this run, whatever the setting says
        self.fixed_address = address  # --lan-address
        self._clock = clock
        saved = db.get_meta_json(META_KEY)
        saved = saved if isinstance(saved, dict) else {}
        self._enabled = saved.get("enabled") is True
        self.phones: list[dict[str, Any]] = [
            p for p in saved.get("phones") or [] if isinstance(p, dict) and p.get("id") and p.get("token_hash")
        ]
        self._code: str | None = None
        self._code_until = 0.0
        self._code_tries = 0
        self._wrong: dict[str, tuple[int, float]] = {}  # address -> wrong codes, time of the last one

    def _save(self) -> None:
        self.db.set_meta_json(META_KEY, {"enabled": self._enabled, "phones": self.phones})

    # --- Switch ---
    @property
    def enabled(self) -> bool:
        return self._enabled or self.force_on

    def set_enabled(self, on: bool) -> None:
        self._enabled = bool(on)
        if not on:
            self.force_on = False
            self._code = None
        self._save()

    def address(self) -> str | None:
        """Where real phones should reach this PC, or None while they may not."""
        if not self.enabled:
            return None
        if self.fixed_address:
            return self.fixed_address
        return next(iter(home_addresses()), None)

    # --- Pairing ---
    def new_code(self) -> str:
        if len(self.phones) >= MAX_PHONES:
            raise ValueError("Remove a phone first. Ten is the most.")
        self._code = f"{secrets.randbelow(1_000_000):06d}"
        self._code_until = self._clock() + CODE_SEC
        self._code_tries = 0
        return self._code

    def code_left_sec(self) -> int:
        return max(0, int(self._code_until - self._clock())) if self._code else 0

    def wait_sec(self, peer: str) -> int:
        """How long this address has to wait after too many wrong codes."""
        tries, last = self._wrong.get(peer, (0, 0.0))
        left = last + LOCK_SEC - self._clock()
        return int(left) + 1 if tries >= MAX_TRIES and left > 0 else 0

    def pair(self, code: str, name: str, peer: str) -> str | None:
        """The new phone's token, or None when the code is wrong, used or too old."""
        if self.wait_sec(peer):
            return None
        now = self._clock()
        valid = self._code is not None and now < self._code_until
        match = hmac.compare_digest(code.encode("utf-8"), (self._code or "no code").encode("utf-8"))
        if not (valid and match):
            self._wrong = {a: w for a, w in self._wrong.items() if now - w[1] < LOCK_SEC}
            self._wrong[peer] = (self._wrong.get(peer, (0, 0.0))[0] + 1, now)
            self._code_tries += 1
            if self._code_tries >= MAX_TRIES:
                self._code = None
            return None
        self._code = None
        self._wrong.pop(peer, None)
        token = secrets.token_urlsafe(32)
        clean = " ".join("".join(c if c.isprintable() else " " for c in name).split())[:40]
        self.phones.append(
            {
                "id": secrets.token_hex(8),
                "name": clean or "Phone",
                "token_hash": _hash(token),
                "paired_at": int(time.time()),
                "seen_at": int(time.time()),
            }
        )
        self._save()
        return token

    def phone_for(self, token: str) -> dict[str, Any] | None:
        found = None
        token_hash = _hash(token)
        for phone in self.phones:
            if hmac.compare_digest(token_hash, str(phone["token_hash"])):
                found = phone
        return found if token else None

    def remove(self, phone_id: str) -> bool:
        kept = [p for p in self.phones if p["id"] != phone_id]
        removed = len(kept) < len(self.phones)
        self.phones = kept
        if removed:
            self._save()
        return removed

    def seen(self, phone_id: str) -> None:
        for phone in self.phones:
            if phone["id"] == phone_id:
                phone["seen_at"] = int(time.time())
                self._save()

    def list_phones(self) -> list[dict[str, Any]]:
        return [{k: p.get(k) for k in ("id", "name", "paired_at", "seen_at")} for p in self.phones]

    # --- The guard in front of every request ---
    def guard(self, req: HttpRequest) -> tuple[int, Any] | None:
        refused = self._wrong_address(req) or self._foreign_page(req)
        if refused or not req.remote:
            return refused
        if not self.enabled or not is_home_address(req.peer):
            return 403, {"error": "Real phones are switched off on the PC."}
        token = _cookie(req)
        phone = self.phone_for(token)
        page = req.method in ("GET", "HEAD")
        if phone is None:
            if (req.method, req.path) in OPEN_TO_ALL:
                return None
            if page and req.path in ("/", "/index.html", PHONE_PAGE):
                req.reply_headers["Location"] = PAIR_PAGE
                return 302, {"error": "Pair this phone first."}
            return 401, {"error": "Pair this phone first."}
        req.phone_id = str(phone["id"])
        if page and req.path in ("/", "/index.html", PAIR_PAGE):
            req.reply_headers["Location"] = PHONE_PAGE + "#"  # the # drops the code from the address
            return 302, {}
        if page and req.path == PHONE_PAGE:
            req.reply_headers["Set-Cookie"] = cookie_header(token)
        return None

    @staticmethod
    def _wrong_address(req: HttpRequest) -> tuple[int, Any] | None:
        """DNS rebinding: a website's own domain can point at this PC, but the Host stays that domain."""
        try:
            host = (urlsplit("//" + req.headers.get("host", "")).hostname or "").lower()
        except ValueError:
            host = ""
        if req.remote:
            pc = socket.gethostname().lower()
            own = {req.local, pc, pc + ".local"}
        else:
            own = THIS_PC
        return None if host in own else (403, {"error": "Wrong address."})

    @staticmethod
    def _foreign_page(req: HttpRequest) -> tuple[int, Any] | None:
        """Another website using the server through someone's browser."""
        refusal = 403, {"error": "Not from this page."}
        origin = req.headers.get("origin")
        if origin is not None:
            return None if origin.lower() == f"http://{req.headers.get('host', '').lower()}" else refusal
        if req.remote and "upgrade" in req.headers:
            return refusal  # browsers always name the page that opens a WebSocket
        foreign = req.headers.get("sec-fetch-site") in ("cross-site", "same-site")
        return refusal if foreign and req.headers.get("sec-fetch-mode") != "navigate" else None


def cookie_header(token: str) -> str:
    return f"{COOKIE}={token}; Max-Age={COOKIE_SEC}; Path=/; HttpOnly; SameSite=Strict"


FORGET_COOKIE = f"{COOKIE}=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict"
