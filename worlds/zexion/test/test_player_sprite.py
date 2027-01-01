"""The Player Sprite option: what a YAML may give, and what the client is sent. Cosmetic: no
part of the logic or of the items' places."""

import unittest
from collections import Counter

from Options import OptionError

from ..options import PlayerSprite
from .bases import generate


def slot_name(value: object) -> str:
    multiworld = generate([{"mode": "standard", "player_sprite": value}])
    return multiworld.worlds[1].fill_slot_data()["player_sprite"]


class TestPlayerSprite(unittest.TestCase):
    def test_the_default_asks_for_no_sprite(self) -> None:
        multiworld = generate([{"mode": "standard"}])
        self.assertEqual(multiworld.worlds[1].fill_slot_data()["player_sprite"], "")
        for value in ("default", "Default", "natu", 0, "", "   "):
            with self.subTest(value=value):
                self.assertEqual(PlayerSprite.from_any(value).sprite_name, "")

    def test_the_games_sprites_by_name(self) -> None:
        for value, name in (("nyatu", "Nyatu"), ("Nyatu", "Nyatu"), ("hunter_x", "Hunter X")):
            with self.subTest(value=value):
                self.assertEqual(PlayerSprite.from_any(value).sprite_name, name)
        # As CHANGE SPRITE writes it: a name like any other, the client finding it.
        self.assertEqual(PlayerSprite.from_any("Hunter X").sprite_name, "Hunter X")

    def test_any_other_text_is_a_sprites_name(self) -> None:
        self.assertEqual(slot_name("  Space Cat (2) "), "Space Cat (2)")
        self.assertEqual(PlayerSprite.from_any(1234).sprite_name, "1234")
        self.assertEqual(PlayerSprite.from_any("é" * 16).sprite_name, "é" * 16)
        self.assertEqual(PlayerSprite.from_any("A" * 32).sprite_name, "A" * 32)
        # A local sprite's folder name, 8 longer than the name CHANGE SPRITE stores.
        self.assertEqual(
            PlayerSprite.from_any("A" * 32 + "_Project").sprite_name, "A" * 32 + "_Project"
        )

    def test_a_name_no_sprite_can_have_is_refused(self) -> None:
        for value in ("A" * 33, "é" * 17, "two\nlines", "nul\x00", "tab\there"):
            with self.subTest(value=value), self.assertRaises(OptionError):
                PlayerSprite.from_any(value)

    def test_it_changes_nothing_else(self) -> None:
        plain = generate([{"mode": "standard"}], seed=7)
        dressed = generate([{"mode": "standard", "player_sprite": "Space Cat"}], seed=7)
        pools = [Counter(i.name for i in m.itempool) for m in (plain, dressed)]
        self.assertEqual(*pools)
        slots = [m.worlds[1].fill_slot_data() for m in (plain, dressed)]
        for slot in slots:
            del slot["player_sprite"]
        self.assertEqual(*slots)
