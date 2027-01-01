"""client/sprites.py: the installed sprite a seed's Player Sprite names (no game: fake folders)."""

from __future__ import annotations

import os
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


@pytest.mark.parametrize("folder", ["Hero_project", "Hero_PROJECT", "Hero_Project"])
def test_where_case_matters_only_the_games_spelling_of_a_local_folder_is_taken(
    installed, folder
) -> None:
    # Windows opens "<name>_Project" whatever the folder's case; Linux only that spelling.
    installed.local(folder)
    assert find(installed, "hero") == b"Hero"
    linux = sprites.find("hero", installed.game, installed.save, linux=True)
    assert linux == (b"Hero" if folder == "Hero_Project" else None)


@pytest.mark.parametrize("linux", [False, True])
@pytest.mark.parametrize("kind", ["built-in", "local"])
def test_a_read_only_coloring_txt_keeps_a_sprite_from_the_game(installed, kind, linux):
    # Both builds open it for writing too, to find the folder.
    local = kind == "local"
    folder = installed.local("Hero_Project") if local else installed.built_in("Hero")
    coloring = folder / "coloring.txt"
    coloring.chmod(0o444)
    if os.access(coloring, os.W_OK):
        pytest.skip("this user writes a read-only file")
    with pytest.raises(sprites.BadSprite, match="read-only"):
        sprites.find("Hero", installed.game, installed.save, linux=linux)
    coloring.chmod(0o644)
    assert sprites.find("Hero", installed.game, installed.save, linux=linux) == b"Hero"


def test_a_workshop_sprites_read_only_coloring_txt_is_let_by(installed):
    folder = installed.workshop(7, "Hero")
    (folder / "coloring.txt").chmod(0o444)
    try:
        stored = sprites.find("Hero", installed.game, installed.save, linux=True)
    finally:
        (folder / "coloring.txt").chmod(0o644)
    assert stored == workshop_name(7)


@pytest.mark.parametrize("text", [b"", b"\x000\n1\n2\n"])
def test_a_coloring_txt_the_game_reads_as_empty_is_a_broken_sprite(installed, text):
    (installed.local("Hero_Project") / "coloring.txt").write_bytes(text)
    with pytest.raises(sprites.BadSprite, match="is empty"):
        find(installed, "Hero")


def test_a_local_sprite_in_a_folder_of_another_case_is_not_one_on_linux(installed) -> None:
    content = installed.local("Hero_Project")
    content.rename(content.with_name("content"))
    if (content / "coloring.txt").is_file():
        pytest.skip("this file system takes either case")
    assert sprites.find("Hero", installed.game, installed.save, linux=True) is None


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
    put(game / "Files" / "Alt Sprites" / "Nyatu", "coloring.txt", "normal.png")
    assert sprites.find("Nyatu", game, tmp_path / "nothing") == b"Nyatu"
    assert sprites.find("Else", game, tmp_path / "nothing") is None


def test_a_game_outside_a_steam_library_has_no_workshop(tmp_path: Path) -> None:
    game = tmp_path / "somewhere" / "Zexion"
    put(game / "Files" / "Alt Sprites" / "Nyatu", "coloring.txt", "normal.png")
    assert sprites.workshop_folder(game) is None
    assert sprites.find("Else", game, tmp_path / "save") is None
    # On Linux that may be a game linked into its library: the Workshop's list is unread, so a
    # name not found elsewhere is not "no such sprite".
    assert sprites.find("Nyatu", game, tmp_path / "save", linux=True) == b"Nyatu"
    with pytest.raises(sprites.SpritesUnreadable, match="Workshop's folder can't be told"):
        sprites.find("Else", game, tmp_path / "save", linux=True)


@pytest.mark.parametrize("missing", ["the game's folder", "the saves' folder", "Alt Sprites"])
def test_a_name_not_found_while_a_list_is_unread_says_so(tmp_path: Path, missing) -> None:
    game = tmp_path / "library" / "steamapps" / "common" / "Zexion"
    if missing != "Alt Sprites":
        put(game / "Files" / "Alt Sprites" / "Nyatu", "coloring.txt", "normal.png")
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


def coloring(colors: list[str] | None = None, newline: str = "\n") -> bytes:
    """A coloring.txt laid out as the game's packs are, its 16 colors ``colors``."""
    rest = iter([str(n) for n in range(16)] if colors is None else colors)
    lines: list[str] = []
    for group in (3, 3, 2, 2, 2, 2, 2):
        lines += ["Colors", "------"]
        for number in range(group):
            lines += [f"Color{number + 1}", next(rest)]
        lines.append(" ")  # a line with a space, which the game counts
    return (newline + newline).join(lines).encode("ascii")  # empty lines, which it doesn't


def test_the_made_coloring_has_its_numbers_where_the_game_reads_them() -> None:
    lines = [line for line in coloring().split(b"\n") if line]
    assert [lines[i] for i in sprites.COLOR_LINES] == [str(n).encode() for n in range(16)]


def built_in_with(installed: Installed, content: bytes) -> None:
    (installed.built_in("Space Cat") / "coloring.txt").write_bytes(content)


@pytest.mark.parametrize("first", ["0", "63", " 63 ", "63.9", "-0.5", "12abc"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_a_color_the_game_can_draw_is_let_by(installed, first, newline) -> None:
    built_in_with(installed, coloring([first] + ["1"] * 15, newline))
    assert find(installed, "Space Cat") == b"Space Cat"


@pytest.mark.parametrize("bad", ["64", "-1", "200", "1e3", "0x40", "red", " ", "9" * 400])
@pytest.mark.parametrize("at", [0, 15])
def test_a_color_the_game_cannot_draw_is_refused(installed, bad, at) -> None:
    colors = ["1"] * 16
    colors[at] = bad
    built_in_with(installed, coloring(colors))
    line = sprites.COLOR_LINES[at] + 1
    with pytest.raises(sprites.BadSprite, match=f"line {line} of"):
        find(installed, "Space Cat")


@pytest.mark.parametrize(
    "content, why",
    [
        (b"Couleur \xe9\n" + coloring(), "UTF-8"),  # saved as ANSI
        (coloring().decode().encode("utf-16"), "UTF-8"),
        (coloring() + b"\n" * 70_000, "bytes"),
    ],
    ids=["ansi", "utf-16", "too-long"],  # the bytes are too long to name them
)
def test_a_file_the_game_cannot_read_or_that_is_no_coloring_is_refused(
    installed, content, why
) -> None:
    built_in_with(installed, content)
    with pytest.raises(sprites.BadSprite, match=why):
        find(installed, "Space Cat")


def test_a_character_past_the_basic_plane_is_let_by(installed) -> None:
    # The game's converter keeps its low 16 bits and reads on.
    built_in_with(installed, "\U0001f600\n".encode() + b"".join(coloring().split(b"\n", 1)[1:]))
    assert find(installed, "Space Cat") == b"Space Cat"


@pytest.mark.parametrize("kind", ["built_in", "local", "workshop"])
def test_a_sprite_without_its_picture_is_refused(installed, kind) -> None:
    folder = {
        "built_in": lambda: installed.built_in("Bare"),
        "local": lambda: installed.local("Bare_Project"),
        "workshop": lambda: installed.workshop(8, "Bare"),
    }[kind]()
    (folder / "normal.png").unlink()
    with pytest.raises(sprites.BadSprite, match="no normal.png"):
        find(installed, "Bare")


def test_a_byte_order_mark_is_let_by(installed) -> None:
    built_in_with(installed, b"\xef\xbb\xbf" + coloring())
    assert find(installed, "Space Cat") == b"Space Cat"


def test_an_empty_first_line_counts_as_the_game_counts_it(installed) -> None:
    built_in_with(installed, b"\r\n" + coloring())  # every color one line further down
    with pytest.raises(sprites.BadSprite, match="line 4 of"):
        find(installed, "Space Cat")


def test_a_short_coloring_is_let_by_as_far_as_it_goes(installed) -> None:
    built_in_with(installed, b"Normal Colors\n------\nColor1\n5\n")
    assert find(installed, "Space Cat") == b"Space Cat"


def test_local_and_workshop_colors_are_read_too(installed) -> None:
    (installed.local("Own_project") / "coloring.txt").write_bytes(coloring(["99"] * 16))
    (installed.workshop(7, "Shared") / "coloring.txt").write_bytes(coloring(["99"] * 16))
    for name in ("Own", "Shared"):
        with pytest.raises(sprites.BadSprite):
            find(installed, name)


def test_the_first_sprite_of_the_name_is_the_one_checked(installed) -> None:
    built_in_with(installed, coloring(["99"] * 16))
    installed.local("Space Cat_project")  # a good one, which the game's order puts after
    with pytest.raises(sprites.BadSprite):
        find(installed, "Space Cat")


def test_a_coloring_that_cannot_be_opened_is_refused(installed, monkeypatch) -> None:
    def refuse(path, mode):
        raise PermissionError("locked")

    monkeypatch.setattr(sprites, "open", refuse, raising=False)
    with pytest.raises(sprites.BadSprite, match="locked"):
        find(installed, "Nyatu")
