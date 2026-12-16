"""Every control has a tip, every tip has a text, and every text is used."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.database import EifelDatabase

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
PAGES = ("phone.html", "index.html")
NOT_APP = ("tip_texts.js", "tip_check.js")
KEY = r"[a-z]+\.[a-z0-9_]+"


def read(name: str) -> str:
    return (FRONTEND / name).read_text(encoding="utf-8")


def load_texts() -> dict[str, str]:
    pairs = re.findall(rf'^  "({KEY})": ("(?:[^"\\]|\\.)*"),$', read("js/tip_texts.js"), re.M)
    texts = {key: json.loads(text) for key, text in pairs}
    assert len(texts) == len(pairs), "the same key is in tip_texts.js twice"
    return texts


TEXTS = load_texts()
SCRIPTS = {p.name: p.read_text(encoding="utf-8") for p in (FRONTEND / "js").glob("*.js") if p.name not in NOT_APP}


def setting_keys() -> set[str]:
    """The career settings get their key from their own name."""
    table = SCRIPTS["career.js"].split("const SETTINGS = [", 1)[1].split("];", 1)[0]
    return {f"setting.{key}" for key in re.findall(r'^\s*\["(\w+)"', table, re.M)}


def used_keys() -> set[str]:
    keys = setting_keys()
    for page in PAGES:
        keys.update(re.findall(r'data-tip="([^"]*)"', read(page)))
    groups = {key.split(".")[0] for key in TEXTS}
    for source in SCRIPTS.values():
        keys.update(k for k in re.findall(rf'"({KEY})"', source) if k.split(".")[0] in groups and not k.endswith((".js", ".css")))
    return keys


class Controls(HTMLParser):
    """Collects buttons, fields and links that have no tip of their own or around them."""

    VOID = {"input", "br", "img", "link", "meta", "hr"}

    def __init__(self) -> None:
        super().__init__()
        self.open: list[tuple[str, bool]] = []
        self.missing: list[str] = []
        self.titles: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        has = "data-tip" in a or any(tip for _, tip in self.open)
        if tag in ("button", "a", "select", "textarea", "canvas", "input") and a.get("type") != "hidden" and not has:
            self.missing.append(self.get_starttag_text())
        if "title" in a:
            self.titles.append(self.get_starttag_text())
        if tag not in self.VOID:
            self.open.append((tag, "data-tip" in a))

    def handle_startendtag(self, tag, attrs):
        depth = len(self.open)
        self.handle_starttag(tag, attrs)
        del self.open[depth:]

    def handle_endtag(self, tag):
        while self.open and self.open.pop()[0] != tag:
            pass


class TestTipTexts(unittest.TestCase):
    def test_every_key_has_a_text(self):
        self.assertEqual(sorted(used_keys() - TEXTS.keys()), [])

    def test_every_text_is_used(self):
        self.assertEqual(sorted(TEXTS.keys() - used_keys() - {"tips.start", "tips.none"}), [])
        self.assertIn('"tips.start"', SCRIPTS["tips.js"])
        self.assertIn('"tips.none"', SCRIPTS["tips.js"])

    def test_texts_are_short_whole_sentences(self):
        for key, text in TEXTS.items():
            with self.subTest(key=key):
                self.assertLessEqual(len(text), 105)
                self.assertRegex(text, r"^[A-Z0-9].*\.$")
                self.assertNotRegex(text, r"[$]|\bmiles? per|\blbs?\b|Click here")


class TestControls(unittest.TestCase):
    def test_every_control_in_the_pages_has_a_tip(self):
        for page in PAGES:
            parser = Controls()
            parser.feed(read(page))
            self.assertEqual(parser.missing, [], page)

    def test_no_native_tooltips_next_to_ours(self):
        for page in PAGES:
            parser = Controls()
            parser.feed(read(page))
            self.assertEqual(parser.titles, [], page)
        for name, source in SCRIPTS.items():
            self.assertNotRegex(source, r"\.title = |setAttribute\(\"title\"", name)

    def test_every_button_made_in_a_script_gets_a_tip(self):
        # The two `button` helpers are called through tip(), which the second check makes sure of.
        for name, source in SCRIPTS.items():
            lines = source.split("\n")
            for i, line in enumerate(lines):
                where = f"{name}:{i + 1}: {line.strip()}"
                if re.search(r'(createElement|make)\("button"', line) and "gar-act-btn nav-item ${cls}" not in line:
                    # A chip may take its tip from the box around it, made just before.
                    self.assertIn("tip(", "\n".join(lines[max(0, i - 4) : i + 30]), where)
                if re.search(r"\b(payButton|button)\(", line) and not re.search(r"function |const btn = |import |\btip\(", line):
                    self.fail(where)


class TestSwitch(unittest.TestCase):
    def test_tips_switch_is_on_by_default_and_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = EifelDatabase(Path(tmp) / "t.db", Path(tmp) / "pois.json")
            try:
                self.assertIs(db.get_overlay_config()["tips"], True)
                db.set_overlay_config({"tips": False})
                self.assertIs(db.get_overlay_config()["tips"], False)
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
