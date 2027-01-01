"""The player's sprite: finding the name the seed asks for among the installed sprites.

A seed may name a sprite (the world's Player Sprite option) for the game a new save starts. The
game stores the chosen sprite in the save by a name of its own (docs/re/memory.md, "The player's
sprite"), which for a sprite from the Steam Workshop is not the name CHANGE SPRITE shows. This
looks for the asked name, ignoring case and outer spaces, among the sprites the game would list,
and gives the bytes the game stores for it. First the sprites that come with the game, then the
player's own, then the Workshop's, by item id. At the option's default, and where none has the
name, the client sends DEFAULT_LOOK, so that the new game does not take whatever sprite the game
last had on.

The game puts a sprite on without checking its files' colors or that its picture is there, so
the named sprite's are looked at here first: with a coloring.txt that can't be read, is empty or
holds a color the game can't draw, or with no normal.png, the sprite is not sent (BadSprite).

Only reads: the game's folder, the Mods/Local/Sprites folder beside the saves, and the
Workshop's content folder in the game's Steam library. That a Workshop item's folder there means
the item is subscribed, as the game's own list needs, is assumed.

Both builds take a built-in or a local sprite's folder only where its coloring.txt opens for
writing too, so a read-only one is not sent (a Workshop item's folder is not tried so:
docs/re/memory.md and docs/re/linux.md, "The player's sprite"). On the Linux build (``linux``)
the file system also tells cases apart, so a local sprite's folder is taken only with the suffix
spelled as the game opens it (the other names are looked for as spelled here, which is the game's
spelling).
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
SAVE_FOLDER = ("Gallant Leaf", "Zexion")  # under the system's data folder, as SDL names it
PROJECT_SUFFIX = "_Project"  # a local sprite's folder: its name, then this
# The local sprites CHANGE SPRITE lists, by name.
LOCAL_NAME = re.compile(r"[A-Za-z0-9 ()]{1,32}\Z")
COLORING = "coloring.txt"  # the game can't load a sprite whose folder lacks it
PICTURE = "normal.png"  # the character's sheet
SHOWN_NAME = "name.txt"  # what CHANGE SPRITE calls a Workshop sprite
SHOWN_NAME_READ = 256
# Where the game reads coloring.txt's 16 color numbers: these lines, counted from 0 without the
# empty ones past the first (docs/re/memory.md, "The player's sprite"). It does not check their
# range.
COLOR_LINES = (3, 5, 7, 12, 14, 16, 21, 23, 28, 30, 35, 37, 42, 44, 49, 51)
COLOR_MAX = 63
COLORING_READ = 65536
# The number the game's reader (C++'s stod) takes from the start of a line.
NUMBER = re.compile(rb"\s*(?![+-]?0[xX])([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)")
WORKSHOP_MARK = b"\x0a"  # a Workshop sprite is stored as this, then its 64-bit item id
# The game compares a save's sprite name with this before it looks for a sprite, and shows its
# own character.
DEFAULT_LOOK = b"DEFAULT"


class SpritesUnreadable(Exception):
    """The name was not found, and not every list of sprites could be read."""


class BadSprite(Exception):
    """The named sprite's coloring.txt can't be read, is empty as the game reads it, is read-only
    where the game must write it to find the sprite, or holds a color the game can't draw; or the
    sprite has no normal.png."""


def save_folder() -> Path | None:
    """The game's folder for saves and local mods on Windows (SDL's preference folder), or
    ZEXION_SAVE_DIR, as the tools read it."""
    override = os.environ.get("ZEXION_SAVE_DIR")
    if override:
        return Path(override)
    appdata = os.environ.get("APPDATA")
    return Path(appdata, *SAVE_FOLDER) if appdata else None


def linux_save_folder(data_home: Path | None) -> Path | None:
    """The same for the Linux build: ZEXION_SAVE_DIR, else the folder in ``data_home``, the data
    folder the running game has (linux_helper.game_folders); None where that is not known."""
    override = os.environ.get("ZEXION_SAVE_DIR")
    if override:
        return Path(override)
    return None if data_home is None else data_home.joinpath(*SAVE_FOLDER)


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


def _check_writable(folder: Path) -> None:
    """BadSprite where ``folder``'s coloring.txt is read-only: the game finds a built-in or a
    local sprite's folder only where that file opens for reading and writing. Only asked of the
    system: the file is not opened so."""
    if not os.access(folder / COLORING, os.W_OK):
        raise BadSprite(f"its {COLORING} is read-only, and the game then doesn't find the sprite")


def _check_files(folder: Path) -> None:
    """BadSprite unless ``folder`` has the sprite's picture and a coloring.txt the game can take
    its 16 colors from. A coloring.txt that stops short is let by: the game then gives the colors
    it lacks values of its own."""
    if not (folder / PICTURE).is_file():
        raise BadSprite(f"it has no {PICTURE}")
    try:
        with open(folder / COLORING, "rb") as file:
            raw = file.read(COLORING_READ + 1)
    except OSError as exc:
        raise BadSprite(str(exc)) from exc
    if len(raw) > COLORING_READ:
        raise BadSprite(f"its {COLORING} is over {COLORING_READ} bytes")
    # The game's reader takes the file as UTF-8, and gives up on one that isn't.
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        raise BadSprite(f"its {COLORING} isn't UTF-8 text") from None
    # The game takes the text up to a NUL, and refuses the sprite where that is nothing.
    if not raw or raw.startswith(b"\0"):
        raise BadSprite(f"its {COLORING} is empty")
    # A line ends at CR or LF, and the rest of a run of them is skipped: an empty first line
    # counts, as the game's split does.
    lines = re.split(rb"[\r\n]+", raw)
    if not lines[-1]:
        lines.pop()
    for index in (i for i in COLOR_LINES if i < len(lines)):
        number = NUMBER.match(lines[index])
        # The game drops the fraction, so -0.5 is 0 and 63.5 is 63.
        if number is None or not -1 < float(number.group(1)) < COLOR_MAX + 1:
            raise BadSprite(
                f"line {index + 1} of its {COLORING}, not counting empty ones, is not a number "
                f"from 0 to {COLOR_MAX}"
            )


def _built_in(game_folder: Path, wanted: str) -> bytes | None:
    root = game_folder / BUILT_IN
    if not root.is_dir():
        raise SpritesUnreadable(f"no {BUILT_IN.as_posix()} folder in the game's folder")
    for folder in _folders(root):
        if folder.name.casefold() == wanted and (folder / COLORING).is_file():
            _check_writable(folder)
            _check_files(folder)
            return folder.name.encode("utf-8")
    return None


def _local(save: Path, wanted: str, linux: bool) -> bytes | None:
    # The folder's own name is taken too, should CHANGE SPRITE show it (not seen in game).
    names = {wanted, wanted.removesuffix(PROJECT_SUFFIX.casefold())}
    for folder in _folders(save / LOCAL):
        suffix = folder.name[-len(PROJECT_SUFFIX) :]
        if suffix != PROJECT_SUFFIX and (linux or suffix.casefold() != PROJECT_SUFFIX.casefold()):
            continue
        name = folder.name[: -len(PROJECT_SUFFIX)]
        if not (LOCAL_NAME.match(name) and name.strip().casefold() in names):
            continue
        if (folder / "Content" / COLORING).is_file():
            _check_writable(folder / "Content")
            _check_files(folder / "Content")
            return name.encode("ascii")
    return None


def _item_ids(root: Path) -> Iterator[tuple[int, Path]]:
    found = [(int(p.name), p) for p in _folders(root) if re.fullmatch(r"[0-9]{1,20}", p.name)]
    yield from sorted((item, p) for item, p in found if item < 2**64)


def _workshop(game_folder: Path, wanted: str, linux: bool) -> bytes | None:
    root = workshop_folder(game_folder)
    if root is None:
        # On Linux the game's folder is its working directory with every link resolved, so a game
        # moved out of its library and linked back gives no Workshop folder: not "no such sprite".
        if linux:
            raise SpritesUnreadable(
                "the Workshop's folder can't be told, as the game's folder is not in a Steam "
                "library's common folder"
            )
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
            _check_files(folder)
            return WORKSHOP_MARK + struct.pack("<Q", item)
    if unread is not None:
        raise SpritesUnreadable(str(unread))
    return None


def find(
    name: str, game_folder: Path | None, save: Path | None, linux: bool = False
) -> bytes | None:
    """The bytes the game stores for the installed sprite ``name``, None where no installed
    sprite has that name. SpritesUnreadable where it wasn't found and a list couldn't be
    read, BadSprite where the sprite with the name can't be used. Never a name longer
    than the save's field. ``linux``: the game is the Linux build (above)."""
    wanted = name.strip().casefold()
    if not wanted:
        return None
    if game_folder is None:
        raise SpritesUnreadable("the game's folder is not known")
    lists = [lambda: _built_in(game_folder, wanted)]
    if save is not None:
        lists.append(lambda: _local(save, wanted, linux))
    lists.append(lambda: _workshop(game_folder, wanted, linux))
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
