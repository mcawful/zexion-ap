"""The player's sprite: finding the name the seed asks for among the installed sprites.

A seed may name a sprite (the world's Player Sprite option) for the game a new save starts. The
game stores the chosen sprite in the save by a name of its own (docs/re/memory.md, "The player's
sprite"), which for a sprite from the Steam Workshop is not the name CHANGE SPRITE shows. This
looks for the asked name, ignoring case and outer spaces, among the sprites the game would list,
and gives the bytes the game stores for it. First the sprites that come with the game, then the
player's own, then the Workshop's, by item id. At the option's default, and where none has the
name, the client sends DEFAULT_LOOK, so that the new game does not take whatever sprite the game
last had on.

Only reads: the game's folder, the Mods/Local/Sprites folder beside the saves, and the
Workshop's content folder in the game's Steam library. That a Workshop item's folder there means
the item is subscribed, as the game's own list needs, is assumed.
"""

from __future__ import annotations

import os
import re
import struct
from collections.abc import Iterator
from pathlib import Path

from .ids import STEAM_APP_ID

NAME_BYTES = 32  # the save's field holds 33, NUL-terminated
BUILT_IN = Path("Files", "Alt Sprites")
LOCAL = Path("Mods", "Local", "Sprites")
PROJECT_SUFFIX = "_project"  # a local sprite's folder: its name, then this
# The local sprites CHANGE SPRITE lists, by name.
LOCAL_NAME = re.compile(r"[A-Za-z0-9 ()]{1,32}\Z")
COLORING = "coloring.txt"  # the game can't load a sprite whose folder lacks it
SHOWN_NAME = "name.txt"  # what CHANGE SPRITE calls a Workshop sprite
SHOWN_NAME_READ = 256
WORKSHOP_MARK = b"\x0a"  # a Workshop sprite is stored as this, then its 64-bit item id
# The game compares a save's sprite name with this before it looks for a sprite, and shows its
# own character.
DEFAULT_LOOK = b"DEFAULT"


class SpritesUnreadable(Exception):
    """The name was not found, and not every list of sprites could be read."""


def save_folder() -> Path | None:
    """The game's folder for saves and local mods on Windows (SDL's preference folder), or
    ZEXION_SAVE_DIR, as the tools read it."""
    override = os.environ.get("ZEXION_SAVE_DIR")
    if override:
        return Path(override)
    appdata = os.environ.get("APPDATA")
    return Path(appdata, "Gallant Leaf", "Zexion") if appdata else None


def workshop_folder(game_folder: Path) -> Path | None:
    """Where Steam keeps the game's Workshop items: beside ``common``, in the library the game
    is installed in. None for a game folder outside a Steam library."""
    common = game_folder.parent
    if common.name.casefold() != "common":
        return None
    return common.parent / "workshop" / "content" / str(STEAM_APP_ID)


def _folders(root: Path) -> list[Path]:
    """The folders in ``root``, by name; none where there is no such folder."""
    try:
        return sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name.casefold())
    except FileNotFoundError:
        return []


def _built_in(game_folder: Path, wanted: str) -> bytes | None:
    root = game_folder / BUILT_IN
    if not root.is_dir():
        raise SpritesUnreadable(f"no {BUILT_IN.as_posix()} folder in the game's folder")
    for folder in _folders(root):
        if folder.name.casefold() == wanted and (folder / COLORING).is_file():
            return folder.name.encode("utf-8")
    return None


def _local(save: Path, wanted: str) -> bytes | None:
    # The folder's own name is taken too, should CHANGE SPRITE show it (not seen in game).
    names = {wanted, wanted.removesuffix(PROJECT_SUFFIX)}
    for folder in _folders(save / LOCAL):
        if not folder.name.casefold().endswith(PROJECT_SUFFIX):
            continue
        name = folder.name[: -len(PROJECT_SUFFIX)]
        if not (LOCAL_NAME.match(name) and name.strip().casefold() in names):
            continue
        if (folder / "Content" / COLORING).is_file():
            return name.encode("ascii")
    return None


def _item_ids(root: Path) -> Iterator[tuple[int, Path]]:
    found = [(int(p.name), p) for p in _folders(root) if re.fullmatch(r"[0-9]{1,20}", p.name)]
    yield from sorted((item, p) for item, p in found if item < 2**64)


def _workshop(game_folder: Path, wanted: str) -> bytes | None:
    root = workshop_folder(game_folder)
    if root is None:
        return None
    unread = None
    for item, folder in _item_ids(root):
        try:
            with open(folder / SHOWN_NAME, "rb") as file:
                raw = file.read(SHOWN_NAME_READ)
        except FileNotFoundError:
            continue  # another kind of item (a translation, say)
        except OSError as exc:
            unread = exc  # the others are still looked at
            continue
        shown = raw.decode("utf-8-sig", "replace").strip()
        if shown.casefold() == wanted and (folder / COLORING).is_file():
            return WORKSHOP_MARK + struct.pack("<Q", item)
    if unread is not None:
        raise SpritesUnreadable(str(unread))
    return None


def find(name: str, game_folder: Path | None, save: Path | None) -> bytes | None:
    """The bytes the game stores for the installed sprite ``name``, None where no installed
    sprite has that name. SpritesUnreadable where it wasn't found and a list couldn't be
    read. Never a name longer than the save's field."""
    wanted = name.strip().casefold()
    if not wanted:
        return None
    if game_folder is None:
        raise SpritesUnreadable("the game's folder is not known")
    lists = [lambda: _built_in(game_folder, wanted)]
    if save is not None:
        lists.append(lambda: _local(save, wanted))
    lists.append(lambda: _workshop(game_folder, wanted))
    failed: str | None = None if save is not None else "the saves' folder is not known"
    for look in lists:
        try:
            stored = look()
        except (OSError, SpritesUnreadable) as exc:
            failed = str(exc)
            continue
        if stored is not None and len(stored) <= NAME_BYTES:
            return stored
    if failed is not None:
        raise SpritesUnreadable(failed)
    return None
