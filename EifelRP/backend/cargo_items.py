"""
Every load in up to three sizes: what it is, how many pieces, how big and how heavy.

The one table for both sides: contracts take the numbers from here, and tools/make_cargo.py
builds one object for each row. A size is a different thing to carry (one oil can, a case of
six, two cases), never the same thing scaled.

A job keeps its load's title in `cargo`, as before. Its size belongs in a field of its own,
`cargo_size`. A job without that field, from an older save, has the size in `USUAL`, with the
same numbers it always had in CARGO_SPECS. This file imports nothing from the app.
"""

from __future__ import annotations

from typing import NamedTuple

SIZES = ("small", "medium", "large")


class Variant(NamedTuple):
    key: str  # the object: its function in tools/cargo_shapes.py and its file name. Never rename one, saved cars use it
    name: str  # in the game's menu, after "Cargo: "
    pieces: int
    liters: float  # one piece
    kg: float  # one piece

    @property
    def spec(self) -> tuple[int, float, float]:
        """What plan_cargo wants."""
        return self.pieces, self.liters, self.kg


V = Variant
# title on the courier board: (small, medium, large). None: this load doesn't come in that size.
LOADS: dict[str, tuple[Variant | None, Variant | None, Variant | None]] = {
    "Carbon Brake Pad Set": (
        V("brake_pads_axle", "Brake Pads, One Axle", 1, 3, 4.5), V("brake_pads", "Brake Pads", 1, 6, 9),
        V("brake_pads_crate", "Brake Pad Crate", 1, 18, 27)),
    "Telemetry Wiring Harness": (
        V("wiring_loom", "Sensor Loom", 1, 3, 1), V("wiring", "Wiring Harness", 1, 12, 4),
        V("wiring_reels", "Wiring Reels", 1, 30, 10)),
    "Forged Center-Lock Nuts": (
        V("wheel_nuts", "Center-Lock Nuts", 1, 2, 2), V("wheel_nuts_case", "Nut and Socket Case", 1, 8, 8),
        V("wheel_gun", "Wheel Gun Kit", 1, 20, 18)),
    "Öhlins Damper Valve Kit": (
        V("damper_single", "Single Damper", 1, 3, 2.5), V("dampers", "Damper Kit", 1, 8, 6),
        V("coilovers", "Set of Coilovers", 1, 35, 24)),
    "Race Brake Fluid Crate": (
        V("brake_fluid_pair", "Brake Fluid, Two Bottles", 1, 3, 2.5), V("brake_fluid", "Brake Fluid Crate", 1, 18, 14),
        V("brake_fluid_stack", "Brake Fluid, Two Crates", 2, 18, 14)),
    "Front Splitter Brackets": (
        V("bracket_bag", "Bracket Bag", 1, 5, 2), V("brackets", "Splitter Brackets", 1, 25, 5),
        V("splitter", "Splitter and Brackets", 1, 60, 12)),
    "Titanium Lug Bolt Case": (
        V("bolt_case", "Bolt Case", 1, 3, 3), V("bolt_tower", "Stacked Bolt Cases", 1, 9, 9),
        V("bolt_cabinet", "Bolt Cabinet", 1, 30, 24)),
    "Hot Paddock Espresso Crate": (
        V("espresso_tray", "Coffee Tray", 1, 8, 2.5), V("espresso", "Espresso Crate", 1, 30, 8),
        V("espresso_machine", "Espresso Machine", 1, 65, 22)),
    "VIP Hospitality Passes": (
        V("passes", "VIP Passes", 1, 1, 0.5), V("passes_tray", "Tray of Passes", 1, 5, 2),
        V("passes_box", "Welcome Packs", 1, 16, 6)),
    "Race-Team Catering Boxes": (
        V("catering_one", "Catering Box", 1, 32, 6), V("catering_two", "Two Catering Boxes", 2, 32, 6),
        V("catering", "Catering Boxes", 4, 32, 6)),
    "Driver Suit Garment Bag": (
        V("suit_box", "Folded Race Suit", 1, 12, 2), V("garment_bag", "Garment Bag", 1, 35, 4),
        V("suit_trunk", "Team Suit Trunk", 1, 80, 14)),
    "Artisan Bakery Delivery": (
        V("bakery_bag", "Bakery Bag", 1, 10, 2), V("bakery", "Bakery Trays", 2, 28, 5),
        V("bakery_stack", "Stack of Bakery Trays", 4, 28, 5)),
    "Signed Team Merch Parcel": (
        V("merch_cap", "Signed Cap Box", 1, 6, 1), V("merch", "Merch Parcel", 1, 20, 4),
        V("merch_stack", "Merch Boxes", 3, 20, 4)),
    "10W-60 Motorsport Oil Case": (
        V("oil_can", "Oil Can", 1, 6, 4.5), V("oil", "Oil Case", 1, 18, 12),
        V("oil_stack", "Two Oil Cases", 2, 18, 12)),
    "Octane Additive Drums": (
        V("octane_can", "Octane Jerry Can", 1, 7, 5), V("octane", "Octane Drums", 2, 30, 27),
        V("octane_four", "Four Octane Drums", 4, 30, 27)),
    "Digital Tyre Gauge Kit": (
        V("gauge", "Tire Gauge Kit", 1, 2, 1), V("gauge_case", "Tire Gauge Case", 1, 10, 4),
        V("inflator", "Tire Inflator", 1, 30, 14)),
    "Station Relay & Fuse Pack": (
        V("fuses", "Relay and Fuse Box", 1, 4, 2), V("fuse_drawers", "Fuse Drawers", 1, 12, 6),
        V("relay_cabinet", "Relay Cabinet", 1, 35, 20)),
    "Brake Cleaner Bulk Carton": (
        V("cleaner_pack", "Brake Cleaner Four-Pack", 1, 4, 2), V("cleaner", "Brake Cleaner Carton", 1, 24, 12),
        V("cleaner_stack", "Two Brake Cleaner Cartons", 2, 24, 12)),
    "Marshal Radio Batteries": (
        V("battery_one", "Radio Battery", 1, 3, 3.5), V("batteries", "Radio Batteries", 1, 10, 11),
        V("battery_rack", "Battery Charging Rack", 3, 10, 11)),
    "Timing Transponder Case": (
        V("transponder_pouch", "Transponder Pouch", 1, 4, 2), V("transponders", "Transponder Case", 1, 16, 7),
        V("timing_rack", "Timing Equipment Case", 1, 48, 18)),
    "Trackside Press Lens Box": (
        V("lens_tube", "Single Press Lens", 1, 7, 3), V("lens", "Press Lens Case", 1, 28, 9),
        V("lens_trunk", "Press Camera Trunk", 1, 70, 20)),
    "Touristenfahrten Wristbands": (
        V("wristbands", "Wristbands", 1, 2, 1), V("wristband_rolls", "Wristband Rolls", 1, 8, 3),
        V("wristband_carton", "Wristband Carton", 1, 24, 9)),
    "Steward Briefing Folder": (
        V("folder", "Briefing Folder", 1, 2, 1.2), V("binders", "Bundle of Binders", 1, 8, 5),
        V("document_box", "Document Box", 1, 22, 12)),
    "Urgent Courier Satchel": (
        V("pouch", "Courier Pouch", 1, 4, 1.5), V("satchel", "Courier Satchel", 1, 14, 4),
        V("duffel", "Courier Duffel Bag", 1, 40, 10)),
    "Sealed Motorsport Parcel": (
        V("parcel_flat", "Flat Parcel", 1, 6, 2.5), V("box", "Cardboard Box", 1, 22, 8),
        V("parcel_stack", "Stack of Parcels", 3, 22, 8)),
    "Spare Key & Logbook Drop": (
        V("logbook", "Keys and Logbook", 1, 1, 0.5), V("key_case", "Key Case", 1, 5, 2),
        V("key_cabinet", "Key Cabinet", 1, 16, 8)),
    "Priority Eifel Dispatch": (
        V("dispatch", "Priority Dispatch", 1, 5, 2), V("dispatch_case", "Priority Case", 1, 16, 6),
        V("dispatch_crate", "Priority Crate", 1, 45, 16)),
    # Big jobs
    "Set of Four Slicks": (
        V("slick_one", "One Slick", 1, 130, 11), V("slick_two", "Two Slicks", 2, 130, 11),
        V("slick", "Four Slicks", 4, 130, 11)),
    "Crated Gearbox": (None, None, V("gearbox", "Crated Gearbox", 1, 180, 85)),
    "Team Dinner for Forty": (
        V("dinner_one", "Dinner Box", 1, 45, 9), V("dinner_three", "Three Dinner Boxes", 3, 45, 9),
        V("dinner", "Team Dinner", 6, 45, 9)),
    "Folding Pit Lounge": (
        V("chair", "Folding Chair", 1, 40, 5), V("chairs_table", "Chairs and Table", 1, 150, 18),
        V("lounge", "Folding Pit Lounge", 3, 150, 18)),
    "Workshop Compressor": (
        V("compressor_hand", "Portable Compressor", 1, 22, 10), V("compressor_cart", "Small Compressor", 1, 80, 28),
        V("compressor", "Workshop Compressor", 1, 200, 60)),
    "Pallet of Washer Fluid": (
        V("washer_fluid_one", "Washer Fluid Crate", 1, 25, 21), V("washer_fluid_three", "Three Washer Fluid Crates", 3, 25, 21),
        V("washer_fluid", "Washer Fluid", 8, 25, 21)),
    "Grandstand Banner Rolls": (
        V("banner_flags", "Bundle of Flags", 1, 15, 4), V("banner_pair", "Two Banner Rolls", 2, 60, 12),
        V("banners", "Banner Rolls", 5, 60, 12)),
    "Marshal Post Generator": (
        V("power_pack", "Battery Power Pack", 1, 25, 14), V("generator_case", "Suitcase Generator", 1, 60, 24),
        V("generator", "Generator", 1, 160, 70)),
    "Village Band Drum Kit": (
        V("snare", "Snare Drum", 1, 20, 5), V("drum_pair", "Two Drums", 2, 75, 8),
        V("drum_kit", "Drum Kit", 5, 75, 8)),
    "Box of Workshop Manuals": (
        V("manual_bundle", "Tied Manuals", 1, 8, 6), V("manual_boxes", "Two Boxes of Manuals", 2, 24, 15),
        V("manuals", "Workshop Manuals", 6, 24, 15)),
    # New: not on the courier board yet
    "Mechanic's Tools": (
        V("toolbox", "Toolbox", 1, 14, 9), V("tool_case", "Tool Case", 1, 38, 24),
        V("tool_chest", "Wheeled Tool Chest", 1, 95, 48)),
    # Night work: three loads of their own, already one of each size
    "Unmarked Envelope": (V("envelope", "Unmarked Envelope", 1, 1, 0.5), None, None),
    "Unmarked Package": (None, V("package", "Unmarked Package", 1, 12, 6), None),
    "Unmarked Crate": (None, None, V("crate", "Unmarked Crate", 1, 60, 25)),
}
del V

# The size a load had before there were sizes. All others were medium.
USUAL: dict[str, str] = {
    **{title: "small" for title in (
        "Forged Center-Lock Nuts", "Titanium Lug Bolt Case", "VIP Hospitality Passes", "Digital Tyre Gauge Kit",
        "Station Relay & Fuse Pack", "Touristenfahrten Wristbands", "Steward Briefing Folder",
        "Spare Key & Logbook Drop", "Priority Eifel Dispatch", "Unmarked Envelope")},
    **{title: "large" for title in (
        "Race-Team Catering Boxes", "Set of Four Slicks", "Crated Gearbox", "Team Dinner for Forty",
        "Folding Pit Lounge", "Workshop Compressor", "Pallet of Washer Fluid", "Grandstand Banner Rolls",
        "Marshal Post Generator", "Village Band Drum Kit", "Box of Workshop Manuals", "Unmarked Crate")},
}


def sizes(title: str) -> list[str]:
    """The sizes this load comes in, small to large."""
    return [size for size, one in zip(SIZES, LOADS.get(title, ())) if one]


def variant(title: str, size: str | None = None) -> Variant | None:
    """The load in this size, or in its usual one when the size is missing or unknown. None: no such load."""
    row = dict(zip(SIZES, LOADS.get(title, ())))
    return row.get(str(size)) or row.get(USUAL.get(title, "medium"))
