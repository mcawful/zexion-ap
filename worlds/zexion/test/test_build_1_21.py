"""1.21's logic (build B4) where it differs from 1.20's (docs/re/randocells.md): code 69's tier
16 in Safety Light and Off, Scavenger Mode's caps, the last column's east neighbor, and the two
map changes a location depends on."""

from __future__ import annotations

import unittest

from .. import data, logic, reach

# Safety's values: Light, Early, Normal and Off (logic.LIGHT_OR_OFF).
LIGHT, EARLY, NORMAL, OFF = 0, 1, 2, 3
SNAKE, LANCE, MACHINE_GUN, FORCE_BLASTER, ARC_PLASMA = 5, 6, 3, 4, 7
POWER_CHIP, CARTRIDGE, CORE, TUNNELER, X_MISSILE, BOX = 33, 13, 8, 15, 18, 36
# The one list with (69, 16), the way north from X6 Y23 into the region of the location behind it,
# as data.py holds it: its cell (23, 6).
TIER_16 = (((69, 16),), (23, 6))
BEHIND = (23, 5)


def opens(mode69: int, have: dict[int, int], *, scavenger: bool = False) -> bool:
    """Whether the tier 16 passage opens with these items."""
    settings = logic.Settings(energy_total=20, mode69=mode69, scavenger=scavenger)
    entries, cell = TIER_16
    return logic.satisfied(entries, have, settings, cell)


class TestCode69Tier16(unittest.TestCase):
    def test_the_data_holds_one_such_way(self) -> None:
        found = [
            (link, way)
            for link, ways in data.ENTRANCES.items()
            for way in ways
            if way is not None and (69, 16) in way[0]
        ]
        link = (data.CELL_REGION[(23, 6)], data.CELL_REGION[BEHIND])
        self.assertEqual(found, [(link, TIER_16)])
        self.assertIn(BEHIND, data.LOCATIONS)
        # The same build walled the cell's east side.
        self.assertNotIn((24, 6), data.CELL_REGION)

    def test_light_and_off_need_a_weapon(self) -> None:
        for mode69 in (LIGHT, OFF):
            with self.subTest(mode69=mode69):
                self.assertFalse(opens(mode69, {}))
                self.assertFalse(opens(mode69, {LANCE: 1}))
                for weapon in (SNAKE, MACHINE_GUN, ARC_PLASMA):
                    self.assertTrue(opens(mode69, {weapon: 1}), weapon)
                self.assertFalse(opens(mode69, {FORCE_BLASTER: 1}))
                self.assertFalse(opens(mode69, {FORCE_BLASTER: 1, POWER_CHIP: 1}))
                armed = {FORCE_BLASTER: 1, POWER_CHIP: 1, CARTRIDGE: 1}
                self.assertTrue(opens(mode69, armed))
                # Missiles, a Missile Box counting ten; no energy is asked for.
                self.assertFalse(opens(mode69, {1: 9, BOX: 3}))  # 39
                self.assertTrue(opens(mode69, {BOX: 4}))  # 40

    def test_early_and_normal_ask_energy_and_a_better_snake(self) -> None:
        energy = {0: 5}
        for mode69 in (EARLY, NORMAL):
            with self.subTest(mode69=mode69):
                self.assertTrue(opens(mode69, {**energy, MACHINE_GUN: 1}))
                self.assertFalse(opens(mode69, {0: 4, MACHINE_GUN: 1}))
                self.assertFalse(opens(mode69, {**energy, SNAKE: 1}))
                for more in ({TUNNELER: 1}, {CORE: 1}, {BOX: 2}):
                    self.assertTrue(opens(mode69, {**energy, SNAKE: 1, **more}), more)

    def test_scavenger_cannot_count_enough_missiles(self) -> None:
        # Forty missiles count as five with the X-Missile and one without, and the Snake's
        # twenty as few; the weapons themselves still count.
        missiles = {BOX: 4, X_MISSILE: 1}
        for mode69 in (LIGHT, OFF):
            self.assertTrue(opens(mode69, missiles))
            self.assertFalse(opens(mode69, missiles, scavenger=True))
            self.assertTrue(opens(mode69, {SNAKE: 1}, scavenger=True))
            self.assertTrue(opens(mode69, {MACHINE_GUN: 1}, scavenger=True))
        self.assertFalse(opens(NORMAL, {0: 5, SNAKE: 1, BOX: 2, X_MISSILE: 1}, scavenger=True))
        self.assertTrue(opens(NORMAL, {0: 5, SNAKE: 1, BOX: 2, X_MISSILE: 1}))


class TestScavengerCaps(unittest.TestCase):
    def counts(self, have: dict[int, int], *, scavenger: bool) -> list[int]:
        c = [have.get(i, 0) if i < logic.FIRST_SPECIAL else 0 for i in range(64)]
        logic.derive(c, logic.Settings(scavenger=scavenger))
        return c

    def test_containers_and_bombs_are_capped(self) -> None:
        have = {1: 40, 2: 9}
        for x_missile, containers in ((0, 1), (1, 5)):
            c = self.counts({**have, X_MISSILE: x_missile}, scavenger=True)
            self.assertEqual((c[1], c[2]), (containers, 1), x_missile)
        off = self.counts(have, scavenger=False)
        self.assertEqual((off[1], off[2]), (40, 9))
        # Under the cap nothing changes, and the X-Missile still needs five containers.
        c = self.counts({1: 4, X_MISSILE: 1}, scavenger=True)
        self.assertEqual((c[1], c[2], c[X_MISSILE]), (4, 0, 0))

    def test_the_combat_tier_counts_them_uncapped(self) -> None:
        have = {1: 25, X_MISSILE: 1}
        for scavenger in (False, True):
            self.assertEqual(self.counts(have, scavenger=scavenger)[62], 4)

    def test_a_list_asking_for_more_missiles_or_bombs_stays_shut(self) -> None:
        on, off = logic.Settings(scavenger=True), logic.Settings()
        have = {1: 40, 2: 9, X_MISSILE: 1}
        for entry in ((1, 16), (2, 12)):  # six containers; two Mega Bombs
            self.assertTrue(logic.satisfied([entry], have, off), entry)
            self.assertFalse(logic.satisfied([entry], have, on), entry)
        self.assertTrue(logic.satisfied([(1, 15)], have, on))  # five, with the X-Missile
        self.assertFalse(logic.satisfied([(1, 12)], {1: 40}, on))  # two, without it

    def test_settings_read_it_from_t44(self) -> None:
        t = bytearray(74)
        self.assertFalse(logic.Settings.of(20, t).scavenger)
        t[logic.SCAVENGER] = 1
        self.assertTrue(logic.Settings.of(20, t).scavenger)

    def test_it_shuts_secret_shuffles_ways_for_good(self) -> None:
        # The two ways into Secret Shuffle's location ask ten and fifty Missile Containers, the
        # only lists of data.py that the caps close with every item held.
        have = dict.fromkeys(range(logic.FIRST_SPECIAL), 99)
        shut = []
        for link, ways in data.ENTRANCES.items():
            for way in ways:
                if way is None:
                    continue
                entries, cell = way
                off, on = (
                    logic.satisfied(
                        entries, have, logic.Settings(scavenger=s), cell, lambda c: True
                    )
                    for s in (False, True)
                )
                if off and not on:
                    shut.append((link, entries))
        self.assertEqual(
            sorted(entries for _, entries in shut),
            [((6, 2), (1, 90), (23, 2)), ((12, 2), (1, 50))],
        )
        secret = data.CELL_REGION[data.SECRET_LOCATION]
        self.assertEqual({link[1] for link, _ in shut}, {secret})
        for i, rule in data.LOCATION_RULES.items():
            cell = reach.ALL_LOCATIONS[i]
            settings = logic.Settings(scavenger=True)
            self.assertTrue(logic.satisfied(rule, have, settings, cell, lambda c: True), cell)


class TestTheLastColumnsEastNeighbor(unittest.TestCase):
    def test_it_is_the_map_edge(self) -> None:
        self.assertIsNone(logic.neighbor(65, (53, 10)))
        self.assertEqual(logic.neighbor(65, (52, 10)), (53, 10))


class TestThe44x47Item(unittest.TestCase):
    """1.21 moved the combat tier 4 of the west passage of X47 Y44 to the item there."""

    def test_the_item_needs_combat_tier_4_and_the_passage_nothing(self) -> None:
        i = data.LOCATIONS.index((44, 47))
        self.assertEqual(data.LOCATION_RULES[i], ((62, 14),))
        self.assertEqual(data.CELL_REGION[(43, 47)], data.CELL_REGION[(44, 47)])
        settings = logic.Settings(energy_total=20, mode69=NORMAL)
        tier_3 = {0: 12, MACHINE_GUN: 1, CARTRIDGE: 1}
        tier_4 = {**tier_3, POWER_CHIP: 1, 19: 1, 22: 1}
        rule = data.LOCATION_RULES[i]
        self.assertFalse(logic.satisfied(rule, tier_3, settings, (44, 47)))
        self.assertTrue(logic.satisfied(rule, tier_4, settings, (44, 47)))


if __name__ == "__main__":
    unittest.main()
