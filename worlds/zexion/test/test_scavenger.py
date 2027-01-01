"""Scavenger Mode as an option: Custom only, in the seed's settings, and the seeds it makes are
beatable."""

from __future__ import annotations

from Fill import distribute_items_restrictive

from .. import custom, logic
from ..locations import location_name
from .bases import RefusalTestCase, ZexionTestBase, fake_world

SEEDS = 4  # of each case below
CASES = (
    {"custom_base": "easy"},
    {"custom_base": "standard"},
    {"custom_base": "ohko"},
    {"custom_base": "standard", "safety": "off"},
    {"custom_base": "easy", "safety": "light", "secret_shuffle": "on"},
    # No X-Missile: one Missile Container counts.
    {"custom_base": "standard", "custom_items": {"X-Missile": "excluded"}},
    {"custom_base": "standard", "gates": "open", "start_room": "landing_pod"},
)


class TestTheOption(RefusalTestCase):
    def test_it_is_custom_modes_alone(self) -> None:
        for mode in ("easy", "standard", "ohko"):
            self.assertIn("scavenger_mode", self.refused(mode=mode, scavenger_mode="on"))

    def test_the_seeds_menu_and_logic_follow_it(self) -> None:
        for value, want in (("preset", 0), ("off", 0), ("on", 1)):
            with self.subTest(value):
                world = fake_world(mode="custom", scavenger_mode=value)
                world.generate_early()
                self.assertEqual(world.menu.setting(custom.SCAVENGER), want)
                self.assertEqual(world.menu.checked()[custom.SCAVENGER], want)
                self.assertEqual(world.logic_settings.scavenger, bool(want))

    def test_no_preset_turns_it_on(self) -> None:
        for name in ("easy", "standard", "ohko"):
            self.assertEqual(custom.Menu.preset(name).setting(custom.SCAVENGER), 0, name)


class TestSeedsWithScavengerAreBeatable(ZexionTestBase):
    """Filled seeds in every Custom base and both goals."""

    auto_construct = False
    run_default_tests = False

    def test_each_case_and_goal(self) -> None:
        for case in CASES:
            for goal in ("core", "os_install_disks"):
                for seed in range(SEEDS):
                    with self.subTest(**case, goal=goal, seed=seed):
                        self.options = {
                            "mode": "custom",
                            "scavenger_mode": "on",
                            "goal": goal,
                            **case,
                        }
                        self.world_setup(seed)
                        distribute_items_restrictive(self.multiworld)
                        self.assertTrue(self.multiworld.can_beat_game())
                        self.assertTrue(self.multiworld.fulfills_accessibility())
                        options = self.world.fill_slot_data()["options"]
                        self.assertEqual(options[str(logic.SCAVENGER)], 1)

    def test_secret_shuffles_location_is_left_out(self) -> None:
        # Its ways ask ten or fifty Missile Containers (test_build_1_22.py).
        for scavenger, there in (("off", True), ("on", False)):
            self.options = {"mode": "custom", "secret_shuffle": "on", "scavenger_mode": scavenger}
            self.world_setup(1)
            names = {loc.name for loc in self.multiworld.get_locations(self.player)}
            self.assertEqual(location_name(154) in names, there, scavenger)
