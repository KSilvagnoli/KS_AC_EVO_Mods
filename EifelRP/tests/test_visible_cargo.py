"""Cargo objects and the rest of EifelRP: never sold or billed, shown on a job, and a warning online."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from backend import ingame_workshop
from backend.cargo import CargoEngine
from backend.car_catalog import CAR_BY_ID, base_car, match_catalog_car
from backend.cargo_layout import FOLDERS, MENU_NAMES
from backend.career import CareerEngine
from backend.contracts import ContractEngine
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from backend.real_weight import SessionLog
from backend.router import EifelRoadRouter
from backend.visible_cargo import CARS, PACKAGE, VisibleCargo
from backend.workshop import SUFFIX, Workshop
from make_cargo import blob, number, package

CAR = "content\\cars\\ks_mazda_mx5_na\\"
WING = CAR + "presets\\parts\\wing.compatiblepart"
LIP = CAR + "presets\\parts\\lip.compatiblepart"
DRUMS = CAR + "presets\\parts\\eifelrp_cargo_drum_kit.compatiblepart"
LOCAL = "[server] [error] Established connection to server :0 (yay, this is good)\n"
ONLINE = "[server] [error] Established connection to server 45.136.30.30:4584 (yay, this is good)\n"
PAGE = "[gameface] [info] Storing origin /{}\n"
STOP = {"name": "A", "x": 0.0, "z": 0.0, "radius_m": 30.0, "category": "garage"}


def saved_car(*parts, folder="ks_mazda_mx5_na", rim=""):
    """The fields of ACE's file that EifelRP reads."""
    car = blob(1, f"content\\cars\\{folder}\\x.actor") + blob(10, blob(1, "x")) + (blob(20, blob(1, rim)) if rim else b"") + b"".join(blob(30, blob(1, p) + number(102, 20)) for p in parts)
    return blob(2, car)


def our_package(*objects, folder=CARS["mazda_mx5_na"]):
    """A package with these (key, description) parts, in the game's own format."""
    files = {}
    for key, text in objects:
        part = f"content\\cars\\{folder}\\presets\\parts\\eifelrp_cargo_{key}"
        files |= {part + ".compatiblepart": blob(1, part + ".carpart"), part + ".carpart": blob(2, text)}
    return package(files, 1)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = EifelDatabase(self.dir / "c.db", self.dir / "pois.json")
        self.addCleanup(self.db.close)
        self.logs = self.dir / "Logs"
        self.logs.mkdir()
        self.log = self.logs / "log-1.txt"


class Shop(Base):
    def setUp(self):
        super().setUp()
        self.app, self.cars = self.dir / "app", self.dir / "p" / "OpenData" / "SavedCars"
        self.app.mkdir()
        self.cars.mkdir(parents=True)
        old, ingame_workshop.send_builds.__defaults__ = ingame_workshop.send_builds.__defaults__, (self.app,)
        self.addCleanup(setattr, ingame_workshop.send_builds, "__defaults__", old)
        self.now = 0.0
        self.shop = self.open()

    def open(self):
        return Workshop(self.db, self.dir, ingame_workshop.GameLog(self.logs))

    def save(self, letter, *parts, folder="ks_mazda_mx5_na"):
        (self.cars / f"{folder}_{letter * 36}{SUFFIX}").write_bytes(saved_car(*parts, folder=folder))

    def poll(self):
        self.now += 10.0
        return self.shop.poll(self.now)

    def labels(self):
        return [p["label"] for c in self.shop.get_snapshot({"mazda_mx5_na"}, True, None)["cars"] for p in c["parts"]]

    def test_a_fitted_object_is_invisible_to_the_shop(self):
        self.save("a")
        self.poll()
        self.save("a", DRUMS)
        self.poll()
        car = self.shop.get_car("a" * 36)
        self.assertEqual((car["parts"], self.shop.unpaid_for("mazda_mx5_na"), self.labels()), ([], 0.0, []))
        build = self.shop.save_build("a" * 36, "Touge")
        self.assertEqual(build["parts"], [])

    def test_objects_are_never_for_sale(self):
        rows = [[DRUMS, "Cargo Drum Kit", "part", "", 1, 0], [WING, "Wing", "part", "", 0, 0]]
        self.log.write_text(f"[ui] KSWPARTS {json.dumps({'car': 'ks_mazda_mx5_na', 'i': 0, 'n': 1, 'rows': rows})} \n")
        self.save("a")
        self.poll()
        shelf = self.shop.get_snapshot({"mazda_mx5_na"}, True, None)["cars"][0]["shelf"]
        self.assertEqual([p["key"] for p in shelf], [WING])
        with self.assertRaises(ValueError):
            self.shop.quote("a" * 36, DRUMS, None)

    def test_lists_and_builds_from_before_are_cleaned(self):
        self.db.set_meta_json("workshop_lists", {"ks_mazda_mx5_na": [[DRUMS, "", "part", "", 1, 0]]})
        part = {"key": DRUMS, "label": "x", "slot": 0, "slot_label": "", "group": "body"}
        self.db.set_meta_json("workshop_builds", [{"id": "1", "name": "B", "guid": "g", "folder": "ks_mazda_mx5_na", "parts": [part]}])
        self.shop = self.open()
        self.assertEqual(self.shop.lists, {"ks_mazda_mx5_na": []})
        self.assertEqual(self.shop.builds[0]["parts"], [])

    def test_a_part_is_bought_once_for_every_copy(self):
        self.save("a")
        self.save("b")
        self.poll()
        self.save("a", WING)
        self.save("b", WING)
        self.poll()
        price = self.shop.bill(self.shop.get_car("a" * 36))
        self.assertGreater(price, 0.0)
        self.assertEqual(self.shop.unpaid_for("mazda_mx5_na"), price)
        self.shop.mark_paid("a" * 36)
        self.assertEqual(self.shop.unpaid_for("mazda_mx5_na"), 0.0)
        self.save("b", WING, LIP)
        self.poll()
        self.assertEqual([p["key"] for p in self.shop.unpaid(self.shop.get_car("b" * 36))], [LIP])

    def test_an_ordered_part_is_owned_by_the_other_copy(self):
        self.shop.lists = {"ks_mazda_mx5_na": [[WING, "", "part", "", 0, 0]]}
        self.save("a")
        self.save("b")
        self.poll()
        self.shop.order("a" * 36, WING)
        self.assertEqual(self.shop.quote("b" * 36, WING, None)["price"], 0.0)

    def test_a_new_copy_is_not_a_way_to_free_parts(self):
        self.save("a")
        self.poll()
        self.shop = self.open()  # also when the copy was made while EifelRP was closed
        self.save("b", WING)
        self.poll()
        self.assertEqual([p["key"] for p in self.shop.unpaid(self.shop.get_car("b" * 36))], [WING])

    def test_the_cargo_car_is_the_same_car(self):
        """What is paid on the MX-5 is paid on its cargo car, and the other way around."""
        own = FOLDERS["mazda_mx5_na"]
        self.save("a", WING)
        self.poll()
        rim = saved_car(WING, folder=own, rim=CAR + "skins\\factory.compatiblerim")
        (self.cars / f"{own}_{'b' * 36}{SUFFIX}").write_bytes(rim)
        self.poll()
        self.assertEqual(self.shop.unpaid_for("mazda_mx5_na"), 0.0)  # factory wheels come with it
        snap = self.shop.get_snapshot({"mazda_mx5_na"}, True, None)["cars"]
        self.assertEqual({(c["model"], c["folder"], c["owned"]) for c in snap}, {("Mazda MX-5 NA", "ks_mazda_mx5_na", True)})
        self.save("b", WING, LIP, folder=own)
        self.poll()
        self.assertEqual([p["key"] for p in self.shop.unpaid(self.shop.get_car("b" * 36))], [LIP])  # but a new part is a new part
        self.shop.mark_paid("b" * 36)
        self.save("a", WING, LIP)
        self.poll()
        self.assertEqual(self.shop.unpaid_for("mazda_mx5_na"), 0.0)

    def test_names_of_the_cargo_car(self):
        for car, folder in FOLDERS.items():
            name = CAR_BY_ID[car]["name"]
            self.assertEqual((base_car(MENU_NAMES[car]), base_car(name)), (name, name))
            self.assertEqual(match_catalog_car(base_car(folder).removeprefix("ks_").replace("_", " "))["id"], car)
            self.assertLess(len(MENU_NAMES[car]), 33)  # what the game's shared memory holds
        self.assertEqual(base_car("ks_mazda_mx5_na"), "ks_mazda_mx5_na")

    def test_first_start_takes_every_car_as_it_is(self):
        self.save("a", WING)
        self.save("b", LIP)
        self.poll()
        self.assertEqual(self.shop.unpaid_for("mazda_mx5_na"), 0.0)

    def test_paid_list_keeps_its_old_shape(self):
        """The original EifelRP reads the same save: a list of keys for each saved copy."""
        self.save("a", WING)
        self.poll()
        self.assertEqual(self.db.get_meta_json("workshop_paid"), {"a" * 36: [WING]})


class Phone(Base):
    def setUp(self):
        super().setUp()
        garage = GarageEngine(self.db)
        garage.buy_catalog_car("mazda_mx5_na")
        self.career = CareerEngine(self.db, garage)
        self.cargo = CargoEngine(self.db, garage, self.career)
        self.jobs = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"))
        self.cargo.attach(self.jobs)
        self.session = SessionLog(self.logs)
        self.visible = self.cargo.visible = VisibleCargo(self.cargo, self.session, self.dir)
        (self.dir / PACKAGE).write_bytes(our_package(("drum_kit", "Cargo Drum Kit"), ("box", "Cargo Cardboard Box"), ("oil", "Cargo Oil Case"), ("oil_stack", "Cargo Two Oil Cases")))
        self.now = 0.0

    def tick(self, text="", connected=True):
        with open(self.log, "a") as log:
            log.write(text)
        self.session.look()
        self.now += 5.0
        return self.visible.update({"connected": connected}, self.now)

    def job(self, **more):
        self.jobs.active = {"id": "j", "job_type": "courier", "cargo": "Village Band Drum Kit", "stage": "to_pickup",
                            "pickup": STOP, "dropoff": STOP, **more}
        return self.jobs.get_snapshot()["active"].get("object")

    def test_job_names_its_object(self):
        self.tick(LOCAL)
        self.assertEqual(self.job(), {"name": "Cargo: Drum Kit"})
        self.assertEqual(self.job(cargo="Something from an old save"), {"name": "Cargo: Cardboard Box"})
        self.assertIsNone(self.job(job_type="passenger"))
        self.cargo.last_car = "porsche_935"
        self.assertEqual(self.job(), {"name": ""})

    def test_the_size_of_the_job_picks_the_object(self):
        self.tick(LOCAL)
        self.assertEqual(self.job(cargo="10W-60 Motorsport Oil Case"), {"name": "Cargo: Oil Case"})
        self.assertEqual(self.job(cargo="10W-60 Motorsport Oil Case", cargo_size="large"), {"name": "Cargo: Two Oil Cases"})

    def test_only_objects_the_package_holds_are_named(self):
        """The no-swap test has the same file name, but holds just one box without our names."""
        self.tick(LOCAL)
        (self.dir / PACKAGE).write_bytes(our_package(("box", "Cardboard box (EifelRP)")))
        self.assertEqual(self.tick(), (True, None))
        self.assertIsNone(self.job())
        self.assertEqual(self.job(cargo="Sealed Motorsport Parcel"), {"name": "Cardboard box (EifelRP)"})
        self.assertIn(PACKAGE, self.tick(ONLINE)[1]["message"])

    def test_every_package_of_ours_warns(self):
        (self.dir / PACKAGE).unlink()
        (self.dir / "EifelRP_Cargo_Broken.kspkg").write_bytes(b"half copied")
        (self.dir / "renamed.kspkg").write_bytes(our_package(("box", "Cargo Cardboard Box")))
        (self.dir / "someone_elses.kspkg").write_bytes(package({"content\\cars\\x\\presets\\parts\\y.compatiblepart": b"1"}, 1))
        message = self.tick(ONLINE)[1]["message"]
        self.assertIn("EifelRP_Cargo_Broken.kspkg and renamed.kspkg", message)
        self.assertNotIn("someone_elses", message)

    def test_a_package_is_read_once(self):
        self.tick(LOCAL)
        with mock.patch("backend.visible_cargo.objects_in", side_effect=AssertionError("read again")):
            self.tick()

    def test_switch(self):
        self.tick(LOCAL)
        self.career.set_config({"visible_cargo": False})
        self.assertEqual(self.tick(), (True, None))
        self.assertIsNone(self.job())
        self.assertIn(PACKAGE, self.tick(ONLINE)[1]["message"])  # the warning has no switch

    def test_no_package_says_nothing(self):
        (self.dir / PACKAGE).unlink()
        self.tick(LOCAL)
        self.assertEqual(self.tick(ONLINE), (False, None))
        self.assertIsNone(self.job())
        self.assertEqual(self.visible.alert(), "")

    def test_warning_before_and_on_a_server(self):
        self.assertIsNone(self.tick(LOCAL + PAGE.format("menu.html|main/main"))[1])
        self.assertEqual(self.visible.alert(), "")
        event = self.tick(PAGE.format("multiplayer.html|multiplayer/serverlist/freeroam"))[1]
        self.assertEqual((self.visible.state, event["title"]), ("joining", "Before You Go Online"))
        self.assertEqual(self.tick(), (False, None))  # once
        self.assertTrue(self.visible.alert().startswith("Before You Go Online: "))
        self.assertIsNotNone(self.tick(ONLINE)[1])
        self.assertEqual(self.visible.state, "online")
        self.tick(LOCAL + PAGE.format("singleplayer.html|singleplayer/freeroam"))
        self.assertEqual((self.visible.state, self.visible.alert()), ("ok", ""))

    def test_a_closed_game_is_no_server(self):
        self.tick(ONLINE)
        self.tick(connected=False)
        self.assertEqual(self.visible.alert(), "")


if __name__ == "__main__":
    unittest.main()
