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

## B1's version number

| Field | |
|---|---|
| Value | B1 is Zexion 1.20, by the developer's numbering (for the Linux build, by the same Steam build id: assumed). |
| Status | assumed: inferred from the title of the 1.21 patch notes, "VERSION 1.20 -> VERSION 1.21", and from B1 being the build in use until 1.21 arrived on 2026-12-11 (the owner's install). The number was not read from the game or its files. |
| Method | assumption, from the developer's patch notes and the owner's install |
| Build | B1 |
| Evidence | The patch notes' title, 2026-12-11 (the notes are not saved). The build that followed: "B2", below. |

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
| | **Sizes that agree with what was measured on Windows** (by symbol size; each correspondence since shown by disassembly, `linux.md`, "Lookup: targets"): `gSaveGames` is 30 × 37,896 bytes, and 37,896 (`0x9408`) is the Windows slot block (`memory.md`, "Save data lives in Zexion.exe's static data"); `gRandoScreenCells` is 247,860 bytes, `Files/RandoCells`' size; `gSavedRandos` is 30 × 2,312 bytes, `gCurrentRando`'s size; `gCurrentSaveGame` is 4 bytes. |
| | **The runtime Steam runs it in.** On the test PC (Flatpak Steam), Steam's `logs/compat_log.txt` maps app 3392510 to `SteamLinuxRuntime_sniper` (Steam Linux Runtime 3.0) at priority 90, as a "non-user mapping": Steam's own choice, not one made in the game's Properties, so there Steam runs this build in sniper by default, not under Proton. Sniper's glibc is 2.31, which a newer host glibc may stand in for (assumed for native Steam and the Steam Deck; under Flatpak's Steam the game ran on the Flatpak runtime's 2.44): `native/README.md`, "Its own runtime", where a release's Linux helper is built for 2.31: CI's build of it loaded and ran in the game on the test PC's Flatpak Steam, on the Flatpak runtime's glibc (2026-11-20). |
| Status | measured (fingerprint, ELF type and segments, symbols, compiler string, imports, data files equal to B1's, the save folder's slots, read with `tools/save_lab.py slots`, 2026-11-18; the default runtime mapping, on the test PC's Flatpak Steam, 2026-11-20); measured in the game (that it runs at its link addresses, 2026-11-18); working in game (that this build runs on a Steam Deck: the Linux helper served the client there on 2026-12-05, the owner's report, and it serves only once the game's GNU build id is B1's, so the build id is inferred from the code, `start` in `native/linux/src/helper.cpp`, not read: `linux.md`, "Seen on a Steam Deck, 2026-12-05 (the 2.0.0 test build)"); assumed (that the Linux build's state matches the Windows build's layout in the fields `linux.md` does not name: those it names were checked one by one; that Steam runs this build by default with native Steam and on a Steam Deck too, from the store's platform list and a Deck's Properties showing "Steam Linux Runtime 3.0", 2026-11-16, not recorded here) |
| Method | `tools/build_id.py` on the install; `readelf -h -l -d -p .comment` and `nm` on a copy in `lab/linux-b1/`; `sha256sum` of the data files; the app manifest's `InstalledDepots`; `tools/save_lab.py slots`; Steam's `logs/compat_log.txt` (the runtime mapping) |
| Build | B1 (Linux) |
| Evidence | Output read on screen, 2026-11-18. The save folder: `~/.var/app/com.valvesoftware.Steam/.local/share/Gallant Leaf/Zexion` (Flatpak Steam keeps its home there), with slots 1 to 30 synced by Steam Cloud from the Windows PC's saves. The runtime mapping: read from Steam's `logs/compat_log.txt` on the test PC by the research agent, 2026-11-20 (not kept). No evidence is recorded for the native Steam and Steam Deck claim in the Status: the store's platform list and the reading of a Deck's Properties (2026-11-16) were not saved, so it stays assumed. The Steam Deck run of 2026-12-05: the owner's report, recorded in `linux.md`, "Seen on a Steam Deck, 2026-12-05 (the 2.0.0 test build)". |

## B2

**Seen, not supported.** Zexion 1.21, by the developer's numbering (assumed: inferred from the
patch notes' title, not read from the game). No release of the mod works with it: the client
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
| Value | **No byte pattern matches.** None of the 253 patterns of the 97 targets in `client/patterns.py` matches even once in this exe's `.text`, which is 3,076,459 bytes (B1's is 2,129,889). In B1's exe copy all 253 match once each. |
| | **The patch notes** list: a port from SDL2 to SDL3; custom sprites in the randomizer; Steam Workshop sprites and translations; Traditional Chinese; randomizer logic changes (the bottom of the central Guardia tower with just the Gravity harness is now in logic, and "various other" logic fixes); a new randomizer option, "Scavenger Mode"; new map pings; saved color sets. |
| | **The Linux build** is not yet fingerprinted or checked. |
| Status | measured (the fingerprint, DLLs, data file hashes and pattern counts); assumed (what the patch notes list: the developer's account, of which only SDL3 was seen here, as DLL names; and that this exe is 1.21, inferred from the notes' title and its arriving with that update, not read from the game); open (the Linux build) |
| Method | `tools/build_id.py`; `sha256sum` of `Palettes`, `Sprites` and `Sprites.png`; each pattern compiled by `client/game.py`'s `compile_pattern` and counted over `.text` of both exe copies; the developer (patch notes) |
| Build | B2; B1 for the comparisons |
| Evidence | Output read on screen, 2026-12-11. Copies in `lab/data/b190ac719dd2/` and `lab/data/6d8a94bd4d64/`. The patch notes, 2026-12-11 (not saved). |

## Older builds

Before the experiments of 2026-10-20, the test machine's save files were written by older
builds: slots 3 to 30 on 2025-12-19, slots 1 and 2 on 2026-06-13. Which builds is not known.
Slots 27 to 30 have since held lab saves written by B1.
