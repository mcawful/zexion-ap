# Game builds

Every fact in `docs/re/` names one of these. Fingerprints come from
`.venv/Scripts/python tools/build_id.py`, which only reads the install.

## B1

Measured 2026-10-20 with `tools/build_id.py`, on the Steam install that was current that day.

- Zexion.exe SHA-256: `6d8a94bd4d641ee2125b4f966b099e2d58530ddfb20531d1d619fc54edde469b`
- Size: 2,474,496 bytes
- PE timestamp: 2026-06-27 07:59:26 UTC
- Machine: x64; DllCharacteristics: HighEntropyVA, DynamicBase (ASLR), NX
- DLLs beside the exe: SDL2.dll, SDL2_image.dll, fmod.dll, freetype.dll, glew32.dll, steam_api64.dll, zlib.dll
- Steam build id: 23943567
- Data files (SHA-256, first 16 hex):
  - `Files/RandoCells`: `c7c841fbd8378ed4` (247,860 bytes)
  - `Files/MapData`: `79a0510f4dbbee0f` (4,590,805 bytes)
  - `Files/Objects`: `72ea406ad4ff9b37` (6,128 bytes)
  - `Files/AreaEvents`: `bb8946fd16dd10ad` (152,802 bytes)
  - `Files/Enemies`: `8e41d2ef5665ceae` (2,686,584 bytes)\*
  - `Files/Flags`: `e9882b596fc69a59` (8 bytes)
  - `Files/Text`: `3bf8cd5e07ede18f` (114,050 bytes)
  - `Files/Bosses`: `265feab61b4aa2cf` (1,176,558 bytes)\*
  - `Files/Missiles`: `4ea5d6ccb2830d21` (473,364 bytes)\*\*

\* Fingerprinted on 2026-10-22, from the same install.
\*\* Fingerprinted on 2026-11-02, from the copy `tools/game_data.py` made of the same install that day.

## Version numbers

| Field | |
|---|---|
| Value | **Each Windows build's version number**, as the game shows it: B1 is Zexion 1.20, B2 and B3 are 1.21, B4 is 1.22. The Linux build of B1 is 1.20 too, by the same Steam build id (assumed); B4's Linux build reads 1.22. |
| Status | measured (the `VERSION` string in each Windows exe copy and in B4's Linux binary; 1.22 also read on B4's OPTIONS screen in the game, on Windows); assumed (B1's Linux build) |
| Method | a search of each exe copy and of the Linux binary for the string; the owner, on the OPTIONS screen |
| Build | B1, B2, B3, B4 |
| Evidence | 2026-12-31: "VERSION 1.20", "VERSION 1.21", "VERSION 1.21" and "VERSION 1.22" in the copies in `lab/data/6d8a94bd4d64/`, `b190ac719dd2/`, `7ce88aa1cbba/` and `ddf529305701/`; the owner's read of B4's OPTIONS screen, the same day. 2027-01-01: "VERSION 1.22" in `lab/data/9bd413a27731/Zexion`. |

## Engine and mod support (B1)

| Field | |
|---|---|
| Value | A native x64 exe with ASLR (DynamicBase and HighEntropyVA), so addresses change on every run. It ships SDL2, SDL2_image, FMOD, FreeType, GLEW, zlib and the Steam API as DLLs beside it, and no Unity, GameMaker or Godot runtime. The only mod folders are `Mods/{Local,Workshop}/{Sprites,Translations}`, and B1 does not read the sprite ones (`memory.md`, "Other players' items"); whether it reads translation mods is not measured. That the engine is custom C++ built with MSVC, with no scripting language, is assumed (the owner's inspection of the exe; no evidence recorded). |
| Status | measured (machine, PE flags, DLLs, mod folder names; sprite mods not read, from disassembly); assumed (custom MSVC C++, no scripting) |
| Method | `tools/build_id.py` (PE header, DLL list); directory listing of the save folder's `Mods/`; disassembly for the sprite paths (`memory.md`) |
| Build | B1 |
| Evidence | `build_id.py` and `ls` of the install and save folders, 2026-10-20. |

## B1 on Linux

Measured 2026-11-18 with `tools/build_id.py`, on a Linux PC's Steam install (Flatpak Steam,
`~/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/Zexion`), the same
Steam build as B1. Zexion on Steam ships a Linux build of its own, which Steam installs on Linux
unless Proton is forced (Steam's default mapping read on the test PC, assumed elsewhere: the
Status below; `../DEVELOPING.md`, "Platforms").

- Zexion (Linux) SHA-256: `cd64cd9ec469b4f1c006ba381b5b1223fd9b47b51b8c8308adc5520d112670e7`
- Size: 3,156,984 bytes
- GNU build id: `4c4416eed9e8a1fa1b373ae3b1badec33510fc90`
- Machine: x86-64; type: EXEC (fixed addresses); symbol table: kept
- Libraries beside the binary: libGLEW.so.2.1, libSDL2-2.0.so.0, libSDL2_image-2.0.so.0,
  libfmod.so.13, libfreetype.so.6.20.2, libsteam_api.so, libz.so.1.3.1
- Steam build id: 23943567
- Steam depots installed: 3392511 (the data files) and 3392513 (the binary and its libraries),
  from the app manifest. The Windows exe's depot was not installed.
- Data files: all nine (`RandoCells`, `MapData`, `Objects`, `AreaEvents`, `Enemies`, `Flags`,
  `Text`, `Bosses`, `Missiles`) have B1's fingerprints above (the first 16 hex digits of their
  SHA-256).

| Field | |
|---|---|
| Value | **The same game as B1, built for Linux.** The data files are B1's (their fingerprints above), from depot 3392511 (that the Windows install takes the same depot is assumed: its depots were not read), and Steam's build id is B1's. The binary is a position-dependent executable (ELF `ET_EXEC`): its four `LOAD` segments go at their link addresses from `0x400000`, so the game's globals are at the same address on every run, with no ASLR for them (the libraries and the heap still move): in the game, its `.rodata` read back at its link address (`linux.md`, "Read from the running game"). It keeps its symbol table (5,480 `.symtab` symbols, 450 dynamic): the game's globals and functions have their source names (`gGameState`, `gSaveGames`, `gCurrentRando`). Built by GCC 9.4.0 (Ubuntu 20.04's, from `.comment`). It finds its libraries beside itself (`RUNPATH` `$ORIGIN`) and imports SDL2's `SDL_GL_SwapWindow` and `SDL_GetPrefPath` by name. Its save folder holds `Save Game N.sav` files of the Windows build's sizes, read by the Windows build's layout (`tools/save_lab.py slots`). |
| | **Sizes that agree with what was measured on Windows** (by symbol size; each correspondence since shown by disassembly, `linux.md`, "B1's lookup: targets"): `gSaveGames` is 30 × 37,896 bytes, and 37,896 (`0x9408`) is the Windows slot block (`memory.md`, "Save data lives in Zexion.exe's static data"); `gRandoScreenCells` is 247,860 bytes, `Files/RandoCells`' size; `gSavedRandos` is 30 × 2,312 bytes, `gCurrentRando`'s size; `gCurrentSaveGame` is 4 bytes. |
| | **The runtime Steam runs it in.** On the test PC (Flatpak Steam), Steam's `logs/compat_log.txt` maps app 3392510 to `SteamLinuxRuntime_sniper` (Steam Linux Runtime 3.0) at priority 90, as a "non-user mapping": Steam's own choice, not one made in the game's Properties, so there Steam runs this build in sniper by default, not under Proton. Sniper's glibc is 2.31, which a newer host glibc may stand in for (assumed for native Steam and the Steam Deck; under Flatpak's Steam the game ran on the Flatpak runtime's 2.44): `native/README.md`, "Its own runtime", where a release's Linux helper is built for 2.31: CI's build of it loaded and ran in the game on the test PC's Flatpak Steam, on the Flatpak runtime's glibc (2026-11-20). |
| Status | measured (fingerprint, ELF type and segments, symbols, compiler string, imports, data files equal to B1's, the save folder's slots, read with `tools/save_lab.py slots`, 2026-11-18; the default runtime mapping, on the test PC's Flatpak Steam, 2026-11-20); measured in the game (that it runs at its link addresses, 2026-11-18); working in game (that this build runs on a Steam Deck: the Linux helper served the client there on 2026-12-05, the owner's report, and 2.0.0's helper serves only once the game's GNU build id is B1's, so the build id is inferred from its code, `start` in `native/linux/src/helper.cpp` at that release, not read: `linux.md`, "Seen on a Steam Deck, 2026-12-05 (the 2.0.0 test build)"); assumed (that the Linux build's state matches the Windows build's layout in the fields `linux.md` does not name: those it names were checked one by one; that Steam runs this build by default with native Steam and on a Steam Deck too, from the store's platform list and a Deck's Properties showing "Steam Linux Runtime 3.0", 2026-11-16, not recorded here) |
| Method | `tools/build_id.py` on the install; `readelf -h -l -d -p .comment` and `nm` on a copy in `lab/linux-b1/`; `sha256sum` of the data files; the app manifest's `InstalledDepots`; `tools/save_lab.py slots`; Steam's `logs/compat_log.txt` (the runtime mapping) |
| Build | B1 (Linux) |
| Evidence | Output read on screen, 2026-11-18. The save folder: `~/.var/app/com.valvesoftware.Steam/.local/share/Gallant Leaf/Zexion` (Flatpak Steam keeps its home there), with slots 1 to 30 synced by Steam Cloud from the Windows PC's saves. The runtime mapping: read from Steam's `logs/compat_log.txt` on the test PC by the research agent, 2026-11-20 (not kept). No evidence is recorded for the native Steam and Steam Deck claim in the Status: the store's platform list and the reading of a Deck's Properties (2026-11-16) were not saved, so it stays assumed. The Steam Deck run of 2026-12-05: the owner's report, recorded in `linux.md`, "Seen on a Steam Deck, 2026-12-05 (the 2.0.0 test build)". |

## B2

**Seen, not supported.** Zexion 1.21 ("Version numbers", above). No release of the mod works
with it: the client
refuses a build it does not know, and the helper hooks nothing in one
([`new-build.md`](new-build.md); neither seen in the game on this build). Of that page's
checklist, only the fingerprint, the data copies and a count of the patterns are done, for the
Windows build.

Measured 2026-12-11 with `tools/build_id.py`, on the owner's Steam install after it updated that
day.

- Zexion.exe SHA-256: `b190ac719dd20660bcd322fd148605637d527bf0689d782bb383200f2d2af868`
- Size: 3,399,680 bytes
- PE timestamp: 2026-12-10 23:41:39 UTC
- Machine: x64; DllCharacteristics: HighEntropyVA, DynamicBase (ASLR), NX
- DLLs beside the exe: SDL3.dll, SDL3_image.dll, fmod.dll, freetype.dll, glew32.dll,
  steam_api64.dll, zlib.dll, and the mod's version.dll and zexion_ap.dll, left in the folder
- Steam build id: 27302775
- Data files (SHA-256, first 16 hex):
  - `Files/RandoCells`: `9eacb281df8fa6cd` (247,860 bytes), changed from B1
  - `Files/MapData`: `33b542db1c92d053` (4,590,805 bytes), changed
  - `Files/Objects`: `72ea406ad4ff9b37` (6,128 bytes), B1's
  - `Files/AreaEvents`: `44e373e887bd3322` (152,802 bytes), changed
  - `Files/Enemies`: `e2c466ad1d202ed6` (2,708,184 bytes), changed
  - `Files/Flags`: `e9882b596fc69a59` (8 bytes), B1's
  - `Files/Text`: `3442d8f6cb10b07e` (118,074 bytes), changed
  - `Files/Bosses`: `81e3fc7da4259f32` (1,177,374 bytes), changed
  - `Files/Missiles`: `491a6a6bc3063adf` (478,804 bytes), changed
- `Palettes`, `Sprites` and `Sprites.png`, which `build_id.py` does not fingerprint: all three
  differ from B1's copies.

| Field | |
|---|---|
| Value | **No byte pattern matches.** None of the 253 patterns of the 97 targets (B1's, as `client/patterns.py` then had them) matches even once in this exe's `.text`, which is 3,076,459 bytes (B1's is 2,129,889). In B1's exe copy all 253 match once each. |
| | **The patch notes** list: a port from SDL2 to SDL3; custom sprites in the randomizer; Steam Workshop sprites and translations; Traditional Chinese; randomizer logic changes (the bottom of the central Guardia tower with just the Gravity harness is now in logic, and "various other" logic fixes); a new randomizer option, "Scavenger Mode"; new map pings; saved color sets. |
| | **The Linux build** is not yet fingerprinted or checked. |
| Status | measured (the fingerprint, DLLs, data file hashes and pattern counts); assumed (what the patch notes list: the developer's account, of which only SDL3 was seen here, as DLL names); open (the Linux build) |
| Method | `tools/build_id.py`; `sha256sum` of `Palettes`, `Sprites` and `Sprites.png`; each pattern compiled by `client/game.py`'s `compile_pattern` and counted over `.text` of both exe copies; the developer (patch notes) |
| Build | B2; B1 for the comparisons |
| Evidence | Output read on screen, 2026-12-11. Copies in `lab/data/b190ac719dd2/` and `lab/data/6d8a94bd4d64/`. The patch notes, 2026-12-11 (not saved). |

## B3

**Seen, not supported.** Zexion 1.21 after a hotfix (it followed B2 the next day, and still
reads 1.21: "Version numbers", above). Looked at offline only, on 2026-12-18; nothing ran in the
game.

- Zexion.exe SHA-256: `7ce88aa1cbba4b554f1797cd8a4b34c37b0b3a043e2d5062d1082d3efc714ccd`
- Size: 3,400,192 bytes
- PE timestamp: 2026-12-11 18:54:12 UTC
- Machine: x64; DllCharacteristics: HighEntropyVA, DynamicBase (ASLR), NX
- DLLs beside the exe: B2's
- Steam build id: 27326308
- Data files: B2's (the nine but `Flags`, which was not copied, have B2's fingerprints above, and
  so do `Palettes`, `Sprites` and `Sprites.png`).

| Field | |
|---|---|
| Value | **B2's data, a different compile of the code, not optimized.** 628,682 instructions against B1's 454,638, `mov [rsp+..]` 20.1% of the stream against 3.7%, and 128 of B1's 2,795 functions have an identical mnemonic sequence. All 253 patterns (B1's, as `client/patterns.py` then had them) match 0 times. |
| Status | measured offline (fingerprint, data hashes, instruction counts, pattern counts) |
| Method | `sha256sum` and the PE header of the exe and data copies; capstone over `.text`; each pattern compiled as the client does and counted |
| Build | B3 |
| Evidence | Copies in `lab/data/7ce88aa1cbba/`; the fresh Easy, Standard and OHKO saves the world's preset data is made from, `lab/backups/20261218-183102/` (slots 7 to 9), 2026-12-18. |

## B4

**The sources' build; no release supports it yet.** Zexion 1.22
("Version numbers", above). `worlds/zexion/data.py` and `logic.py` are B4's, and so are
the client's and the Windows helper's known build and patterns ([`memory.md`](memory.md),
"Lookup: targets"). Looked at offline on 2026-12-31, and first run in the game the same day
("B4 in the game", below).

- Zexion.exe SHA-256: `ddf529305701ef3f90c9aeeaf02ee46676841202f7800c5853e6f7da79a9afdc`
- Size: 2,874,880 bytes
- PE timestamp: 2026-12-31 02:58:07 UTC
- Machine: x64; DllCharacteristics: HighEntropyVA, DynamicBase (ASLR), NX
- DLLs beside the exe: B2's names
- Steam build id: 27802344
- Data files (SHA-256, first 16 hex):
  - `Files/RandoCells`: `0046e6cdbac5fd47` (247,860 bytes), changed from B3
  - `Files/MapData`: `2aa58faef4f520cb` (4,590,805 bytes), changed from B3 by two bytes
  - `Files/Objects`: B1's. `Files/AreaEvents`, `Enemies`, `Text`, `Bosses`, `Missiles`: B2's.
    `Files/Flags` was not copied.
  - `Palettes`: `cd8b0874e540e2fa` (85,838 bytes), changed; `Sprites` and `Sprites.png`: B2's.

| Field | |
|---|---|
| Value | **Optimized again.** All 97 targets of `client/patterns.py` were located offline at their B4 addresses. Of B1's patterns, only 10 targets kept them all (50 more kept at least one; 37 needed new ones): replaced for B4, so that each target's match once ([`memory.md`](memory.md), "Pattern sources on B4"). |
| | **Against B1, the data the world reads:** `RandoCells` differs in 31 records ([`randocells.md`](randocells.md), "1.22 (B4) against B1"). In `MapData`'s 2,916 cell records, the item bytes, the objects of every cell, and the records of the 34 start candidates are B1's; ten cells' records differ, none a location or a start room. `Text` only gained strings (small labels 448 to 480, among them 459, "SCAVENGER MODE"), so the indexes the mod uses are unchanged. The three mode presets' rows in the exe are byte for byte B1's. |
| Status | measured offline (fingerprint, data hashes, record comparisons, target locations and pattern counts, preset rows) |
| Method | `sha256sum` and the PE header of the copies; byte comparison of `RandoCells` and `MapData` record by record; `gen_world_data.py`'s preset rows, read from the exe copies; the targets located by function alignment and reference voting against B1's |
| Build | B4; B1 for the comparisons |
| Evidence | Copies in `lab/data/ddf529305701/`, `lab/data/6d8a94bd4d64/`; the scoping scripts and notes in `lab/v3/` (local), 2026-12-31. |

## B4 in the game

The first run in the game on B4, 2026-12-31. The second, on 2027-01-01, is below it.

| Field | |
|---|---|
| Value | **The run.** The owner at the PC, with CI's build of `develop` at 0ff14f1 (which still called itself 2.0.0) and the client from the source at the same commit. No crash and no client error was reported, and no item was doubled or lost. |
| | **Seen: the start.** With no client, the proxy loaded the helper, which found its addresses by its own scan (`tools/helper.py status`: `build=B4 hooked=1 configured=1 scan=ok addresses=scan title=1`, 165 frames a second), and the title screen showed its three lines. `tools/check_patterns.py --live` resolved all 97 targets that build had. |
| | **Seen: an AP save and seed.** The file select's AP logo and disk counts; the pause screen's OS Install Disk row and picture; EQUIPMENT's OS INSTALL DISK entry; the ASSIST menu locked, and open in a seed that allows it. New AP games in two slots, one seed with Random Start. Checks, each sent once; received items and their popups, each once; other players' items marked collected (in a new save of a seed already played, and one checked from the server); an Intel Chip's hint; a save loaded again with nothing doubled; the client leaving and coming back. |
| | **Seen: the rest.** Both traps with AILMENTS at NORMAL, REDUCED and IMMUNE, each lasting as long as at NORMAL. With a custom sprite (Nyatu), the logo, popup icon and disk picture drawn right; a sprite changed in game was lost at the next save or teleport, with the mod off too, so that is the game's own (`memory.md`, "The player's sprite"). An AP ending on the OS Install Disks goal: RETURN HOME WITH THE DISKS?, the client sending the goal, the mod's note on the Feats screen, and `GameUnlocks.sav` byte for byte as before. Two yellow pings on the map, at the places `worlds/zexion/logic.py` reaches only with Safety ignored. |
| | **Seen: Scavenger Mode** (a second seed): what refills ammunition, [`randocells.md`](randocells.md), "What refills ammunition with Scavenger Mode". |
| | **Not covered:** a plain randomizer ending still earning its Feats; a core-goal ending; DeathLink; translations; the passage at X6 Y23 (code 69, tier 16); the item at X47 Y44; refill stations; the refill on a received X-Missile or Javelin Missiles (added after the run); Scrap Energy and Scrap Chunk; TELEPORT back to the start; Linux. Whether a Steam achievement popped was not stated. The two targets added later that day (`sprite_loadout`, `sprite_random`) and the Player Sprite option had not run (they did in the second run). |
| Status | working in game (2026-12-31, B4), for what is named as seen |
| Method | the owner's play and reports; `tools/helper.py status` and `tools/check_patterns.py --live` (read only); reads of the running game and of the save files by the session that ran the test |
| Build | B4; the mod: CI run 53044973632's build of `develop` at 0ff14f1 (`zexion_ap.dll` SHA-256 `f1b99a87c6b9…`, `version.dll` `532f607eeea6…`) |
| Evidence | 2026-12-31: `lab/v3/live/` (local): the notes, checklist, logs and scripts; the save folder's backups `lab/backups/20261231-195016` (before) and `20261231-204410` (before the ending); `GameUnlocks.sav` SHA-256 `8fec8a69dffc…` before and after the ending. |

The second run, 2027-01-01, on the Player Sprite option and the refills added after the first.

| Field | |
|---|---|
| Value | **The run.** The owner at the PC, with CI's build of `develop` at caa5598 (3.0.0) and the client from the source at the same commit. No client error was logged. |
| | **Seen: the sprite.** `player_sprite` as `Nyatu`, as `Hunter X`, as the Workshop sprite `GameBoy`, as a name no sprite has (the client warned) and not set: every new save started with the sprite asked for, the standard character for the last two. Nyatu, the Workshop sprite and both standard starts were still there after a save was loaded again (Hunter X after a load: not noted). The save held `Nyatu` for Nyatu, `DEFAULT` for the standard character, and `0x0A` then the item's id, little-endian, for the Workshop sprite. |
| | **Seen: the sprite's colors were wrong.** A new Hunter X save was drawn in Natu's colors (the owner's report; the loadout held Hunter X's own, which nothing drew with). Seen on Hunter X only: the owner thinks Nyatu had them too, and GameBoy's colors, as far as seen the standard ones, could not show it. The mod wrote the name alone, not the colors (`memory.md`, "The player's sprite"). Picking a sprite in CHANGE SPRITE set its colors, which stayed after a save. The mod has set them since (seen in the third run, below). CHANGE SPRITE's random choice did not stay on (the owner's report: the game's own fault), so a new game with it on was not tried. |
| | **Seen: the refills of received weapons.** In a normal seed, received X-Missile and Javelin Missiles each took the missiles from 0/3 to 3/3 (the X-Missile's bomb refill there was not tried). In Scavenger Mode, X-Missile took 0/7 missiles and 0/1 bombs to 5/7 and 1/1, and Javelin Missiles took 0/7 missiles to 3/7 with the bombs unchanged. One rise from 1/3 to 3/3 in a normal seed is not explained. It was not the mod's refill, which comes as a weapon's byte goes from 0 to 1, and neither changed; the owner takes it for a quit without saving, which a check then showed does put the saved count back. |
| | **Seen: also.** TELEPORT to the start in a save whose seed starts in a chosen room works. |
| | **Not covered:** whether a broken missile block stays broken after a save (seen in the third run, below); refill stations; the passage at X6 Y23 and the item at X47 Y44; a plain randomizer ending's Feats; a core-goal ending; Linux. |
| Status | working in game (2027-01-01, B4), for what is named as seen; the colors measured wrong |
| Method | the owner's play and reports; reads of the running game, of the client's logs and of the save files by the session that ran the test |
| Build | B4; the mod: CI run 53087231280's build of `develop` at caa5598 (`zexion_ap.dll` SHA-256 `f76344b9f258…`, `version.dll` `7552db265cd7…`) |
| Evidence | 2027-01-01: `lab/v3/live2/` (local): the notes, checklist, logs and scripts; the save folder's backup `lab/backups/20270101-001939` (before). |

The third run, 2027-01-01, on the colors a new save's sprite starts in.

| Field | |
|---|---|
| Value | **The run.** The owner at the PC, with CI's build of f5935c6 (3.0.0) and the client from the source at the same commit. No error in the three client logs; asked, the owner reported no freeze or flicker at the start of a new save. |
| | **Seen: a named sprite's colors.** New saves with `player_sprite` as `Nyatu` and as `Hunter X` each started in the sprite's own colors: the saved preference and the save's 16 bytes (file `0x92E3`) both held its `coloring.txt`'s. Both looked the same after a save and a load from the title, CHANGE SPRITE not opened. |
| | **Seen: the default look**, right after the Hunter X save: as the new game started, the preference went from Hunter X's colors to the standard 16, and the save holds the standard 16. That save was not loaded again. The owner's stored Natu colors are the standard ones, so the preference the helper puts back holds the same bytes: that it is put back was not seen. |
| | **Seen: older saves.** Two of the owner's older saves looked as they were left. Against the backup made before the run, only the test slot and the two preferences files changed; `ColorLoadouts.sav` did not. |
| | **Seen: Scavenger Mode.** With the X-Missile, a save topped 0/7 missiles and 0/1 bombs up to 5/7 and 1/1. A missile block broken with one missile near X41 Y19 was still broken after a save and a load from the title. |
| | **Not covered:** a player's own Natu colors kept after a default start; a sprite with a missing or broken picture or bad colors; a new game with no client; refill stations; the passage at X6 Y23 and the item at X47 Y44; a plain randomizer ending's Feats; a core-goal ending; Linux. |
| Status | working in game (2027-01-01, B4), for what is named as seen |
| Method | the owner's play and reports; reads of the running game, of the client's logs and of the save files by the session that ran the test |
| Build | B4; the mod: CI run 53101793931's build of f5935c6 (`zexion_ap.dll` SHA-256 `93b466616f6c…`, `version.dll` `10aa0cdd38d6…`) |
| Evidence | 2027-01-01: `lab/v3/live3/` (local): the notes, checklist, logs and scripts; the save folder's backup `lab/backups/20270101-090916` (before). |

## B4 on Linux

**The sources' Linux build; no release supports it yet.** Zexion 1.22 (`VERSION 1.22` in the
binary). The Linux helper and the client know this build alone: 1.20's Linux build ("B1 on Linux")
was supported up to Zexion AP 2.0.0. Looked at offline on 2027-01-01: **nothing has run in the
game**.

- Zexion (Linux) SHA-256: `9bd413a277311dc6542f32487c4166863a441acdc4a5e2ae6b1c6740a3d8bba6`
- Size: 3,263,680 bytes
- GNU build id: `279aad225e9c6a4896d97d4ebccfd47f0515abd9`
- Machine: x86-64; type: EXEC (fixed addresses); symbol table: kept
- Libraries beside the binary: libGLEW.so.2.1, libSDL3.so.0, libSDL3_image.so.0, libfmod.so.13,
  libfreetype.so.6.20.2, libsteam_api.so, libz.so.1.3.1
- Steam build id: 27802344 (Windows B4's)
- Steam depots in the app manifest: 3392511 and 3392513, as "B1 on Linux"
- Data files: `RandoCells`, `MapData`, `Objects`, `AreaEvents`, `Enemies`, `Text`, `Bosses`,
  `Missiles`, `Palettes`, `Sprites` and `Sprites.png` have Windows B4's fingerprints; `Flags`
  (not copied from Windows B4, so not compared) is `cfde07e65e661bc9`, not the fingerprint B1 and B2 recorded; `build_id.py` is the only thing here that reads it.

| Field | |
|---|---|
| Value | **Windows B4's game, built for Linux.** The same Steam build id, and every data file compared is byte for byte Windows B4's (`Flags` was not compared), so the world's data and logic are this build's too. A position-dependent executable (ELF `ET_EXEC`) that keeps its symbol table, built by GCC 9.4.0 (Ubuntu 20.04's, from `.comment`), unoptimized as B1's. It is on SDL3: it names `libSDL3.so.0` and `libSDL3_image.so.0`, and its reference to `SDL_GL_SwapWindow` is versioned (`SDL3_0.0.0`). What changed against B1's Linux build for the helper and the client: [`linux.md`](linux.md), "Linux 1.22". |
| Status | measured offline (fingerprint, symbols, imports and symbol versions, compiler string, data hashes, app manifest); open (that it runs, and anything in it) |
| Method | `sha256sum` of the binary and the data files of the owner's copy and of `lab/data/ddf529305701/`; `client/elf.py` over a copy in `lab/data/9bd413a27731/` (build id, sections, symbols, versions); the app manifest in the copy's `steamapps/` |
| Build | B4 (Linux); B4 (Windows) and B1 (Linux) for the comparisons |
| Evidence | Output read on screen, 2027-01-01. The copy was provided by the owner, from a Linux install. |

## Older builds

Before the experiments of 2026-10-20, the test machine's save files were written by older
builds: slots 3 to 30 on 2025-12-19, slots 1 and 2 on 2026-06-13. Which builds is not known.
Slots 27 to 30 have since held lab saves written by B1.
