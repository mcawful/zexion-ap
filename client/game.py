"""Find and access Zexion's game state in the running process, by byte pattern.

``attach`` refuses a build not in ``patterns.KNOWN_BUILDS`` and locates each target
(``patterns.CLIENT_TARGETS``, all of ``patterns.TARGETS``) by scanning .text; every pattern
must match exactly once and a target's patterns must agree, else ``PatternError`` and nothing
is touched; but for the client's optional targets
(``patterns.CLIENT_ONLY_TARGETS``), which may be missing: only a read or write of one then
raises. Every read and write first checks the process is alive (``GameNotRunning`` only once
it has exited).

Item writes are compare-and-set and read back, as are the two that mark a location collected
(``set_item_collected``, ``set_map_collected``: docs/re/memory.md, "What decides whether an item
appears"). A grant lasts only once the game saves it (docs/re/memory.md, "Granting each kind of
item"); client/session.py gives again what a reload took, and marks again. ``state()`` can read
IN_PLAY mid-load (the load sets two of its three values before restoring the inventory), so
writers use ``settled_state()`` and re-check after writing (docs/re/memory.md, "Telling play
from menus, the title screen and death").

On Linux ``attach`` attaches to the game's Linux build (``attach_linux``): a known build by
its binary's build id and hash, its targets (client/linux_targets.py, the ones this module
reads and writes) from the binary's symbol table, and every read and write through the Linux
helper in the game (client/linux_helper.py), which must be loaded by the game's launch options.
``base`` is 0 there and ``rva`` holds the targets' addresses. The Windows helper's own targets and
``code_checks`` are Windows-only: with the Linux build ticks.attach_helper leaves the Windows
helper alone, and the Linux helper gives the items with their popups and shows other players'
items (linux_helper.LinuxMod).
"""

from __future__ import annotations

import re
import struct
import sys
import time
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from . import ids, pe, process
from .ids import LOCATIONS, MAP_SIZE, SECRET_SHUFFLE, SECTION_SIZE, WRITABLE_ITEMS
from .patterns import (
    CLIENT_ONLY_TARGETS,
    CLIENT_TARGETS,
    KNOWN_BUILDS,
    RETIRED_BUILDS,
    TARGETS,
    Build,
    Pattern,
    Target,
)
from .save_patch import OPTIONS_AT, TABLE_AT

SLOTS = 30  # save slots
SLOT_STRIDE = 0x9408  # a slot's first block in the slot array
# The loaded slot's block from +0x9354: a stamp that changes with each save (play time,
# assumed), then the continue point's row and column (docs/re/save-format.md); and the block's
# death count at +0x93D8, which a death raises as it rewrites the block's play time without a
# save (docs/re/memory.md, "A save at the Landing Pod").
SAVE_STAMP_AT, SAVE_STAMP_SIZE = 0x9354, 10
DEATHS_AT = 0x93D8
PLAYER_CELL = 0x107A  # in the player state: the game's X, then its Y (this repo's y, then x)
# The game's last message (last_message: its slot, then its sequence number at +8), current
# while the slot holds that sequence number at +0x1D8. The slot keeps its text as glyphs: their
# count at +0x200, pointers from +0x220, each glyph's character at +0x1C4. Only a save at a
# save point shows GAME SAVED, in the frame it writes the block (docs/re/memory.md, "The
# mission prompt", "A save at the Landing Pod").
MESSAGE_SEQUENCE = 0x1D8
MESSAGE_GLYPH_COUNT, MESSAGE_GLYPHS, GLYPH_CHARACTER = 0x200, 0x220, 0x1C4
GAME_SAVED = b"GAME SAVED"

# The per-cell state (cell_state): 9 bytes a map cell, in the map grid's order: the states of the
# cell's 8 objects, then its item's, which the game reads to decide whether the item appears when
# the cell is loaded (docs/re/memory.md, "What decides whether an item appears").
CELL_STRIDE, CELL_ITEM = 9, 8
ITEM_THERE, ITEM_COLLECTED = 0, 1  # 2: held by an object of the cell; 3: dropped by it
# The live item objects (item_pool): in use while the dword at +0x1D8 is not 0, the item's map
# cell at +0x3AC (the game's X, this repo's y) and +0x3AD (docs/re/memory.md, "Live item
# objects").
ITEM_OBJECTS, ITEM_OBJECT_SIZE = 128, 0x3B0
ITEM_OBJECT_CELL = 0x3AC

PROCESS = "Zexion.exe"
FLAGS = 0x9C4  # the loaded game's flags, one byte each
# Player state fields, by offset from the player state, which starts 0x108E before the
# inventory (docs/re/memory.md).
INVENTORY_IN_PLAYER_STATE = 0x108E
ENERGY_NOW = 0xCEA  # signed 16-bit; -1 from death until the respawn
# Player-state offsets of the energy, missile and bomb numbers (signed 16-bit), in the order
# supplies() returns them: energy, max energy, missiles, max missiles, bombs, max bombs.
SUPPLY_FIELDS = (0xCEA, 0xCEC, 0xCBC, 0xCC0, 0xCBE, 0xCC2)
# One read covering the supplies (from the first, 0xCBC), the player's cell and the inventory
# (player_state).
PLAYER_SPAN = (min(SUPPLY_FIELDS), INVENTORY_IN_PLAYER_STATE + len(ids.GAME_ITEMS))
NO_SAVE_LOADED = 0xFF  # save_loaded's value on the title and file-select screens
# The player's link to their Energy Shield: pointer, then the object's serial (32-bit), pool
# type (16-bit, 2), two unused bytes and its slot (32-bit). The object holds the same serial,
# type and slot from +0x1D8 (docs/re/memory.md, "Received Energy Shields").
SHIELD_LINK = 0xFE8
SHIELD_POOL_TYPE = 2
OBJECT_HANDLE = 0x1D8
HANDLE = struct.Struct("<IHxxi")  # serial, pool type, slot; the two bytes between are not set

# What state() returns.
NO_SAVE = "no save loaded"
MENU = "menu"
DEAD = "dead"
IN_PLAY = "in play"
CHANGING = "changing"  # settled_state(): two reads disagreed
SETTLE_SECONDS = 0.1  # several frames


class GameError(RuntimeError):
    """Base class for everything this module refuses to do."""


class GameNotRunning(GameError):
    """The attached process has exited (or was never found)."""


class AccessDenied(GameError):
    """Windows refused to open the game (error 5): Zexion runs as administrator and the client
    does not."""


def unsupported_line(stamp: int, size: int, known: Iterable[Build] = KNOWN_BUILDS) -> str:
    """What the client says of a Windows exe it doesn't know, by its header: the release that
    supports a retired one, else whether it is newer than every known one."""
    builds = list(known)
    needs = " or ".join(b.version for b in builds)
    for old in RETIRED_BUILDS:
        if old.timestamp == stamp and old.size_of_image == size:
            return (
                f"This version of the Zexion client and mod needs Zexion {needs}, and this is "
                f"Zexion {old.version}: update the game, or use Zexion AP {old.release}, its "
                f"APWorld included, for {old.version}."
            )
    if builds and stamp > max(b.timestamp for b in builds):
        return UNSUPPORTED
    return (
        f"This version of Zexion isn't supported: this client needs the latest Zexion {needs}. "
        "Let Steam update the game, then try again."
    )


class PatternError(GameError):
    """A pattern matched zero or several times, or a target's patterns disagreed."""


UNSUPPORTED = (
    "This version of Zexion isn't supported yet (a game update?): wait for a new release of "
    "the Zexion client and mod."
)


class UnknownBuild(GameError):
    """The running Zexion is not a build docs/re/ has been checked on. ``player`` is what the
    client says of it."""

    def __init__(self, message: str, player: str = UNSUPPORTED) -> None:
        super().__init__(message)
        self.player = player


class SuppliesChanged(GameError):
    """``set_supplies`` found other numbers than the caller read, and wrote nothing."""


class WriteStateUnknown(GameError):
    """A write failed part-way: the byte may or may not have changed. Re-read before acting."""


class ReadBackMismatch(GameError):
    """The write was made, but reading it back gave something else: the game changed it
    straight after (a reload, a clamp), or the write did not take. ``read_back`` holds what
    was read."""

    def __init__(self, message: str, read_back: bytes):
        super().__init__(message)
        self.read_back = read_back


@dataclass(frozen=True)
class PlayerState:
    """The player state's fields a poll uses, from one read (Game.player_state)."""

    inventory: bytes  # one byte per item ID 0-50
    supplies: tuple[int, ...]  # as Game.supplies returns them
    energy: int  # current energy, as Game.energy
    # The player's map cell as the player update keeps it (docs/re/memory.md, "Other players'
    # items"): +0x107A, floor(x / 320), and +0x107B, floor((y - 8) / 224).
    cell: tuple[int, int]


# --- pure helpers (tested without the game) ----------------------------------------------


def compile_pattern(text: str) -> re.Pattern[bytes]:
    parts = []
    for tok in text.split():
        parts.append(b"." if tok == "??" else re.escape(bytes([int(tok, 16)])))
    # A lookahead finds every start position, so overlapping matches are all counted.
    return re.compile(b"(?=" + b"".join(parts) + b")", re.DOTALL)


def find_unique(code: bytes, pattern: Pattern) -> int:
    """Offset of the only match of ``pattern`` in ``code``."""
    hits = [m.start() for m in compile_pattern(pattern.text).finditer(code)]
    if len(hits) != 1:
        raise PatternError(f"pattern matched {len(hits)} times, expected once: {pattern.text}")
    return hits[0]


def resolve(code: bytes, code_rva: int, pattern: Pattern) -> int:
    """The RVA ``pattern`` leads to, given ``code`` loaded at ``code_rva``."""
    if pattern.kind == "at":
        return code_rva + find_unique(code, pattern) + pattern.addend
    if pattern.kind != "rip":
        # An image-base displacement is only an address if a register holds the image base,
        # which a pattern cannot show; such patterns are refused rather than trusted.
        raise PatternError(f"pattern kind {pattern.kind!r} is not accepted, only 'rip' or 'at'")
    at = find_unique(code, pattern)
    field = struct.unpack_from("<i", code, at + pattern.disp_at)[0]
    return code_rva + at + pattern.rip_end + field + pattern.addend


def locate_all(
    code: bytes,
    code_rva: int,
    targets: Iterable[Target] = TARGETS,
    optional: Collection[str] = (),
) -> dict[str, int]:
    """RVA of every target; every pattern of a target must agree. A target named in
    ``optional`` whose patterns do not is left out instead of raising."""
    out = {}
    for target in targets:
        try:
            found = {resolve(code, code_rva, p) for p in target.patterns}
            if len(found) != 1:
                listed = ", ".join(f"{v:#x}" for v in sorted(found))
                raise PatternError(f"{target.name}: patterns disagree ({listed})")
        except PatternError:
            if target.name in optional:
                continue
            raise
        out[target.name] = found.pop()
    return out


def parse_player_state(span: bytes) -> PlayerState:
    """The fields of a read of the player state over PLAYER_SPAN."""
    start = PLAYER_SPAN[0]

    def i16(field: int) -> int:
        return struct.unpack_from("<h", span, field - start)[0]

    inv = INVENTORY_IN_PLAYER_STATE - start
    cell = PLAYER_CELL - start
    return PlayerState(
        inventory=bytes(span[inv : inv + len(ids.GAME_ITEMS)]),
        supplies=tuple(i16(f) for f in SUPPLY_FIELDS),
        energy=i16(ENERGY_NOW),
        cell=(span[cell], span[cell + 1]),
    )


def identify_build(header: bytes, known: Iterable[Build] = KNOWN_BUILDS) -> Build:
    """The known build with the PE image's TimeDateStamp and SizeOfImage."""
    known = tuple(known)
    try:
        h = pe.parse(header)
    except pe.PEError as exc:
        raise GameError(str(exc)) from exc
    stamp, size = h.timestamp, h.size_of_image
    for build in known:
        if build.timestamp == stamp and build.size_of_image == size:
            return build
    raise UnknownBuild(
        f"Zexion.exe build with timestamp {stamp:#x} and image size {size:#x} is not one "
        "docs/re/ has been checked on; refusing to touch it",
        unsupported_line(stamp, size, known),
    )


def code_section(header: bytes) -> tuple[int, int]:
    """(RVA, size) of .text, from the first 4 KiB of a PE image."""
    try:
        text = pe.parse(header).section(".text")
    except pe.PEError as exc:
        raise GameError(str(exc)) from exc
    return text.va, text.vsize


@dataclass(frozen=True)
class Seed:
    """The loaded seed, from its randomizer section."""

    locations: tuple[tuple[int, int], ...]  # (x, y) per location, in table order
    items: bytes  # item ID per location


def parse_seed(blob: bytes) -> Seed:
    """Check the randomizer section looks right before anything uses it.

    154 distinct (x, y) cells on the map, sorted by y then x, then 4 zero bytes, then 154 item
    IDs from 0 to 50; with Secret Shuffle (setting t37 set) 155 cells, filling those 4 bytes,
    and 155 item IDs (docs/re/randocells.md, "The pool"). Anything else means the section is not
    where it was located, or no randomizer save is loaded.
    """
    if len(blob) != SECTION_SIZE:
        raise GameError(f"randomizer section is {len(blob)} bytes, expected {SECTION_SIZE}")
    n = LOCATIONS + bool(blob[OPTIONS_AT + SECRET_SHUFFLE])
    cells = tuple(struct.unpack_from("<HH", blob, 4 * i) for i in range(n))
    if any(not (0 <= x < MAP_SIZE and 0 <= y < MAP_SIZE) for x, y in cells):
        raise GameError("randomizer section: a location cell is off the map")
    if len(set(cells)) != n or list(cells) != sorted(cells, key=lambda c: (c[1], c[0])):
        raise GameError("randomizer section: location cells are not distinct and sorted")
    if any(blob[4 * n : TABLE_AT]):
        raise GameError("randomizer section: no zero gap after the location list")
    items = bytes(blob[TABLE_AT : TABLE_AT + n])
    if any(i not in ids.GAME_ITEMS for i in items):
        raise GameError("randomizer section: an item ID is out of range")
    return Seed(cells, items)


def on_linux(g: object) -> bool:
    """Whether ``g``, the attached game, is the game's Linux build (``Game.platform``): the one
    test of it the client makes. False for no game, and for the stand-ins of a test that have no
    platform."""
    return getattr(g, "platform", "windows") == "linux"


# --- the running game ---------------------------------------------------------------------


@dataclass
class Game:
    """An attached Zexion process with the targets it was attached with located (the
    client's, patterns.CLIENT_TARGETS, by default)."""

    pm: object
    base: int
    rva: dict[str, int]
    pid: int
    build: Build
    platform: str = "windows"  # "linux": the Linux build, through its helper (see on_linux)
    # On Linux: where the player state's pointer is and what it must hold (checked by state()),
    # and the targets docs/re/linux.md has only assumed, which nothing writes through.
    linux_player: tuple[int, int] | None = None
    unwritable: frozenset[str] = frozenset()

    @classmethod
    def attach(
        cls, targets: Iterable[Target] = CLIENT_TARGETS, optional: Collection[str] | None = None
    ) -> Game:
        """Attach to the running game and locate ``targets`` (the client's by default). The
        targets named in ``optional`` (for the client's: patterns.CLIENT_ONLY_TARGETS; none
        for another list) may be missing: a read or write of one then raises PatternError."""
        if sys.platform.startswith("linux"):
            return cls.attach_linux()
        if optional is None:
            optional = CLIENT_ONLY_TARGETS if targets is CLIENT_TARGETS else ()
        try:
            pm = process.Process(PROCESS)
        except process.ProcessNotFound as exc:
            raise GameNotRunning(f"{PROCESS} is not running") from exc
        except process.ProcessAccessDenied as exc:
            raise AccessDenied(f"opening {PROCESS} failed: {exc}") from exc
        except process.ProcessError as exc:
            raise GameError(f"opening {PROCESS} failed: {exc}") from exc
        try:
            module = pm.module()
            if module is None or not module[0]:
                raise GameError(f"{PROCESS} is running but its module was not found")
            base = module[0]
            header = pm.read_bytes(base, 0x1000)
            build = identify_build(header)
            text_rva, text_size = code_section(header)
            code = pm.read_bytes(base + text_rva, text_size)
            rva = locate_all(code, text_rva, targets, optional)
            return cls(pm, base, rva, pm.process_id, build)
        except GameError:
            pm.close_process()
            raise
        except Exception as exc:
            pm.close_process()
            raise GameError(f"attaching to {PROCESS} failed: {exc}") from exc

    @classmethod
    def attach_linux(cls) -> Game:
        """Attach to the game's Linux build through its helper (client/linux_helper.py), its
        targets from the binary's symbol table (client/linux_targets.py). It refuses an unknown
        build, a binary lacking a target's symbol, no helper, and a player state that is not
        where the layout puts it, or not set yet (docs/re/linux.md, "Read from the running
        game"): an attach a moment later may then succeed."""
        from . import elf, linux_helper, linux_targets, procfs

        try:
            found = linux_helper.find_game()
        except procfs.ProcessError as exc:
            raise GameError(f"finding Zexion failed: {exc}") from exc
        except linux_helper.GameNotFound as exc:
            raise GameNotRunning(str(exc)) from exc
        except linux_helper.UnknownLinuxBuild as exc:
            raise UnknownBuild(str(exc), exc.player or UNSUPPORTED) from exc
        except linux_helper.LinuxHelperError as exc:
            raise GameError(str(exc)) from exc
        try:
            rva = linux_targets.resolve(found.image)
            holder, expected = linux_targets.player_state(found.image)
        except (linux_targets.TargetError, elf.ELFError) as exc:
            raise GameError(f"Zexion's binary lacks a target: {exc}") from exc
        try:
            pm = linux_helper.LinuxProcess(found)
        except linux_helper.LinuxHelperError as exc:
            raise GameError(str(exc)) from exc
        game = cls(pm, 0, rva, found.pid, found.build)
        game.platform = "linux"
        game.linux_player = (holder, expected)
        game.unwritable = frozenset(t.name for t in linux_targets.TARGETS if not t.measured)
        try:
            game._check_player_state()
        except GameError:
            pm.close_process()
            raise
        return game

    def _check_player_state(self) -> None:
        """On Linux: the player state is where the layout puts it, which the fixed addresses of
        the inventory and its neighbors assume. GameError when its pointer is not set yet or is
        elsewhere."""
        if self.linux_player is None:
            return
        holder, expected = self.linux_player
        pointer = struct.unpack("<Q", self._read_pointer(holder, 8))[0]
        if pointer == 0:
            raise GameError("the game has not set up its player state yet")
        if pointer != expected:
            raise GameError(
                f"the player state is at {pointer:#x}, not {expected:#x} where this build's "
                "layout puts it: not using it"
            )

    def _alive(self) -> bool:
        return self.pm.alive()

    def _check_alive(self) -> None:
        if not self._alive():
            raise GameNotRunning(f"{PROCESS} (pid {self.pid}) has exited")

    def _failure(self, what: str, address: int, exc: Exception) -> GameError:
        if not self._alive():
            return GameNotRunning(f"{PROCESS} (pid {self.pid}) exited during {what}")
        return GameError(f"{what} at {address:#x} failed in a running game: {exc}")

    def code_checks(self, keys: Iterable[str], size: int) -> dict[str, bytes]:
        """The first ``size`` bytes of each located target among ``keys`` that lies in the
        game's code (.text), as the game holds them: what the helper compares before it uses
        cached addresses (client/offline.py: a fallback, since the helper finds its own).
        Windows-only: the Linux build has no such cache."""
        if self.platform != "windows":
            raise GameError("code_checks is for the Windows build's helper")
        start, length = code_section(self._read_pointer(self.base, 0x1000))
        out = {}
        for key in keys:
            rva = self.rva.get(key)
            if rva is not None and start <= rva < start + length:
                out[key] = self._read_pointer(self.base + rva, size)
        return out

    # Every access goes through _read_pointer or _write, which check liveness first.
    def _at(self, target: str) -> int:
        """A located target's address; PatternError for an optional one that was not found."""
        if target not in self.rva:
            raise PatternError(f"{target} was not found in this build of the game")
        return self.base + self.rva[target]

    def _read(self, target: str, offset: int, size: int) -> bytes:
        return self._read_pointer(self._at(target) + offset, size)

    def _read_pointer(self, address: int, size: int) -> bytes:
        """Read at an address: a located target's, or a pointer the game holds."""
        self._check_alive()
        try:
            data = self.pm.read_bytes(address, size)
        except Exception as exc:
            raise self._failure("read", address, exc) from exc
        if len(data) != size:
            raise GameError(f"short read at {address:#x}: {len(data)} of {size} bytes")
        return data

    def _write(self, target: str, offset: int, data: bytes) -> None:
        self._check_alive()
        if target in self.unwritable:
            raise GameError(f"{target} is not yet measured on this build: nothing is written to it")
        address = self._at(target) + offset
        try:
            self.pm.write_bytes(address, data)
        except Exception as exc:
            raise WriteStateUnknown(f"write at {address:#x} failed part-way: {exc}") from exc
        try:
            back = self.pm.read_bytes(address, len(data))
        except Exception as exc:
            raise WriteStateUnknown(f"write at {address:#x} could not be read back: {exc}") from exc
        if back != data:
            raise ReadBackMismatch(
                f"read-back of {target}+{offset:#x} gave {back.hex()}, not the {data.hex()} "
                "written",
                back,
            )

    # --- state ------------------------------------------------------------------------

    def map_grid(self) -> bytes:
        return self._read("map_grid", 0, MAP_SIZE * MAP_SIZE)

    def inventory(self) -> bytes:
        """One byte per item ID 0-50."""
        return self._read("inventory", 0, len(ids.GAME_ITEMS))

    def flag_bytes(self, first: int, count: int) -> bytes:
        """``count`` of the loaded game's flags from ``first``, in one read (0 to 0x9C3;
        docs/re/memory.md, "Keys, the gates and the key markers" and "The ending")."""
        if first < 0 or count <= 0 or first + count > FLAGS:
            raise ValueError(
                f"flags {first} to {first + count - 1} are outside the 0x{FLAGS:X} flags"
            )
        return self._read("flags", first, count)

    def cell_items(self) -> bytes:
        """Each map cell's item state (ITEM_THERE, ITEM_COLLECTED, or 2 or 3 while an object of
        the cell holds the item or has dropped it), in the map grid's order, from one read."""
        cells = MAP_SIZE * MAP_SIZE
        return self._read("cell_state", 0, cells * CELL_STRIDE)[CELL_ITEM::CELL_STRIDE]

    def loaded_cells(self) -> bytes:
        """Each map cell's loaded byte, in the map grid's order: not 0 while the game has the
        cell's objects loaded, its item among them (the array right after the per-cell state:
        docs/re/memory.md, "What decides whether an item appears")."""
        cells = MAP_SIZE * MAP_SIZE
        return self._read("cell_state", cells * CELL_STRIDE, cells)

    def live_item_cells(self) -> set[tuple[int, int]]:
        """The map cells (x, y) of the item objects now in the loaded rooms, from one read of
        the pool: an item that is there to pick up, whatever its cell's state says."""
        pool = self._read("item_pool", 0, ITEM_OBJECTS * ITEM_OBJECT_SIZE)
        out = set()
        for at in range(0, len(pool), ITEM_OBJECT_SIZE):
            if struct.unpack_from("<I", pool, at + OBJECT_HANDLE)[0]:
                y, x = struct.unpack_from("<2b", pool, at + ITEM_OBJECT_CELL)
                out.add((x, y))
        return out

    def _set_cell_byte(self, target: str, offset: int, expected: int, value: int) -> None:
        """Compare-and-set one byte of a per-cell array, then read it back (as set_item)."""
        current = self._read(target, offset, 1)[0]
        if current != expected:
            raise GameError(
                f"{target}+{offset:#x} holds {current}, not the expected {expected}; not written"
            )
        self._write(target, offset, bytes([value]))

    def set_item_collected(self, cell: tuple[int, int]) -> None:
        """Compare-and-set a map cell's item state from ITEM_THERE to ITEM_COLLECTED, which
        keeps the game from making the cell's item when it loads the cell (an item object
        already there stays until its room is left). Refuses (``GameError``) if the byte does
        not hold ITEM_THERE just before the write."""
        x, y = cell
        if not (0 <= x < MAP_SIZE and 0 <= y < MAP_SIZE):
            raise ValueError(f"cell {cell} is not on the map")
        offset = (y * MAP_SIZE + x) * CELL_STRIDE + CELL_ITEM
        self._set_cell_byte("cell_state", offset, ITEM_THERE, ITEM_COLLECTED)

    def set_map_collected(self, cell: tuple[int, int], expected: int) -> None:
        """Compare-and-set a map cell's marker to collected (ids.COLLECTED), as a pickup
        leaves it. Refuses (``GameError``) if the cell does not hold ``expected`` just before
        the write."""
        x, y = cell
        if not (0 <= x < MAP_SIZE and 0 <= y < MAP_SIZE):
            raise ValueError(f"cell {cell} is not on the map")
        self._set_cell_byte("map_grid", y * MAP_SIZE + x, expected, ids.COLLECTED)

    def set_item(self, item: int, expected: int, value: int) -> None:
        """Compare-and-set an item's inventory byte, then read it back.

        Refuses (``GameError``) if the byte does not hold ``expected`` just before the write,
        so a grant cannot overwrite a change the game made since the caller looked. The
        caller decides when writing is safe; see the module docstring. For Energy Tanks,
        Missile Containers and Mega Bombs the byte alone does not change the energy, missile
        or bomb numbers the game uses (docs/re/memory.md, "Granting each kind of item").
        """
        if item not in WRITABLE_ITEMS:
            raise ValueError(f"item {item} is not an item this module writes")
        for v in (expected, value):
            if not 0 <= v <= 0xFF:
                raise ValueError(f"value {v} does not fit a byte")
        current = self._read("inventory", item, 1)[0]
        if current != expected:
            raise GameError(
                f"item {item} holds {current}, not the expected {expected}; not written"
            )
        self._write("inventory", item, bytes([value]))

    def supplies(self) -> tuple[int, ...]:
        """Energy, max energy, missiles, max missiles, bombs, max bombs, read at once."""
        return self.player_state().supplies

    def set_supplies(self, expected: Sequence[int], new: Sequence[int]) -> None:
        """Compare-and-set the six numbers ``supplies()`` returns, writing only those that
        change, each read back. Refuses (``GameError``) if any differs from ``expected`` just
        before the write, as when the player fired or took damage since the caller looked."""
        if len(expected) != len(SUPPLY_FIELDS) or len(new) != len(SUPPLY_FIELDS):
            raise ValueError("supplies are six numbers")
        if any(not -0x8000 <= v <= 0x7FFF for v in new):
            raise ValueError(f"supplies {tuple(new)} do not fit 16 bits")
        current = self.supplies()
        if current != tuple(expected):
            raise SuppliesChanged(f"supplies are {current}, not the expected {tuple(expected)}")
        for field, old, value in zip(SUPPLY_FIELDS, current, new, strict=True):
            if value != old:
                offset = field - INVENTORY_IN_PLAYER_STATE
                self._write("inventory", offset, struct.pack("<h", value))

    def energy(self) -> int:
        """Current energy (signed); -1 from the moment of death until the respawn (measured),
        so 0 or below counts as dead (0 itself is an assumption)."""
        return self.player_state().energy

    def shield_up(self) -> bool:
        """Whether the player has an Energy Shield up: the player's link to it is set, and the
        object it points to holds the link's serial, as the game's own test reads it, and its
        pool type and slot. A link whose object does not match counts as no shield."""
        link = self._read("inventory", SHIELD_LINK - INVENTORY_IN_PLAYER_STATE, 8 + HANDLE.size)
        pointer = struct.unpack_from("<Q", link, 0)[0]
        serial, pool, slot = HANDLE.unpack_from(link, 8)
        if pointer == 0 or serial == 0 or pool != SHIELD_POOL_TYPE:
            return False
        return HANDLE.unpack(self._read_pointer(pointer + OBJECT_HANDLE, HANDLE.size)) == (
            serial,
            pool,
            slot,
        )

    def state(self, energy: int | None = None) -> str:
        """NO_SAVE, MENU, DEAD or IN_PLAY. Only IN_PLAY is a state to write items in.
        ``energy`` is the current energy if the caller has just read it (player_state)."""
        if self._read("save_loaded", 0, 1)[0] == NO_SAVE_LOADED:
            return NO_SAVE
        if self._read("menu_state", 0, 1)[0] != 0:
            return MENU
        if (self.energy() if energy is None else energy) <= 0:
            return DEAD
        self._check_player_state()  # on Linux: the state to write in rests on it
        return IN_PLAY

    def player_state(self) -> PlayerState:
        """The inventory, supplies, energy and the player's cell, read at once."""
        start, end = PLAYER_SPAN
        return parse_player_state(
            self._read("inventory", start - INVENTORY_IN_PLAYER_STATE, end - start)
        )

    def settled_state(self, gap: float = SETTLE_SECONDS) -> str:
        """``state()`` read twice, ``gap`` seconds apart; CHANGING if the two differ."""
        first = self.state()
        time.sleep(gap)
        second = self.state()
        return second if second == first else CHANGING

    def pickup_counter(self) -> int:
        """The ITEMS counter (16-bit): pickups, except items 27-31 and 38-45
        (reconcile.UNCOUNTED_PICKUPS). A cell the client marks collected leaves it alone, which
        is how the client's sum tells such a cell from one picked up
        (reconcile.marked_count). Optional for the client (``patterns.CLIENT_ONLY_TARGETS``).

        Not a per-location signal; the map grid is (docs/re/memory.md).
        """
        return struct.unpack("<H", self._read("pickup_counter", 0, 2))[0]

    def transition_timer(self) -> int:
        """Frames left before the game runs its queued transition routine (signed 32-bit); 0
        with none queued. A TELEPORT TO counts it down for a second that reads as play before
        its load, which takes back what was written since the entry was chosen
        (docs/re/memory.md, "Telling play from menus, the title screen and death")."""
        return struct.unpack("<i", self._read("transition_timer", 0, 4))[0]

    def rando_marker(self) -> int:
        """1 when the loaded save is a randomizer save, 0 for a normal one. Loading a normal
        save leaves the previous randomizer section in memory (measured), so ``rando_blob()``
        means something only while this reads 1."""
        return struct.unpack("<H", self._read("rando_marker", 0, 2))[0]

    def save_stamp(self) -> bytes:
        """The loaded slot (``current_slot``, 0-based, 4 bytes), its block's SAVE_STAMP_SIZE
        bytes from SAVE_STAMP_AT, then its death count (4 bytes at DEATHS_AT): new after every
        save, its continue point the save point last used, but new after a death too."""
        raw = self._read("current_slot", 0, 4)
        slot = struct.unpack("<i", raw)[0]
        if not 0 <= slot < SLOTS:
            raise GameError(f"the current slot reads {slot}")
        block = self._read(
            "slot_array", slot * SLOT_STRIDE + SAVE_STAMP_AT, DEATHS_AT + 4 - SAVE_STAMP_AT
        )
        return raw + block[:SAVE_STAMP_SIZE] + block[DEATHS_AT - SAVE_STAMP_AT :]

    def game_saved(self) -> int | None:
        """The sequence number of the game's last message if it reads GAME SAVED, else None.
        Read after save_stamp: the save shows the message before it writes the block, so a
        stamp read new comes with the message read after it."""
        pointer, sequence = struct.unpack("<Qi", self._read("last_message", 0, 12))
        if pointer == 0:
            return None
        own = struct.unpack("<i", self._read_pointer(pointer + MESSAGE_SEQUENCE, 4))[0]
        if own != sequence:
            return None  # not the current message (one event puts an older pointer back)
        count = struct.unpack("<i", self._read_pointer(pointer + MESSAGE_GLYPH_COUNT, 4))[0]
        if count != len(GAME_SAVED):
            return None
        glyphs = struct.unpack(
            f"<{count}Q", self._read_pointer(pointer + MESSAGE_GLYPHS, 8 * count)
        )
        for glyph, character in zip(glyphs, GAME_SAVED, strict=True):
            if glyph == 0:
                return None
            read = struct.unpack("<i", self._read_pointer(glyph + GLYPH_CHARACTER, 4))[0]
            if read != character:
                return None
        return sequence

    def rando_blob(self) -> bytes:
        """The loaded save's randomizer section, as from file offset 0x12814."""
        return self._read("rando_blob", 0, SECTION_SIZE)

    def seed(self) -> Seed:
        """The loaded seed's locations and items, checked (``parse_seed``)."""
        return parse_seed(self.rando_blob())
