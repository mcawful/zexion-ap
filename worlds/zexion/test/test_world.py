import contextlib
import itertools
import random
import re
import unittest
from argparse import Namespace
from collections import Counter
from collections.abc import Callable
from typing import Any
from unittest import mock

from BaseClasses import (
    CollectionState,
    Item,
    ItemClassification,
    Location,
    LocationProgressType,
    MultiWorld,
)
from Fill import FillError, distribute_items_restrictive
from Options import OptionError
from test.general import gen_steps, setup_multiworld
from worlds.AutoWorld import call_all
from worlds.generic.Rules import add_item_rule, exclusion_rules, locality_rules

from .. import custom, data, reach, rules
from ..items import (
    AREA_MAP,
    DATA_DISC,
    DRAWN_AS,
    GAME,
    INTEL_CHIP,
    KEY_CODES,
    NAMES,
    SCRAP_CHUNK,
    SCRAP_ENERGY,
    SCRAP_METAL,
    TRAPS,
    UPGRADES,
    ZexionItem,
    code_of,
)
from ..locations import LOCATION_ID_BASE, location_name
from ..logic import FIRST_SPECIAL
from ..options import ROOM_NAMES, Goal, StartRoom
from ..world import (
    CORE_REGION,
    DISC_REPLACES,
    DRAWS,
    FILLER_ORDER,
    FOREIGN,
    FOREIGN_PROGRESSION,
    HOME,
    MAX_DISKS,
    NOT_HINTED,
    SCAVENGER_SCRAP,
    START_REACH,
    ZexionWorld,
    filler_needed,
    goal_pool,
)
from .bases import (
    STANDARD_GUNS,
    RefusalTestCase,
    ZexionTestBase,
    disks,
    drawing,
    drawn_gun,
    every_list,
    fake_world,
    generate,
    pool_names,
    seed_drawing,
)


def two_zexion_players(options: dict[str, Any]) -> MultiWorld:
    """Two Zexion players, Alpha (1) and Beta (2), with the same options, set up as the
    generator does through generate_basic: item_links in the options make real groups
    (MultiWorld.set_item_links), and link_items is left to the test."""
    multiworld = MultiWorld(2)
    multiworld.game = {1: GAME, 2: GAME}
    multiworld.player_name = {1: "Alpha", 2: "Beta"}
    multiworld.set_seed(1)
    args = Namespace()
    for name, option in ZexionWorld.options_dataclass.type_hints.items():
        value = options.get(name, option.default)
        setattr(args, name, {player: option.from_any(value) for player in (1, 2)})
    multiworld.set_options(args)
    multiworld.set_item_links()
    multiworld.state = CollectionState(multiworld)  # after the groups, which it counts
    steps = ("generate_early", "create_regions", "create_items", "set_rules")
    for step in (*steps, "connect_entrances", "generate_basic"):
        call_all(multiworld, step)
    return multiworld


class TestDefaultStart(ZexionTestBase):
    """The default options: Standard from a Random Start, the core goal, DeathLink off and
    assists locked; a location reachable with the starting items alone."""

    def test_starting_items_reach_some_locations(self) -> None:
        reachable = [
            loc
            for loc in self.multiworld.get_locations(self.player)
            if loc.can_reach(self.multiworld.state)
        ]
        self.assertGreaterEqual(len(reachable), 1)

    def test_the_start_is_a_random_start(self) -> None:
        # Standard's starting score is below 27, so Random Start leaves the flagged rooms out.
        self.assertEqual(self.world.options.start_room.value, StartRoom.option_random_start)
        self.assertFalse(data.START_TABLE[self.world.start["index"]][2])
        self.assertTrue(self.world.passes(self.world.start))

    def test_slot_data_names_the_start(self) -> None:
        slot = self.world.fill_slot_data()
        index = slot["start_index"]
        # The index names the drawn room in the menu's start table (its cell, by the game's
        # table, not the world's room dicts), and the column and row are that room's.
        self.assertEqual(data.START_TABLE[index][:2], self.world.start["cell"])
        room = data.START_ROOMS[index]
        self.assertEqual((slot["start_column"], slot["start_row"]), (room["column"], room["row"]))
        # The room table against start records read from saves (docs/re/save-format.md, "The
        # seed's start"): slot 28's Random Start drew Landing Pod, index 6, column 191, row 329,
        # and slot 29's index 4, column 148, row 869, cell (10, 43).
        self.assertEqual(ROOM_NAMES.index("landing_pod"), 6)
        for i, cell, column, row in ((6, (13, 16), 191, 329), (4, (10, 43), 148, 869)):
            known = data.START_ROOMS[i]
            self.assertEqual((known["cell"], known["column"], known["row"]), (cell, column, row))
            self.assertEqual(data.START_TABLE[i][:2], cell)
        self.assertIsNone(slot["second_start"])
        self.assertEqual(len(slot["locations"]), 154)

    def test_goal_needs_all_four_keys(self) -> None:
        self.collect_all_but(["Omega Key", "Victory"])
        self.assertFalse(self.can_reach_location("Zexion"))
        self.collect_by_name("Omega Key")
        self.assertTrue(self.can_reach_location("Zexion"))

    def test_goal_is_in_the_core_entered_from_the_door(self) -> None:
        core = self.multiworld.get_location("Zexion", self.player).parent_region
        self.assertEqual(core.name, CORE_REGION)
        self.assertNotIn(data.CORE["cell"], data.CELL_REGION)  # RandoCells needs Abridged Finale
        door = rules.region_name(data.CELL_REGION[data.CORE["door"]])
        self.assertEqual([e.parent_region.name for e in core.entrances], [door])

    def test_the_way_into_the_core_needs_its_lists(self) -> None:
        # B1's core: (27, 42) to (28, 42) needs code 51 (Wall Jump Boots with G-Diffuser or
        # Gravity Harness, or Zenith Thrusters) or the Jump Booster.
        self.assertEqual(data.CORE["needs"], [(((51, 1), (22, 1)), None)])
        entrance = self.multiworld.get_entrance("Into the core", self.player)
        for names, expected in (
            ((), False),
            (("Wall Jump Boots",), False),
            (("Jump Booster",), True),
            (("Wall Jump Boots", "G-Diffuser"), True),
            (("Zenith Thrusters",), True),
        ):
            state = CollectionState(self.multiworld)
            for name in names:
                state.collect(self.world.create_item(name), True)
            with self.subTest(names=names):
                self.assertEqual(entrance.access_rule(state), expected)

    def test_ways_that_look_at_a_neighbor_are_rechecked_when_it_is_reached(self) -> None:
        # Codes 64 to 67 pass once the neighboring cell is reached: Archipelago rechecks the way
        # when that cell's region is reached (an indirect condition).
        registered = 0
        for (a, b), ways in data.ENTRANCES.items():
            if not {a, b} <= self.world.created_regions:
                continue
            for k, way in enumerate(ways):
                if way is None or not rules.neighbor_regions(*way):
                    continue
                name = f"{rules.region_name(a)} to {b}" + (f" #{k + 1}" if len(ways) > 1 else "")
                entrance = self.multiworld.get_entrance(name, self.player)
                for r in rules.neighbor_regions(*way) & self.world.created_regions:
                    region = self.multiworld.get_region(rules.region_name(r), self.player)
                    self.assertIn(entrance, self.multiworld.indirect_connections.get(region, ()))
                    registered += 1
        self.assertGreaterEqual(registered, 4)  # B1: region 390's four ways

    def test_every_item_a_rule_reads_is_progression(self) -> None:
        # Directly in a list, or through a derived code (logic.derive): the weapon upgrades
        # count only with their weapons, but are items of their own with Guns First off.
        read = {code for entries in every_list() for code, _ in entries if code < FIRST_SPECIAL}
        read |= UPGRADES
        for code in sorted(read):
            with self.subTest(item=NAMES[code]):
                self.assertTrue(self.world.create_item(NAMES[code]).advancement)

    def test_slot_data_says_death_link_is_off_and_assists_are_locked(self) -> None:
        slot = self.world.fill_slot_data()
        self.assertEqual((slot["death_link"], slot["allow_assists"]), (False, False))

    def test_assist_unlock_is_not_in_the_pool_but_can_be_made(self) -> None:
        self.assertEqual(self.count("Assist Unlock"), 0)
        item = self.world.create_item("Assist Unlock")
        self.assertEqual(item.code, 3392510_000 + 100)
        self.assertFalse(item.advancement)

    def test_mode_and_items_are_standards(self) -> None:
        self.assertEqual(self.world.mode_name, "standard")
        self.assertEqual(self.world.logic_settings.energy_total, 20)
        self.assertEqual(self.count("Energy Tank"), 3)  # the starting inventory
        self.assertEqual(self.world.fill_slot_data()["mode"], "standard")

    def test_slot_data_sets_up_the_menu_as_the_mode(self) -> None:
        menu = self.world.fill_slot_data()["menu"]
        self.assertEqual(len(menu["seed_text"]), 16)
        self.assertLessEqual(set(menu["seed_text"]), set("0123456789ABCDEF"))
        self.assertEqual((len(menu["start"]), len(menu["pool"])), (27, 27))
        standard = data.MODES["standard"]["menu"]
        self.assertEqual((menu["start"], menu["pool"]), (standard["start"], standard["pool"]))
        # Starting Location names the start room (value index + 1); nothing else changes.
        location = [t - 10 for t in range(22, 28)]
        value = self.world.start["index"] + 1
        self.assertEqual(
            [menu["settings"][i] for i in location], [value >> b & 1 for b in range(6)]
        )
        others = [i for i in range(64) if i not in location]
        self.assertEqual(
            [menu["settings"][i] for i in others], [standard["settings"][i] for i in others]
        )
        self.assertEqual(menu["second_target"], [0, 20, 509])

    def test_no_discs_and_the_keys_in_the_pool(self) -> None:
        pool = pool_names(self)
        self.assertNotIn("OS Install Disk", pool)
        self.assertEqual(
            sum(pool.count(k) for k in ("Alpha Key", "Beta Key", "Gamma Key", "Omega Key")), 4
        )
        slot = self.world.fill_slot_data()
        self.assertEqual(
            (slot["goal"], slot["discs_required"], slot["disc_locations"]), ("core", 0, [])
        )

    def test_location_groups_are_the_areas(self) -> None:
        groups = self.world.location_name_groups
        self.assertIn("Guardia 22,7", groups["Guardia"])
        named = set().union(*(names for g, names in groups.items() if g != "Everywhere"))
        # The game's 154 and Secret Shuffle's 155th, in its area "???".
        self.assertEqual(len(named), len(data.LOCATIONS) + 1)
        self.assertEqual(groups["???"], {"??? 48,20"})


class TestDeathLinkAndAssistsOn(ZexionTestBase):
    options = {"death_link": True, "allow_assists": True}

    def test_slot_data_says_so(self) -> None:
        slot = self.world.fill_slot_data()
        self.assertEqual((slot["death_link"], slot["allow_assists"]), (True, True))


class TestEasy(ZexionTestBase):
    options = {"mode": "easy"}

    def test_easy_has_its_own_pool_items_and_settings(self) -> None:
        self.assertEqual(self.world.logic_settings.energy_total, 40)
        self.assertEqual(self.count("Energy Tank"), 5)
        self.assertEqual(pool_names(self).count("Energy Tank"), 35)


class TestOtherStart(ZexionTestBase):
    options = {"start_room": "open_cave"}

    def test_start_follows_the_option(self) -> None:
        self.assertEqual(self.world.start, data.START_ROOMS[17])
        self.assertEqual(self.world.start["cell"], (23, 22))


class TestStartRooms(unittest.TestCase):
    """The game's rules for a start room (docs/re/locations.md, "Which start rooms the world
    offers")."""

    def test_a_room_the_starting_items_reach_nothing_from_is_refused(self) -> None:
        # With none of Standard's guns: no draw suits it.
        worlds = [drawing(gun) for gun in STANDARD_GUNS]
        empty = [
            r
            for r in data.START_ROOMS
            if not any(w.seed_reach.sphere0(r["cell"]).locations for w in worlds)
        ]
        self.assertTrue(empty)
        with self.assertRaises(OptionError) as caught:
            fake_world(start_room=empty[0]["index"] + 1).generate_early()
        message = str(caught.exception)
        self.assertIn("reach no location", message)
        self.assertIn(f"any of the {DRAWS} draws", message)
        for gun in STANDARD_GUNS:  # every gun was drawn in 64 draws
            self.assertIn(gun, message)
        # Custom with one gun but a coin flip (Slide Mod): the draws differ, so it names them.
        custom = {
            "mode": "custom",
            "custom_base": "standard",
            "random_gun": "off",
            "custom_items": {"Arc Plasma": "pool", "Slide Mod": "random"},
        }
        with self.assertRaises(OptionError) as caught:
            fake_world(start_room=empty[0]["index"] + 1, **custom).generate_early()
        self.assertIn(f"any of the {DRAWS} draws", str(caught.exception))
        self.assertIn("(starting with Progressive Machine Gun)", str(caught.exception))
        # Easy's draws all start alike: the error names no draws.
        with self.assertRaises(OptionError) as caught:
            fake_world(mode="easy", start_room=empty[0]["index"] + 1).generate_early()
        self.assertIn("reach no location", str(caught.exception))
        self.assertNotIn("draws", str(caught.exception))

    def test_a_room_only_some_guns_suit_is_drawn_again_for_one_of_them(self) -> None:
        # Below Junkyard suits Standard's Force Blaster only, White Crysmoon its Lance only and
        # Phobyss Entry both (docs/re/locations.md, "Which start rooms the world offers"). A
        # draw of a gun that suits the room is kept (drawing asserts it); another is drawn again.
        suits = {
            "below_junkyard": {"Progressive Force Blaster"},
            "white_crysmoon": {"Progressive Lance"},
            "phobyss_entry": {"Progressive Force Blaster", "Progressive Lance"},
        }
        for room, guns in suits.items():
            for gun in STANDARD_GUNS:
                world = fake_world(start_room=room)
                world.random = random.Random(seed_drawing(gun))
                world.generate_early()
                with self.subTest(room=room, gun=gun):
                    self.assertEqual(world.start, data.START_ROOMS[ROOM_NAMES.index(room)])
                    self.assertTrue(world.passes(world.start))
                    if gun in guns:
                        self.assertEqual(drawn_gun(world), gun)
                    else:
                        self.assertIn(drawn_gun(world), guns)

    def test_any_room_the_starting_items_reach_from_is_taken(self) -> None:
        # One location is enough, as in the game (every item reaches the core from each room).
        # Which rooms those are follows the gun Standard drew.
        for gun, count in STANDARD_GUNS.items():
            world = drawing(gun)
            rooms = [r for r in data.START_ROOMS if world.passes(r)]
            with self.subTest(gun):
                self.assertEqual(len(rooms), count)
                one = [r for r in rooms if len(world.seed_reach.sphere0(r["cell"]).locations) == 1]
                self.assertTrue(one)
                self.assertIn(data.START_ROOMS[ROOM_NAMES.index("landing_pod")], rooms)
            if gun == "Progressive Lance":  # the fresh save's draw, which data.MODES holds
                sphere0 = data.MODES["standard"]["sphere0_indices"]
                indices = [i for i, s in enumerate(sphere0) if s]
                self.assertEqual([r["index"] for r in rooms], indices)
            for room in rooms:
                chosen = drawing(gun, start_room=room["index"] + 1)
                self.assertEqual(chosen.start, room)
                every = chosen.seed_reach.every(room["cell"])
                self.assertEqual(chosen.kept_locations, set(every.locations))

    def test_settings_that_do_not_reach_the_cores_door_are_refused(self) -> None:
        door = data.CELL_REGION[data.CORE["door"]]
        real = reach.Seed.every

        def without_door(seed: reach.Seed, *starts: tuple[int, int]) -> reach.Reach:
            got = real(seed, *starts)
            return reach.Reach(got.regions - {door}, got.locations)

        with mock.patch.object(reach.Seed, "every", without_door):
            with self.assertRaisesRegex(OptionError, "does not suit"):
                fake_world(start_room="landing_pod").generate_early()
            with self.assertRaisesRegex(OptionError, "no start room"):
                fake_world(start_room="random_start").generate_early()
            # The disk goal does not enter the core.
            fake_world(start_room="landing_pod", goal=Goal.option_os_install_disks).generate_early()

    def test_disk_settings_that_do_not_reach_the_landing_pod_are_refused(self) -> None:
        pod = data.CELL_REGION[HOME["cell"]]
        real = reach.Seed.every

        def without_pod(seed: reach.Seed, *starts: tuple[int, int]) -> reach.Reach:
            got = real(seed, *starts)
            return reach.Reach(got.regions - {pod}, got.locations)

        goal = Goal.option_os_install_disks
        with mock.patch.object(reach.Seed, "every", without_pod):
            with self.assertRaisesRegex(OptionError, "does not reach the Landing Pod"):
                fake_world(start_room="open_cave", goal=goal).generate_early()
            with self.assertRaisesRegex(OptionError, "no start room"):
                fake_world(start_room="random_start", goal=goal).generate_early()
            # The core goal does not go home.
            fake_world(start_room="open_cave").generate_early()
            # The check after the pool is fitted, whatever passed the start.
            with mock.patch.object(ZexionWorld, "passes", lambda w, room: True):
                world = fake_world(start_room="open_cave", goal=goal)
                with self.assertRaisesRegex(
                    OptionError, r"do not reach the Landing Pod.* from start room Kresezoa 22,23"
                ):
                    world.generate_early()

    def test_random_start_never_picks_a_flagged_room_below_the_score(self) -> None:
        for mode in ("easy", "standard", "ohko"):
            for seed in range(10):
                world = fake_world(mode=mode, start_room="random_start")
                world.random = random.Random(seed)
                world.generate_early()
                with self.subTest(mode=mode, seed=seed):
                    self.assertFalse(data.START_TABLE[world.start["index"]][2])
                    self.assertTrue(world.passes(world.start))
                    if world.second is not None:
                        self.assertNotEqual(world.start["cell"], world.second["cell"])

    def test_random_is_random_start(self) -> None:
        self.assertEqual(StartRoom.from_any("random").value, StartRoom.option_random_start)
        self.assertEqual(len(ROOM_NAMES), len(data.START_ROOMS))
        # The game's default: its menu shows Random Start, and fresh saves hold it
        # (docs/re/randocells.md, "The randomizer menu's settings").
        self.assertEqual(StartRoom.default, StartRoom.option_random_start)

    def test_the_values_are_the_menus_starting_location(self) -> None:
        # Random Start is 0 and room n of the start table n + 1, as the menu stores them
        # (docs/re/randocells.md, "Starting Location and the second teleport target"); the
        # menu's value and slot data's start_index follow from it. Nothing else.
        expected = {"random_start": 0} | {name: i + 1 for i, name in enumerate(ROOM_NAMES)}
        self.assertEqual(StartRoom.options, expected)
        self.assertEqual(StartRoom.options["landing_pod"], 7)
        self.assertEqual(StartRoom.options["waste_zone"], 34)
        with self.assertRaises(KeyError):
            StartRoom.from_any("automatic")


class TestNames(unittest.TestCase):
    def test_location_names_give_the_area_and_the_games_x_then_y(self) -> None:
        # Cell (7, 22), which the game shows as X22, Y7 in Guardia (docs/re/locations.md).
        self.assertEqual(location_name(data.LOCATIONS.index((7, 22))), "Guardia 22,7")
        self.assertEqual(location_name(data.LOCATIONS.index((1, 22))), "Exodia 22,1")


class TestOHKO(ZexionTestBase):
    options = {"mode": "ohko"}

    def test_ohko_has_two_starts_and_leaves_unreachable_locations_out(self) -> None:
        self.assertIsNotNone(self.world.second)
        self.assertNotEqual(self.world.start["cell"], self.world.second["cell"])
        created = [loc for loc in self.multiworld.get_locations(self.player) if loc.address]
        self.assertEqual(len(created), len(self.world.kept_locations))
        self.assertLess(len(created), len(data.LOCATIONS))
        pool = [i for i in self.multiworld.itempool if i.player == self.player]
        self.assertEqual(len(pool), len(created))
        self.assertNotIn("Energy Tank", [i.name for i in pool])
        self.assertEqual(self.count("Energy Tank"), 0)

    def test_the_two_starts_reach_enough_with_the_starting_items(self) -> None:
        start, second, seed = self.world.start, self.world.second, self.world.seed_reach
        both = seed.sphere0(start["cell"]).locations | seed.sphere0(second["cell"]).locations
        self.assertGreaterEqual(len(both), 1)  # the game's rule (ZexionWorld.passes)

    def test_slot_data_names_the_second_target(self) -> None:
        slot = self.world.fill_slot_data()
        self.assertEqual(slot["mode"], "ohko")
        second = self.world.second
        self.assertEqual(
            slot["second_start"],
            {"index": second["index"], "column": second["column"], "row": second["row"]},
        )
        menu = slot["menu"]
        self.assertEqual(slot["data_build"], data.DATA_BUILD)
        self.assertIsNone(menu["second_target"], "the seed's second start is written instead")
        self.assertEqual(len(menu["start_table"]), 34)
        self.assertEqual(menu["table_build"], data.DATA_BUILD)
        index = slot["second_start"]["index"]
        self.assertEqual(tuple(menu["start_table"][index][:2]), tuple(second["cell"]))
        self.assertEqual(len(slot["kept_locations"]), len(self.world.kept_locations))

    def test_left_out_locations_hold_scrap_metal(self) -> None:
        items = self.world.fill_slot_data()["location_items"]
        left_out = set(range(len(data.LOCATIONS))) - self.world.kept_locations
        self.assertTrue(left_out)
        self.assertEqual({items[i] for i in left_out}, {SCRAP_METAL})


def fill_recording(multiworld: MultiWorld) -> list[Location]:
    """Fill ``multiworld``; the locations the Zexion worlds opened their starts with, in the
    order they placed them (Archipelago's fill places the rest otherwise)."""
    order: list[Location] = []
    place = Location.place_locked_item

    def record(location: Location, item: Item) -> None:
        if location.address is not None:
            order.append(location)
        place(location, item)

    with mock.patch.object(Location, "place_locked_item", record):
        distribute_items_restrictive(multiworld)
    return order


# The items that open Easy's Below Machinus alone (its starting items reach one location).
OPENERS = ["Gravity Harness", "Zenith Thrusters", "Progressive Lance", "Jump Booster"]
# The items that open Easy's Jungle Entry alone (its starting items reach two locations).
JUNGLE_OPENERS = (
    "Wall Jump Boots", "Progressive Snake", "Progressive Lance", "Phaser", "Gravity Harness",
    "Zenith Thrusters",
)  # fmt: skip


class TestTheStartIsOpened(ZexionTestBase):
    """In Archipelago's fill, before it places progression, the world places items that open
    the way out of what the starting items reach until the starting state reaches START_REACH
    of the player's locations that are not excluded (ZexionWorld.open_the_start, from
    fill_hook). Without it the fill stops with "No more spots to place" on each of the seeds
    below, as these tests set the world up: OHKO with the OS Install Disks goal from Tower
    Gauntlet, seed 187, Below Machinus in Easy with either goal and in Standard, and Vulknor
    Entry and Below Arena in Easy (docs/re/locations.md, "Which start rooms the world
    offers")."""

    auto_construct = False
    run_default_tests = False

    def mine(self) -> list:
        return [loc for loc in self.multiworld.get_locations(self.player) if loc.address]

    def fill_in_order(self, seed: int) -> list[Location]:
        self.world_setup(seed)
        return fill_recording(self.multiworld)

    def assert_warns(self, text: str, call: Callable[[], object]) -> None:
        """That ``call`` logs a warning holding ``text``, whether or not the fill then fails."""
        with self.assertLogs(level="WARNING") as logs, contextlib.suppress(FillError):
            call()
        self.assertTrue(any(text in line for line in logs.output), logs.output)

    def assert_filled(self, multiworld: MultiWorld) -> None:
        # Each item in one location: none the world placed is placed again.
        for location in multiworld.get_filled_locations():
            self.assertIs(location.item.location, location)
        self.assertTrue(multiworld.can_beat_game(CollectionState(multiworld)))
        self.assertTrue(multiworld.fulfills_accessibility())

    def test_the_seeds_that_failed_fill(self) -> None:
        disks = "os_install_disks"
        cases = (
            ({"mode": "ohko", "goal": disks, "start_room": "tower_gauntlet"}, 187),
            ({"mode": "easy", "start_room": "below_machinus"}, 2),
            ({"mode": "easy", "goal": disks, "start_room": "below_machinus"}, 3),
            ({"mode": "standard", "start_room": "below_machinus"}, 3),
            ({"mode": "easy", "start_room": "vulknor_entry"}, 46),
            ({"mode": "easy", "start_room": "below_arena"}, 25),
        )
        for options, seed in cases:
            with self.subTest(**options, seed=seed):
                self.options = options
                order = self.fill_in_order(seed)
                self.assertTrue(order)
                self.assert_filled(self.multiworld)
                # Each where the starting items and the items placed before it reach it.
                state = CollectionState(self.multiworld)
                for location in order:
                    self.assertTrue(location.can_reach(state), location)
                    self.assertTrue(location.locked)
                    self.assertEqual(location.item.player, self.player)
                    state.collect(location.item, True, location)
                reached = [loc for loc in self.mine() if loc.can_reach(state)]
                self.assertGreaterEqual(len(reached), START_REACH)

    def step_without(self, room: str, alone: tuple[str, ...]) -> tuple[list, int, list, object]:
        """The opening step from Easy's ``room`` on seed 1 with the items in ``alone`` taken out
        of the pool, with how many locations the start reaches and which of them are empty."""
        self.options = {"mode": "easy", "start_room": room}
        self.world_setup(1)
        mine = self.mine()
        pool = [item for item in self.multiworld.itempool if item.name not in alone]
        state = self.multiworld.state.copy()
        state.sweep_for_advancements()
        empty = [loc for loc in mine if loc.can_reach(state)]
        step, _ = self.world.opening_step(state, mine, len(empty), pool, empty)
        return step, len(empty), empty, state

    def test_a_pair_where_no_item_opens_alone(self) -> None:
        # Easy's Jungle Entry (room 10): its starting items reach 2 locations; six items each
        # reach more alone. Without them in the pool, only pairs do (Slide Mod with the Jump
        # Booster): one in each location. No preset's start lacks one that does alone; Custom's
        # items can.
        alone = JUNGLE_OPENERS
        step, reached, empty, state = self.step_without("jungle_entry", alone)
        self.assertEqual(reached, 2)
        self.assertEqual(len(step), 2)
        mine = self.mine()

        def reach_with(items: list) -> int:
            more = state.copy()
            for item in items:
                more.collect(item, True)
            return sum(1 for loc in mine if loc.can_reach(more))

        items = [item for item, _ in step]
        self.assertGreater(reach_with(items), reached)
        for item in items:
            self.assertEqual(reach_with([item]), reached)
        self.assertEqual({loc.name for _, loc in step}, {loc.name for loc in empty})

    def test_no_pair_in_one_location(self) -> None:
        # Easy's Guardia Lab (room 7) reaches one location: without its four single openers, a
        # pair would need two. Such a start cannot be won; the world places nothing.
        alone = ("Gravity Harness", "Jump Booster", "Progressive Lance", "Zenith Thrusters")
        step, reached, _, _ = self.step_without("guardia_lab", alone)
        self.assertEqual(reached, 1)
        self.assertEqual(step, [])
        # The warning names that cause.
        pool = [i for i in self.multiworld.itempool if i.advancement and i.name not in alone]
        spots = list(self.multiworld.get_unfilled_locations())
        self.assert_warns(
            "too few of those locations", lambda: self.world.open_the_start(pool, spots)
        )
        self.assertFalse([loc for loc in self.mine() if loc.locked])

    def test_pairs_kept_out_warn_so(self) -> None:
        # Easy's Jungle Entry without its six single openers in the pool, and its two start
        # locations taking no progression (an item rule): the pairs that open it together are
        # kept out, and the warning says so, not that too few locations are free.
        alone = JUNGLE_OPENERS
        _, reached, empty, _ = self.step_without("jungle_entry", alone)
        self.assertEqual(reached, 2)
        for location in empty:
            add_item_rule(location, lambda item: not item.advancement)
        pool = [i for i in self.multiworld.itempool if i.advancement and i.name not in alone]
        spots = list(self.multiworld.get_unfilled_locations())
        self.assert_warns(
            "every two that do together are kept", lambda: self.world.open_the_start(pool, spots)
        )
        self.assertFalse([loc for loc in self.mine() if loc.locked])

    def test_not_in_excluded_locations(self) -> None:
        # Easy from Landing Pod: its starting items reach 3 locations; with 2 excluded, which
        # take no progression, the start is opened through the third.
        self.options = {"mode": "easy", "start_room": "landing_pod"}
        self.world_setup(1)
        excluded = {"Kresezoa 25,25", "Machinus 27,24"}
        exclusion_rules(self.multiworld, self.player, excluded)
        order = fill_recording(self.multiworld)
        self.assertTrue(order)
        self.assertFalse({loc.name for loc in order} & excluded)
        self.assertIn("Machinus 24,29", {loc.name for loc in order})
        self.assert_filled(self.multiworld)

    def reached_with(self, order: list[Location]) -> set[str]:
        """This player's locations the starting items and the items placed in ``order`` reach."""
        state = CollectionState(self.multiworld)
        for location in order:
            state.collect(location.item, True, location)
        return {loc.name for loc in self.mine() if loc.can_reach(state)}

    def test_excluded_locations_do_not_count(self) -> None:
        # Exclude 8 of the locations the opened start reaches: it opens on until 20 that are
        # not excluded are reached, since excluded locations take no progression. On seed 5
        # (Easy, Landing Pod) the opened start reaches exactly 20, so counting the excluded ones
        # would stop it at 12 that are not. No traps: they change the seed's draws.
        self.options = {"mode": "easy", "start_room": "landing_pod", "trap_percentage": 0}
        self.world_setup(5)
        order = fill_recording(self.multiworld)
        self.assertEqual(len(self.reached_with(order)), START_REACH)
        placed = {loc.name for loc in order}
        excluded = set(sorted(self.reached_with(order) - placed)[:8])
        self.world_setup(5)
        exclusion_rules(self.multiworld, self.player, excluded)
        order = fill_recording(self.multiworld)
        self.assertGreaterEqual(len(self.reached_with(order) - excluded), START_REACH)
        self.assert_filled(self.multiworld)

    def test_a_start_left_with_nothing_to_take_warns(self) -> None:
        # Every location Landing Pod's starting items reach (Easy: 3) excluded.
        self.options = {"mode": "easy", "start_room": "landing_pod"}
        self.world_setup(1)
        excluded = {"Kresezoa 25,25", "Machinus 27,24", "Machinus 24,29"}
        exclusion_rules(self.multiworld, self.player, excluded)
        self.assert_warns(
            "excluded or already filled", lambda: distribute_items_restrictive(self.multiworld)
        )

    def linked(self, seed: int, **options: Any) -> MultiWorld:
        """Two Easy players from Below Machinus, with these options, through Archipelago's item
        link steps (Main.py: set_item_links, then link_items before the fill)."""
        options = {"mode": "easy", "start_room": "below_machinus", **options}
        multiworld = setup_multiworld([ZexionWorld] * 2, steps=(), seed=seed, options=options)
        multiworld.set_item_links()
        multiworld.state = CollectionState(multiworld)
        for step in gen_steps:
            call_all(multiworld, step)
        locality_rules(multiworld)
        multiworld.link_items()
        return multiworld

    def test_items_an_item_link_shares(self) -> None:
        # The four items that open Below Machinus alone, linked: the link's copy is placed, in
        # one of the players' own locations. Seed 4 fails without the link's items counted.
        link = {"name": "Openers", "item_pool": OPENERS, "replacement_item": None}
        multiworld = self.linked(4, item_links=[{**link, "link_replacement": False}])
        group = next(iter(multiworld.groups))
        order = fill_recording(multiworld)
        self.assertIn(group, {loc.item.player for loc in order})
        self.assertLessEqual({loc.player for loc in order}, {1, 2})
        self.assert_filled(multiworld)

    def test_openers_kept_out_by_non_local_items_warn(self) -> None:
        # The same four in both players' non_local_items: no item a start location can take
        # opens it, alone or with another.
        multiworld = self.linked(1, non_local_items=OPENERS)
        self.assert_warns(
            "item that reaches more alone is kept out",
            lambda: distribute_items_restrictive(multiworld),
        )
        for location in multiworld.get_filled_locations():
            if location.locked and location.address is not None:
                self.assertNotIn(location.item.name, OPENERS)

    def test_in_a_multiworld_each_opens_its_own(self) -> None:
        options = [
            {"mode": "easy", "start_room": "below_machinus"},
            {"mode": "ohko", "goal": "os_install_disks", "start_room": "tower_gauntlet"},
        ]
        multiworld = setup_multiworld([ZexionWorld, ZexionWorld], seed=1, options=options)
        order = fill_recording(multiworld)
        self.assertEqual({loc.player for loc in order}, {1, 2})
        for location in order:
            self.assertEqual(location.item.player, location.player)
        self.assert_filled(multiworld)

    def test_nothing_is_placed_where_the_start_reaches_enough(self) -> None:
        # Custom on Easy's base, starting with the Zenith Thrusters and the Gravity Harness: 48
        # locations from Landing Pod.
        starts = {"Zenith Thrusters": "start", "Gravity Harness": "start"}
        self.options = {"mode": "custom", "custom_items": starts, "start_room": "landing_pod"}
        self.assertEqual(self.fill_in_order(1), [])


class TestSlotDataForTheClient(ZexionTestBase):
    """The slot data the client builds its plan and new game from."""

    def test_location_items_are_this_worlds_items_as_game_ids(self) -> None:
        distribute_items_restrictive(self.multiworld)
        items = self.world.fill_slot_data()["location_items"]
        self.assertEqual(len(items), len(data.LOCATIONS))
        traps = 0
        for i, code in enumerate(items):
            placed = self.multiworld.get_location(location_name(i), self.player).item
            own = DRAWN_AS.get(code_of[placed.name], code_of[placed.name])  # Intel Chip: 49
            if own in TRAPS:
                self.assertEqual(code, FOREIGN_PROGRESSION, "this world's own trap: important")
                traps += 1
                continue
            self.assertEqual(code, SCRAP_METAL if own in (SCRAP_ENERGY, SCRAP_CHUNK) else own)
        self.assertGreater(traps, 0, "the default seed has traps")
        self.assertNotIn(FOREIGN, items, "47 only for another player's item")
        self.assertEqual(
            items.count(FOREIGN_PROGRESSION), traps, "48 only for another player's item or a trap"
        )

    def test_another_worlds_item_is_scrap_energy_or_for_progression_scrap_chunk(self) -> None:
        kinds = [
            ItemClassification.progression,
            ItemClassification.useful,
            ItemClassification.filler,
            ItemClassification.trap,
            ItemClassification.progression | ItemClassification.useful,
        ]
        for i, kind in enumerate(kinds):
            location = self.multiworld.get_location(location_name(i), self.player)
            location.item = Item("Something", kind, 1, self.player + 1)
        items = self.world.fill_slot_data()["location_items"]
        self.assertEqual(
            items[: len(kinds)],
            # Another game's trap looks important too (the owner's choice).
            [FOREIGN_PROGRESSION, FOREIGN, FOREIGN, FOREIGN_PROGRESSION, FOREIGN_PROGRESSION],
        )

    def test_another_zexion_players_supplies_are_minor_like_this_players_own(self) -> None:
        # Progression for the rules' counts, but the game marks supplies minor on the map.
        other = self.player + 1
        ids = self.world.item_name_to_id
        skip_balancing = ItemClassification.progression_skip_balancing
        placed = [
            ZexionItem("Missile Container", skip_balancing, ids["Missile Container"], other),
            ZexionItem("Energy Tank", skip_balancing, ids["Energy Tank"], other),
            ZexionItem("Navcore", ItemClassification.progression, ids["Navcore"], other),
            # Another game's item that happens to share a supply's name: not a Zexion supply.
            Item("Energy Tank", ItemClassification.progression, 1, other),
        ]
        for i, item in enumerate(placed):
            self.multiworld.get_location(location_name(i), self.player).item = item
        items = self.world.fill_slot_data()["location_items"]
        self.assertEqual(items[:4], [FOREIGN, FOREIGN, FOREIGN_PROGRESSION, FOREIGN_PROGRESSION])

    def test_start_items_amounts_and_options_are_the_modes(self) -> None:
        slot = self.world.fill_slot_data()
        start = {int(k): v for k, v in slot["start_items"].items()}
        self.assertEqual(start, self.world.start_inventory)
        gun = code_of[drawn_gun(self.world)]
        self.assertEqual(start, {0: 3, 1: 3, gun: 1})  # Energy Tanks, Missile Containers, a gun
        self.assertEqual(slot["amounts"], [3, 17, 3, 122, 0, 12])
        options = {int(t): v for t, v in slot["options"].items()}
        # Guns First, X Crystals, X Blocks, Abridged Finale, Double Teleport, Secret Shuffle,
        # Scavenger Mode, Safety Normal and Gates Unlocked.
        want = {10: 1, 30: 0, 31: 0, 32: 0, 33: 0, 37: 0, 44: 0, 42: 0, 43: 1, 72: 0, 73: 1}
        self.assertEqual(options, want)
        self.assertIn(72, options)  # Gates
        self.assertIn(10, options)  # Guns First

    def test_the_energy_shield_can_go_to_any_world(self) -> None:
        # Received, the client's helper runs its pickup event, which gives the shield.
        self.assertNotIn("Energy Shield", self.world.options.local_items.value)

    def test_the_energy_shield_is_filler_and_the_navcore_is_not(self) -> None:
        # No rule reads the shield, and a disks seed's disks replace it last. As filler it can fill
        # the places only filler may take (a minimal accessibility player's unreachable
        # locations, excluded ones), so those do not run out of filler before the disks leave
        # the useful items a place; the Navcore stays useful, the limit the OS Install Disks
        # option's text names.
        shield = self.world.create_item("Energy Shield")
        self.assertEqual(shield.classification, ItemClassification.filler)
        self.assertEqual(
            self.world.create_item("Navcore").classification, ItemClassification.useful
        )

    def test_a_second_progressive_copy_is_the_upgrade(self) -> None:
        # As AP's Main does for start_inventory, which the test base does not run.
        for name in ("Progressive Snake", "Progressive Snake", "Missile Box"):
            self.multiworld.push_precollected(self.world.create_item(name))
        start = {int(k): v for k, v in self.world.fill_slot_data()["start_items"].items()}
        self.assertEqual((start.get(5), start.get(15), start.get(36)), (1, 1, 1))


class TestAreaMapHints(ZexionTestBase):
    """Area Maps are hints by default: Intel Chips, which the game holds as the Area Map, and
    the slot data lists where this player's progression items are (client/hints.py)."""

    def test_the_hint_list_holds_every_placed_progression_item_but_supplies_once(self) -> None:
        distribute_items_restrictive(self.multiworld)
        hints = self.world.fill_slot_data()["hints"]
        placed = [
            loc
            for loc in self.multiworld.get_filled_locations()
            if loc.item.player == self.player
            and loc.item.advancement
            and loc.address is not None
            and code_of[loc.item.name] not in NOT_HINTED
        ]
        self.assertEqual(len(hints), len(placed))
        self.assertEqual(len({(p, loc) for p, loc, _ in hints}), len(hints), "no location twice")
        for player, address, code in hints:
            location = self.multiworld.get_location(
                self.multiworld.worlds[player].location_id_to_name[address], player
            )
            self.assertEqual(code_of[location.item.name], code)
            self.assertTrue(location.item.advancement)
        codes = {code for _, _, code in hints}
        self.assertTrue({27, 28, 29, 30} <= codes, "the four keys are hinted")
        self.assertFalse(codes & NOT_HINTED)

    def test_an_item_links_items_are_hinted_to_its_members(self) -> None:
        # The group's item goes to every member, so it is this player's to find.
        mine, other = self.player + 1, self.player + 2
        self.multiworld.groups[mine] = {"players": {self.player, other}}
        self.multiworld.groups[other] = {"players": {other}}
        ids = self.world.item_name_to_id
        progression = ItemClassification.progression
        placed = [
            ZexionItem("Slide Mod", progression, ids["Slide Mod"], mine),
            ZexionItem("Phaser", progression, ids["Phaser"], other),
        ]
        locations = [self.multiworld.get_location(location_name(i), self.player) for i in (0, 1)]
        for location, item in zip(locations, placed, strict=True):
            location.place_locked_item(item)
        hints = self.world.fill_slot_data()["hints"]
        self.assertIn([self.player, locations[0].address, code_of["Slide Mod"]], hints)
        self.assertNotIn(locations[1].address, [address for _, address, _ in hints])

    def test_area_maps_become_intel_chips(self) -> None:
        pool = pool_names(self)
        self.assertNotIn("Area Map", pool)
        self.assertEqual(pool.count("Intel Chip"), self.world.pool_codes.count(code_of["Area Map"]))
        chip = self.world.create_item("Intel Chip")
        self.assertEqual(chip.code, 3392510_000 + 101)
        self.assertEqual(chip.classification, ItemClassification.filler, "as the Area Map")
        self.assertIs(self.world.fill_slot_data()["intel_chip"], True)
        # They reveal nothing, so a received one loses nothing: not kept in this world.
        self.assertNotIn("Area Map", self.world.options.local_items.value)

    def test_the_game_holds_an_intel_chip_as_the_area_map(self) -> None:
        # The pool's Area Maps are drawn per seed, and some seeds draw none: one of this
        # player's filler items gives way to an Intel Chip (filler too), so the fill places one.
        pool = self.multiworld.itempool
        swap = next(
            i
            for i, item in enumerate(pool)
            if item.player == self.player
            and item.classification == ItemClassification.filler
            and item.name != "Intel Chip"
        )
        pool[swap] = self.world.create_item("Intel Chip")
        distribute_items_restrictive(self.multiworld)
        slot = self.world.fill_slot_data()
        own = own_locations(self, "Intel Chip")
        self.assertTrue(own)
        self.assertEqual({slot["location_items"][i] for i in own}, {49})
        self.assertNotIn(101, slot["location_items"])


class TestItemLinkHints(unittest.TestCase):
    """A real item link between two Zexion players (item_links, then AP's link_items): the
    group's items, wherever they land, are in both members' hints."""

    def test_the_groups_items_are_hinted_to_both_members(self) -> None:
        pool = ["Slide Mod", "Phaser", "Wall Jump Boots"]
        link = {"name": "Linked", "item_pool": pool, "replacement_item": None}
        multiworld = two_zexion_players({"item_links": [{**link, "link_replacement": True}]})
        multiworld.link_items()
        multiworld._all_state = None  # as the generator does after linking
        distribute_items_restrictive(multiworld)
        (group,) = multiworld.groups
        linked = {
            (loc.player, loc.address, code_of[loc.item.name])
            for loc in multiworld.get_filled_locations()
            if loc.item.player == group and loc.item.advancement and loc.address is not None
        }
        self.assertEqual({code for _, _, code in linked}, {code_of[name] for name in pool})
        for player in (1, 2):
            hints = {tuple(h) for h in multiworld.worlds[player].fill_slot_data()["hints"]}
            self.assertLessEqual(linked, hints, multiworld.player_name[player])


class TestAreaMapHintsOff(ZexionTestBase):
    options = {"area_map_hints": False}

    def test_no_hints_without_the_option(self) -> None:
        distribute_items_restrictive(self.multiworld)
        self.assertEqual(self.world.fill_slot_data()["hints"], [])

    def test_area_maps_stay_area_maps(self) -> None:
        pool = pool_names(self)
        self.assertNotIn("Intel Chip", pool)
        self.assertEqual(pool.count("Area Map"), self.world.pool_codes.count(code_of["Area Map"]))
        self.assertIs(self.world.fill_slot_data()["intel_chip"], False)

    def test_area_maps_stay_in_this_world(self) -> None:
        # An Area Map reveals the map around the square it lies in, by the game's own pickup.
        self.assertIn("Area Map", self.world.options.local_items.value)


class TestAreaMapsStayInTheirOwnWorld(unittest.TestCase):
    """Two Zexion players with Area Map Hints off: through the fill, with Archipelago's locality
    rules, each player's Area Maps land in their own world only."""

    def test_each_players_area_maps_are_in_their_own_world(self) -> None:
        multiworld = two_zexion_players({"area_map_hints": False})
        locality_rules(multiworld)
        distribute_items_restrictive(multiworld)
        maps = [loc for loc in multiworld.get_filled_locations() if loc.item.name == "Area Map"]
        self.assertTrue({1, 2} <= {loc.item.player for loc in maps}, "both players have some")
        for location in maps:
            with self.subTest(location.name, player=location.player):
                self.assertEqual(location.item.player, location.player)
        self.assertTrue(multiworld.can_beat_game(CollectionState(multiworld)))

    def test_area_maps_take_excluded_then_unreached_and_leave_priority_last(self) -> None:
        multiworld = two_zexion_players({"area_map_hints": False})
        world = multiworld.worlds[1]
        start = multiworld.state.copy()
        start.sweep_for_advancements()
        own = [loc for loc in multiworld.get_locations(1) if loc.address is not None]
        reached = [loc for loc in own if loc.can_reach(start)]
        unreached = [loc for loc in own if not loc.can_reach(start)]
        excluded, priority = unreached[:2], unreached[2:4]
        for location in excluded:
            location.progress_type = LocationProgressType.EXCLUDED
        for location in priority:
            location.progress_type = LocationProgressType.PRIORITY
        # In an order the sort must undo: priority, reached, unreached, then excluded.
        spots = [*priority, reached[0], unreached[4], *excluded]
        scrap = world.create_item("Scrap Metal")
        pool = [*(world.create_item("Area Map") for _ in range(3)), scrap]
        world.place_area_maps(pool, spots)
        self.assertEqual(pool, [scrap])
        self.assertEqual(spots, [*priority, reached[0]], "excluded, then what the start misses")
        for location in (*excluded, unreached[4]):
            self.assertEqual(location.item.name, "Area Map", location.name)
        world.place_area_maps([world.create_item("Area Map")], spots)
        self.assertEqual(spots, priority, "then what the start reaches, priority left")
        world.place_area_maps([world.create_item("Area Map")], spots)
        self.assertEqual(len(spots), 1, "priority taken once nothing else is left")

    def test_the_fill_does_not_strand_one_beside_a_player_short_of_filler(self) -> None:
        # Beta: 30 disks (one filler item left) and 16 excluded locations, which take Alpha's
        # Scrap.
        # Left to the fill's last step, one of Alpha's Area Maps found only Beta's locations
        # open on this seed ("No more spots to place"): the world places them first.
        names = sorted(ZexionWorld.location_name_to_id)
        options = [
            {"mode": "standard", "area_map_hints": False},
            {**disks(placed=30, required=20), "exclude_locations": names[0::2][:16]},
        ]
        multiworld = generate(options, seed=3)
        distribute_items_restrictive(multiworld)
        maps = [loc for loc in multiworld.get_filled_locations() if loc.item.name == "Area Map"]
        self.assertTrue(maps)
        self.assertEqual({loc.player for loc in maps}, {1})
        self.assertTrue(multiworld.can_beat_game(CollectionState(multiworld)))


def filler_left(world: ZexionWorld, placed: int) -> int:
    """The filler items (Scrap, Area Maps as Intel Chips, Energy Shields) a Standard world with
    this many disks keeps: its pool's drawn Scrap, Area Maps and Energy Shields and the keys'
    four places as Scrap Metal, less one for each disk (DISC_REPLACES). Standard keeps all 154
    locations."""
    return max(0, sum(world.pool_codes.count(c) for c in DISC_REPLACES) + 4 - placed)


class TestExcludedLocationsNeedFiller(ZexionTestBase):
    """Standard with 16 disks keeps a few filler items (the pool's are drawn per seed): one more
    excluded location than those would stop AP's fill, so the world refuses it first, naming the
    options."""

    options = disks(placed=16, required=12)

    def setUp(self) -> None:
        super().setUp()
        self.filler = filler_left(self.world, 16)

    def exclude(self, n: int) -> list:
        # Excluded as the generator excludes one (worlds.generic.Rules.exclusion_rules).
        kept = sorted(self.world.kept_locations)[:n]
        out = [self.multiworld.get_location(location_name(i), self.player) for i in kept]
        for location in out:
            location.progress_type = LocationProgressType.EXCLUDED
        return out

    def test_as_many_excluded_as_filler_left_fill_with_it(self) -> None:
        excluded = self.exclude(self.filler)
        ZexionWorld.stage_pre_fill(self.multiworld)
        distribute_items_restrictive(self.multiworld)
        kinds = {location.item.classification for location in excluded}
        self.assertLessEqual(kinds, {ItemClassification.filler, ItemClassification.trap})

    def test_one_more_is_refused_with_the_options_named(self) -> None:
        n = self.filler + 1
        self.exclude(n)
        with self.assertRaises(OptionError) as caught:
            ZexionWorld.stage_pre_fill(self.multiworld)
        message = str(caught.exception)
        self.assertIn(f"{n} excluded locations, but only {self.filler} filler items", message)
        self.assertIn("OS Install Disks (16", message)
        self.assertIn("exclude_locations", message)

    def test_another_players_filler_makes_up_the_difference(self) -> None:
        self.exclude(self.filler + 1)
        other = Item("Something", ItemClassification.filler, 1, self.player + 1)
        self.multiworld.itempool.append(other)
        ZexionWorld.stage_pre_fill(self.multiworld)


class TestExcludedLocationsNameThePlayerOver(unittest.TestCase):
    """Two Zexion players: Alpha excludes as many locations as their filler items, and Beta one
    more than theirs. The multiworld is one short, and the error names Beta."""

    def test_the_player_over_is_named_not_the_one_at_their_filler(self) -> None:
        multiworld = two_zexion_players(disks(placed=16, required=12))
        filler = {p: filler_left(multiworld.worlds[p], 16) for p in (1, 2)}
        for player, n in ((1, filler[1]), (2, filler[2] + 1)):
            kept = sorted(multiworld.worlds[player].kept_locations)[:n]
            for i in kept:
                location = multiworld.get_location(location_name(i), player)
                location.progress_type = LocationProgressType.EXCLUDED
        with self.assertRaises(OptionError) as caught:
            ZexionWorld.stage_pre_fill(multiworld)
        message = str(caught.exception)
        want = f"Zexion (Beta): {filler[2] + 1} excluded locations, but only {filler[2]} filler"
        self.assertIn(want, message)

    def test_another_players_area_maps_do_not_make_up_the_difference(self) -> None:
        # Area Map Hints off: Alpha's Area Maps stay in Alpha's world (local_items), so they
        # cannot fill Beta's excluded locations. Alpha keeps only them as filler here.
        multiworld = two_zexion_players({**disks(placed=16, required=12), "area_map_hints": False})
        alpha = multiworld.worlds[1]
        pool = multiworld.itempool
        pool[:] = [
            item
            for item in pool
            if item.player != 1 or item.advancement or item.useful or item.name == "Area Map"
        ]
        pool += [alpha.create_item("Area Map") for _ in range(3)]
        filler = filler_left(multiworld.worlds[2], 16)
        kept = sorted(multiworld.worlds[2].kept_locations)[: filler + 1]
        for i in kept:
            multiworld.get_location(
                location_name(i), 2
            ).progress_type = LocationProgressType.EXCLUDED
        with self.assertRaises(OptionError) as caught:
            ZexionWorld.stage_pre_fill(multiworld)
        message = str(caught.exception)
        self.assertIn(f"Zexion (Beta): {filler + 1} excluded locations", message)
        self.assertIn("such as a Zexion player's Area Maps with Area Map Hints off", message)
        # The same Area Maps with Area Map Hints on would go anywhere: counted for Beta.
        alpha.options.local_items.value.discard("Area Map")
        ZexionWorld.stage_pre_fill(multiworld)


class TestAssistUnlockStaysOutOfItsOwnWorld(ZexionTestBase):
    """An Assist Unlock at this player's own location would be handed out as Scrap Metal and
    never received, so the assist lock would never lift: an item rule keeps it out (plando
    places through the same rule). Sent from the server console, it is just an item ID, its name
    looked up in item_name_to_id (TestDefaultStart, test_assist_unlock_is_not_in_the_pool_...)."""

    def test_only_this_players_own_assist_unlock_is_refused(self) -> None:
        state = self.multiworld.state
        mine = self.world.create_item("Assist Unlock")
        theirs = ZexionItem(mine.name, mine.classification, mine.code, self.player + 1)
        scrap = self.world.create_item("Scrap Metal")
        for location in self.multiworld.get_locations(self.player):
            if location.address is None:
                continue
            with self.subTest(location.name):
                self.assertFalse(location.can_fill(state, mine, check_access=False))
                self.assertTrue(location.can_fill(state, theirs, check_access=False))
                self.assertTrue(location.can_fill(state, scrap, check_access=False))


def own_locations(test: ZexionTestBase, name: str) -> list[int]:
    """The location indices holding this player's item ``name`` (one player in these tests)."""
    found = test.multiworld.find_item_locations(name, test.player)
    return sorted(loc.address - LOCATION_ID_BASE for loc in found)


def assert_disks_took_in_order(test: ZexionTestBase, placed: int) -> None:
    """The disks took the places of DISC_REPLACES in its order from the seed's drawn pool, less
    the locations left out, the keys' four places as Scrap Metal: each kind used up before the
    next is touched. An Intel Chip counts as the Area Map it replaced."""
    drawn = Counter(test.world.pool_codes)
    # The locations left out take their filler first, before the keys' places become Scrap
    # Metal (create_items).
    for _ in range(len(test.world.location_cells) - len(test.world.kept_locations)):
        drawn[next(c for c in FILLER_ORDER if drawn[c])] -= 1
    drawn[SCRAP_METAL] += 4
    pool = Counter(code_of[name] for name in pool_names(test))
    pool[AREA_MAP] += pool.pop(INTEL_CHIP, 0)
    taken = [drawn[c] - pool[c] for c in DISC_REPLACES]
    test.assertEqual(pool[DATA_DISC], placed)
    test.assertEqual(sum(taken), placed)
    for i, n in enumerate(taken):
        test.assertGreaterEqual(n, 0)
        if n:
            test.assertEqual([pool[c] for c in DISC_REPLACES[:i]], [0] * i, "earlier kinds first")


class TestDiscHuntStandard(ZexionTestBase):
    # No traps: they take the Scrap the disks leave, any of its kinds (test_traps.py).
    options = {**disks(), "start_room": "landing_pod", "trap_percentage": 0}  # home at once

    def test_the_keys_are_gone_and_the_discs_are_in(self) -> None:
        pool = pool_names(self)
        self.assertEqual(pool.count("OS Install Disk"), 20)
        for key in ("Alpha Key", "Beta Key", "Gamma Key", "Omega Key"):
            self.assertNotIn(key, pool)
        self.assertEqual(len(pool), len(data.LOCATIONS))

    def test_discs_take_scrap_then_area_maps(self) -> None:
        assert_disks_took_in_order(self, 20)
        self.assertEqual(pool_names(self).count("Missile Container"), 62, "supplies untouched")

    def test_no_core_event_and_the_discs_win(self) -> None:
        self.assertNotIn("Zexion", [loc.name for loc in self.multiworld.get_locations(self.player)])
        regions = [r.name for r in self.multiworld.get_regions(self.player)]
        self.assertNotIn(CORE_REGION, regions)
        self.assertFalse(self.multiworld.has_beaten_game(self.multiworld.state))
        discs = self.get_items_by_name("OS Install Disk")
        self.collect(discs[:14])
        self.assertFalse(self.multiworld.has_beaten_game(self.multiworld.state))
        self.collect(discs[14])
        self.assertTrue(self.multiworld.has_beaten_game(self.multiworld.state))

    def test_discs_are_hinted_but_not_balanced(self) -> None:
        distribute_items_restrictive(self.multiworld)
        hints = self.world.fill_slot_data()["hints"]
        self.assertEqual(sum(1 for _, _, code in hints if code == 44), 20, "every disk")
        disc = self.world.create_item("OS Install Disk")
        self.assertTrue(disc.advancement)
        self.assertTrue(disc.skip_in_prog_balancing)

    def test_own_discs_are_stand_ins_listed_for_the_client(self) -> None:
        distribute_items_restrictive(self.multiworld)
        slot = self.world.fill_slot_data()
        own = own_locations(self, "OS Install Disk")
        self.assertTrue(own)
        self.assertEqual(slot["disc_locations"], own)
        self.assertEqual({slot["location_items"][i] for i in own}, {FOREIGN_PROGRESSION})
        self.assertNotIn(44, slot["location_items"], "the game never hands out a disc")
        self.assertEqual(
            (slot["goal"], slot["discs_required"], slot["discs_placed"]),
            ("os_install_disks", 15, 20),
        )
        self.assertEqual(slot["discs_start"], 0)

    def test_a_starting_disc_is_counted_not_written(self) -> None:
        self.multiworld.push_precollected(self.world.create_item("OS Install Disk"))
        slot = self.world.fill_slot_data()
        self.assertEqual(slot["discs_start"], 1)
        self.assertNotIn("44", slot["start_items"])


class TestDiscHuntAwayFromThePod(ZexionTestBase):
    # Open Cave (23, 22): its starting items do not reach the Landing Pod.
    options = {**disks(), "start_room": "open_cave"}

    def test_the_disks_win_only_with_the_landing_pod_reached(self) -> None:
        self.assertEqual(self.world.start["cell"], (23, 22))
        home = self.multiworld.get_region(
            rules.region_name(data.CELL_REGION[HOME["cell"]]), self.player
        )
        self.collect(self.get_items_by_name("OS Install Disk"))
        self.assertFalse(home.can_reach(self.multiworld.state))
        self.assertFalse(self.multiworld.has_beaten_game(self.multiworld.state), "not home yet")
        self.collect_all_but(["OS Install Disk"])
        self.assertTrue(home.can_reach(self.multiworld.state))
        self.assertTrue(self.multiworld.has_beaten_game(self.multiworld.state))


class TestDiscHuntStandardFull(ZexionTestBase):
    options = disks(placed=30, required=30)  # the options' most

    def test_all_but_one_of_the_scrap_maps_and_shields_give_way(self) -> None:
        # 27 filler drawn and the keys' 4 places: 31 for 30 disks.
        assert_disks_took_in_order(self, 30)
        left = Counter(pool_names(self))
        names = ("Scrap Metal", "Scrap Energy", "Scrap Chunk", "Intel Chip", "Energy Shield")
        self.assertEqual(sum(left[name] for name in names), 1)


class TestDiscHuntEasyFull(TestDiscHuntStandardFull):
    options = disks("easy", 30, 30)


class TestDiscHuntOHKO(ZexionTestBase):
    options = disks("ohko", 30, 30)

    def test_ohko_fits_30_after_its_left_out_locations(self) -> None:
        assert_disks_took_in_order(self, 30)
        self.assertEqual(len(pool_names(self)), len(self.world.kept_locations))


class TestDiscHuntEasy(ZexionTestBase):
    # No traps: they take the Scrap the disks leave, any of its kinds (test_traps.py).
    options = {**disks("easy", 10, 10), "trap_percentage": 0}

    def test_ten_discs_take_scrap_only(self) -> None:
        assert_disks_took_in_order(self, 10)
        pool = pool_names(self)
        self.assertEqual(pool.count("Intel Chip"), self.world.pool_codes.count(AREA_MAP))


class TestDiscOptionsChecked(unittest.TestCase):
    def test_more_required_than_placed_is_an_error(self) -> None:
        with self.assertRaises(OptionError):
            fake_world(**disks(placed=10, required=11)).generate_early()

    def test_starting_disks_count_toward_the_required(self) -> None:
        def world(required: int) -> ZexionWorld:
            return fake_world(
                **disks(placed=10, required=required), start_inventory={"OS Install Disk": 5}
            )

        world(15).generate_early()  # 10 placed and 5 to start with
        with self.assertRaises(OptionError) as caught:
            world(16).generate_early()
        self.assertIn("plus the 5 in start_inventory", str(caught.exception))

    def test_99_disks_at_most_placed_and_starting(self) -> None:
        # The helper's counts show two digits (world.MAX_DISKS).
        def world(start: int, from_pool: int = 0) -> ZexionWorld:
            return fake_world(
                **disks(placed=30),
                start_inventory={"OS Install Disk": start},
                start_inventory_from_pool={"OS Install Disk": from_pool},
            )

        self.assertEqual(MAX_DISKS, 99)
        world(69).generate_early()  # 30 placed and 69 to start with
        with self.assertRaises(OptionError) as caught:
            world(70).generate_early()
        self.assertIn("come to 100, more than the 99", str(caught.exception))
        # From the pool, only the disks past the placed ones are more.
        world(59, from_pool=40).generate_early()
        with self.assertRaises(OptionError):
            world(60, from_pool=40).generate_early()

    def test_what_discs_replace_is_read_by_no_rule(self) -> None:
        # Codes from 50 up are derived from the items (logic.derive), not item counts: 50 there
        # is not the Energy Shield.
        items = {c for entries in every_list() for c, _ in entries if c < FIRST_SPECIAL}
        self.assertFalse(items & (set(DISC_REPLACES) | {27, 28, 29, 30, 44}))


class TestGoalPool(unittest.TestCase):
    """``goal_pool``, which create_items and start_problems shape the pool with, and
    ``filler_needed``, which fit_pool makes the pool fit by."""

    def test_the_core_goal_only_leaves_the_locations_out(self) -> None:
        codes = [*KEY_CODES, SCRAP_METAL, AREA_MAP, SCRAP_METAL]
        self.assertEqual(goal_pool(codes, 0, None), codes)
        self.assertEqual(goal_pool(codes, 2, None), [*KEY_CODES, AREA_MAP])  # Scrap first

    def test_the_disks_take_the_keys_places_first_and_the_shields_last(self) -> None:
        codes = [*KEY_CODES, SCRAP_METAL, AREA_MAP, custom.ENERGY_SHIELD]
        self.assertEqual(
            Counter(goal_pool(codes, 0, 0)), {SCRAP_METAL: 5, AREA_MAP: 1, custom.ENERGY_SHIELD: 1}
        )
        left_after = {
            2: {SCRAP_METAL: 3, AREA_MAP: 1, custom.ENERGY_SHIELD: 1},
            5: {AREA_MAP: 1, custom.ENERGY_SHIELD: 1},  # the Scrap, keys' places included, gone
            6: {custom.ENERGY_SHIELD: 1},
            7: {},
        }
        for placed, left in left_after.items():
            self.assertEqual(Counter(goal_pool(codes, 0, placed)), {**left, DATA_DISC: placed})

    def test_filler_needed(self) -> None:
        codes = [*KEY_CODES, custom.ENERGY_SHIELD, custom.ENERGY_SHIELD, SCRAP_METAL]
        self.assertEqual(filler_needed(codes, 3, None), 3)
        self.assertEqual(filler_needed(codes, 3, 1), 3)  # the spare (6) covers it
        self.assertEqual(filler_needed(codes, 3, 10), 7)  # 3 and 4 more than the spare

    def test_it_raises_only_below_the_filler_needed(self) -> None:
        # Four keys and two shields are spare: 6 disks need no filler past the locations left out.
        for left_out in (0, 5):
            codes = [*KEY_CODES, *[custom.ENERGY_SHIELD] * 2, *[SCRAP_METAL] * left_out]
            self.assertEqual(filler_needed(codes, left_out, 6), left_out)
            self.assertEqual(Counter(goal_pool(codes, left_out, 6)), {DATA_DISC: 6})
            self.assertEqual(filler_needed(codes, left_out, 7), left_out + 1)
            with self.assertRaises(StopIteration):
                goal_pool(codes, left_out, 7)

    def test_it_never_raises_once_the_filler_needed_is_met(self) -> None:
        # Drawn pools of every preset, with the locations left out and the disks of each case,
        # made to hold the filler it needs where compression can (as fit_pool does).
        cases = list(itertools.product((0, 1, 7, 15, 40), (None, 1, 16, 30)))
        made_any = 0
        for mode in ("easy", "standard", "ohko"):
            menu = custom.Menu.preset(mode)
            for seed in range(25):
                rng = random.Random(seed)
                drawn = custom.pool_items(menu, custom.resolve(menu, rng)[1], rng)
                for left_out, placed in cases:
                    needed = filler_needed(drawn, left_out, placed)
                    try:
                        codes = custom.compress(drawn, needed, FILLER_ORDER)
                    except custom.PoolError:
                        continue
                    made = goal_pool(codes, left_out, placed)
                    made_any += 1
                    self.assertEqual(len(made), len(codes) - left_out, (mode, seed, left_out))
                    self.assertEqual(made.count(DATA_DISC), placed or 0)
                    self.assertEqual(any(c in KEY_CODES for c in made), placed is None)
        self.assertGreater(made_any, 1000)  # most cases are pools the filler is enough for


class TestScavengerKeepsScrap(unittest.TestCase):
    """With Scavenger Mode, SCAVENGER_SCRAP of the pool's Scrap stay, after the left-out
    locations, the disks and the traps (world.py, goal_pool, add_traps; docs/re/locations.md,
    "Where the world departs from the game")."""

    @staticmethod
    def options(base: str = "easy", placed: int | None = None, **more: Any) -> dict[str, Any]:
        options = {"mode": "custom", "custom_base": base, "scavenger_mode": "on", **more}
        if placed is not None:
            options |= disks("custom", placed=placed, required=min(placed, 10))
        return options

    def pool(self, seed: int = 1, **options: Any) -> list[int]:
        """The item pool of a one-player seed, by item code, as generation makes it."""
        multiworld = generate([options], seed=seed)
        world = multiworld.worlds[1]
        items = [code_of[i.name] for i in multiworld.itempool]
        self.assertEqual(len(items), len(world.kept_locations))
        return items

    def scrap(self, items: list[int]) -> int:
        return sum(c in (SCRAP_METAL, SCRAP_ENERGY, SCRAP_CHUNK) for c in items)

    def test_the_minimum_holds(self) -> None:
        cases = itertools.product(data.MODES, (None, 16, 30), (0, 15, 100), (1, 2))
        for base, placed, traps, seed in cases:
            with self.subTest(base=base, disks=placed, traps=traps, seed=seed):
                options = self.options(base, placed, trap_percentage=traps)
                items = self.pool(seed, **options)
                self.assertGreaterEqual(self.scrap(items), SCAVENGER_SCRAP)
                self.assertEqual(items.count(DATA_DISC), placed or 0)

    def test_the_traps_take_only_the_scrap_above_it(self) -> None:
        items = self.pool(**self.options(trap_percentage=100))
        self.assertEqual(self.scrap(items), SCAVENGER_SCRAP)
        self.assertTrue(set(items) & set(TRAPS))

    def test_the_disks_take_the_other_filler_first(self) -> None:
        codes = [*KEY_CODES, *[SCRAP_METAL] * 8, AREA_MAP, AREA_MAP, custom.ENERGY_SHIELD]
        made = goal_pool(codes, 0, 3, keep=10)
        self.assertEqual(Counter(made), {SCRAP_METAL: 12, DATA_DISC: 3})
        # Past the two Area Maps and the shield, the Scrap above the minimum goes.
        made = goal_pool(codes, 0, 5, keep=10)
        self.assertEqual(Counter(made), {SCRAP_METAL: 10, DATA_DISC: 5})
        with self.assertRaises(StopIteration):
            goal_pool(codes, 0, 6, keep=10)
        self.assertEqual(filler_needed(codes, 0, 5, keep=10), 10)
        self.assertEqual(filler_needed(codes, 0, 6, keep=10), 11)

    def test_a_pool_that_passes_the_check_never_fails_later(self) -> None:
        # Every small pool: goal_pool keeps the Scrap and runs exactly where the pool has the
        # filler_needed.
        counts = itertools.product(range(4), range(3), (0, 4), range(3), range(4))
        for scrap, maps, keys, shields, keep in counts:
            codes = [SCRAP_METAL] * scrap + [AREA_MAP] * maps + list(KEY_CODES[:keys])
            codes += [custom.ENERGY_SHIELD] * shields
            for left_out, placed in itertools.product(range(3), (None, 1, 3, 6)):
                case = (scrap, maps, keys, shields, keep, left_out, placed)
                enough = scrap + maps >= filler_needed(codes, left_out, placed, keep)
                try:
                    made = goal_pool(codes, left_out, placed, keep)
                except (StopIteration, ValueError):
                    self.assertFalse(enough, case)
                    continue
                kept = self.scrap(made) >= keep
                if keep:
                    self.assertEqual(kept, enough, case)
                else:
                    self.assertTrue(enough, case)

    def test_without_scavenger_nothing_is_kept(self) -> None:
        # The disks take the Scrap first, and the traps may take all that is left.
        codes = [*KEY_CODES, *[SCRAP_METAL] * 8, AREA_MAP, AREA_MAP, custom.ENERGY_SHIELD]
        made = goal_pool(codes, 0, 5)
        self.assertEqual(
            Counter(made), {SCRAP_METAL: 7, AREA_MAP: 2, custom.ENERGY_SHIELD: 1, DATA_DISC: 5}
        )
        options = {"mode": "custom", "trap_percentage": 100}
        self.assertEqual(self.scrap(self.pool(**options)), 0)
        options |= disks("custom", placed=30, required=10)
        self.assertEqual(self.scrap(self.pool(**options)), 0)

    def test_too_many_disks_is_an_error_that_says_how_many_fit(self) -> None:
        # Bulk Missiles' boxes and the most Energy Tanks leave little filler, and too few
        # single containers to make more.
        def options(placed: int) -> dict[str, Any]:
            return self.options(
                "standard",
                placed,
                pool_missiles=589,
                pool_mega_bombs=9,
                pool_energy_tanks=37,
            )

        with self.assertRaises(OptionError) as caught:
            fake_world(**options(30)).generate_early()
        message = str(caught.exception)
        self.assertIn(f"keeps at least {SCAVENGER_SCRAP} Scrap", message)
        most = int(re.search(r"at most (\d+) fit", message)[1])
        self.assertLess(most, 30)
        self.assertGreaterEqual(self.scrap(self.pool(**options(most))), SCAVENGER_SCRAP)
        with self.assertRaises(OptionError):
            fake_world(**options(most + 1)).generate_early()

    def test_a_seed_with_30_disks_can_be_beaten(self) -> None:
        for base in data.MODES:
            with self.subTest(base=base):
                multiworld = generate([self.options(base, 30, trap_percentage=100)])
                distribute_items_restrictive(multiworld)
                self.assertTrue(multiworld.can_beat_game(multiworld.state))
                self.assertTrue(multiworld.fulfills_accessibility())


class TestDrawsFitTheStartOptions(unittest.TestCase):
    """A draw whose starting items do not fit the start options is drawn again (world.py,
    draw_items; docs/re/locations.md, "Where the world departs from the game")."""

    def test_standard_never_draws_a_third_snake(self) -> None:
        # Two Progressive Snakes from the pool and Standard's own Snake would be three.
        options = {"start_inventory_from_pool": {"Progressive Snake": 2}}
        guns = set()
        for seed in range(40):
            world = fake_world(**options)
            world.random = random.Random(seed)
            world.generate_early()
            guns.add(drawn_gun(world))
        self.assertEqual(guns, set(STANDARD_GUNS) - {"Progressive Snake"})

    def test_options_no_draw_fits_are_refused_with_the_first_draws_problems(self) -> None:
        options = {"start_inventory_from_pool": {"Progressive Snake": 3}}
        with self.assertRaisesRegex(OptionError, "Progressive Snake: a weapon and its upgrade"):
            fake_world(**options).generate_early()


class TestStartInventoryChecked(RefusalTestCase):
    """start_inventory the client could not give is refused in generation (starting.py)."""

    def test_what_a_new_game_can_start_with_passes(self) -> None:
        fine = {
            "Energy Tank": 4,
            "Missile Container": 6,  # 9 with Standard's own 3
            "Missile Box": 3,
        }
        # Items the game holds once, which the pool holds too: from it (test_start_inventory).
        from_pool = {"Progressive Snake": 2, "Slide Mod": 1, "Alpha Key": 1, "Beta Key": 1}
        fake_world(start_inventory=fine, start_inventory_from_pool=from_pool).generate_early()

    def test_items_no_new_game_can_hold_are_refused(self) -> None:
        for name in (
            "Energy Shield",
            "Scrap Metal",
            "Scrap Energy",
            "Scrap Chunk",
            "Area Map",
            "Intel Chip",
            "Assist Unlock",
            "Mega Bomb",
            "Bomb Box",
        ):
            with self.subTest(name):
                self.assertIn(name, self.refused({name: 1}))

    def test_missile_containers_count_the_modes_own(self) -> None:
        self.assertIn("10 Missile Containers", self.refused({"Missile Container": 7}))
        # OHKO starts with 3 too; Easy's own are 3.
        self.assertIn("Missile Containers", self.refused({"Missile Container": 7}, mode=2))

    def test_keys_must_be_the_first_ones(self) -> None:
        self.assertIn("keys", self.refused({"Beta Key": 1}))
        self.assertIn("keys", self.refused({"Alpha Key": 1, "Gamma Key": 1}))
        self.assertIn("Alpha Key", self.refused({"Alpha Key": 2}))

    def test_one_of_an_upgrade_and_two_of_a_weapon(self) -> None:
        self.assertIn("Slide Mod", self.refused({"Slide Mod": 2}))
        # Easy starts with a Power Cartridge of its own.
        self.assertIn("Power Cartridge", self.refused({"Power Cartridge": 1}, mode=0))
        self.assertIn("Progressive Lance", self.refused({"Progressive Lance": 3}))

    def test_an_upgrade_is_a_second_weapon_with_guns_first(self) -> None:
        # Every preset has Guns First: its seeds hold no upgrade of its own.
        self.assertIn("second Progressive Machine Gun", self.refused({"Pulse Wave": 1}))

    def test_without_guns_first_one_of_each_weapon_and_upgrade(self) -> None:
        off = {"mode": "custom", "guns_first": "off", "random_gun": "off"}
        # None is in the pool: the Lance and the Pulse Wave excluded, the Focal Crystal started.
        items = {"Lance": "excluded", "Pulse Wave": "excluded", "Focal Crystal": "start"}
        fine = {"Pulse Wave": 1, "Progressive Lance": 1}
        fake_world(start_inventory=fine, custom_items=items, **off).generate_early()
        # Standard starts with the Machine Gun (Random Gun off).
        machine_gun = {"Progressive Machine Gun": 1}
        self.assertIn("Progressive Machine Gun", self.refused(machine_gun, **off))
        self.assertIn("Tunneler", self.refused({"Tunneler": 2}, **off))

    def test_a_disk_needs_the_disk_goal(self) -> None:
        self.assertIn("OS Install Disk", self.refused({"OS Install Disk": 1}))
