"""The Player Sprite option: what a YAML may give, and what the client is sent. Cosmetic: no
part of the logic or of the items' places."""

import unittest
from collections import Counter

from Fill import distribute_items_restrictive
from Options import OptionError

from ..options import PlayerSprite
from .bases import generate


def slot_name(value: object) -> str:
    multiworld = generate([{"mode": "standard", "player_sprite": value}])
    return multiworld.worlds[1].fill_slot_data()["player_sprite"]


class TestPlayerSprite(unittest.TestCase):
    def test_the_default_asks_for_the_standard_look(self) -> None:
        multiworld = generate([{"mode": "standard"}])
        self.assertEqual(multiworld.worlds[1].fill_slot_data()["player_sprite"], "")
        # None: a YAML value left blank, or null.
        for value in ("default", "Default", " default ", "natu", "Natu ", 0, None, "", "   "):
            with self.subTest(value=value):
                option = PlayerSprite.from_any(value)
                self.assertEqual(option.sprite_name, "")
                self.assertEqual(option.value, 0)

    def test_the_games_sprites_by_name(self) -> None:
        for value, name in (
            ("nyatu", "Nyatu"),
            ("Nyatu", "Nyatu"),
            ("hunter_x", "Hunter X"),
            (" hunter_x ", "Hunter X"),
            (1, "Nyatu"),
            (2, "Hunter X"),
        ):
            with self.subTest(value=value):
                self.assertEqual(PlayerSprite.from_any(value).sprite_name, name)
        # As CHANGE SPRITE writes it: a name like any other, the client finding it.
        self.assertEqual(PlayerSprite.from_any("Hunter X").sprite_name, "Hunter X")

    def test_any_other_text_is_a_sprites_name(self) -> None:
        self.assertEqual(slot_name("  Space Cat (2) "), "Space Cat (2)")
        for value, name in (
            (1234, "1234"),
            ("1", "1"),  # quoted: a name, not the first choice
            (1.0, "1.0"),
            ("é" * 16, "é" * 16),
            ("猫" * 10, "猫" * 10),
            ("A" * 32, "A" * 32),
            # The ideographic and no-break spaces and the joiners are names' characters.
            ("山\u3000田", "山\u3000田"),
            ("a\u00a0b", "a\u00a0b"),
            ("a\u200cb", "a\u200cb"),
            ("\U0001f408\u200d\u2b1b", "\U0001f408\u200d\u2b1b"),
            # A local sprite's folder name, 8 longer than the name CHANGE SPRITE stores.
            ("A" * 32 + "_Project", "A" * 32 + "_Project"),
        ):
            with self.subTest(value=value):
                self.assertEqual(PlayerSprite.from_any(value).sprite_name, name)

    def test_a_name_no_sprite_can_have_is_refused(self) -> None:
        for value in ("A" * 33, "é" * 17, "two\nlines", "nul\x00x", "tab\there"):
            with self.subTest(value=value), self.assertRaises(OptionError):
                PlayerSprite.from_any(value)
        for value in ("a\u2028b", "a\u2029b", "a\x85b", "a\ud800b"):
            with self.subTest(value=ascii(value)), self.assertRaises(OptionError):
                PlayerSprite.from_any(value)
        with self.assertRaisesRegex(OptionError, "at most 32 bytes"):
            PlayerSprite.from_any("猫" * 11)
        with self.assertRaises(OptionError) as raised:
            PlayerSprite.from_any("A" * 500)
        self.assertLess(len(str(raised.exception)), 250, "a long name is cut in the message")

    def test_a_yaml_switch_is_not_a_sprite(self) -> None:
        # YAML reads yes, on and true as True, which is also the number 1.
        for value in (True, False):
            with self.subTest(value=value), self.assertRaisesRegex(OptionError, "quotes"):
                PlayerSprite.from_any(value)
        self.assertEqual(PlayerSprite.from_any("on").sprite_name, "on")

    def test_random_draws_among_the_games_own(self) -> None:
        drawn = {PlayerSprite.from_any("random").sprite_name for _ in range(200)}
        self.assertEqual(drawn, {"", "Nyatu", "Hunter X"})

    def test_it_changes_nothing_else(self) -> None:
        for mode, sprite in (("easy", "nyatu"), ("standard", "Space Cat"), ("ohko", "hunter_x")):
            with self.subTest(mode=mode, sprite=sprite):
                plain = generate([{"mode": mode}], seed=7)
                dressed = generate([{"mode": mode, "player_sprite": sprite}], seed=7)
                both = (plain, dressed)
                # Not one draw more, of the multiworld's or the world's, from any step.
                self.assertEqual(*[m.random.getstate() for m in both])
                self.assertEqual(*[m.worlds[1].random.getstate() for m in both])
                self.assertEqual(*[Counter(i.name for i in m.itempool) for m in both])
                for m in both:
                    distribute_items_restrictive(m)
                self.assertEqual(
                    *[[(x.name, x.item.name) for x in m.get_filled_locations()] for m in both]
                )
                slots = [m.worlds[1].fill_slot_data() for m in both]
                for slot in slots:
                    del slot["player_sprite"]
                self.assertEqual(*slots)
