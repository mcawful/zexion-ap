"""Generate worlds/zexion/data.py, the APWorld's map and rules, from the game's own files.

    gen_world_data.py [--cells FILE] [--starts FILE] [--backup FOLDER] [--mode NAME=SAVE ...]

Reads (all copies in lab/, never the game folder):

- RandoCells (``game_data.py RandoCells`` copies it to lab/data/<build>/);
- for each of the three modes, a randomizer save made right at the start of a seed in that
  mode, for its item pool, starting inventory and settings (by default slots 7 (Easy),
  8 (Standard) and 9 (OHKO) of a backup in lab/backups/, ``--backup`` names it;
  docs/re/randocells.md, "The randomizer's modes"); ``--mode`` replaces one mode's save; the
  location list is the same in every seed;
- the start-room candidates (lab/data/<build>/start-candidates.json, docs/re/save-format.md;
  for B4, B1's: ``STARTS_BUILD``);
- the game's exe (lab/data/<build>/Zexion.exe, ``game_data.py --exe``), for each mode's preset
  of the randomizer menu (docs/re/memory.md, "The game-mode panel"), which the client's
  ARCHIPELAGO choice sets up; each preset is checked against the mode's fresh save;
- MapData and Text (``game_data.py MapData Text``), for the area each location and start room
  is in, as the pause screen's REGION: names it (docs/re/locations.md, "Location names"), and
  MapData for the cells holding Zexion (the core goal, ``CORE``: docs/re/locations.md, "The
  core goal is Zexion's cell in the core") and the Bomb Box Secret Shuffle makes a location
  (``secret_location``, ``SECRET_LOCATION``).

Cells joined by always-open passages are merged into one region, and each conditional passage
between two regions becomes an entrance carrying the requirement list of the cell it leaves
from (docs/re/locations.md, "Regions are cells joined by open passages" and "The region graph
holds what the settings reach"). The map is shared by all modes. The generator refuses data
where a mode's start rooms reach different regions or locations with every item. The output is
a Python module of plain data, which worlds/zexion turns into regions and rules
(worlds/zexion/logic.py, reach.py); each mode's lists here (``regions``, ``location_indices``,
``sphere0_indices``) are what its tests compare the world's own results with.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import struct
import sys
from collections import Counter
from pathlib import Path

import randocells as rc
from protected import ROOT, assert_writable, lab_dir

sys.path.insert(0, str(ROOT))  # the client package
from client import newgame, pe  # noqa: E402
from client import save_patch as sp  # noqa: E402

OUT = ROOT / "worlds" / "zexion" / "data.py"
# The backup in lab/backups/ holding each mode's fresh save (``SLOTS``), made at the start of its
# seed on build B3 (1.21's earlier build, whose menu presets are B4's: docs/re/builds.md);
# docs/re/locations.md names it as the evidence; ``--backup`` takes another with the same slots.
BACKUP = "20261218-183102"
SLOTS = {"easy": 7, "standard": 8, "ohko": 9}
MODES = tuple(SLOTS)


def default_modes(backup: str = BACKUP) -> dict[str, Path]:
    """Fresh saves matched to the modes (docs/re/randocells.md, "The randomizer's modes"): the
    ``SLOTS`` of ``backup`` (a name under lab/backups/, or an absolute path)."""
    folder = Path(backup)
    if not folder.is_absolute():
        folder = lab_dir() / "backups" / backup
    return {name: folder / f"Save Game {slot}.sav" for name, slot in SLOTS.items()}


# The build whose start-candidates.json a build's data takes, where it is not its own. The
# game's start table is filled while it runs (zero in the exe), so B4's cannot be read from the
# exe copy: B1's 34 rooms are assumed unchanged on 1.21. Every cell's object list, and every
# one of those rooms' MapData records, are byte-identical in B1 and B4 (docs/re/builds.md).
STARTS_BUILD = {"ddf529305701": "6d8a94bd4d64"}


def full_inventory(start: Counter, pool: list[int]) -> Counter:
    have = Counter(start)
    for item in pool:
        rc.logic.collect(have, item, guns_first=True)
    return have


def components(cells: set, grid) -> dict:
    """Strongly connected components of the open passages among ``cells``: cell -> index."""
    succ = {c: [] for c in cells}
    for x, y in cells:
        for d, (dx, dy) in rc.STEP.items():
            n = (x + dx, y + dy)
            if n in cells and grid[y][x].passage[d] == rc.OPEN:
                succ[(x, y)].append(n)
    index, low, on_stack, stack, comp = {}, {}, set(), [], {}
    counter = found = 0
    for root in sorted(cells, key=lambda c: (c[1], c[0])):
        if root in index:
            continue
        work = [(root, 0)]
        while work:
            node, i = work.pop()
            if i == 0:
                index[node] = low[node] = counter
                counter += 1
                stack.append(node)
                on_stack.add(node)
            if i < len(succ[node]):
                work.append((node, i + 1))
                nxt = succ[node][i]
                if nxt not in index:
                    work.append((nxt, 0))
                elif nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
                continue
            for nxt in succ[node]:
                if nxt in on_stack:
                    low[node] = min(low[node], low[nxt])
            if low[node] == index[node]:
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp[w] = found
                    if w == node:
                        break
                found += 1
    return comp


ARRAY = len(newgame.START_WITH_ORDER)
# The section's 27-entry arrays, the start-with array then the pool (docs/re/save-format.md).
START_WITH, POOL = newgame.START_WITH, newgame.START_WITH + ARRAY
# Each mode's menu preset in the exe's .rdata, per build: the start-with array, the pool
# array, and settings 10 to 73 (docs/re/memory.md, "The mode presets' rows in the exe").
# Checked against the fresh saves below, so a wrong address fails.
PRESETS = {
    "6d8a94bd4d64": {
        "easy": (0x20D3E8, 0x20D1E0, 0x20D190),
        "standard": (0x20E3D0, 0x20E3B0, 0x20D220),
        "ohko": (0x20D260, 0x20D200, 0x20D420),
    },
    "ddf529305701": {
        "easy": (0x26D670, 0x26D720, 0x26D750),
        "standard": (0x26D540, 0x26D560, 0x26D6C0),
        "ohko": (0x26D6A0, 0x26D700, 0x26D610),
    },
}
# The array entries of the five guns (4-8) and their upgrades (13-17), which the Random Gun
# and Guns First settings change.
GUNS = range(4, 9)
GUN_UPGRADES = range(13, 18)
COLOR = 12  # the player's choice, not the mode's
OBJECT_25 = 25  # a start room holding it is flagged in the menu's start table


def rdata(exe: bytes, rva: int, size: int) -> bytes:
    try:
        return pe.read_rva(exe, rva, size)
    except pe.PEError as exc:
        raise SystemExit(f"{exc} of the exe") from exc


def menu_preset(exe: bytes, build: str, name: str, save: bytes) -> dict:
    """The mode's menu preset, checked against its fresh save: settings 10 to 73 (but the
    color) equal, and every array entry outside the guns as the placement resolves it."""
    if build not in PRESETS or name not in PRESETS[build]:
        raise SystemExit(f"no menu preset known for {name} on build {build}")
    start_at, pool_at, settings_at = PRESETS[build][name]
    start, pool = rdata(exe, start_at, ARRAY), rdata(exe, pool_at, ARRAY)
    settings = rdata(exe, settings_at, 64)
    if not set(start) <= {0, 1} or not set(pool) <= {0, 1} or not set(settings) <= {0, 1}:
        raise SystemExit(f"{name}'s preset at {start_at:#x} is not 0/1 entries")
    saved = save[sp.OPTIONS + 10 : sp.OPTIONS + 74]
    wrong = [t + 10 for t in range(64) if t + 10 != COLOR and settings[t] != saved[t]]
    if wrong:
        raise SystemExit(f"{name}'s preset settings {wrong} differ from its fresh save")
    for i in range(ARRAY):
        if i in GUNS or i in GUN_UPGRADES:
            continue
        got = (save[START_WITH + i], save[POOL + i])
        want = {(1, 0), (0, 1)} if (start[i], pool[i]) == (1, 1) else {(start[i], pool[i])}
        if got not in want:
            raise SystemExit(f"{name}'s preset entry {i} is not its fresh save's {got}")
    return {"start": list(start), "pool": list(pool), "settings": list(settings)}


def check_fresh(data: bytes, name: str) -> None:
    """Refuse a save that is not right at the start of its seed (save_patch's check of a fresh
    save): its inventory would be taken for the starting inventory."""
    try:
        sp.check_fresh(data)
    except sp.PatchError as exc:
        raise SystemExit(f"{name}: {exc}") from exc
    if rc.start_from_save(data) is None:
        raise SystemExit(f"{name} has no start record")


def mode_starts(grid, locations, pool, start_inv, settings, candidates, name) -> list:
    """Each start room's reach in a mode: the cells and locations every item reaches from it
    alone, and the locations its starting inventory reaches (the tests' oracle for
    worlds/zexion/reach.py)."""
    full = full_inventory(start_inv, pool)
    starts = []
    for cand in candidates:
        start = tuple(cand["cell"])
        cells, every = rc.reached(grid, locations, full, settings, start)
        _, sphere0 = rc.reached(grid, locations, start_inv, settings, start)
        print(
            f"{name}: start {cand['index']:2d} {start}: every item reaches {len(every)} "
            f"locations, the starting items {len(sphere0)}"
        )
        starts.append({"cells": cells, "location_indices": every, "sphere0_indices": sphere0})
    return starts


def shared(values: list, name: str, what: str) -> list:
    """The one value every start of mode ``name`` has for ``what``, which the mode holds once
    (every start has the same, on build B1)."""
    if any(v != values[0] for v in values):
        raise SystemExit(f"{name}: its starts differ in {what}; the world needs them the same")
    return values[0]


# The area of each map cell, as the pause screen shows it (docs/re/locations.md, "Location
# names"): MAP_CELLS is record 0's 16-bit area field in MapData, records indexed X * 54 + Y
# (this repo's cell (a, b) is X = b, Y = a); MAP_AREAS gives each area's index into Text.
# The offsets were measured on B1 and hold on B4, whose item bytes, area table and object lists
# equal B1's (docs/re/builds.md). The files they read are pinned per build (the data folder's
# name), by the first 16 digits of their SHA-256.
FILE_SHA256 = {
    "6d8a94bd4d64": {
        "RandoCells": "c7c841fbd8378ed4",
        "MapData": "79a0510f4dbbee0f",
        "Text": "3bf8cd5e07ede18f",
    },
    "ddf529305701": {
        "RandoCells": "0046e6cdbac5fd47",
        "MapData": "2aa58faef4f520cb",
        "Text": "3442d8f6cb10b07e",
    },
}
MAP_CELLS, MAP_CELL_SIZE, MAP_AREAS = 0x3E5749, 0x9A, 0x45F94D
TEXT_HEADER, TEXT_ENTRY = 6, 32


def area_name(text: str) -> str:
    """GUARDIA -> Guardia, R'TALVA -> R'Talva."""
    return "'".join(part.capitalize() for part in text.split("'"))


def check_file(name: str, data: bytes, build: str) -> None:
    """Refuse a data file that is not ``build``'s, as ``FILE_SHA256`` pins it."""
    want = FILE_SHA256.get(build, {}).get(name)
    if want is None:
        raise SystemExit(f"no {name} known for build {build}")
    got = hashlib.sha256(data).hexdigest()[:16]
    if got != want:
        raise SystemExit(f"{name} is not build {build}'s ({got}): nothing here was checked on it")


def cell_areas(map_data: bytes, text: bytes, cells, build: str) -> dict[tuple, str]:
    """The area name of each cell (a, b) given, from MapData and Text of ``build``."""
    check_file("MapData", map_data, build)
    check_file("Text", text, build)
    out = {}
    for a, b in cells:
        area = struct.unpack_from("<h", map_data, MAP_CELLS + (b * 54 + a) * MAP_CELL_SIZE)[0]
        index = map_data[MAP_AREAS + area * 2 + 1]
        start = TEXT_HEADER + index * TEXT_ENTRY
        out[(a, b)] = area_name(text[start : start + TEXT_ENTRY].split(b"\0")[0].decode("latin1"))
    return out


# The core goal (docs/re/locations.md, "The core goal is Zexion's cell in the core"). MapData's
# per-cell item byte, field 0x3A of the same records (docs/re/randocells.md, "The pool"), is 31
# (Zexion) in two cells: the core's, and the ship's. RandoCells lets its flood into the core only
# through one passage whose list is code 68 with Abridged Finale's tier, so with the modes'
# settings no start reaches the core and it has no region. The world puts its goal there,
# entered from the last cell it keeps, with the lists RandoCells has inside the core.
MAP_ITEM, ZEXION = 0x3E5701 + 0x3A, 31
ABRIDGED_FINALE = (68, 32)  # the code-68 entry that passes only with Abridged Finale on


def item_cells(map_data: bytes, item: int, build: str) -> list[tuple[int, int]]:
    """The cells (a, b) whose item byte is ``item``, from MapData of ``build``."""
    check_file("MapData", map_data, build)
    return [
        (i % 54, i // 54) for i in range(54 * 54) if map_data[MAP_ITEM + i * MAP_CELL_SIZE] == item
    ]


def core_goal(grid, kept: set, zexion: list) -> dict:
    """The core: Zexion's cell that no start reaches (``kept`` is every cell with a region), the
    kept cell whose passage leads in (needing only Abridged Finale), and the requirement lists on
    the way from there to Zexion, as ENTRANCES writes a way. Refuses a map where that is not one
    door and one way through, which a new build would need looked at by hand."""
    inside = [c for c in zexion if c not in kept]
    if len(inside) != 1:
        raise SystemExit(f"expected one Zexion cell outside the kept cells, got {inside}")
    goal = inside[0]
    doors = []
    for x, y in sorted(kept):
        for d, (dx, dy) in rc.STEP.items():
            n = (x + dx, y + dy)
            if n not in kept and grid[y][x].lists[d] == [ABRIDGED_FINALE]:
                doors.append(((x, y), n))
    if len(doors) != 1:
        raise SystemExit(f"expected one passage into the core needing Abridged Finale: {doors}")
    door, first = doors[0]
    came = {first: None}
    todo = [first]
    inner = []  # every conditional passage among the core's cells
    while todo:
        x, y = todo.pop(0)
        for d, (dx, dy) in rc.STEP.items():
            n = (x + dx, y + dy)
            passage = grid[y][x].passage[d]
            if n in kept or passage == rc.WALL or not (0 <= n[0] < 54 and 0 <= n[1] < 54):
                continue
            if passage == rc.CONDITIONAL:
                inner.append(((x, y), n))
            if n not in came:
                came[n] = ((x, y), passage)
                todo.append(n)
    if goal not in came:
        raise SystemExit(f"the core's door {door} does not lead to Zexion's cell {goal}")
    needs, step = [], goal
    while came[step] is not None:
        (x, y), passage = came[step]
        if passage == rc.CONDITIONAL:
            d = next(d for d, (dx, dy) in rc.STEP.items() if (x + dx, y + dy) == step)
            entries = tuple(grid[y][x].lists[d])
            inner.remove(((x, y), step))
            needs.insert(0, (entries, (x, y) if any(c >= 64 for c, _ in entries) else None))
        step = (x, y)
    if inner:
        raise SystemExit(f"the core has conditional passages off the way to Zexion: {inner}")
    return {"door": door, "cell": goal, "needs": needs}


# Settings that open cells no preset reaches (docs/re/locations.md, "The region graph holds what
# the settings reach"): X Crystals and X Blocks, whose cells (6, 26) and (7, 26) are a shorter way
# between two regions. Abridged Finale stays off: it opens the core, which the world enters by its
# own entrance (``core_goal``).
OPENING = (30, 31)
# Secret Shuffle (t37) opens six cells of their own, one of them the Bomb Box that is its 155th
# location (``SECRET_ITEM``). Their regions are numbered after every other region, so the
# regions the presets reach keep their numbers (``components_after``).
SECRET_ITEM = 37  # MapData's item byte of the cell Secret Shuffle adds to the location list


def opened_cells(grid, modes: dict, candidates: list, opening: tuple = OPENING) -> set:
    """The cells each mode's every item reaches from every start room with ``opening`` on."""
    cells = set()
    for mode in modes.values():
        settings = mode["settings"]
        options = bytearray(settings.options)
        for t in opening:
            options[t] = 1
        opened = dataclasses.replace(settings, options=bytes(options))
        full = full_inventory(Counter(mode["start_inventory"]), mode["pool"])
        for cand in candidates:
            cells |= rc.reachable_cells(grid, full, opened, tuple(cand["cell"]))
    return cells


def components_after(base: set, extra: set, grid) -> dict:
    """The regions of ``base`` as ``components`` numbers them, then those of ``extra`` after
    them. Refuses ``extra`` cells that join a region of ``base``: its regions would change."""
    comp = components(base, grid)
    full = components(base | extra, grid)
    joined = {full[c] for c in base} & {full[c] for c in extra}
    if joined or len({full[c] for c in base}) != len(set(comp.values())):
        raise SystemExit(f"the cells {sorted(extra)} join or merge regions of the others")
    first, renumber = len(set(comp.values())), {}
    for c in sorted(extra, key=lambda c: (c[1], c[0])):
        renumber.setdefault(full[c], first + len(renumber))
        comp[c] = renumber[full[c]]
    return comp


def secret_location(map_data: bytes, locations: list, build: str) -> tuple[int, int]:
    """The cell (a, b) whose item byte is ``SECRET_ITEM``: the location Secret Shuffle adds
    (docs/re/randocells.md, "The pool"), from MapData of ``build``."""
    found = item_cells(map_data, SECRET_ITEM, build)
    if len(found) != 1 or found[0] in locations:
        raise SystemExit(f"expected one cell of item {SECRET_ITEM} outside the list, got {found}")
    return found[0]


def build(
    cells_path: Path,
    mode_saves: dict[str, Path],
    starts_path: Path,
    exe_path: Path,
    map_data: bytes,
) -> dict:
    cells = cells_path.read_bytes()
    check_file("RandoCells", cells, cells_path.parent.name)
    grid = rc.parse(cells)
    exe = exe_path.read_bytes()
    got = hashlib.sha256(exe).hexdigest()
    if not got.startswith(cells_path.parent.name):
        raise SystemExit(f"{exe_path.name} is not build {cells_path.parent.name}'s ({got[:12]})")
    candidates = json.loads(starts_path.read_text(encoding="utf-8"))
    modes, locations = {}, None
    for name, save_path in mode_saves.items():
        data = save_path.read_bytes()
        check_fresh(data, save_path.name)
        mode_locations, pool = rc.seed_from_save(data)
        if locations is None:
            locations = mode_locations
        elif mode_locations != locations:
            raise SystemExit(f"{save_path.name}: its location list differs from the others")
        start_inv = rc.inventory_from_save(data)
        settings = rc.settings_from_save(data)
        modes[name] = {
            "amounts": struct.unpack_from("<6h", data, sp.AMOUNTS),
            "settings": settings,
            "pool": pool,
            "start_inventory": dict(sorted(start_inv.items())),
            "starts": mode_starts(grid, locations, pool, start_inv, settings, candidates, name),
            "menu": menu_preset(exe, cells_path.parent.name, name, data),
        }

    union = opened_cells(grid, modes, candidates)
    build_name = cells_path.parent.name
    secret = secret_location(map_data, locations, build_name)
    extra = opened_cells(grid, modes, candidates, OPENING + (sp.SECRET_SHUFFLE,)) - union
    if secret not in extra:
        raise SystemExit(f"Secret Shuffle's location {secret} is not among the cells it opens")
    comp = components_after(union, extra, grid)
    union |= extra
    cell_region = {c: comp[c] for c in sorted(union)}

    entrances = {}
    for x, y in union:
        here = comp[(x, y)]
        for d, (dx, dy) in rc.STEP.items():
            n = (x + dx, y + dy)
            if n not in union or comp[n] == here:
                continue
            passage = grid[y][x].passage[d]
            if passage == rc.WALL:
                continue
            key = (here, comp[n])
            if passage == rc.OPEN:
                entrances[key] = [None]  # always open: other ways in add nothing
                continue
            if entrances.get(key) == [None]:
                continue
            entries = tuple(grid[y][x].lists[d])
            ways = entrances.setdefault(key, [])
            way = (entries, (x, y) if any(code >= 64 for code, _ in entries) else None)
            if way not in ways:
                ways.append(way)

    location_rules = {}
    for i, (x, y) in enumerate([*locations, secret]):  # the secret one is index 154
        if grid[y][x].item_gated:
            location_rules[i] = tuple(grid[y][x].item_needs)

    for name, mode in modes.items():
        starts = mode.pop("starts")
        regions = [sorted({comp[c] for c in st["cells"]}) for st in starts]
        mode["regions"] = shared(regions, name, "regions")
        locations_of = [st["location_indices"] for st in starts]
        mode["location_indices"] = shared(locations_of, name, "locations")
        mode["sphere0_indices"] = [st["sphere0_indices"] for st in starts]
    return {
        "locations": locations,
        "secret_location": secret,
        "modes": modes,
        "cell_region": cell_region,
        "entrances": entrances,
        "location_rules": location_rules,
        "build": cells_path.parent.name,
        # Every start-room candidate, for the world to judge with the seed's settings.
        "start_rooms": [
            {"index": c["index"], "cell": tuple(c["cell"]), "column": c["column"], "row": c["row"]}
            for c in candidates
        ],
        # The randomizer menu's start table, as it builds it when it opens: every candidate
        # room in order, with its flag (the room holds object 25), checked against the game's
        # own table (docs/re/memory.md, "The game-mode panel: NORMAL / RANDOMIZER", "The start
        # table").
        "start_table": [
            (c["cell"][0], c["cell"][1], int(OBJECT_25 in c["objects"])) for c in candidates
        ],
        "core": core_goal(grid, set(cell_region), item_cells(map_data, ZEXION, build_name)),
    }


def render(d: dict, source: str) -> str:
    out = [
        '"""The APWorld\'s map and rules. Generated by tools/gen_world_data.py; do not edit.',
        "",
        f"Source: {source}.",
        "A cell (a, b) is shown in the game as X = b, Y = a (docs/re/randocells.md).",
        '"""',
        "",
        "# fmt: off",
        "# ruff: noqa: E501",
        "# The game's 154 locations, in the order of its location list: cell (a, b), X = b, Y = a.",
        f"LOCATIONS = {[tuple(c) for c in d['locations']]!r}",
        "# The 155th, a location only with Secret Shuffle: location index 154, at the game's list",
        '# position 134 (docs/re/randocells.md, "The pool").',
        f"SECRET_LOCATION = {tuple(d['secret_location'])!r}",
        "",
        "# Per mode, from its fresh save and the exe's preset ('menu'). 'regions' and",
        "# 'location_indices': what every item reaches from each start room, the same from all",
        "# of them; 'sphere0_indices': what the starting items reach from each, in START_ROOMS'",
        "# order. The world works these out itself when a seed is generated (reach.py); its",
        "# tests compare the results with them.",
        "MODES = {",
    ]
    for name, m in d["modes"].items():
        out += [
            f"    {name!r}: {{",
            f"        'amounts': {m['amounts']!r},",
            f"        'pool': {list(m['pool'])!r},",
            f"        'start_inventory': {m['start_inventory']!r},",
            f"        'regions': {m['regions']!r},",
            f"        'location_indices': {m['location_indices']!r},",
            f"        'sphere0_indices': {m['sphere0_indices']!r},",
            f"        'menu': {m['menu']!r},",
            "    },",
        ]
    out += [
        "}",
        "",
        "# Cell -> the index of its region.",
        f"CELL_REGION = {d['cell_region']!r}",
        "",
        "# (from region, to region) -> ways through: None (always open) or (entries, cell),",
        "# where cell is set when the entries hold a code 64-69, which is checked at a cell.",
        f"ENTRANCES = {dict(sorted(d['entrances'].items()))!r}",
        "",
        "# Location index -> the requirements for collecting its item, where it has any.",
        f"LOCATION_RULES = {d['location_rules']!r}",
        "",
        "# Every start-room candidate, in the start table's order: its index, cell and the",
        "# save point's tile column and row (docs/re/save-format.md).",
        *d["starts_note"],
        f"START_ROOMS = {d['start_rooms']!r}",
        "",
        "# The randomizer menu's start table: each candidate room's cell (x, y) and flag (the",
        "# rooms of START_ROOMS, above). And the start of the SHA-256 of the exe this file's",
        "# data came from: the client uses the table on that build alone.",
        f"START_TABLE = {d['start_table']!r}",
        f"DATA_BUILD = {d['build']!r}",
        "",
        "# The area of each location's and start room's cell, as the pause screen's REGION: names",
        "# it (from MapData and Text), for the names players see.",
        f"CELL_AREAS = {d['cell_areas']!r}",
        "",
        "# The core goal: Zexion's cell in the core, which no start reaches here (RandoCells",
        "# opens the core only with Abridged Finale); the kept cell whose passage leads in; and",
        "# the ways on from there to Zexion's cell, all needed, each as ENTRANCES writes a way.",
        f"CORE = {d['core']!r}",
        "",
    ]
    return "\n".join(out)


def parse_mode(text: str) -> tuple[str, Path]:
    name, sep, path = text.partition("=")
    if not sep or not name or not path:
        raise argparse.ArgumentTypeError(f"expected NAME=SAVE, got {text!r}")
    return name, Path(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--cells", type=Path)
    parser.add_argument("--starts", type=Path)
    parser.add_argument("--mode", type=parse_mode, action="append", help="NAME=SAVE")
    parser.add_argument(
        "--backup",
        default=BACKUP,
        help="the lab/backups/ folder of the three modes' fresh saves (slots 7, 8 and 9)",
    )
    parser.add_argument("--exe", type=Path, help="default: Zexion.exe next to RandoCells")
    parser.add_argument("--map-data", type=Path, help="default: MapData next to RandoCells")
    parser.add_argument("--text", type=Path, help="default: Text next to RandoCells")
    args = parser.parse_args(argv)
    unknown = sorted({name for name, _ in args.mode or []} - set(MODES))
    if unknown:
        # data.py needs every mode the world's Mode option offers (generate_early reads it).
        raise SystemExit(f"no such mode {unknown}: the modes are {sorted(MODES)}")
    mode_saves = {**default_modes(args.backup), **dict(args.mode or [])}
    cells_path = rc.find_randocells(args.cells)
    build_name = cells_path.parent.name
    starts_build = STARTS_BUILD.get(build_name, build_name)
    starts_path = args.starts or cells_path.parent.parent / starts_build / "start-candidates.json"
    exe_path = args.exe or cells_path.parent / "Zexion.exe"
    map_path = args.map_data or cells_path.parent / "MapData"
    text_path = args.text or cells_path.parent / "Text"
    map_data = map_path.read_bytes()
    d = build(cells_path, mode_saves, starts_path, exe_path, map_data)
    named = {tuple(c) for c in d["locations"]} | {(x, y) for x, y, _ in d["start_table"]}
    named.add(d["secret_location"])
    text = text_path.read_bytes()
    d["cell_areas"] = dict(sorted(cell_areas(map_data, text, named, build_name).items()))
    d["starts_note"] = []
    if args.starts is None and starts_build != build_name:
        d["starts_note"] = [
            f"# These are build {starts_build}'s, assumed unchanged on {build_name} (1.21): the",
            "# table is filled while the game runs, so it cannot be read from the exe copy.",
        ]
    saves = ", ".join(
        f"{name}: {path.name} (SHA-256 {hashlib.sha256(path.read_bytes()).hexdigest()[:12]})"
        for name, path in mode_saves.items()
    )
    origin = f"from {args.starts.name}" if args.starts else f"of build {starts_build}"
    source = (
        f"RandoCells, MapData, Text and Zexion.exe of build {build_name}; "
        f"start candidates {origin}; fresh saves {saves}"
    )
    out = assert_writable(OUT)
    out.write_text(render(d, source), encoding="utf-8", newline="\n")
    n_ways = sum(len(w) for w in d["entrances"].values())
    print(
        f"{len(set(d['cell_region'].values()))} regions, {len(d['entrances'])} region links "
        f"({n_ways} ways), {len(d['location_rules'])} gated locations; "
        f"Zexion at {d['core']['cell']}, the core entered from {d['core']['door']} -> {out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
