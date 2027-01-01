"""Byte patterns that locate game state in Zexion.exe, and the game builds they were checked on.

Each target has two or more patterns from different code (candidates from tools/make_pattern.py);
every one must match exactly once in .text and all must lead to the same address
(client/game.py, which lets the client attach without its optional targets,
``CLIENT_ONLY_TARGETS``). Where a pattern refers to a field inside the target rather than its start,
another refers to the start, so a layout change makes them disagree. Recorded with evidence
in docs/re/memory.md. ``rvas`` is what each target resolved to on each build it was checked
on, by the build's name in ``KNOWN_BUILDS`` (tools/check_patterns.py compares them), for
checking only: code never uses it as an address. The Windows helper scans the game with the same
patterns to find its own addresses: tools/gen_native_patterns.py writes them into
native/src/findaddr_patterns.h, which tests/test_gen_native_patterns.py checks is current, so run
it after any change here.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Build:
    name: str
    sha256: str  # of Zexion.exe on disk
    timestamp: int  # PE TimeDateStamp
    size_of_image: int  # PE SizeOfImage
    version: str = ""  # the game's version, as players know it

    @property
    def data_sha256(self) -> str:
        """The SHA-256 of the Windows exe whose map data this build has: its own."""
        return self.sha256


@dataclass(frozen=True)
class RetiredBuild:
    """A Windows build an earlier release supports and this one does not."""

    version: str
    sha256: str  # of Zexion.exe on disk
    timestamp: int  # PE TimeDateStamp
    size_of_image: int  # PE SizeOfImage
    release: str  # the last release of this mod that supports it


# Builds whose meaning (item IDs, map values, struct layouts) docs/re/ has been checked on.
KNOWN_BUILDS = (
    Build(
        "B4",
        "ddf529305701ef3f90c9aeeaf02ee46676841202f7800c5853e6f7da79a9afdc",
        0x6B35C4BF,
        0x1291000,
        "1.22",
    ),
)

# Refused with its own message (client/game.py, identify_build): the helper hooks SDL3.dll, which
# these do not use. Their map data also dates the seeds an older world made (data_version).
RETIRED_BUILDS = (
    RetiredBuild(
        "1.20",
        "6d8a94bd4d641ee2125b4f966b099e2d58530ddfb20531d1d619fc54edde469b",
        0x6A3F82DE,
        0x1204000,
        "2.0.0",
    ),
)

# The data build of a seed whose slot data names none: a world older than 3.0.0, so 1.20's.
OLD_DATA_BUILD = RETIRED_BUILDS[0].sha256[:12]


@dataclass(frozen=True)
class RetiredLinuxBuild:
    """A Linux build an earlier release supports and this one does not."""

    version: str
    build_id: str  # its GNU build id, hex
    release: str  # the last release of this mod that supports it


@dataclass(frozen=True)
class LinuxBuild:
    name: str  # the Windows build it is the Linux counterpart of
    sha256: str  # of the Linux binary, Zexion, on disk
    build_id: str  # its GNU build id, hex: what the Linux helper identifies it by
    version: str  # the game's version
    data_sha256: str  # of the Windows exe whose map data it shares (docs/re/builds.md)


# Linux binaries docs/re/linux.md maps (docs/re/builds.md, "B4 on Linux"). Their addresses come
# from the binary's own symbol table, never from here (CLAUDE.md, "Rules").
KNOWN_LINUX_BUILDS = (
    LinuxBuild(
        "B4",
        "9bd413a277311dc6542f32487c4166863a441acdc4a5e2ae6b1c6740a3d8bba6",
        "279aad225e9c6a4896d97d4ebccfd47f0515abd9",
        "1.22",
        KNOWN_BUILDS[0].sha256,
    ),
)

# Refused with its own message (client/linux_helper.py, find_game), as RETIRED_BUILDS' Windows
# ones are.
RETIRED_LINUX_BUILDS = (
    RetiredLinuxBuild("1.20", "4c4416eed9e8a1fa1b373ae3b1badec33510fc90", "2.0.0"),
)


def data_version(data_build: str) -> str | None:
    """The game version whose map data a seed's ``data_build`` (worlds/zexion/data.py,
    DATA_BUILD: the start of an exe's SHA-256) names, or None for one this client doesn't know."""
    if len(data_build) < 12:
        return None
    for build in (*KNOWN_BUILDS, *RETIRED_BUILDS):
        if build.sha256.startswith(data_build.lower()):
            return build.version
    return None


def same_data(data_build: str, build: Build | LinuxBuild) -> bool:
    """Whether a seed made with the data ``data_build`` names fits the game ``build``."""
    return len(data_build) >= 12 and build.data_sha256.startswith(data_build.lower())


@dataclass(frozen=True)
class Pattern:
    text: str  # hex bytes, "??" for wildcards
    disp_at: int  # offset in the match of the 32-bit field leading to the address
    # "rip": match + rip_end + field; "at": the match itself (a function start); "rva": printed
    # by tools/make_pattern.py only, refused by the client.
    kind: str
    rip_end: int  # offset of the end of the referring instruction
    addend: int  # added to what the field leads to


@dataclass(frozen=True)
class Target:
    name: str
    description: str
    rvas: dict[str, int] = field(hash=False)  # what it resolved to, by build name
    patterns: tuple[Pattern, ...] = ()


def rip(text: str, disp_at: int, rip_end: int, addend: int = 0) -> Pattern:
    """A pattern whose 32-bit field at ``disp_at`` is relative to the end of its instruction,
    ``rip_end`` bytes into the match: the target is that end + the field + ``addend``."""
    return Pattern(text, disp_at, "rip", rip_end, addend)


def at(text: str, addend: int = 0) -> Pattern:
    """A pattern whose match is the target's own bytes (a function's start, or an instruction),
    or starts ``addend`` bytes before them (an instruction found with the code just before it,
    as for keys_branch and popup_width_code)."""
    return Pattern(text, 0, "at", 0, addend)


# One line per pattern: the formatter would spread each over seven. Where each pattern comes from
# on B4: docs/re/memory.md, "Pattern sources on B4".
# fmt: off
TARGETS = (
    Target("map_grid", "the live 54 x 54 map grid (one byte per cell; 0x1B = item collected)", {"B4": 0x31436D}, (
        rip("48 8D 05 ?? ?? ?? ?? FF C5 49 03 C2 42 0F B6 0C 00 80 F9 18", 3, 7),
        rip("4C 8D 0D ?? ?? ?? ?? 4C 03 CB 46 0F BE 04 0E 41 80 F8 0C", 3, 7),
    )),
    Target("cell_state", "the live per-cell state, 9 bytes a map cell: its 8 objects' states, then its item's (0 there, 1 collected, 2 held by an object, 3 dropped by it)", {"B4": 0x314ED1}, (
        rip("48 8D 35 ?? ?? ?? ?? 4C 8D 35 ?? ?? ?? ?? 4D 03 F0 4C 8D 3D ?? ?? ?? ?? 4C 8D 25 ?? ?? ?? ??", 3, 7),
        rip("4C 8D 0D ?? ?? ?? ?? 48 69 C8 E6 01 00 00 48 6B F0 36", 3, 7),
    )),
    Target("inventory", "the live inventory, one byte per item ID (inside the player state)", {"B4": 0x31D14E}, (
        rip("C6 05 ?? ?? ?? ?? 01 44 89 25 ?? ?? ?? ?? 44 88 25 ?? ?? ?? ?? C7 05 ?? ?? ?? ?? 00 00 03 00", 2, 7, -0x2),
        rip("48 8B 05 ?? ?? ?? ?? 48 89 90 30 01 00 00 48 8B 05 ?? ?? ?? ?? 48 89 88 38 01 00 00 48 8B 05 ?? ?? ?? ?? 4C 89 80 40 01 00 00", 3, 7, 0x71E),
        rip("48 0F BF 05 ?? ?? ?? ?? 48 69 C8 90 02 00 00 48 8D 05 ?? ?? ?? ??", 4, 8, -0xB2),
    )),
    Target("pickup_counter", "the pickup counter shown as ITEMS: x/150 (16-bit)", {"B4": 0x2FFE38}, (
        rip("66 FF 0D ?? ?? ?? ?? EB ?? 66 83 F8 07 75 ?? B8 01 00 00 00", 3, 7),
        rip("0F BF 05 ?? ?? ?? ?? F3 0F 11 74 24 40 F3 0F 11 74 24 38 48 8B 4C D1 F8", 3, 7),
    )),
    Target("pickup_list", "the loaded save's major-item list (file 0x9333): 26 icon codes in pickup order, its length at +0x1A", {"B4": 0x2FFE50}, (
        rip("88 05 ?? ?? ?? ?? 0F B6 83 32 93 00 00 88 05 ?? ?? ?? ?? 0F B6 83 33 93 00 00", 2, 6),
        rip("0F B6 05 ?? ?? ?? ?? 88 83 31 93 00 00 0F B6 05 ?? ?? ?? ?? 88 83 32 93 00 00", 3, 7),
        rip("48 0F BE 05 ?? ?? ?? ?? 3C 1A 7D 0E 46 88 84 20 ?? ?? ?? ??", 4, 8, -0x1A),
    )),
    Target("rando_blob", "the loaded save's randomizer section: location list, item table, settings", {"B4": 0xC0D3A0}, (
        rip("0F BF 05 ?? ?? ?? ?? 83 F8 09 0F 8E ?? ?? ?? ?? 8B C8 B8 67 66 66 66", 3, 7, -0x6C4),
        rip("4C 8D 1D ?? ?? ?? ?? 0F 1F 80 00 00 00 00 48 6B F6 C5", 3, 7),
    )),
    Target("slot_array", "the in-memory copy of every save slot's first block (stride 0x9408)", {"B4": 0xE00ED0}, (
        rip("4C 8D 35 ?? ?? ?? ?? 43 88 04 0F 49 8D 8E E5 7B 00 00", 3, 7),
        rip("48 8D 0D ?? ?? ?? ?? 48 69 D8 08 94 00 00 49 8D 04 0E", 3, 7),
    )),
    Target("menu_state", "nonzero while a menu is open (pause, map, quit or file-select menus); 0 otherwise", {"B4": 0xBCCBD6}, (
        rip("C6 05 ?? ?? ?? ?? 02 48 8B 07 33 F6 44 8B C6 48 8B 78 10 48 8B 87 E0 01 00 00 48 8B 08 48 8B 91 F0 01 00 00 8B CE 39 8A D8 01 00 00", 2, 7),
        rip("C6 05 ?? ?? ?? ?? 00 C6 80 20 01 00 00 00 75 ?? E8 ?? ?? ?? ?? FF 15 ?? ?? ?? ??", 2, 7),
    )),
    Target("save_loaded", "the loaded slot's empty marker (file 0x9360): 0xFF when no save is loaded", {"B4": 0x2FFE3A}, (
        rip("80 3D ?? ?? ?? ?? FF 74 ?? 48 8B 40 38 C6 80 20 01 00 00 01 EB ?? 48 8B 40 38 C6 80 20 01 00 00 00 48 8B 87 F0 01 00 00 41 BE 18 00 00 00", 2, 7),
        rip("C6 05 ?? ?? ?? ?? 00 80 3E 02 75 ?? C6 06 03 48 0F BE 0D ?? ?? ?? ?? 33 DB", 2, 7),
        rip("C6 05 ?? ?? ?? ?? FF 66 89 05 ?? ?? ?? ?? 48 8D 0D ?? ?? ?? ?? 33 C0 48 89 0D ?? ?? ?? ?? 66 89 05 ?? ?? ?? ??", 2, 7),
    )),
    Target("rando_marker", "the loaded save's randomizer marker (file 0x9402, 16-bit): 1 for a randomizer save, 0 for a normal one; the randomizer section is copied in only when it is 1", {"B4": 0x312AA8}, (
        rip("0F B7 83 00 94 00 00 66 89 05 ?? ?? ?? ?? 8B 83 04 94 00 00 89 05 ?? ?? ?? ?? 66 89 2D ?? ?? ?? ??", 10, 14),
        rip("0F B7 05 ?? ?? ?? ?? 4C 8D 14 37 66 89 84 37 00 94 00 00", 3, 7),
    )),
    Target("message_fn", "the game message function: shows a popup (memory.md, Game functions the helper calls)", {"B4": 0x1F31C0}, (
        rip("E8 ?? ?? ?? ?? 44 38 3D ?? ?? ?? ?? 48 8B D8 66 44 89 BC 24 90 00 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? C7 80 24 16 00 00 00 00 00 00 48 8B C8", 1, 5),
        rip("E8 ?? ?? ?? ?? 4C 8B C0 48 89 B8 78 01 00 00 66 89 B0 80 01 00 00 4C 39 B0 68 01 00 00 74 ?? 48 89 B8 68 01 00 00 66 89 B0 70 01 00 00 40 88 B8 20 01 00 00", 1, 5),
    )),
    Target("sound_fn", "the game's play-a-sound function", {"B4": 0x246E70}, (
        rip("E8 ?? ?? ?? ?? F2 0F 10 93 08 02 00 00 48 8D 35 ?? ?? ?? ?? F2 0F 10 83 10 02 00 00 0F 28 CA F2 0F 58 47 18 F2 0F 58 8B 00 02 00 00 66 41 FF C7", 1, 5),
        rip("E8 ?? ?? ?? ?? 8B 86 E0 01 00 00 48 8B 8B 00 03 00 00 89 83 DC 02 00 00 8B 83 E4 02 00 00 89 41 48 80 BF 5E 93 00 00 FF", 1, 5),
        at("4C 8B DC 55 41 54 41 57 49 8D 6B C1"),
    )),
    Target("sound_system", "the static sound-system object the sound function takes first", {"B4": 0x2900C0}, (
        rip("F3 0F 10 44 11 5C 0F B7 54 11 5A 48 8D 0D ?? ?? ?? ?? F3 0F 11 44 24 20 E8 ?? ?? ?? ??", 14, 18),
        rip("48 8D 0D ?? ?? ?? ?? F2 0F 10 97 00 11 00 00 0F 57 C0 66 89 74 24 38 BA 65 00 00 00 66 89 6C 24 30 F3 44 0F 11 7C 24 28 66 0F 5A DB 66 0F 5A D2", 3, 7),
    )),
    Target("hud_number_fn", "sets a HUD number object's value (a double in xmm1)", {"B4": 0x2526D0}, (
        rip("E8 ?? ?? ?? ?? 0F BF 87 BE 0C 00 00 48 8D 8F B8 0B 00 00 66 0F 6E C8 F3 0F E6 C9 E8 ?? ?? ?? ?? 48 8B 87 E8 09 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 0F BF 87 BE 0C 00 00 48 8D 8F B8 0B 00 00 66 0F 6E C8 F3 0F E6 C9 E8 ?? ?? ?? ?? 48 8B CF", 1, 5),
        at("48 89 6C 24 ?? 57 48 83 EC 60 66 0F 2F C9 48 8B F9"),
    )),
    Target("hud_layout_fn", "lays out the missile and bomb HUD (icons and digits) from the player state", {"B4": 0x232F60}, (
        rip("E8 ?? ?? ?? ?? 44 0F BF 87 BC 0C 00 00 48 8D 8F 30 0B 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 0F BF 83 EA 0C 00 00 F2 0F 10 83 F0 0C 00 00", 1, 5),
    )),
    Target("energy_hud_fn", "redraws the energy-tank HUD from the player state", {"B4": 0x234AE0}, (
        rip("E8 ?? ?? ?? ?? 48 8B CF E8 ?? ?? ?? ?? 48 8B CF E8 ?? ?? ?? ?? 44 0F BF 87 BC 0C 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? F2 0F 10 9F 08 11 00 00 48 8D 0D ?? ?? ?? ?? F2 0F 10 97 00 11 00 00 BA 46 00 00 00", 1, 5),
        at("40 53 56 41 57 48 81 EC 80 00 00 00 0F BF 81 EC 0C 00 00"),
    )),
    Target("weapon_strip_fn", "redraws the weapon-switch icon strip while it is on screen", {"B4": 0x219AD0}, (
        rip("E8 ?? ?? ?? ?? 44 38 BF A7 10 00 00 75 06 41 0F B7 D7", 1, 5),
        rip("E8 ?? ?? ?? ?? 01 2D ?? ?? ?? ?? 0F 88 ?? ?? ?? ?? 80 3D ?? ?? ?? ?? 00 48 BA 00 00 00 00 00 00 28 40", 1, 5),
        at("48 83 EC 18 0F B6 05 ?? ?? ?? ?? 45 33 D2 4C 8B C1 84 C0"),
    )),
    Target("suit_color_fn", "sets the suit's palette (Magnus Armor's color), through OpenGL", {"B4": 0x24A910}, (
        rip("E8 ?? ?? ?? ?? BA FF FF FF FF 0F B6 CB E8 ?? ?? ?? ?? FF C3 83 FB 05 7C DF E8 ?? ?? ?? ?? 48 B8 01 01 01 01 01 01 01 01", 1, 5),
        at("40 53 55 56 57 41 54 41 55 41 56 41 57 48 83 EC 58 4C 0F BE 35 ?? ?? ?? ?? 48 8D 1D ?? ?? ?? ??"),
    )),
    Target("item_records", "holds a pointer to the item records (100 bytes each, indexed by item ID)", {"B4": 0xC0CD38}, (
        rip("48 8B 15 ?? ?? ?? ?? BB 08 00 00 00 48 0F BF 86 E8 01 00 00", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 48 83 C0 0A 48 6B CE 64 48 03 C8", 3, 7),
    )),
    Target("last_message", "holds a pointer to the last popup message, with its sequence number at +8", {"B4": 0x3126C0}, (
        rip("4C 89 05 ?? ?? ?? ?? 4D 85 C0 74 ?? 41 C7 80 EC 01 00 00 01 00 00 00", 3, 7),
        rip("4C 8B 05 ?? ?? ?? ?? 4D 85 C0 0F 84 ?? ?? ?? ?? 66 83 F9 02 7F 28", 3, 7),
    )),
    Target("weapon_strip_gate", "a byte that is set while the weapon strip may be redrawn", {"B4": 0xC0FF9D}, (
        rip("44 38 3D ?? ?? ?? ?? 74 12 66 44 39 BF 4C 0A 00 00", 3, 7),
        rip("44 38 3D ?? ?? ?? ?? 75 ?? 48 8B 83 E8 09 00 00 44 38 B8 20 01 00 00", 3, 7),
    )),
    Target("transition_fn", "holds the routine the game runs when the transition timer ends (a new game: newgame_fn)", {"B4": 0xC10C30}, (
        rip("48 39 1D ?? ?? ?? ?? 75 ?? E8 ?? ?? ?? ?? 48 8B 86 E0 01 00 00 4C 8D 0D ?? ?? ?? ?? 48 8B 08 83 81 30 02 00 00 03", 3, 7),
        rip("48 89 0D ?? ?? ?? ?? 48 8B 8B F0 01 00 00 48 8B 51 10", 3, 7),
    )),
    Target("transition_timer", "frames left before the game runs transition_fn (32-bit)", {"B4": 0xD26550}, (
        rip("C7 05 ?? ?? ?? ?? 01 00 00 00 C6 05 ?? ?? ?? ?? 02 48 C7 05 ?? ?? ?? ?? FF FF FF FF E8 ?? ?? ?? ?? 48 8B 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 33 D2", 2, 10),
        rip("C7 05 ?? ?? ?? ?? 28 00 00 00 C6 04 3B 00 66 0F 6E D8", 2, 10),
    )),
    Target("flags", "the loaded game's flags, one byte each (0x9C4 of them; flag 250: the ending began)", {"B4": 0x2FF45D}, (
        rip("48 8D 0D ?? ?? ?? ?? 48 3B C1 72 ?? 33 C9 41 0F B6 84 08 ED 00 00 00", 3, 7),
        rip("48 8D 0D ?? ?? ?? ?? C6 05 ?? ?? ?? ?? 00 89 2D ?? ?? ?? ?? 40 88 2D ?? ?? ?? ?? C6 80 20 01 00 00 00", 3, 7),
        rip("48 8D 0D ?? ?? ?? ?? 48 3B C1 72 17 41 B8 C4 09 00 00", 3, 7),
    )),
    Target("event_table", "holds a pointer to the loaded area events, 0x28 bytes each (the AreaEvents file)", {"B4": 0xD26560}, (
        rip("4C 8B 05 ?? ?? ?? ?? 33 D2 49 81 C0 E0 23 01 00 41 0F B6 CF 49 0F BE 00 FF 94 C6 ?? ?? ?? ?? 0F B6 55 ??", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 48 8D 0C 89 44 0F B6 4C C8 22 4C 8D 14 C8", 3, 7),
    )),
    Target("event_count", "the number of loaded area events (16-bit)", {"B4": 0xE000B8}, (
        rip("48 8D 15 ?? ?? ?? ?? 48 8B CB FF 15 ?? ?? ?? ?? 48 8B 05 ?? ?? ?? ?? 48 85 C0 75 ?? 48 0F BF 0D ?? ?? ?? ?? BA 28 00 00 00", 3, 7),
        rip("0F BF 05 ?? ?? ?? ?? 3B C8 0F 8D ?? ?? ?? ?? 48 63 C1 0F B6 93 11 02 00 00", 3, 7),
    )),
    Target("text_table", "holds a pointer to the loaded Text table, 32 bytes an entry (the Text file)", {"B4": 0x2FF358}, (
        rip("48 03 15 ?? ?? ?? ?? E8 ?? ?? ?? ?? 48 8B 87 F0 01 00 00 80 B8 30 02 00 00 00 74 ?? 0F BE 05 ?? ?? ?? ?? 41 B9 94 00 00 00", 3, 7),
        rip("48 03 15 ?? ?? ?? ?? E8 ?? ?? ?? ?? 48 8B 87 F0 01 00 00 80 B8 30 02 00 00 00 74 ?? 0F BE 05 ?? ?? ?? ?? 41 B9 92 01 00 00", 3, 7),
        rip("48 03 15 ?? ?? ?? ?? E8 ?? ?? ?? ?? 48 8B 87 F0 01 00 00 80 B8 30 02 00 00 00 74 32 0F BE 05 ?? ?? ?? ?? 41 B9 8F 01 00 00", 3, 7),
    )),
    Target("equipment_fn", "the pause menu's EQUIPMENT callback, which builds the equipment screen", {"B4": 0x15A4C0}, (
        at("48 8B C4 48 89 58 18 55 56 57 41 54 41 55 41 56 41 57 48 81 EC 90 00 00 00"),
        rip("48 8D 05 ?? ?? ?? ?? 48 89 86 C0 02 00 00 48 89 BE D8 01 00 00 4C 89 A6 F8 01 00 00 4C 89 A6 00 02 00 00 44 89 AE E0 01 00 00", 3, 7),
    )),
    Target("equip_panel_fn", "the equipment screen's panel handler", {"B4": 0xBACB0}, (
        rip("4C 8D 05 ?? ?? ?? ?? 33 D2 41 8B CF E8 ?? ?? ?? ?? B9 D0 02 00 00 48 8B F8", 3, 7),
        rip("4C 8D 05 ?? ?? ?? ?? 33 D2 B9 0A 00 00 00 E8 ?? ?? ?? ?? 48 8B F0 45 8B F5", 3, 7),
        at("40 55 53 56 57 41 54 41 55 41 56 41 57 48 8D AC 24 ?? ?? ?? ?? B8 78 12 00 00"),
    )),
    Target("widget_move_fn", "places a widget at its panel's position plus an offset, with its label", {"B4": 0xB2CF0}, (
        rip("E8 ?? ?? ?? ?? 41 8B DF 4C 89 AF E8 02 00 00 44 89 AF C6 02 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 44 89 74 24 ?? 48 8D 96 60 02 00 00 C7 44 24 ?? 30 00 00 00 B8 04 00 00 00", 1, 5),
        at("48 89 5C 24 08 57 48 83 EC 20 48 8B B9 D8 01 00 00 48 8B D9 45 84 C9"),
    )),
    Target("text_place_fn", "places a text object's glyphs from (x, y), 8 pixels apart", {"B4": 0xAFD70}, (
        rip("E8 ?? ?? ?? ?? 0F BF 95 ?? ?? ?? ?? 44 8B CB 45 8B C7 EB ?? F2 0F 5C CE", 1, 5),
        rip("E8 ?? ?? ?? ?? 41 B9 02 00 00 00 45 8B C1 0F BF 95 ?? ?? ?? ?? 48 8B 86 E0 01 00 00", 1, 5),
        at("48 83 EC 58 66 41 0F 6E C0 45 8B D0"),
    )),
    Target("widget_new_fn", "makes a menu widget: its label, panel, handler, callback, record and index", {"B4": 0xB2B00}, (
        rip("E8 ?? ?? ?? ?? 48 8B 8E E0 01 00 00 41 B8 07 00 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 48 8B 8E E0 01 00 00 48 89 81 B0 00 00 00", 1, 5),
        at("48 89 6C 24 ?? 48 89 74 24 ?? 57 41 54 41 55 41 56 41 57 48 83 EC 20"),
    )),
    Target("sprite_sheet_fn", "gives an object a sprite definition's frames (the item icons for the equipment screen)", {"B4": 0x77370}, (
        rip("E8 ?? ?? ?? ?? 4D 8B 14 24 49 8B 42 20 48 8B 88 E0 01 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 4D 8B 54 EA 60 41 C6 82 20 01 00 00 00", 1, 5),
    )),
    Target("panel_link_fn", "links a panel's widgets, their labels and glyphs into its menu's draw list", {"B4": 0xB4150}, (
        at("48 89 5C 24 08 57 48 83 EC 20 33 DB"),
        rip("E8 ?? ?? ?? ?? 49 8B CD 0F 1F 00 48 8B 86 E0 01 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 41 8B DD C7 87 D8 01 00 00 00 00 00 00", 1, 5),
    )),
    Target("text_set_fn", "writes a string into a text object's glyphs from one glyph on, blanking the rest", {"B4": 0x98990}, (
        rip("E8 ?? ?? ?? ?? 44 38 3D ?? ?? ?? ?? 48 8B 87 E0 01 00 00 48 8B 48 10 74 ?? C6 44 24 ?? 01", 1, 5),
        at("40 53 55 56 57 48 83 EC 28 48 8B F9"),
    )),
    Target("routine_table", "the transition routines: 2 the pause (idle), 4 the ending, 15 the SKIP ESCAPE prompt's builder, which RETURN HOME reuses", {"B4": 0x2FF2C0}, (
        rip("48 8B 05 ?? ?? ?? ?? 33 F6 48 89 05 ?? ?? ?? ?? 66 89 35 ?? ?? ?? ?? EB 11", 3, 7, -0x28),
        rip("48 03 0D ?? ?? ?? ?? 48 89 8F E8 01 00 00 0F B7 46 2E", 3, 7, -0xA0),
    )),
    Target("fade", "the fade of the global level: its target +0x93, step +0x9F and countdown +0xAB", {"B4": 0x3127B8}, (
        rip("48 8D 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 44 0F 28 4C 24 30 44 0F 28 44 24 40", 3, 7),
        rip("48 8D 15 ?? ?? ?? ?? 48 8D 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 48 8B 0D ?? ?? ?? ?? 8B C7 40 38 B9 A7 10 00 00", 3, 7),
        rip("C6 05 ?? ?? ?? ?? 04 74 ?? C6 05 ?? ?? ?? ?? 00 44 88 25 ?? ?? ?? ?? 8B 05 ?? ?? ?? ?? 45 33 F6", 2, 7, -0x93),
    )),
    Target("fade_level", "the global level the fade moves (a signed byte: 4 normal, below 0 black)", {"B4": 0x312C13}, (
        rip("44 88 0D ?? ?? ?? ?? 84 D2 79 04 32 C0 EB 54 41 80 F9 08", 3, 7),
        rip("0F B6 05 ?? ?? ?? ?? 38 87 93 00 00 00 7E 04 FE C0", 3, 7),
    )),
    Target("keys_branch", "the pause screen's jne to its KEYS panel's code, taken when flag 39 is set (75 35)", {"B4": 0x1D0DF7}, (
        at("80 3D ?? ?? ?? ?? 00 ?? 35 80 BB A9 10 00 00 00 75 2C 80 BB AA 10 00 00 00 75 23", 0x7),
        rip("4C 8D 0D ?? ?? ?? ?? 0F B6 0D ?? ?? ?? ?? 4C 8B 05 ?? ?? ?? ?? 48 89 B4 24 ?? ?? ?? ?? 4C 89 74 24 ??", 3, 7, 0xB7),
    )),
    Target("options_back_fn", "OPTION MENU's way back to the pause screen, which its opener puts in the pause menu's +0x68", {"B4": 0x1D0A90}, (
        rip("48 8D 0D ?? ?? ?? ?? 48 89 48 68 0F BF 05 ?? ?? ?? ?? 48 8D 0D ?? ?? ?? ?? F3 0F 10 05 ?? ?? ?? ??", 3, 7),
        at("40 53 48 83 EC 30 48 8B D9 E8 ?? ?? ?? ?? BA 11 00 00 00 C6 05 ?? ?? ?? ?? 00 B1 07 E8"),
    )),
    Target("rando_slots", "every slot's copy of its randomizer section, 0x908 bytes each (the section's layout)", {"B4": 0xF18380}, (
        rip("48 8D 05 ?? ?? ?? ?? 48 8B CB 48 03 D0 FF 15 ?? ?? ?? ?? 48 8B CB FF 15 ?? ?? ?? ?? 48 8B 8C 24 ?? ?? ?? ??", 3, 7),
        rip("48 8D 05 ?? ?? ?? ?? 48 8B CB 48 03 D0 FF 15 ?? ?? ?? ?? 48 8B CB FF 15 ?? ?? ?? ?? 48 8B 85 ?? ?? ?? ??", 3, 7),
        rip("48 8D 05 ?? ?? ?? ?? 48 8B CB 48 03 D0 FF 15 ?? ?? ?? ?? 48 8B CB FF 15 ?? ?? ?? ?? 48 8B 7C 24 ??", 3, 7),
    )),
    Target("text_new_fn", "(characters, length, 32): makes a text object and its glyphs, from the game's heap", {"B4": 0x9A040}, (
        rip("E8 ?? ?? ?? ?? BA 58 00 00 00 41 B8 78 00 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 48 8B 5C 24 ?? 48 89 87 D8 01 00 00 F2 0F 11 B7 48 01 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? EB ?? 49 8B C4 48 89 87 F0 01 00 00 48 8B 44 24 ??", 1, 5),
    )),
    Target("text_link_fn", "(text): puts a text object's glyphs in its draw list, right after it", {"B4": 0xB09F0}, (
        rip("E8 ?? ?? ?? ?? 41 8B 86 D8 01 00 00 8B D6 41 89 86 EC 01 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 48 8B 05 ?? ?? ?? ?? 44 89 B3 80 00 00 00 4C 89 73 78", 1, 5),
    )),
    Target("draw_layer", "holds the draw list new screen objects join (head +0x18, tail +0x20)", {"B4": 0xC10C58}, (
        rip("48 8B 15 ?? ?? ?? ?? 48 8B 42 20 48 85 C0 74 ?? 48 89 70 10", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 48 8B 48 20 48 85 C9 74 ?? 48 89 59 10 EB ?? 48 89 58 18 48 89 4B 18 48 C7 43 10 00 00 00 00 48 89 58 20 48 89 03 48 8B CB", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 48 8B 48 18 48 8B 41 18 48 8B 11 48 85 C0 74 04 4C 89 70 10 48 8B 41 18 48 89 44 2F 18", 3, 7),
    )),
    Target("map_handler", "holds the map screen's per-frame handler (0x1D4520 on B4), the map menu's mark", {"B4": 0xC0D2B0}, (
        rip("48 8B 05 ?? ?? ?? ?? 48 89 81 68 01 00 00 66 44 89 81 70 01 00 00 48 8B 82 E0 01 00 00", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 48 89 81 68 01 00 00 66 89 91 70 01 00 00 48 8B 86 E0 01 00 00 48 BB 00 00 00 00 00 40 9F 40", 3, 7),
    )),
    Target("seen_marker_code", "the item update's write of the square under an item on screen in a randomizer game (46 bytes on B4, base + 1 or 2 by ID); the helper rewrites it so item 48 takes a major's class in AP saves", {"B4": 0x20D01F}, (
        at("0F BF 05 ?? ?? ?? ?? F2 0F 5C DA 66 0F 6E C0 F3 0F E6 C0 66 0F 2F D8 77 ??", 0x19),
        rip("E9 ?? ?? ?? ?? 48 89 48 08 48 8B 05 ?? ?? ?? ?? 48 89 83 00 02 00 00", 1, 5, -0x2E),
        at("80 BB 4C 03 00 00 00 0F 84 ?? ?? ?? ?? 48 0F BF 83 E8 01 00 00", -0x2E),
    )),
    Target("text_cut_code", "the text window's top cut (24 bytes, `mov eax, ebp` to the signed mod 8); the helper rewrites it to take off the glyph's row, so tall popups' lines stop flashing", {"B4": 0xB09B2}, (
        at("48 8B 05 ?? ?? ?? ?? 48 89 81 98 01 00 00 ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? ?? 66 0F 6E C0 E9 ?? ?? ?? ??", 0xE),
        at("48 8B 05 ?? ?? ?? ?? 48 89 81 98 01 00 00 8D 04 36 66 44 89 A9 A0 01 00 00 B9 08 00 00 00 2B C8 41 03 CE 81 E1 07 00 00 80", 0xFE),
        rip("44 8B 83 18 02 00 00 8B 93 14 02 00 00 44 2B 83 F8 01 00 00 2B 93 F4 01 00 00 F2 0F 11 83 C0 00 00 00 F2 0F 11 A3 C8 00 00 00 F2 0F 11 83 D0 00 00 00 E8 ?? ?? ?? ??", 51, 55, 0x3F2),
    )),
    Target("file_panel_fn", "the save entries' panel handler (the file select, COPY FILE and DELETE FILE)", {"B4": 0xBF440}, (
        at("48 8B C4 56 57 48 83 EC 58 48 8B B9 F8 01 00 00"),
        rip("4C 8D 05 ?? ?? ?? ?? 4D 8B CC 8B D7 B9 04 00 00 00 49 89 44 24 68", 3, 7),
    )),
    Target("file_entry_fn", "the file select's save entry handler (event 0xF fills the entry)", {"B4": 0x105200}, (
        at("48 89 5C 24 18 55 56 57 41 54 41 55 41 56 41 57 48 81 EC D0 00 00 00"),
        rip("4C 8D 25 ?? ?? ?? ?? 0F 1F 00 B8 56 55 55 55 B9 D0 02 00 00", 3, 7),
    )),
    Target("copy_entry_fn", "COPY FILE's save entry handler", {"B4": 0x11A320}, (
        at("48 89 6C 24 ?? 48 89 74 24 ?? 57 41 54 41 55 41 56 41 57 48 83 EC 60"),
        rip("48 8D 05 ?? ?? ?? ?? 48 89 87 C8 02 00 00 48 8D 05 ?? ?? ?? ?? E9 ?? ?? ?? ??", 3, 7),
    )),
    Target("delete_entry_fn", "DELETE FILE's save entry handler", {"B4": 0x1195C0}, (
        at("48 89 5C 24 ?? 48 89 6C 24 ?? 56 57 41 55 41 56 41 57 48 83 EC 60"),
        rip("48 8D 05 ?? ?? ?? ?? 48 89 87 C8 02 00 00 48 8D 05 ?? ?? ?? ?? 48 8D 80 ?? ?? ?? ?? 49 03 C7", 3, 7),
    )),
    Target("malloc_slot", "the import slot of the C runtime's malloc, the game's heap", {"B4": 0x268730}, (
        rip("FF 15 ?? ?? ?? ?? 48 8B F8 48 85 C0 75 ?? 4C 8B 4C 24 ?? E9 ?? ?? ?? ??", 2, 6),
        rip("FF 15 ?? ?? ?? ?? 41 BE FF FF FF FF 41 BD 4C 00 00 00", 2, 6),
    )),
    Target("free_slot", "the import slot of the C runtime's free, which a closing menu frees its arrays with", {"B4": 0x268748}, (
        rip("FF 15 ?? ?? ?? ?? 48 8B 4B 40 48 C7 43 40 00 00 00 00", 2, 6),
        rip("FF 15 ?? ?? ?? ?? 48 8B 4B 10 48 C7 43 10 00 00 00 00", 2, 6),
    )),
    Target("start_count", "the start table's count (16-bit): the randomizer menu's start rooms, 0 until it opens", {"B4": 0xF3330C}, (
        rip("0F BF 0D ?? ?? ?? ?? FF C1 41 83 FE 01 73 11 B8 01 00 00 00", 3, 7),
        rip("66 89 1D ?? ?? ?? ?? 66 43 89 BC 85 ?? ?? ?? ?? 41 FF C3 41 83 FB 36", 3, 7),
    )),
    Target("start_cells", "the start table's map cells, (x, y) as two 16-bit values each", {"B4": 0xF35BD0}, (
        rip("4C 8B 15 ?? ?? ?? ?? 49 0F BF C1 48 6B C8 36 49 0F BF C2 48 03 C8 4C 69 C1 9A 00 00 00 41 0F B7 C9 66 C1 E1 02 66 44 03 C9 41 0F BF CA 66 41 C1 E1 02 42 0F BF 84 06 ?? ?? ?? ??", 3, 7),
        rip("66 89 1D ?? ?? ?? ?? 66 43 89 BC 85 ?? ?? ?? ?? 41 FF C3 41 83 FB 36", 3, 7, 0x28C4),
    )),
    Target("start_flags", "the start table's flags, one byte per room: 1 if it holds object 25", {"B4": 0xF33780}, (
        rip("40 38 3D ?? ?? ?? ?? 89 BD ?? ?? ?? ?? 75 ?? 33 C0 41 0F B7 FF 66 89 44 24 ??", 3, 7),
        rip("66 89 1D ?? ?? ?? ?? 66 43 89 BC 85 ?? ?? ?? ?? 41 FF C3 41 83 FB 36", 3, 7, 0x474),
    )),
    Target("sprite_texture", "holds a pointer to the sprite data; its +0x40 is the Sprites.png texture object", {"B4": 0xC0CD30}, (
        rip("48 8B 0D ?? ?? ?? ?? 32 DB 48 89 41 40 48 8B 05 ?? ?? ?? ??", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 0F BF 48 02 48 8B 05 ?? ?? ?? ?? 66 0F 6E C1 F3 0F E6 C0 F2 0F 11 80 B8 00 00 00 48 8B 05 ?? ?? ?? ?? 0F BF 08 66 0F 6E C1", 3, 7),
    )),
    Target("current_slot", "the save slot being played or started, 0-based (32-bit)", {"B4": 0xC0CD50}, (
        rip("8B 0D ?? ?? ?? ?? F7 E9 8B C2 C1 E8 1F 03 D0 8D 04 52 2B C8 B8 80 00 00 00 66 89 87 DA 01 00 00", 2, 6),
        rip("48 63 05 ?? ?? ?? ?? 48 69 C8 08 94 00 00 66 83 BC 39 00 94 00 00 01 75 ?? 41 B8 02 00 00 00 66 89 74 24 ??", 3, 7),
        rip("48 63 05 ?? ?? ?? ?? 48 69 D0 08 94 00 00 41 B8 08 94 00 00 48 03 D6 48 8B CB", 3, 7),
    )),
    Target("newgame_fn", "the new-game routine: builds a new game from the randomizer section and saves it", {"B4": 0xA89F0}, (
        rip("48 8D 05 ?? ?? ?? ?? F3 0F 10 0D ?? ?? ?? ?? B9 08 00 00 00 48 89 05 ?? ?? ?? ?? BA 25 00 00 00 0F BF 05 ?? ?? ?? ??", 3, 7),
        rip("48 8D 05 ?? ?? ?? ?? 48 89 05 ?? ?? ?? ?? 48 8D 0D ?? ?? ?? ?? 0F BF 05 ?? ?? ?? ?? BA 25 00 00 00", 3, 7),
        at("4C 8B DC 53 55 56 57 48 81 EC 08 02 00 00"),
    )),
    Target("current_menu", "holds the most recently opened menu (its panels at [menu]; the file screen's panel 3)", {"B4": 0xD28048}, (
        rip("48 8B 05 ?? ?? ?? ?? BA 05 00 00 00 48 8B 08 48 8B 19 48 8B 83 E0 01 00 00 4C 8B 00 49 8B C8 41 FF 90 C8 02 00 00 48 8B 83 E0 01 00 00", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? BA 05 00 00 00 48 8B 08 48 8B 01 48 8B 88 E0 01 00 00 48 8B 01 48 8B C8 FF 90 C8 02 00 00 0F B6 05 ?? ?? ?? ??", 3, 7),
    )),
    Target("randomizer_menu", "the randomizer menu's state: seed text, item arrays, amounts, settings at fixed offsets", {"B4": 0xD270A0}, (
        rip("48 8D 0D ?? ?? ?? ?? 44 8D 5A 01 0F BE 8C 08 94 00 00 00 44 8D 04 1B 23 CB F7 D9 66 45 1B C9", 3, 7),
        rip("48 8D 05 ?? ?? ?? ?? 0F B6 44 38 07 3C 39 7E ?? 2C 07 2C 30", 3, 7),
    )),
    Target("widget_handler_fn", "the generic menu-widget input handler (calls a widget's callback on select)", {"B4": 0xE7A10}, (
        rip("4C 8D 0D ?? ?? ?? ?? 4C 8B C3 BA 05 00 00 00 48 89 01", 3, 7),
        rip("48 8D 05 ?? ?? ?? ?? 48 89 86 C8 02 00 00 33 C0 33 DB", 3, 7),
        at("85 D2 0F 88 ?? ?? ?? ?? 48 89 5C 24 ?? 57 48 83 EC 20 48 89 74 24 ?? 8B DA 48 8B B1 D8 01 00 00 48 8B F9 83 FA 05 7F ?? 48 8B 86 F8 02 00 00"),
    )),
    Target("panel_handler_fn", "the menu-panel handler", {"B4": 0xB6EC0}, (
        rip("4C 8D 05 ?? ?? ?? ?? 33 D2 B9 03 00 00 00 48 8B E8 E8 ?? ?? ?? ?? B9 D0 02 00 00 48 8B F8 FF 15 ?? ?? ?? ?? 41 BC FF FF FF FF", 3, 7),
        at("48 89 5C 24 08 57 48 83 EC 40 48 8B 99 D8 01 00 00 48 8B F9 85 D2 0F 85 ?? ?? ?? ?? 48 8B 89 F0 01 00 00"),
    )),
    Target("rando_menu_fn", "the RANDOMIZER choice's callback: opens the randomizer menu", {"B4": 0x1A7250}, (
        rip("E8 ?? ?? ?? ?? 4C 8B 35 ?? ?? ?? ?? E8 ?? ?? ?? ?? 49 8B 06 48 8D 3D ?? ?? ?? ?? BA 0F 00 00 00", 1, 5),
        at("40 53 55 56 57 41 54 41 55 41 56 41 57 48 81 EC 88 00 00 00 48 8B 05 ?? ?? ?? ?? 48 8D 0D ?? ?? ?? ?? 33 D2"),
    )),
    Target("placement_fn", "the randomizer's placement: the item table, starting items and amounts", {"B4": 0x112DE0}, (
        rip("E8 ?? ?? ?? ?? E8 ?? ?? ?? ?? 84 C0 0F 84 ?? ?? ?? ?? 48 63 05 ?? ?? ?? ?? 48 69 F8 08 94 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? E8 ?? ?? ?? ?? 45 33 C0 84 C0 44 0F 45 C3 EB ?? 44 0F B6 C3", 1, 5),
    )),
    Target("rando_newgame_fn", "queues a randomizer new game in the current slot (the play-anyway path)", {"B4": 0x117850}, (
        at("48 89 5C 24 ?? 57 48 81 EC C0 00 00 00 48 8B 05 ?? ?? ?? ?? 48 33 C4"),
        rip("48 8D 05 ?? ?? ?? ?? 48 89 86 C0 02 00 00 4C 89 AE C8 02 00 00 48 89 BE D8 01 00 00 4C 89 B6 F8 01 00 00 4C 89 B6 00 02 00 00 44 89 BE E0 01 00 00 44 89 A6 4C 02 00 00 44 89 BE 50 02 00 00 4C 89 BE 54 02 00 00 44 88 B6 48 02 00 00 4C 89 B6 78 02 00 00 4C 89 B6 80 02 00 00 4C 89 B6 88 02 00 00 4C 89 B6 90 02 00 00 4C 89 B6 98 02 00 00 4C 89 B6 A0 02 00 00 4C 89 B6 A8 02 00 00 4C 89 B6 B0 02 00 00 C7 86 E8 01 00 00 F4 FF FB FF C7 86 EC 01 00 00 4C 00 0C 00", 3, 7),
    )),
    Target("popup_width_code", "the pickup popup's `mov edx, 24` (its line width) on the path items with no icon take; the helper changes the 24 for other players' items", {"B4": 0x1FA5B}, (
        at("BA ?? ?? ?? ?? C7 44 24 30 B4 00 00 00 41 B9 58 00 00 00 41 B8 A0 00 00 00 E8 ?? ?? ?? ?? 44 38 3D"),
        rip("48 0F BF 86 E8 01 00 00 48 6B C8 64 48 8D 69 0A 48 03 EB 44 38 7C 19 08 48 8B CD 0F 84 ?? ?? ?? ?? E8 ?? ?? ?? ?? 41", 29, 33),
        at("48 8D 8C 24 92 00 00 00 4A 8D 14 40 41 B8 6A 00 00 00 E8 ?? ?? ?? ?? EB ?? BA ?? ?? ?? ??", 0x19),
    )),
    Target("item_pool", "the pool of 128 live item objects, 0x3B0 bytes each (memory.md, Live item objects)", {"B4": 0xA9DD00}, (
        rip("66 89 15 ?? ?? ?? ?? 48 0F BF C2 48 69 C8 B0 03 00 00 83 BC 0B ?? ?? ?? ?? 00 74 ?? 66 FF C2 0F BF C2 66 89 15 ?? ?? ?? ?? 3D 80 00 00 00 7C ?? 0F BF C2", 3, 7, -0x1D800),
        rip("0F B7 15 ?? ?? ?? ?? 66 83 FA FF 0F 85 ?? ?? ?? ?? 33 D2 66 89 15 ?? ?? ?? ??", 3, 7, -0x1D800),
    )),
    Target("palette_table", "the palette objects by number, eight bytes each (an object's +0x198 is one of them)", {"B4": 0xC0F290}, (
        rip("48 8B 05 ?? ?? ?? ?? 48 8B 11 48 89 82 98 01 00 00 66 89 B2 A0 01 00 00 48 8B 83 E0 01 00 00 48 8B 95 ?? ?? ?? ?? 48 8B 88 80 00 00 00", 3, 7),
        rip("4C 8D 0D ?? ?? ?? ?? 49 8B 04 D1 48 39 83 98 01 00 00", 3, 7),
    )),
    Target("frame_clock", "the 64-bit count item animations follow (the item update at 0x20cd60 on B4 divides it)", {"B4": 0x2FF420}, (
        rip("48 8B 0D ?? ?? ?? ?? 48 8B C1 48 F7 D8 48 0F 48 C1 48 99 48 2B C2 48 D1 F8 48 99 83 E0 01 48 33 C2 48 2B C2 66 83 C0 45", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 48 99 49 0F BF 4C 30 04 48 F7 F9", 3, 7),
    )),
    Target("sprite_templates", "holds the pointer to the sprite definitions' object templates; +0x110 is the items'", {"B4": 0xD26DF0}, (
        rip("48 8B 05 ?? ?? ?? ?? 48 8B CE 41 B8 D8 01 00 00 48 8B 98 10 01 00 00", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 4C 8B 78 08 FF 15 ?? ?? ?? ?? 48 8B D8 48 85 C0 74 ?? 48 8B C8 49 8B D7 41 B8 D8 01 00 00 E8 ?? ?? ?? ?? 45 33 C0 4C 89 7B 30 4C 89 03 48 8D 05 ?? ?? ?? ??", 3, 7),
    )),
    Target("event_handlers", "the area-event handlers, a function pointer per event type (the pickup calls one)", {"B4": 0xC0CD60}, (
        rip("4C 8D 0D ?? ?? ?? ?? 4C 8D 04 C8 40 0F B6 CD 49 0F BE 00 41 FF 14 C1 48 8B 5C 24 58", 3, 7),
        rip("4C 8D 0D ?? ?? ?? ?? 4C 8D 04 C8 41 0F B6 CD 49 0F BE 00", 3, 7),
    )),
    Target("death_fn", "the player's death: death_fn(player, 0), called once energy is 0 or below (DeathLink)", {"B4": 0x237AB0}, (
        rip("E8 ?? ?? ?? ?? E9 ?? ?? ?? ?? 66 83 F8 03 0F 85 ?? ?? ?? ?? 49 8B B6 40 01 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 80 BB FE 0C 00 00 00 0F 28 7C 24 40", 1, 5),
    )),
    Target("assist_menu_fn", "ASSIST's callback in the options menu with a save loaded: opens the assist menu", {"B4": 0x1B1400}, (
        at("40 53 55 56 57 41 54 41 55 41 56 41 57 48 83 EC 68 48 8B 05 ?? ?? ?? ?? 0F 29 74 24 ?? 48 8B 48 18 48 85 C9 74 ?? 48 8D 15 ?? ?? ?? ?? 4C 8D 05 ?? ?? ?? ?? 48 8B 81 98 01 00 00 48 3B C2 74 ?? 49 3B C0 75 ?? C6 81 20 01 00 00 00 48 8B 49 10 48 85 C9 75 ?? 48 8B 05 ?? ?? ?? ?? 48 8D 0D ?? ?? ?? ?? F3 0F 10 05 ?? ?? ?? ??"),
        rip("48 8D 05 ?? ?? ?? ?? 48 89 86 C0 02 00 00 B8 01 00 00 00 89 86 50 02 00 00 48 89 86 54 02 00 00 48 89 BE D8 01 00 00 48 89 AE F8 01 00 00 48 89 AE 00 02 00 00 44 89 B6 E0 01 00 00 C7 86 4C 02 00 00 FF FF FF FF 40 88 AE 48 02 00 00 48 89 AE 78 02 00 00 48 89 AE 80 02 00 00 48 89 AE 88 02 00 00 48 89 AE 90 02 00 00 48 89 AE 98 02 00 00 48 89 AE A0 02 00 00 48 89 AE A8 02 00 00 48 89 AE B0 02 00 00 C7 86 E8 01 00 00 F4 FF FC FF C7 86 EC 01 00 00 4C 00 0C 00 48 8B 87 E0 01 00 00 33 DB 41 8B EE 44 8B C3 41 BB 1A 00 00 00", 3, 7),
    )),
    Target("object_pool", "the general objects, 1000 of 0x5C8 bytes (items in reversed-gravity rooms among them)", {"B4": 0x688110}, (
        rip("66 89 15 ?? ?? ?? ?? 0F 1F 40 00 48 0F BF C2 48 69 C8 C8 05 00 00", 3, 7, -0x169540),
        rip("0F B7 15 ?? ?? ?? ?? 66 3B D3 0F 85 ?? ?? ?? ?? 41 8B D0 66 89 15 ?? ?? ?? ??", 3, 7, -0x169540),
        rip("0F B7 15 ?? ?? ?? ?? 48 8D 3D ?? ?? ?? ?? 66 83 FA 01 7C ?? 90 48 0F BF C2", 3, 7, -0x169540),
    )),
    Target("halt_flag", "a byte the death routine (and much of the game) returns early on while it is set", {"B4": 0x2FF2BD}, (
        rip("80 3D ?? ?? ?? ?? 00 75 10 66 FF 8B BE 0C 00 00 33 C0 66 89 83 8C 10 00 00 FF 05 ?? ?? ?? ?? B9 CC 01 00 00", 2, 7),
        rip("40 38 2D ?? ?? ?? ?? 75 ?? 0F B7 8F BC 0C 00 00 66 FF C9", 3, 7),
    )),
    Target("ailments", "the AILMENTS assist setting (16-bit): at 2 the Balorb's wave does nothing, and the per-frame code shortens or ends both ailments (Traps)", {"B4": 0x312A94}, (
        rip("66 44 39 25 ?? ?? ?? ?? 0F 84 ?? ?? ?? ?? 69 05 ?? ?? ?? ?? 6D 4E C6 41", 4, 8),
        rip("0F B7 15 ?? ?? ?? ?? 66 41 3B D6 ?? ?? 66 83 E8 03 66 89 83 C2 0D 00 00", 3, 7),
    )),
    Target("ailments_hit_code", "the per-frame code's two tests of AILMENTS for the disruption's timer (42 bytes); the helper makes their jne's jmp's while a trap's runs (Traps)", {"B4": 0x229ADA}, (
        at("0F B7 15 ?? ?? ?? ?? 66 41 3B D6 ?? 14 66 83 E8 03 66 89 83 C2 0D 00 00 0F B7 15 ?? ?? ?? ?? EB 03 0F B7 C1 66 41 3B D4 ?? 09"),
        at("0F B7 83 C2 0D 00 00 8D 48 FF 66 89 8B C2 0D 00 00 0F B7 15", 0x11),
        rip("0F B7 83 C4 0D 00 00 4C 8B B4 24 ?? ?? ?? ?? 66 85 C0 0F 8E ?? ?? ?? ??", 20, 24, -0x15D),
    )),
    Target("ailments_wave_code", "the per-frame code's two tests of AILMENTS for the disorientation's timer (41 bytes); the helper makes their jne's jmp's while a trap's runs (Traps)", {"B4": 0x229B4E}, (
        at("0F B7 0D ?? ?? ?? ?? 66 83 F9 01 ?? 16 66 3B C5 7E 11 66 89 AB C4 0D 00 00 0F B7 C5 0F B7 0D ?? ?? ?? ?? 66 41 3B CC ?? 09"),
        rip("0F B7 83 C4 0D 00 00 4C 8B B4 24 ?? ?? ?? ?? 66 85 C0 0F 8E ?? ?? ?? ?? 66 FF C8 BD 3C 00 00 00 66 89 83 C4 0D 00 00 0F B7 0D", 20, 24, -0xE9),
        at("66 3B C5 75 ?? F2 0F 10 9B 08 11 00 00 48 8D 0D ?? ?? ?? ??", -0x32),
    )),
    Target("ending_unlocks", "the ending's first Steam call, where its achievement, database entries and Feats begin; the helper jumps from here to ending_join in AP saves", {"B4": 0x9EB2E}, (
        at("4C 8B DC 57 48 83 EC 50 48 83 3D ?? ?? ?? ?? 00 48 8B 05 ?? ?? ?? ??", 0x4E),
        at("48 8B 08 48 8B 01 FF 50 30 48 8D 0D ?? ?? ?? ?? FF 15 ?? ?? ?? ?? 48 8B 08 48 8B 01 FF 50 48 0F B6 86 B4 10 00 00", -0xD),
        rip("48 83 C4 30 5B C3 CC CC CC CC CC CC 48 83 EC 28 E8 ?? ?? ?? ?? 48 83 C4 28 E9", 17, 21, 0x4E),
    )),
    Target("ending_join", "where the ending goes on after its achievements and Feats: just before it sets flag 250", {"B4": 0x9EF63}, (
        rip("80 BE BA 10 00 00 00 0F 84 ?? ?? ?? ?? 80 3D ?? ?? ?? ?? 00 C6 05 ?? ?? ?? ?? 01 75 ??", 9, 13),
        at("C6 05 ?? ?? ?? ?? 01 0F 57 C0 C6 05 ?? ?? ?? ?? 01 33 C0 48 8D 15 ?? ?? ?? ??", 0x7),
    )),
    Target("stats_context", "the Steamworks accessor context of ISteamUserStats, which every achievement call passes to SteamInternal_ContextInit", {"B4": 0x290D10}, (
        rip("48 8D 0D ?? ?? ?? ?? 4D 89 63 F0 4D 89 6B E8 4D 89 73 E0", 3, 7),
        rip("48 8D 0D ?? ?? ?? ?? FF 15 ?? ?? ?? ?? 48 8B 08 48 8B 01 FF 50 48 48 8B 1D ?? ?? ?? ?? 48 0F BF 86 E8 01 00 00 48 6B C8 64 66 83 7C 19 3C 19", 3, 7),
        rip("48 8D 0D ?? ?? ?? ?? FF 15 ?? ?? ?? ?? 4C 8D 0D ?? ?? ?? ?? 48 8B 08 8D 43 FE 99 2B C2 D1 F8 4C 8B 01 48 63 D0 49 8B 94 D1 80 00 00 00 41 FF 50 38", 3, 7),
    )),
    Target("context_init_slot", "the import slot of steam_api64's SteamInternal_ContextInit, every Steamworks accessor's way to its interface", {"B4": 0x268C40}, (
        rip("FF 15 ?? ?? ?? ?? 48 8D 15 ?? ?? ?? ?? 48 8B 08 48 8B 01 FF 50 30 48 8D 0D ?? ?? ?? ?? FF 15 ?? ?? ?? ?? 48 8B 08 48 8B 01 FF 50 48 0F B7 53 1A", 2, 6),
        rip("FF 15 ?? ?? ?? ?? 4C 8D 0D ?? ?? ?? ?? 48 8B 08 8D 43 FE 99 2B C2 D1 F8 4C 8B 01 48 63 D0 49 8B 94 D1 80 00 00 00 41 FF 50 38", 2, 6),
    )),
    # The translations (docs/re/memory.md, "Translation patterns").
    Target("translation", "the translation object (buffers, offset tables, flags)", {"B4": 0xBCCBE0}, (
        rip("48 8D 15 ?? ?? ?? ?? 48 8D 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 66 0F 6F 05 ?? ?? ?? ?? 4C 8D 45 ??", 3, 7),
        rip("48 8D 15 ?? ?? ?? ?? 48 8D 8D ?? ?? ?? ?? E8 ?? ?? ?? ?? 44 0F B6 F8 48 8B 0F", 3, 7),
    )),
    Target("tr_flag", "1 while a translation is on", {"B4": 0xBCCC71}, (
        rip("44 38 3D ?? ?? ?? ?? 0F 84 ?? ?? ?? ?? 48 0F BF 96 E8 01 00 00", 3, 7),
        rip("40 38 3D ?? ?? ?? ?? 74 ?? 48 63 83 E0 01 00 00 48 69 C8 38 02 00 00", 3, 7),
        rip("80 3D ?? ?? ?? ?? 00 4E 8D 34 3E 74 1A F2 0F 10 05 ?? ?? ?? ??", 2, 7),
    )),
    Target("small_text", "SmallText.txt's wide buffer", {"B4": 0xBCCC10}, (
        rip("48 8B 05 ?? ?? ?? ?? 0F 57 C0 49 89 5B 08 0F 11 44 24 38", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 49 89 7B 10 4D 89 73 D8 4C 8D 34 48", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 48 8B B9 F0 01 00 00 48 8D 1C 50", 3, 7),
    )),
    Target("small_offsets", "SmallText's int32 offsets", {"B4": 0xBCCC38}, (
        rip("48 8B 05 ?? ?? ?? ?? 48 8B F1 49 63 D0 0F 29 74 24 60", 3, 7),
        rip("48 8B 0D ?? ?? ?? ?? 44 8B C3 66 44 2B C0 48 63 91 CC 04 00 00", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 48 8B B7 30 02 00 00 48 63 88 C8 05 00 00", 3, 7),
    )),
    Target("item_names", "ItemNames.txt's wide buffer", {"B4": 0xBCCC28}, (
        rip("48 8B 05 ?? ?? ?? ?? 48 8D 8C 24 92 00 00 00 4A 8D 14 40", 3, 7),
        rip("48 8B 0D ?? ?? ?? ?? 4A 8D 14 41 41 B8 6B 00 00 00", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 48 8D 14 48 48 8D 4C 24 62", 3, 7),
    )),
    Target("item_name_offsets", "ItemNames' int32 offsets", {"B4": 0xBCCC58}, (
        rip("48 8B 0D ?? ?? ?? ?? 4C 63 04 91 41 83 F8 FF 75 0E", 3, 7),
        rip("48 8B 0D ?? ?? ?? ?? 4C 63 04 91 41 83 F8 FF 74 1E", 3, 7),
        rip("48 8B 05 ?? ?? ?? ?? 4A 63 0C 88 48 8B 05 ?? ?? ?? ?? 48 8D 14 48 48 8D 4C 24 62", 3, 7),
    )),
    Target("small_count", "SmallText's entry count (16-bit)", {"B4": 0xF18068}, (
        rip("0F B7 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 4C 8B 84 24 ?? ?? ?? ?? 48 8B 94 24 ?? ?? ?? ?? 48 8B 12 0F B7 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 4C 8B 84 24 ?? ?? ?? ??", 3, 7),
        rip("66 3B 05 ?? ?? ?? ?? 7D ?? 66 85 C0 79 ?? 66 45 89 BC 3A ?? ?? ?? ?? 48 8B 86 E0 01 00 00", 3, 7),
    )),
    Target("large_count", "LargeText's entry count (16-bit)", {"B4": 0xE00540}, (
        rip("0F B7 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 4C 8B 84 24 ?? ?? ?? ?? 48 8B 94 24 ?? ?? ?? ?? 48 8B 12 0F B7 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 48 8B 84 24 ?? ?? ?? ??", 3, 7),
        rip("48 0F BF 0D ?? ?? ?? ?? BA 96 00 00 00 FF 15 ?? ?? ?? ?? 48 89 05 ?? ?? ?? ??", 4, 8),
    )),
    Target("item_name_count", "ItemNames' entry count (16-bit)", {"B4": 0xF16B70}, (
        rip("0F B7 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 48 8B 84 24 ?? ?? ?? ?? 4C 8B 30 BA 04 00 00 00", 3, 7),
        rip("48 8D 15 ?? ?? ?? ?? 48 8B CB FF 15 ?? ?? ?? ?? 48 8B 05 ?? ?? ?? ?? 48 85 C0 75 ?? 48 0F BF 0D ?? ?? ?? ?? BA 10 00 00 00", 3, 7),
    )),
    Target("hd_messages", "the four HD message objects, 0x238 bytes each", {"B4": 0xE00550}, (
        rip("4C 8D 3D ?? ?? ?? ?? 48 63 87 E0 01 00 00 48 69 F0 38 02 00 00", 3, 7),
        rip("4C 8D 25 ?? ?? ?? ?? 4C 8B 87 20 02 00 00 F2 0F 10 2D ?? ?? ?? ??", 3, 7),
        rip("48 8D 2D ?? ?? ?? ?? 48 69 F8 38 02 00 00 4C 89 B4 24 88 08 00 00", 3, 7),
    )),
    Target("message_slots", "the four message slots, 0x1628 bytes each", {"B4": 0xBC5EB8}, (
        rip("39 05 ?? ?? ?? ?? 7E 06 89 05 ?? ?? ?? ?? 0F BF 43 04 39 05 ?? ?? ?? ?? 7E 06 89 05 ?? ?? ?? ?? 0F BF 43 04 39 05 ?? ?? ?? ?? 7E 06", 2, 6, -0x1EC),
        rip("89 2D ?? ?? ?? ?? 89 2D ?? ?? ?? ?? 89 2D ?? ?? ?? ?? 89 2D ?? ?? ?? ?? 74 ?? 48 89 5C 24 ?? 48 8B DD", 2, 6, -0x1EC),
        rip("48 8D 35 ?? ?? ?? ?? 45 8B D3 49 69 DA 28 16 00 00 45 39 9C 1F ?? ?? ?? ??", 3, 7, -0xA20),
    )),
    Target("hd_text_fn", "puts a wide text on a message (pickup, GAME SAVED)", {"B4": 0x1F7970}, (
        rip("E8 ?? ?? ?? ?? 48 8B 15 ?? ?? ?? ?? BB 08 00 00 00 48 0F BF 86 E8 01 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 48 63 15 ?? ?? ?? ?? 48 8D 05 ?? ?? ?? ?? 48 89 05 ?? ?? ?? ?? 4C 8D 3D ?? ?? ?? ??", 1, 5),
        rip("E8 ?? ?? ?? ?? 48 63 15 ?? ?? ?? ?? 48 8D 05 ?? ?? ?? ?? 48 89 05 ?? ?? ?? ?? 4C 8D 35 ?? ?? ?? ??", 1, 5),
        at("48 8B C4 48 83 EC 78 0F 29 70 D8 48 89 68 10"),
    )),
    Target("hd_build_fn", "builds a label's HD glyphs from a wide string (takes it by value)", {"B4": 0x8AE30}, (
        rip("E8 ?? ?? ?? ?? 4C 8B 86 F0 01 00 00 8B 8C 24 A8 00 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 49 8B CE E8 ?? ?? ?? ?? 49 8B CE E8 ?? ?? ?? ?? 4C 8B 74 24 68", 1, 5),
        at("48 8B C4 56 41 54 48 81 EC 58 01 00 00 83 3D ?? ?? ?? ?? 01"),
    )),
    Target("wstring_new_fn", "the game's std::wstring assign (ptr, len)", {"B4": 0x17E30}, (
        rip("E8 ?? ?? ?? ?? 48 8B 86 F0 01 00 00 4C 8D 0D ?? ?? ?? ?? F3 0F 10 84 24 A0 00 00 00", 1, 5),
        at("40 56 41 56 41 57 48 83 EC 30 48 B8 FE FF FF FF FF FF FF 7F"),
    )),
    Target("sprite_loadout", "the character loadout in use: the chosen sprite's name, whether one is chosen (+0x38) and whether its pictures are loaded (+0x48); the new-game routine takes the save's sprite from it", {"B4": 0xD27010}, (
        rip("0F B6 1D ?? ?? ?? ?? 80 FB 0A 75 16 48 8B 05 ?? ?? ?? ?? 48 89 05", 3, 7),
        rip("48 8D 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 48 83 F8 20 0F 83 ?? ?? ?? ?? 66 FF C0 33 C9", 3, 7),
        rip("44 89 05 ?? ?? ?? ?? 48 83 7E 38 07 76 06 48 8B 4E 20 EB 04 48 8D 4E 20 48 8B 46 30 4C 8D 1C 41 49 8B D3 E8 ?? ?? ?? ?? 49 3B C3 74 3C", 3, 7, -0x24),
    )),
    Target("sprite_random", "a byte: CHANGE SPRITE's random choice is on, which the new-game routine takes before the chosen sprite", {"B4": 0xDFFF01}, (
        rip("80 3D ?? ?? ?? ?? 00 74 14 48 8D 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 8B 35 ?? ?? ?? ?? EB 70", 2, 7),
        rip("80 3D ?? ?? ?? ?? 00 0F 84 ?? ?? ?? ?? 49 8B CE E8 ?? ?? ?? ?? 33 DB 41 BF 0A 00 00 00", 2, 7),
        rip("C6 05 ?? ?? ?? ?? 01 48 63 8D E0 01 00 00 48 8B 83 F0 01 00 00", 2, 7),
    )),
    Target("sprite_apply_fn", "CHANGE SPRITE's pick: bool f(name, loadout, magnus) loads the named sprite's pictures and colors (DEFAULT: the standard look)", {"B4": 0x94FD0}, (
        rip("E8 ?? ?? ?? ?? EB 40 66 83 F8 03 75 35 40 38 B7 A7 10 00 00", 1, 5),
        rip("E8 ?? ?? ?? ?? 0F B6 1D ?? ?? ?? ?? 80 FB 0A 75 19 88 1D ?? ?? ?? ?? 48 8B 05 ?? ?? ?? ??", 1, 5),
        at("4C 8B DC 49 89 5B 18 49 89 73 20 57 41 54 41 55 41 56 41 57 48 81 EC 70 03 00 00"),
    )),
    Target("sprite_colors", "the 16 color numbers the character is drawn with, as the saved color preference holds them; the new-game routine copies them into the save", {"B4": 0xC0FFD8}, (
        rip("0F B6 05 ?? ?? ?? ?? 42 C6 84 37 5E 93 00 00 00", 3, 7),
        rip("0F B6 0D ?? ?? ?? ?? 88 05 ?? ?? ?? ?? 0F B6 05 ?? ?? ?? ?? 88 05 ?? ?? ?? ?? 0F B6 05 ?? ?? ?? ??", 3, 7),
    )),
)
# fmt: on

# The targets the client locates: all of them, as the RE tools do.
CLIENT_TARGETS = TARGETS
# Targets the client reads and writes that the helper is not given (native.CONFIG_KEYS): it has
# no use for them, and a key added to its config makes the offline cache written before it
# refused until the client runs again. The client attaches without one whose patterns no
# longer match (game.Game.attach): only what reads it stops, the marking of other players'
# items (client/session.py, ``mark``, which needs both: the per-cell state to write, and the
# pickup counter to tell a marked cell from one picked up), which says so once, while items
# and checks go on.
CLIENT_ONLY_TARGETS = frozenset({"cell_state", "pickup_counter"})
