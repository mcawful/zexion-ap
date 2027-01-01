# Working in zexion-ap

Archipelago (AP) multiworld support for **Zexion** (Gallant Leaf, Steam app 3392510), a native
x64 exe on SDL2 (SDL3 from 1.21) and FMOD with no modding API (it also has a Linux build, which
the mod supports too: [`docs/re/linux.md`](docs/re/linux.md)): its mod folders are for sprites
and translations only, and build B1 does not read the sprite ones
([`docs/re/builds.md`](docs/re/builds.md)).
Everything here comes from reverse engineering, hence the evidence rules below.

**Status:** the released mod has been played on build B1 (Zexion 1.20) and supports it alone; the
game is now 1.22. 3.0.0, for 1.22 only, is in progress and unreleased: on `develop` the world's
data and logic, and the client's and both helpers' known build, are 1.22's (B4), with Scavenger
Mode as a Custom option. The client's and the Windows helper's byte patterns are B4's, the Windows
helper hooks `SDL3.dll`, and its code patches are in B4's bytes
([`docs/re/memory.md`](docs/re/memory.md), "The helper's patches on B4"). B4 was first played on
Windows on 2026-12-31, and again on 2027-01-01: what those runs covered and what they did not is
in [`docs/re/builds.md`](docs/re/builds.md), "B4 in the game". The rest on B4 was read offline,
and **nothing has run on Linux B4** (the binary and stand-in tests only:
[`docs/re/linux.md`](docs/re/linux.md), "Linux 1.22").
Releases (the version: "Releases and versions") are
published from `main` on GitHub's
[Releases page](https://github.com/mcawful/zexion-ap/releases); the version in the repo is
`world_version` in `worlds/zexion/archipelago.json` (3.0.0, unreleased; the last release is
2.0.0). 1.2.0 (2026-11-16) was the Windows-only
mod; 2.0.0, released 2026-12-05, added Linux and the Steam Deck, the Windows helper's own scan,
the seed copies for Steam Cloud, the Linux helper's self-configure and an archive for each system,
each with what has run in the game (2.0.0's test build on a Steam Deck, 2026-12-05; Windows on a
fresh PC not yet): [`docs/DEVELOPING.md`](docs/DEVELOPING.md), "Status".

Where things are:

- How the pieces fit, the terms, what each feature does:
  [`docs/DEVELOPING.md`](docs/DEVELOPING.md).
- The in-game helper: [`native/README.md`](native/README.md).
- What has been measured, and how: [`docs/re/README.md`](docs/re/README.md).
- When the game is patched: [`docs/re/new-build.md`](docs/re/new-build.md).
- The long ones (`docs/re/memory.md`, `save-format.md`, `randocells.md`, `locations.md`,
  `linux.md` and `native/README.md`) are read by section, not whole: search for `^##` to find the
  heading (`native/README.md`'s sections are `###`; memory.md's "Lookup: targets" maps each target
  to its heading; linux.md's "Lookup: targets" gives each symbol and offset, with what 1.22
  changed in "Linux 1.22", and "B1's lookup: targets" names the section of each of 1.20's rows),
  then read just that range. memory.md alone is tens of thousands of tokens.

## Rules

- **Measured vs. assumed.** Every fact in `docs/re/` (offsets, patterns, formats, item and flag
  IDs) says how it was established and on which build, as
  [`docs/re/README.md`](docs/re/README.md) defines. An assumption is labeled as one until
  measured. Nothing is "working in game" until it has run in the real game, with the date and
  build recorded.
- **No hard-coded addresses.** ASLR is on and the game is still patched. Live addresses come
  only from byte patterns checked to match exactly once: the client's, and the Windows helper's own
  scan of the game with the same patterns (`client/patterns.py`, generated into
  `native/src/findaddr_patterns.h` by `tools/gen_native_patterns.py`: never typed twice, never an
  address in it). Struct offsets, and per-build offsets
  into an exe copy read offline, are allowed when `docs/re/memory.md` records them for that
  build. `Target.rvas` in `client/patterns.py` is for checks only. The Linux build is a
  fixed-address executable that keeps its symbol table (`docs/re/builds.md`, "B4 on Linux"):
  there, live addresses come from that table, by name, once the binary's GNU build id matches a
  known build, plus offsets `docs/re/linux.md` records for that build; an address read from the
  table is never written into code (the owner's decision, 2026-11-18), except `LinuxTarget.b4`
  in `client/linux_targets.py`, which is for checks only, as `Target.rvas` is: tests compare the
  resolved addresses with it and nothing live uses it.
- **The game install and the real save folder are read-only to us.** Hooks block direct writes
  ("Repo tooling"). Save experiments work on copies in `lab/` through `tools/save_lab.py`; only
  its `install` (an empty slot, after a verified backup) and `restore` write the save folder. The
  client never writes it. The one exception is the helpers' own seed copies (owner's decision,
  2026-11-20): the Windows helper and the Linux helper write `ZexionAP-seed-<NAME>.sav` there, so
  Steam Cloud carries a seed's file with the saves to another machine. They write only a name
  that starts with `ZexionAP-seed-` and ends in `.sav`, never a `Save Game`, `GameUnlocks` or
  `Preferences` file or any other the game uses, delete nothing there but their own `.sav.tmp`
  after a write that failed, and never open a save file. Which seeds, when, how and the cap of 30: [`docs/DEVELOPING.md`](docs/DEVELOPING.md),
  "How it fits together" ("The seed copies in the save folder"), and `native/README.md`, "Seed
  files in the save folder". The client and Claude never write the save folder, and the tools only
  through `save_lab.py install` and `restore`. The write guard stays as it is for Claude's own
  tool calls. Tests never write the real folders: they use fakes (a test's own folder,
  `ZEXION_SAVE_DIR` for the Python tools); the helper built for tests, and the test-only core
  every test program links, take only folders inside the temporary folder and refuse any other
  write (`ZAP_TEST_BUILD`, `ZAP_TEST_SAVE_DIR`), and a canary in CTest and pytest fails a run that
  changes the real folders (`native/README.md`, "Seed files in the save folder", "Test builds").
  The same hooks block writes to the mod's offline files,
  `%LOCALAPPDATA%\ZexionAP` (the seed list, labels and disk counts; on Linux the seeds' files and
  the helper's socket token, in `$XDG_DATA_HOME/ZexionAP`, else `~/.local/share/ZexionAP`): only
  the helper writes them, and they change what the mod does with no client running.
- **Ask first, every time,** before anything that changes the running game or the saves:
  `grant.py set`, `memscan.py write`, `helper.py load` and `unload`, a client run (it may load
  the helper, and with or without it writes the game's map: "The client"), the client's
  `/reload_mod`, and `save_lab.py install` and `restore`. Grants and memory writes go only
  into a lab slot; grants only while the player stands still in play. Loading the helper
  (`helper.py load`), starting the game with the mod, and a client run also make the helper write
  seed copies into the real save folder for the saves there (see above), which Steam uploads
  (seen between two Windows PCs, 2026-11-20, B1 inferred; not on Linux): ask first for those too.
- **Branches and releases.** `main` holds released code; `develop` holds code ready for the next
  release. Work on a short-lived topic branch cut from `develop`, merged into `develop` by pull
  request, then deleted. `develop` and `main` take changes only through pull requests with every CI
  check passing. **Only the owner merges `develop` into `main` (with a merge commit, the only method
  `main` allows); Claude never merges into `main`.** That merge starts the release: the Linux
  helper is built first, with a read-only token, and the release job then waits for the owner's
  approval in GitHub, each attempt (a re-run too), before it builds the Windows helper or tags or
  publishes anything. Before opening the pull request into `main`, raise the version ("Releases
  and versions"). The flow:
  [`docs/DEVELOPING.md`](docs/DEVELOPING.md), "Branches and releases".
- **This repo is public.** Never commit game files, exe or memory dumps, saves (real or
  patched), Steam account ids, or anything from `lab/` or `private/`. Facts go in `docs/re/`;
  the bytes they came from stay local.
- **Documentation describes the repo as it is.** A change that makes a doc line false fixes it
  in the same change; new behavior is described where its subject already lives. Skill and agent
  files count.
- **American English**, in prose and in names that read as prose (test names, log lines,
  errors).

## Setup

Windows, Linux or macOS, with git and uv. Commands here are for a POSIX shell: bash or zsh, Git
Bash on Windows (PowerShell differs only in `VAR=value command`). `.venv/Scripts/` is the venv's
folder on Windows; on Linux and macOS it is `.venv/bin/`, in every command in this file. The mod
supports the game's Windows and Linux builds. The Windows helper, `client/process.py` (the Windows
API) and the live tools `memscan.py` and `helper.py load` and `unload` are Windows-only. The
client also runs against the game's Linux build, which has a helper of its own that runs every
part of the Windows helper's but unloading and a new game's sprite (not yet), and so do `grant.py`,
`check_patterns.py --live` and `helper.py status`. What has run in the game there and what has not:
[`docs/DEVELOPING.md`](docs/DEVELOPING.md), "Platforms".

uv, either way: `python -m pip install --user uv`, then type `python -m uv` for `uv` below
(`--user` leaves it off `PATH`); or uv's own installer
([docs.astral.sh/uv](https://docs.astral.sh/uv/getting-started/installation/)), which puts `uv`
on `PATH`. On Linux and macOS the installer is the way: Debian's, Ubuntu's and Homebrew's
Pythons refuse `pip install --user`.

```sh
uv python install 3.13                # AP 0.6.8 refuses 3.14
uv venv --seed --python 3.13 .venv    # --seed: AP's updater uses pip
uv pip install --python .venv -r requirements-dev.txt
.venv/Scripts/python tools/ap_checkout.py   # AP at AP_VERSION into .ap/ (gitignored), with its
                                            # and the worlds' requirements; links worlds/zexion
```

## Checks

CI runs all four on every push to and pull request into `develop` or `main` (ruff and pytest on
Windows, Ubuntu and macOS; AP's world tests on Ubuntu), and the native builds below, the Linux
helper also built and tested in the Steam Runtime's SDK (`native-linux-runtime`, "Linux helper
(Steam Runtime)": it must load on glibc 2.31) and that build then checked as a release checks it
(`native-linux-runtime-check`, "Linux helper (Steam Runtime) loads": `tools/build_apworld.py
--check-linux-helper`, then `tests/test_native_linux.py` and
`tests/test_native_linux_init_order.py` against that build), and a dry run of the release's build
with it (`release-dry-run`, "release build, dry run", which keeps what it built as the
`release-dry-run` artifact for 7 days). A pull request into `main` also runs the release gate
(`.github/workflows/release-gate.yml`).
`/preflight` runs the four locally; the fourth needs `.ap/`.

```sh
.venv/Scripts/ruff format --check .
.venv/Scripts/ruff check .
.venv/Scripts/python -m pytest
cd .ap/Archipelago && AP_TEST_WORLDS=zexion ../../.venv/Scripts/python -m pytest test/general worlds/zexion/test
```

The helper, on Windows only (Visual Studio 2022 or later with its C++ tools, and CMake 3.20 or
later; CMake's default Visual Studio generator). CI's native job runs these, then
`tests/test_native.py`; what the tests cover: [`native/README.md`](native/README.md), "Building".

```sh
cmake -S native -B native/build -A x64
cmake --build native/build --config Release
ctest --test-dir native/build -C Release --output-on-failure
```

The Linux helper, on Linux (GCC or Clang, and CMake 3.20 or later:
`uv pip install --python .venv cmake`). CI's `native-linux` job runs these:

```sh
.venv/bin/cmake -S native -B native/build
.venv/bin/cmake --build native/build -j
.venv/bin/ctest --test-dir native/build --output-on-failure
.venv/bin/python -m pytest tests/test_native_linux.py tests/test_native_linux_init_order.py
```

Nothing in `tests/` needs the game, and CI never runs it.

## Running things

### The client

```sh
.venv/Scripts/python -m client.zexion_client --nogui --verbose archipelago://NAME@localhost:38281
```

- From source it needs `.ap/` with the world linked in (`ap_checkout.py`): AP's
  client looks up its game's data at startup. From the Launcher it uses the Launcher's AP.
  `ZEXION_AP_DIR` points it at another AP folder, and `ZEXION_SAVE_DIR` at another save
  folder to look for the player's own sprites in.
- `--verbose` also logs what it sets up in the game for the seed, and each marking below
  ("Marked collected in this save (...)"). `--keep-randomizer` leaves RANDOMIZER on the menu
  instead of offering ARCHIPELAGO.
- While this seed's save is in play it marks other players' items the server has as checked
  collected in the game's memory (the cell's item state and its map cell), with the helper or
  without: [`native/README.md`](native/README.md), "Other players' items", "Kept collected".
- On attaching it uses or loads the helper (which one: [`native/README.md`](native/README.md),
  "Getting in"; `ZEXION_DLL` names a build). Without a usable helper, items are written directly
  with no popup and no seed can be started. On Linux it attaches to the game's Linux build through
  the Linux helper (preloaded by the game's launch options) and runs that way, with the Windows
  helper's features but unloading and a new game's sprite; what the Linux helper does, and what has run in the game:
  [`docs/DEVELOPING.md`](docs/DEVELOPING.md), "Platforms". `/reload_mod` unloads it and loads it
  again a few seconds later (for a misbehaving mod; popups still queued are lost); on Linux, where
  the Linux helper stays for the game's run, it says to restart Zexion instead.
- While `zexion_ap.disabled` sits in the game's folder, neither the proxy nor the client loads
  the game folder's helper, and the client says so (its own build, `native/build` or
  `ZEXION_DLL`, still loads). On Linux a `zexion_ap.disabled` beside `libzexion_ap.so` turns the
  preloaded helper off, and the client then can't reach the game: it says only "Can't reach the
  running game", and its log that it found no helper in Zexion, asking whether `libzexion_ap.so`
  is in the game's launch options (the setup guide gives the relative `LD_PRELOAD="./libzexion_ap.so:$LD_PRELOAD"
  %command%`, with the full path as a fallback).

### Tools

Each tool's `--help` (its docstring) has the details. Only these tools and the client open the
game or save folders.

| Command (`.venv/Scripts/python tools/...`) | What | Changes the game? |
|---|---|---|
| `build_id.py` | which build is installed | no |
| `save_lab.py slots`, `backup`, `copy`, `diff`, `patch` | saves, on copies (`/save-lab`); `slots` lists a save deleted in the game as empty: it keeps its data, but the game marks it empty | no |
| `save_lab.py install`, `restore` | write the save folder, and refuse while the game runs; `install` fills an empty slot, a deleted save's too | **yes: ask** |
| `memscan.py find`, `snap`, `cmp`, `read`, `classify`, `record` | search live memory (`/find-address`) | no |
| `memscan.py write ADDR HEX --yes` | write live memory (logs to `lab/memscan.jsonl`) | **yes: ask** |
| `grant.py show`, `watch` | the live inventory by name | no |
| `grant.py set ITEM VALUE --expect N --yes` | grant by hand (inventory byte only; logs to `lab/grants.jsonl`) | **yes: ask** |
| `helper.py status` | is the helper loaded; its frame rate (on Linux, the Linux helper's, and whether the game's memory reads through it) | no |
| `helper.py load --yes`, `unload --yes` | load or unload the helper (logs to `lab/helper.jsonl`) | **yes: ask** |
| `check_patterns.py EXE` or `--live` | `client/patterns.py` against an exe copy or the running game | no |
| `game_data.py NAMES --exe` | copy game data into `lab/data/<exe-hash-12>/` | no |
| `make_pattern.py EXE RVA` | candidate byte patterns | no |
| `randocells.py SAVE --fresh` | reachable locations of a new seed | no |
| `gen_world_data.py [--backup FOLDER]` | regenerate `worlds/zexion/data.py` (the three modes' fresh saves come from a `lab/backups/` folder, `--backup`) | no |
| `gen_native_patterns.py [--check]` | regenerate `native/src/findaddr_patterns.h` from `client/patterns.py` (after any change to it) | no |
| `gen_sample_yamls.py` | regenerate `samples/` (needs `.ap/`) | no |
| `build_apworld.py` | a release into `dist/`: the apworld and an archive for each system | no |
| `release_check.py [--base REF] [--above TAG]` | the release version; fails unless above `TAG` and the version at git `REF`, and its notes are written | no |
| `release_notes.py [VERSION] [--previous TAG] [--notes FILE] [--out FILE]` | the release's message, to check before it is published | no |

The tools find the game through Steam's library list (on Windows, from the registry; on Linux,
from a native, Flatpak or Snap Steam's folder) and the saves through `%APPDATA%` (on Linux,
SDL's folder for the game or Flatpak Steam's: `docs/DEVELOPING.md`, "Platforms").
`ZEXION_GAME_DIR` (or `build_id.py --game-dir`), `ZEXION_SAVE_DIR`
(or `save_lab.py --save-dir`) and `ZEXION_LAB_DIR` point them elsewhere; the tests use the
last two. `memscan.py`, `grant.py`, `helper.py` and `check_patterns.py --live` work on the
running game. `memscan.py` and `helper.py load` and `unload` are Windows-only (the Windows API);
`grant.py` and `check_patterns.py --live` attach as the client does (`game.Game.attach`), so on
Linux they read the game's Linux build, and `grant.py set` writes it, through the Linux helper
(no such run recorded yet), and `helper.py status` runs there too; the rest run anywhere given
those folders.

## Releases and versions

`tools/build_apworld.py` writes the release's three files into `dist/`: `zexion.apworld` (the
world without its tests, with `client` as `worlds.zexion.client`), on its own for anyone who needs
only the world, and an archive for each system, `zexion-ap-<version>-windows.zip` and
`zexion-ap-<version>-linux.tar.gz` (Linux and the Steam Deck). Each unpacks into a folder of its
own name and holds `zexion.apworld`, the mod for that system (`zexion_ap.dll` and `version.dll`, or
`libzexion_ap.so`, the Linux helper as the release workflow builds it in the Steam Runtime's SDK,
marked executable in the tarball), the player guides `zexion-setup-guide.md` and
`zexion-game-page.md` (copies of `worlds/zexion/docs/setup_en.md` and `en_Zexion.md`, which name
each other by those names), the sample YAMLs from `samples/`, one per mode, and a `README.md`
made at build time from the setup guide's section for that system ("Install", or "Linux and Steam
Deck"), never kept by hand. It makes and reads back each archive before it writes anything, dates
every file by `SOURCE_DATE_EPOCH` or else the commit's time (two builds of one commit are the
same bytes), and refuses an `--out` holding any other file. It packs only git-tracked
files and refuses missing, stale or mismatched DLLs or Linux
helper, a Linux helper that would not load in the Steam Runtime (a glibc symbol version newer
than its 2.31, an unnumbered one such as `GLIBC_PRIVATE`, or a version of any library but glibc's:
`libc`, `libm`, `ld-linux`, and `libdl`, `libpthread` and `librt`, which 2.31 keeps out of `libc`;
so no libstdc++, whose runtime is linked in), a mismatched `world_version`, samples that are
missing, untracked or for another version, and a setup guide without a README's section (its
docstring): rebuild `native/` first.
`--check-linux-helper PATH` checks one Linux helper alone, as the build would, and builds nothing.
Run locally, the builder needs a Linux helper it accepts: Windows can't build one, and a build on
a newer distribution is refused when it asks for a newer glibc (one on glibc 2.44 asked for 2.38),
so put the `libzexion_ap-runtime` artifact of CI's `native-linux-runtime` job in `native/build`,
or build it in the SDK's container (the image `ci.yml` pins). The packaged client has no build of
its own, so it uses the helper in the game's folder. On GitHub, `.github/workflows/release.yml`
builds the release and publishes it once the owner approves (`docs/DEVELOPING.md`, "Branches and
releases"). The
release's message is written for players: the version's notes, `docs/releases/<version>.md`, then
the install guide in `.github/release-footer.md`, then the compare link from the previous release,
put together by `tools/release_notes.py`. `tests/test_release_notes.py` checks the notes here
rebuild 1.0.0's published message (the later ones carry an install guide that has changed);
`tests/test_release_footer.py` that the files the guide names are the release's.

- **The release version** is one number in four places: `VERSION` in `client/native.py`,
  `kVersion` in `native/src/dllmain.cpp` and in `native/linux/src/core.h`, and `world_version` in
  `worlds/zexion/archipelago.json`. Raise all four together before a release:
  `tests/test_cross_checks.py` checks they match (`build_apworld.py` checks the helpers' builds
  name it too), and the release gate (`tools/release_check.py`, in
  `.github/workflows/release-gate.yml`) that it is above the last release and the version on
  `main`. The helper shows it on the title screen. The sample YAMLs name it too: run
  `tools/gen_sample_yamls.py` after raising it (the world test and `build_apworld.py` check).
- **The release notes** are written in the pull request that raises the version, drafted from
  the pull requests merged since the last release; the owner approves the wording there. Copy
  `docs/releases/TEMPLATE.md` to `docs/releases/<version>.md`; how they read, with 1.1.0's as
  the example: [`docs/releases/README.md`](docs/releases/README.md). The release gate refuses a
  version whose notes are missing, empty, unfinished (a `TODO` from the template or a `{{...}}`
  left in), or with an "Updating from" section that is malformed or not from the last release;
  pytest fails on `develop` until the repo's version has notes.
- `pyproject.toml`'s `0.0.0` is unused.

## Layout

- `worlds/zexion/`: the APWorld. `world.py` (the `World`), `items.py`,
  `locations.py`, `options.py`, `rules.py`, `web_world.py`, the player docs in `docs/`,
  `archipelago.json`, `test/`. `__init__.py` registers the Zexion Client launcher entry and
  `archipelago://` links. `logic.py` holds the game's rules (shared with
  `tools/randocells.py`); `reach.py` works out, when a seed is generated, the locations,
  regions and start rooms its settings reach; `custom.py` the randomizer menu's state (a preset's
  or Custom mode's), the menu's limits, and the game's rules for the pool, the starting items
  and Random Start; `starting.py` the starting items the client can
  give (generation refuses the rest); `plando.py` what item plando may give a player (refused
  past it) and the plando'd locations a seed lacks (a warning). `data.py` is generated by
  `tools/gen_world_data.py`: never edit it by hand (`docs/re/locations.md`); its per-mode
  lists are what `test/test_reach.py` checks `reach.py` against. `test/test_client_agrees.py`
  checks the client's codes and slot data readers against the world.
- `client/`: the AP client, a package (relative imports):

  | Module | Job |
  |---|---|
  | `zexion_client.py` | `CommonClient` wiring, the commands, the game loop |
  | `session.py` | one poll: checks, the goal, grants, other players' items kept collected |
  | `reconcile.py` | what to give: should own minus inventory |
  | `state.py` | the client's state, by lifetime (a connection, a helper, a seed, a load, an attached game's `GameRun`), and pure decisions on it (what a step gives through: `plan_give`, `after_step`) |
  | `ticks.py` | the side tasks with the helper: one tick for either, through `helper_link` |
  | `storage.py` | records in the server's data storage; Area Map hints |
  | `game.py` | attach, locate by pattern, checked reads and writes, `state()`; `on_linux` |
  | `patterns.py` | byte patterns per target; known builds; `Target.rvas` |
  | `process.py` | another process's memory through the Windows API |
  | `pe.py` | the PE header fields the client and tools read |
  | `elf.py` | the ELF fields and symbols of the game's Linux build |
  | `procfs.py` | Linux processes by name, through `/proc` |
  | `linux_helper.py` | the Linux game and its helper's socket; reads and writes through it |
  | `linux_targets.py` | the client's targets on the Linux build: symbol and offset |
  | `ids.py` | item and location codes; the game's sizes |
  | `save_patch.py` | the seed's plan from slot data; the save's layout |
  | `native.py` | load the helper and talk to it over its pipe |
  | `newgame.py` | the seed as `ap_newgame` |
  | `aplabels.py` | other players' items as `ap_labels` |
  | `sprites.py` | the installed player sprites, by the name CHANGE SPRITE shows |
  | `hints.py` | which item each Area Map or Intel Chip hints |
  | `discs.py` | the OS Install Disks count, the loaded save's own: `discs` |
  | `deathlink.py` | deaths out, and received ones to deal (`die`) |
  | `shields.py` | received Energy Shields (`shield`) |
  | `offline.py` | `offline_put`: files for AP saves without the client |

- `native/`: the helper `zexion_ap.dll` (which finds the game's addresses itself at start, so it
  should work with no client on a first launch: `src/findaddr.cpp`; stand-in tests and an offline
  exe copy only, until it ran on B4 in the game with no client, 2026-12-31) and, in `proxy/`, the proxy
  `version.dll`; in `linux/`, the Linux helper `libzexion_ap.so`, which also builds the sources of
  `src/` it shares (`Game`, through `src/platform.h`) and configures itself from the game's own
  symbols at every start, like the Windows helper from its scan (stand-in tests only, not yet run
  in the game from a first start; 2.0.0's, on 1.20, configured itself with no client on a Steam
  Deck, 2026-12-05, whether as a first start not reported). The helpers share, in `src/`: the requests that act on the game
  and which of them set something a client's going puts back (`game_requests.cpp`), what the
  serving thread hands the game's thread of the seeds (`offline_inbox.cpp`), `Game::client_gone`
  and the frame's watch order (`Game::watch_rest`), and the seed files (`offline.cpp`, over a file
  system a platform: `offline_fs_win.cpp`, `offline_fs_posix.cpp`); the Windows helper's own seed
  state, scan and copy thread are `host_offline.cpp`. What each does:
  [`native/README.md`](native/README.md), and [`docs/DEVELOPING.md`](docs/DEVELOPING.md),
  "Platforms".
- `samples/`: the release's sample YAMLs, one per mode: Archipelago's template of each of the
  world's presets (`web_world.py`, `options_presets`), Easy's, Standard's and OHKO's without
  Custom mode's own options, written by `tools/gen_sample_yamls.py`;
  `worlds/zexion/test/test_samples.py` fails while one is out of date (after a change to the
  options, their descriptions or the version: run the tool again).
- `tools/`: RE and save tooling, and the release builder and its checks. `tools/protected.py`
  defines the protected folders (for the tools and the write guard) and `append_log`;
  `tools/versions.py` reads the release version and the versions the release tools are given.
- `docs/re/`: the reverse-engineering record.
- `docs/releases/`: each release's notes for players, the template and the style guide.
- `tests/`: pytest, host-only. `fakes.py` holds the shared fakes (process, game, a binary of B4's
  symbols, a `/proc`, `Answering` for a helper that answers by script and keeps its requests,
  `LinuxPm` for the Linux helper's connection, the client's context on Archipelago's stand-ins:
  `zc`, `context`, `stepping`; a seed's plan, a fresh save). `test_ticks_linux.py` holds the
  Linux build's ticks, helper and poll. `test_cross_checks.py` reads `native/src` and
  `native/linux/src` (through `native_source.py`, which knows where the sources are and which
  files each platform builds) for what the client and the helpers must agree on (version, builds,
  `config` keys, the request names and the
  replies the client branches on, the offline seed's header and keys, the label separator, the
  font's punctuation, the item record count, the flags and layouts both read), and the world's
  `world_version`. `test_gen_native_patterns.py` fails while `native/src/findaddr_patterns.h` is out of
  date; `test_native_scan.py` (with `ZEXION_EXE`, locally) compares the helper's own scan of an exe
  copy with the client's, and `test_linux_scan.py` (with `ZEXION_LINUX_EXE`, locally) the Linux
  helper's addresses and patch bytes with a copy of the game's Linux binary.
  `test_build_apworld.py`, `test_gen_world_data.py`, `test_release_check.py`,
  `test_release_notes.py` and `test_release_footer.py` test the release builder, the data
  generator, the release gate, the release's message and the install guide in it.
- Gitignored: `lab/` (save backups, working copies, snapshots), `private/` (notes that must not
  be public), `.ap/` (the pinned AP checkout).

## Repo tooling

Committed under `.claude/`, so they apply to anyone working here:

- `.claude/settings.json`: the hook `guard_protected.py` blocks writes into the game install,
  the save folder, Steam's cloud cache for the game and the mod's offline files
  (`%LOCALAPPDATA%\ZexionAP`, and Linux's) (rules: its docstring; cases:
  `tests/test_guard_hook.py`). So does a command that deletes, moves out, changes or searches and
  acts on a folder above them (`~`, `$APPDATA`, `%LOCALAPPDATA%`, `/`, a drive's root, Roaming,
  `.var`, Steam's own folders; `..` or a last name that is only a wildcard up to one: `rm -rf ~`,
  `mv "$APPDATA" x`, `find ~ -delete`, `gci $env:APPDATA -r | ri`, `cd ~ && rm -rf *`), and one
  with a name pattern that may match the files in them (`*.sav`, `Save*`, `*seed*`, `token`, a
  bare `*`: `find lab -name '*.sav' -delete` blocks, use `rm` with the paths). Reads, creating
  files in such a folder and copying into it pass (`find "$APPDATA" -name x -print`, `ls -R ~`,
  `cd ~ && git clone`, `cp a ~`). A `cd` into a folder the guard can't know (a variable, which
  may be empty and then goes home; a substitution) counts as unknown, so a glob or a clean right
  after it blocks, a temporary folder's too: `d=$(mktemp -d) && cd "$d" && rm -rf *`, `cd "$(git
  rev-parse --show-toplevel)" && git clean -fdx` and `cd "$RUNNER_TEMP" && rm -rf *` are false
  positives; name the folder instead (`rm -rf "$d"/*`, `git -C "$d" clean -fdx`). The guard's
  docstring lists what each verb does to count and what it misses: wrappers it does not know (`chrt`, `flock`, `strace`, `parallel`, `wsl`) and
  shell forms that hide the verb (`command cd`, a script piped into a shell), PowerShell and .NET
  calls, other tools (`takeown`, `icacls`, `Clear-Content`), code in other languages
  (`python -c shutil.rmtree`), other variables (`$PUBLIC/..`, `$HOMEDRIVE$HOMEPATH`, `~+`), UNC
  admin shares and links, a script word over 2000 characters (`sh -c`, `eval`, `cmd /c`), cmd
  forms like `@rd`, `rd/s/q` and `if errorlevel`, and a subshell in the middle of a pipeline
  (`ls ~ | (cat) | xargs rm -rf`); and
  archives or tree copies into the home folder (`tar -x -C ~`, `rsync -a x ~/`, `cp -r x ~`)
  pass: they add files and overwrite only what the archive holds, unless the overwrite is asked
  for (`unzip -o`, `tar --overwrite`, `Expand-Archive -Force`). The repo's own build and
  release files are no protected folder, whatever their names: `rm native/build/libzexion_ap.so`,
  `cp x native/build/version.dll`, `rm dist/zexion_ap.dll` and `mkdir -p dist/x` pass, and the
  same names in the game's install block. A `sed` script is no path (the script of `sha256sum
  dist/* | sed -E 's/^(.{12})[^ ]* \\*?/\\1  /'` read as one was three wildcard names, which
  may be `Gallant Leaf/Zexion`, and blocked any `rm`, `cp` or `mkdir` in the same command);
  `unzip -l`, `tar -t` and `zipinfo` only list, so they count as reads. The
  guard also reads Monitor's and the terminal tool's
  (`mcp__terminal__run_in_terminal`) commands, and `settings.json`'s matcher sends them to it: it
  runs for Write, Edit, MultiEdit, NotebookEdit, Bash, PowerShell, Monitor and the terminal tool.
  The hook has a 120 s timeout in `settings.json`, a backstop: a hook that times out lets the
  call through, so the guard's own protection is its deadline of about a second, which blocks
  when it runs out. It answers within about a second (two at most: one read, the lexing of one
  word and the scan for heredocs are not interrupted): a command
  over `MAX_COMMAND` characters is blocked unread; one over a size budget (`MAX_WORK`: many
  different words, counting a word with a wildcard and each redirect target for more;
  `MAX_SEGMENTS`: many commands; `MAX_FOLDERS`: many different folders a `cd` goes to) counts as
  reaching a protected folder, so only a read-only one passes; and one that takes over `DEADLINE`
  to read is blocked (the lexer, the heredoc pass and each read of a word or pattern look at the
  clock). A long commit message or PR body is one word to it, a script counts its different words
  against the budget, and long text goes to a file with the Write tool. More than `MAX_HEREDOCS`
  heredocs, or a heredoc saved to or copied to more than `MAX_SAVED_NAMES` files, count as code
  (they are not cut out as data). The links in a command's words are followed only for its first
  `MAX_LINK_WORDS` different words (a known gap: every word is still read for a parent of a
  protected folder). The values are at the top of `guard_protected.py`, with what each limit
  does. `deny` rules for Edit and Write back it up for the save folder, the game install and the cloud cache (not the offline files); only the game-install one has been
  seen to fire.
  `ruff_on_edit.py` formats and lints each edited `.py`. An allowlist runs `git status`, `diff`,
  `log` and `show`, the read-only forms of `git branch` (bare, `-a`, `-r`, `-v`, `-vv`,
  `--show-current`, `--list`), `ruff check`, `ruff format --check`, pytest, `build_id.py` and
  `save_lab.py slots`/`diff` without asking. Its rules match by prefix, so an `ask` list makes the
  forms that write prompt instead: `--output` on `git diff`, `log` and `show`; `--fix`,
  `--add-noqa`, `-o` and `--config` on `ruff check`; `--basetemp` and `--junit` on pytest.
- Both hook commands run through `.claude/hooks/run_python.sh` (in `sh` on Linux and macOS,
  Git Bash on Windows, as Claude Code runs hook commands), not a bare `python`: that is missing
  on Debian, Ubuntu and macOS, the Microsoft Store stub on some Windows machines, or Python 2,
  and a hook that fails that way lets the call through. It runs the hook with the first Python
  3.11 or later that can run it (the repo's `.venv`, then `python3`, `python`, `py -3`) and,
  with none, blocks a guard call whose payload mentions the saves, a Steam folder or `ZexionAP`,
  as the guard does when it breaks (cases: `tests/test_hook_runner.py`).
- Skills: `/preflight` (the checks; without the toolchain a change is unverified), `/save-lab`
  (Steam Cloud, backups, copies, diffs, patches, install, restore), `/find-address` (a value in
  memory to a byte pattern, recorded with evidence).
- Subagents: `docs-reviewer` (docs a change made wrong, behavior nothing describes),
  `logic-reviewer` (APWorld rules not backed by `docs/re/locations.md`; soft-locks),
  `re-auditor` (hard-coded addresses, unchecked reads, unsafe hooks, double or lost items in
  client, tool and helper diffs). Each sets its model and effort in its frontmatter:
  `docs-reviewer` runs on Sonnet at high effort; `logic-reviewer` on Opus at high, since a
  missed soft-lock breaks seeds; `re-auditor` on Opus at high too, since what it misses can lose
  or double an item.
