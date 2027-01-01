"""The Linux helper's own addresses and patch sites (native/linux/src/helper.cpp, and the shared
sources' Linux bytes) against a copy of the game's Linux binary.

Never in CI: there is no game there. ZEXION_LINUX_EXE names a copy of the binary; no helper is
built or run. The Windows counterpart is test_native_scan.py.
"""

from __future__ import annotations

import hashlib
import os
import re
import struct
from pathlib import Path

import pytest
from native_source import (
    for_platform,
    function_body,
    linux_client_keys,
    linux_config_table,
    linux_source,
    source,
    without_comments,
)

from client import elf, patterns

EXE = os.environ.get("ZEXION_LINUX_EXE", "")
pytestmark = pytest.mark.skipif(
    not EXE, reason="needs ZEXION_LINUX_EXE (a copy of the game's Linux binary)"
)
FLAGS = 0xED  # the flags, in gGameState (native/src/game_layout.h)


@pytest.fixture(scope="module")
def image() -> elf.Image:
    return elf.parse(Path(EXE).read_bytes())


def rows() -> dict[str, tuple[str, int]]:
    """Each address the helper takes from the game's symbols: key, symbol, offset."""
    found = {name: (symbol, offset) for name, _, symbol, offset in linux_config_table()}
    found.update({name: (symbol, offset) for name, symbol, offset in linux_client_keys()[1]})
    return found


def at(image: elf.Image, key: str) -> int:
    symbol, offset = rows()[key]
    return image.symbol(symbol).value + offset


def game_bytes(file: str, declaration: str) -> bytes:
    """The bytes the Linux build of ``file`` expects in the game, as ``declaration`` lists them."""
    text = without_comments(for_platform(source(file), False))
    return bytes(
        int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", function_body(text, declaration))
    )


def test_it_is_the_known_build(image: elf.Image) -> None:
    (build,) = patterns.KNOWN_LINUX_BUILDS
    assert image.build_id() == build.build_id
    assert hashlib.sha256(image.data).hexdigest() == build.sha256


def test_every_address_of_the_helpers_is_in_the_binary(image: elf.Image) -> None:
    code = image.section(".text")
    writable = [image.section(".data"), image.section(".bss")]
    for key, (name, offset) in rows().items():
        symbol = image.symbol(name)
        address = symbol.value + offset
        assert offset < symbol.size, key
        if symbol.type == elf.STT_FUNC:
            assert code.addr <= address < code.addr + code.size, key
        else:
            assert any(s.addr <= address < s.addr + s.size for s in writable), key
    names = re.findall(r'constexpr char k\w+\[\] = "(\w+)";', linux_source("helper.cpp"))
    assert len(names) > 4
    for name in names:
        if name.startswith(("_Z", "g")):  # the game's own, not a file's name or the tests'
            image.symbol(name)


def test_the_sites_the_helper_patches_hold_the_games_bytes(image: elf.Image) -> None:
    # The popup's width: `mov esi, 24`.
    assert image.read(at(image, "popup_width_code"), 5) == b"\xbe\x18\x00\x00\x00"
    branch = game_bytes("pause.cpp", "kGameBranch[2] =")
    assert image.read(at(image, "keys_branch"), len(branch)) == branch
    cut = game_bytes("text.cpp", "kTextCutGame[kTextCutSize] =")
    assert len(cut) == 14
    assert image.read(at(image, "text_cut_code"), len(cut)) == cut
    tests = game_bytes("mapmarks.cpp", "kSeenTests[2][kSeenTestSize] =")
    assert len(tests) == 46
    (second,) = re.findall(r"kSeenSecondTest = (0x[0-9A-F]+);", source("mapmarks.h"))
    for site, test in ((0, tests[:23]), (int(second, 16), tests[23:])):
        assert image.read(at(image, "seen_marker_code") + site, 23) == test


def test_a_new_games_sprite_is_where_the_game_reads_it(image: elf.Image) -> None:
    loader = at(image, "sprite_apply_fn")
    # Three arguments, as the helper calls it: name (rdi), loadout (rsi), magnus (edx, a byte).
    assert image.read(loader + 0x10, 7) == b"\x48\x89\xbd\xb8\xfc\xff\xff"  # mov [rbp-0x348], rdi
    assert image.read(loader + 0x17, 7) == b"\x48\x89\xb5\xb0\xfc\xff\xff"  # mov [rbp-0x350], rsi
    assert image.read(loader + 0x1E, 8) == b"\x89\xd0\x88\x85\xac\xfc\xff\xff"  # mov al, edx

    def target(site: int, size: int) -> int:
        """Where the instruction of ``size`` bytes at ``site``, ending in a rip displacement,
        points."""
        (displacement,) = struct.unpack_from("<i", image.read(site + size - 4, 4))
        return site + size + displacement

    # The new-game routine: the color preference copied into the slot, then the sprite's name by
    # the random choice, else the loadout's if it is chosen.
    routine = image.symbol("_Z16StartNewGameExitv").value
    assert target(routine + 0x14A, 7) == at(image, "sprite_colors")
    assert target(routine + 0x16B, 7) == at(image, "sprite_random")
    assert target(routine + 0x184, 7) == at(image, "sprite_loadout") + 0x38  # chosen
    assert target(routine + 0x18F, 7) == at(image, "sprite_loadout")


@pytest.mark.parametrize(
    ("key", "declaration"),
    [
        ("ailments_hit_code", "kHitGame[kHitPatchSize] ="),
        ("ailments_wave_code", "kWaveGame[kWavePatchSize] ="),
    ],
)
def test_the_ailments_tests_are_the_games_and_read_ailments(
    image: elf.Image, key: str, declaration: str
) -> None:
    expected = game_bytes("trap.cpp", declaration)
    site = at(image, key)
    now = bytearray(image.read(site, len(expected)))
    loads = [m.start() for m in re.finditer(re.escape(b"\x0f\xb7\x05"), expected)]
    assert len(loads) == 2
    for load in loads:  # `movzx eax, word [rip+d]`, seven bytes: d is AILMENTS
        (displacement,) = struct.unpack_from("<i", now, load + 3)
        assert site + load + 7 + displacement == at(image, "ailments")
        now[load + 3 : load + 7] = bytes(4)
    assert bytes(now) == expected


def test_the_endings_site_and_join_are_the_games(image: elf.Image) -> None:
    site, join = at(image, "ending_unlocks"), at(image, "ending_join")
    call = image.read(site, 12)
    assert call[:6] == b"\xbf\x0d\x00\x00\x00\xe8"  # mov edi, 13; call
    (rel,) = struct.unpack_from("<i", call, 6)
    assert site + 10 + rel == image.symbol("_Z17setTheAchievementi").value
    assert call[10:] == b"\x66\xc7"  # the word store after it
    store = image.read(join, 7)  # mov byte [flag 250], 1
    (rel,) = struct.unpack_from("<i", store, 2)
    assert (store[:2], store[6]) == (b"\xc6\x05", 1)
    assert join + 7 + rel == image.symbol("gGameState").value + FLAGS + 250
