"""Work out which items to give the player, from what the game shows and what AP sent.

The client never counts its own grants. It compares, item by item, what the player should own
with what the live inventory holds, and gives only the difference:

    should own = the seed's starting items
               + the items the game itself handed out at the locations collected so far
               + the items received from other worlds

The collected locations come from the live map grid (a cell reading COLLECTED), and the game
hands out what the seed's item table holds there (client/newgame.py). Both the map and the
inventory go back to the last save when the player dies or reloads, so the difference stays
right: an item the save lost is given again, and one the game handed out is never given twice.
An inventory above what the player should own is left alone. A cell the client marked collected
itself (another player's item the server has as checked: session.Session.mark) was never picked
up and gives nothing: the one Scrap Metal a stand-in's pickup gives is counted only for those
picked up, which the game's pickup counter tells apart (``marked_count``). Nothing is ever taken
away. A stand-in picked up and then lost to a death or a reload is marked once the save is back,
and owes nothing then either: its Scrap Metal went with the load.

Only the supplies and Scrap Metal are counts (``COUNTED``; docs/re/save-format.md, "Inventory:
one byte per item ID at 0x92F3"). Every other item is held once, as the game's own seeds hold it
(docs/re/randocells.md, "The pool"), so its byte is never written above 1: a second copy (the
server console's ``/send`` or a client's ``!getitem``, an item link's replacement item, or a
plando in a seed from before the world refused one: worlds/zexion/plando.py) is not written, as
what the game does with a 2 there is not measured.

With Guns First on (setting t10, every preset), a weapon and its upgrade are one progressive
item, which the game turns into the upgrade on a second copy (docs/re/randocells.md, "The
evaluator works on a table of 64 counts"); should it not, the upgrade is still owed and given.
With it off, every item counts as itself.

The X-Missile's and the Javelin Missiles' pickups also refill ammunition, so giving one does too,
once (``refilled``; the helper's ``apply`` does the same for what it writes).

Pure functions; client/game.py does the reading and writing, in a settled in-play state.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from . import ids
from .ids import BOMB_BOX, ENERGY_TANK, MEGA_BOMB, MISSILE_BOX, MISSILE_CONTAINER, PROGRESSIVE

UPGRADE_OF = {u: w for w, u in PROGRESSIVE.items()}

# The items the game holds as a count (the module's docstring); every other byte is 0 or 1.
COUNTED = frozenset(
    {ENERGY_TANK, MISSILE_CONTAINER, MEGA_BOMB, MISSILE_BOX, BOMB_BOX, ids.SCRAP_METAL}
)

# Items whose byte cannot be written: Zexion (the goal).
NOT_GRANTABLE = {ids.ZEXION}
# Items never put in the inventory: the Data Disc, which the client counts instead
# (client/discs.py), as holding one changes the game's endings; and the traps, which the helper
# sets off with their popups (native/README.md, "Traps").
NOT_IN_INVENTORY = {ids.DATA_DISC, *ids.TRAPS}
# Records 46-50 all name Scrap Metal's byte as the one their pickup increments, so each of
# these counts as one Scrap Metal, collected or received (docs/re/memory.md, "Other players'
# items"; docs/re/save-format.md, "Inventory").
COUNTED_AS_SCRAP = {ids.STAND_IN, ids.STAND_IN_PROGRESSION, ids.AREA_MAP, ids.ENERGY_SHIELD}
# What a location holds in place of another player's item, or of this world's own OS Install
# Disk or trap (client/newgame.py): the only cells the client ever marks collected hold one.
STAND_INS = frozenset({ids.STAND_IN, ids.STAND_IN_PROGRESSION})
# The items whose pickup the game's pickup counter (ITEMS on the pause screen) leaves out: the
# pickup tests the inventory byte its record names, which for these is the item's own
# (docs/re/memory.md, "The pickup counter and the collected cells").
UNCOUNTED_PICKUPS = frozenset(range(27, 32)) | frozenset(range(38, 46))


def collected_locations(grid: bytes, cells: Sequence[tuple[int, int]]) -> set[int]:
    """Indices of the locations whose map cell reads collected."""
    return {i for i, (x, y) in enumerate(cells) if grid[y * ids.MAP_SIZE + x] == ids.COLLECTED}


def marked_count(
    location_items: Sequence[int], collected: Iterable[int], pickups: int | None
) -> int:
    """How many of the collected locations were never picked up, but marked collected by the
    client (session.Session.mark): those the pickup counter (``pickups``, game.Game.
    pickup_counter) does not account for. Every pickup of a location's item raises the counter
    by one, but for the items it leaves out, and a mark leaves it alone (docs/re/memory.md,
    "The pickup counter and the collected cells"). 0 with no counter read (None): every
    collected cell then counts as picked up."""
    if pickups is None:
        return 0
    counted = sum(1 for i in collected if location_items[i] not in UNCOUNTED_PICKUPS)
    return max(0, counted - pickups)


def should_own(
    start_items: Mapping[int, int],
    location_items: Sequence[int],
    collected: Iterable[int],
    received: Iterable[int],
    guns_first: bool = True,
    marked: int = 0,
) -> Counter[int]:
    """How many of each item the player should own; with Guns First, progressive weapons under
    the weapon. ``marked`` of the collected locations were marked by the client, not picked up
    (``marked_count``): each is a stand-in's, and its Scrap Metal is not owed."""
    total: Counter[int] = Counter()
    merged = UPGRADE_OF if guns_first else {}

    def count(item: int, n: int = 1) -> None:
        if item in NOT_IN_INVENTORY:
            return
        item = ids.SCRAP_METAL if item in COUNTED_AS_SCRAP else item
        total[merged.get(item, item)] += n

    for item, n in start_items.items():
        count(item, n)
    stand_ins = 0
    for i in collected:
        if location_items[i] in STAND_INS:
            stand_ins += 1
        else:
            count(location_items[i])
    count(ids.STAND_IN, max(0, stand_ins - max(0, marked)))  # those picked up
    for item in received:
        count(item)
    return total


def shields_owed(received: Iterable[int], spawned: int) -> int:
    """How many received Energy Shields have not been given yet (``spawned``: those counted
    as given). Its effect is not a byte: its pickup spawns the shield (docs/re/memory.md,
    "Received Energy Shields"), which the helper does for a received one."""
    return max(0, sum(1 for item in received if item == ids.ENERGY_SHIELD) - max(0, spawned))


def owned(inventory: bytes, guns_first: bool = True) -> Counter[int]:
    """What the inventory holds; with Guns First, progressive weapons under the weapon."""
    have: Counter[int] = Counter()
    for item in range(min(len(inventory), len(ids.GAME_ITEMS))):
        if not inventory[item]:
            continue
        if guns_first and (item in PROGRESSIVE or item in UPGRADE_OF):
            have[UPGRADE_OF.get(item, item)] += 1
        else:
            have[item] += inventory[item]
    return have


@dataclass(frozen=True)
class Grants:
    inventory: dict[int, int]  # item -> new byte value
    not_grantable: dict[int, int]  # item -> how many are owed but cannot be written


def grants(inventory: bytes, target: Counter[int], guns_first: bool = True) -> Grants:
    """The inventory bytes to raise so the player owns `target` (from ``should_own`` with the
    same ``guns_first``)."""
    have = owned(inventory, guns_first)
    new: dict[int, int] = {}
    stuck: dict[int, int] = {}
    for item, want in sorted(target.items()):
        if item not in COUNTED and not (guns_first and item in PROGRESSIVE):
            want = min(want, 1)  # held once: a byte of 1 (the module's docstring)
        missing = want - have[item]
        if missing <= 0:
            continue
        if item in NOT_GRANTABLE:
            stuck[item] = missing
        elif item in PROGRESSIVE and guns_first:
            upgrade = PROGRESSIVE[item]
            for byte in (item, upgrade):
                if missing and inventory[byte] == 0:
                    new[byte] = 1
                    missing -= 1
            if missing:
                stuck[item] = missing  # more copies than a weapon and its upgrade
        elif inventory[item] + missing > 0xFF:
            stuck[item] = missing
        else:
            new[item] = inventory[item] + missing
    return Grants(new, stuck)


@dataclass(frozen=True)
class Supplies:
    """The player state's energy, missile and bomb numbers (docs/re/memory.md)."""

    energy: int
    energy_max: int
    missiles: int
    missiles_max: int
    bombs: int
    bombs_max: int


# What an item's pickup adds to (missiles, bombs), by item ID: docs/re/memory.md, "The pickups
# that refill". FULL fills to the maximum; Scavenger Mode adds a few.
FULL = 0x7FFF
REFILLS = {ids.X_MISSILE: (FULL, FULL), ids.JAVELIN_MISSILES: (FULL, 0)}
SCAVENGER_REFILLS = {ids.X_MISSILE: (5, 1), ids.JAVELIN_MISSILES: (3, 0)}


def refilled(supplies: Supplies, items: Iterable[int], scavenger: bool) -> Supplies:
    """``supplies`` after the refills of ``items``, each newly given: up to the maximum, never
    lowering a count. Call it with the capacities already brought up (``supplies_after``)."""

    def up(count: int, maximum: int, add: int) -> int:
        return max(count, min(count + add, maximum))

    table = SCAVENGER_REFILLS if scavenger else REFILLS
    for item in items:
        missiles, bombs = table.get(item, (0, 0))
        supplies = replace(
            supplies,
            missiles=up(supplies.missiles, supplies.missiles_max, missiles),
            bombs=up(supplies.bombs, supplies.bombs_max, bombs),
        )
    return supplies


def supplies_after(inventory: bytes, before: Supplies) -> Supplies:
    """The supplies the inventory's counts give, by the pickup routine's rules: max missiles is
    Missile Containers + 10 x Missile Boxes and current missiles rise by the same amount; bombs
    likewise from Mega Bombs and Bomb Boxes; and if Energy Tanks x 16 is above max energy, max
    and current energy both become it."""
    missiles_max = inventory[MISSILE_CONTAINER] + 10 * inventory[MISSILE_BOX]
    bombs_max = inventory[MEGA_BOMB] + 10 * inventory[BOMB_BOX]
    energy, energy_max = before.energy, before.energy_max
    if inventory[ENERGY_TANK] * 16 > energy_max:
        energy = energy_max = inventory[ENERGY_TANK] * 16
    return Supplies(
        energy=energy,
        energy_max=energy_max,
        missiles=before.missiles + max(0, missiles_max - before.missiles_max),
        missiles_max=max(missiles_max, before.missiles_max),
        bombs=before.bombs + max(0, bombs_max - before.bombs_max),
        bombs_max=max(bombs_max, before.bombs_max),
    )
