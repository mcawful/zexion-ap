"""client/sprites.py: the installed sprite a seed's Player Sprite names (no game: fake folders)."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest
from fakes import Installed, put

from client import sprites
from client.ids import STEAM_APP_ID


def find(installed: Installed, name: str) -> bytes | None:
    return sprites.find(name, installed.game, installed.save)


@pytest.fixture
def installed(tmp_path: Path) -> Installed:
    return Installed(tmp_path)


def workshop_name(item: int) -> bytes:
    return b"\x0a" + struct.pack("<Q", item)


@pytest.mark.parametrize(
    "asked, stored",
    [("Nyatu", b"Nyatu"), ("nyatu", b"Nyatu"), ("  HUNTER x  ", b"Hunter X")],
)
def test_a_built_in_sprite_by_any_case_is_stored_as_its_folder(installed, asked, stored) -> None:
    assert find(installed, asked) == stored


def test_a_local_sprite_is_stored_without_its_project_suffix(installed) -> None:
    installed.local("My Hero (2)_Project")
    assert find(installed, "my hero (2)") == b"My Hero (2)"
    assert find(installed, "My Hero (2)_Project") == b"My Hero (2)"


@pytest.mark.parametrize(
    "folder, files",
    [
        ("Sneaky-Dash_Project", ("coloring.txt",)),  # CHANGE SPRITE doesn't list it
        ("A" * 33 + "_Project", ("coloring.txt",)),
        ("Bare_Project", ("normal.png",)),  # nothing the game could load
        ("Plain", ("coloring.txt",)),  # no project
    ],
)
def test_a_local_folder_the_game_would_not_list_or_load_is_not_matched(
    installed, folder, files
) -> None:
    installed.local(folder, files)
    for asked in (folder, folder.removesuffix("_Project")):
        assert find(installed, asked) is None


def test_a_workshop_sprite_is_stored_as_its_item_id(installed) -> None:
    installed.workshop(123456789, "Space Cat ✨\r\n".encode("utf-8-sig"))
    assert find(installed, "space cat ✨") == workshop_name(123456789)


def test_of_two_workshop_sprites_of_one_name_the_lower_id_is_taken(installed) -> None:
    installed.workshop(900, "Twin")
    installed.workshop(1000, "Twin")
    assert find(installed, "twin") == workshop_name(900)


def test_the_games_own_come_before_the_players_and_the_workshops(installed) -> None:
    installed.local("Nyatu_Project")
    installed.workshop(5, "Nyatu")
    assert find(installed, "Nyatu") == b"Nyatu"
    installed.local("Other_Project")
    installed.workshop(6, "Other")
    assert find(installed, "Other") == b"Other"


def test_a_workshop_item_without_a_name_or_colors_is_no_sprite(installed) -> None:
    installed.workshop(7, "Half", coloring=False)
    put(installed.workshop_root / str(STEAM_APP_ID) / "8", "coloring.txt")  # no name.txt
    assert find(installed, "Half") is None


@pytest.mark.parametrize("asked", ["", "   ", "No Such Sprite", "DEFAULT", "Natu"])
def test_a_name_no_installed_sprite_has_is_not_matched(installed, asked) -> None:
    assert find(installed, asked) is None


def test_no_mods_and_no_workshop_folder_are_no_error(tmp_path: Path) -> None:
    game = tmp_path / "library" / "steamapps" / "common" / "Zexion"
    put(game / "Files" / "Alt Sprites" / "Nyatu", "coloring.txt")
    assert sprites.find("Nyatu", game, tmp_path / "nothing") == b"Nyatu"
    assert sprites.find("Else", game, tmp_path / "nothing") is None


def test_a_game_outside_a_steam_library_has_no_workshop(tmp_path: Path) -> None:
    game = tmp_path / "somewhere" / "Zexion"
    put(game / "Files" / "Alt Sprites" / "Nyatu", "coloring.txt")
    assert sprites.workshop_folder(game) is None
    assert sprites.find("Else", game, tmp_path / "save") is None


@pytest.mark.parametrize("missing", ["the game's folder", "the saves' folder", "Alt Sprites"])
def test_a_name_not_found_while_a_list_is_unread_says_so(tmp_path: Path, missing) -> None:
    game = tmp_path / "library" / "steamapps" / "common" / "Zexion"
    if missing != "Alt Sprites":
        put(game / "Files" / "Alt Sprites" / "Nyatu", "coloring.txt")
    with pytest.raises(sprites.SpritesUnreadable):
        sprites.find(
            "Else",
            None if missing == "the game's folder" else game,
            None if missing == "the saves' folder" else tmp_path / "save",
        )


def test_a_name_found_in_another_list_than_the_unread_one_is_taken(installed) -> None:
    assert sprites.find("Nyatu", installed.game, None) == b"Nyatu"


def test_the_saves_folder_is_appdata_or_the_tools_override(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.delenv("ZEXION_SAVE_DIR", raising=False)
    assert sprites.save_folder() == tmp_path / "Gallant Leaf" / "Zexion"
    monkeypatch.setenv("ZEXION_SAVE_DIR", str(tmp_path / "other"))
    assert sprites.save_folder() == tmp_path / "other"
    monkeypatch.delenv("ZEXION_SAVE_DIR")
    monkeypatch.delenv("APPDATA")
    assert sprites.save_folder() is None
