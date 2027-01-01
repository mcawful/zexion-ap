# Locations and what reaching them takes

The APWorld's locations and rules are not written by hand: `tools/gen_world_data.py` generates
`worlds/zexion/data.py` from the game's `RandoCells` file, and `worlds/zexion/logic.py` checks
the requirement lists the way the game does. Which locations a seed keeps, which regions it
creates and which start rooms it offers, the world works out when the seed is generated, from
its settings (`worlds/zexion/reach.py`). This page records how that data is derived and
what backs it. The format of `RandoCells` and the meaning of every code are in
[`randocells.md`](randocells.md); the save fields in [`save-format.md`](save-format.md). Cells
are this repo's (x, y), or as the game shows them (X26 Y22, "Machinus 27,24"); axes and
directions per `randocells.md`, "Grid order". Format and statuses per [`README.md`](README.md).

## The 154 locations are the game's own list, 155 with Secret Shuffle

| Field | |
|---|---|
| Value | The world's locations are the 154 cells of the randomizer's location list, in its order, which is the same in every seed (`save-format.md`, "What changes between randomizer seeds"). Each is named after its area and its map cell as the game displays them (below, "Location names"). A location whose cell has its own item requirements (byte `+0x44` of the cell's record) gets them as its access rule: 61 of the 154 (62 on B4, "The world's data is 1.22's (B4)"). With Secret Shuffle (setting 37) the game's list holds a 155th, the Bomb Box at (20, 48), X48 Y20, at list position 134 in grid order (`randocells.md`, "The pool"); it has no requirements of its own. The world gives it location index 154, after the others, so every location keeps its id in every seed, and the client puts the slot data's lists in the game's order where it reads or writes the game's list (`client/save_patch.py`, `game_order`). |
| Status | measured (the list and its order; the 155th's place, in a seed the game made with Secret Shuffle on, B1, 2026-10-28, `lab/work/slot5-secret-shuffle-fresh.sav`: `randocells.md`, "The pool"); working in game, B1, 2026-10-28 (Secret Shuffle in an AP seed: an ARCHIPELAGO new game of a Custom seed with it on, which RANDO SETTINGS showed on, taken by the client as the seed's, its 155-entry list in the game's order, table and Secret Shuffle byte; list positions 133, 135 and 141 (Pulsava 48,14, 49,15 and 51,21, location indices 133, 134 and 140) gave the items placed there, S-Blade, Navcore and Power Core, and were checked under their names; position 134, the 155th, "??? 48,20" (location index 154), reached through its six cells with the items the logic asks there (Plasma Burst and 10 Missile Containers, sent from the server's console) and the assist menu, gave the Lance placed there and was checked under its name: the Lance's byte 1, no Bomb Box and no bombs from it (the bombs read 1 of 1, the one Mega Bomb sent), and the owner's report that the popup and the pause screen looked right); not traced (the game's ITEMS counter, `pickup_counter`, read by the tools only and not by the client, stayed at 4 for the 155th's pickup while each of the other four pickups raised it) |
| Method | `tools/gen_world_data.py` reading the location list of the fresh Easy and Standard saves (it checks the two are identical) and each cell's record, and MapData for the one cell of item 37 outside the list (`secret_location`); the Secret Shuffle seed's list read from its save; in game, the client and the helper with the owner playing |
| Build | B1 |
| Evidence | `lab/backups/20261020-212018/Save Game 28.sav` and `Save Game 29.sav`, and `lab/data/6d8a94bd4d64/RandoCells`, 2026-10-21; `lab/work/slot5-secret-shuffle-fresh.sav` and `lab/data/6d8a94bd4d64/MapData`, 2026-10-28; the AP seed: `lab/ap/live44` (seed, `server.log`, `iris.log`), 2026-10-28, helper 0.30.0 built from the branch, client from source. |

## Location names

| Field | |
|---|---|
| Value | A location, start room or second teleport target is named "*Area* *X*,*Y*", as in "Guardia 22,7": the area the pause screen names after REGION:, then the cell's X and Y as the pause screen shows them (this repo's cell (x, y) is X = y, Y = x: `randocells.md`, "Grid order"). The area comes from the pause screen's own lookup (`0x16CD7B`): the cell's area is the 16-bit value at `+0x361C58` + (X × 54 + Y) × `0x9A`, and the region's text is entry `[+0xCDE231 + area × 2]` of the `Text` file (32-byte entries after a 6-byte header). Both tables are loaded from the `MapData` file: the cell records (the same `0x9A`-byte records) start at file offset `0x3E5701` (`save-format.md`, "The continue point and the seed's start"), so a cell's area is at `0x3E5749` + index × `0x9A` (equal to the loaded table's, read from the running game, in all 2,916 cells), and the area table at `0x45F94D`, the region the second byte of each 2-byte entry. `tools/gen_world_data.py` reads them for every location and start room (`CELL_AREAS` in `data.py`), after checking both files' hashes. The 154 locations lie in 11 areas (Kresezoa, Machinus, Crysmoon, Guardia, Pulsava, Phobyss, Vulknor, Fijedar, Vallahar, Exodia, R'Talva: text entries 0 to 7, 18, 19 and 22), and the names are unique. |
| Status | measured (the lookup, by disassembly; the file offsets; two of the 11 areas, Pulsava and Guardia, against the pause screen, the other nine from the lookup alone; Secret Shuffle's 155th, "??? 48,20", its area's text "???", from the lookup, and the owner's report that the pause screen looked right there, 2026-10-28) |
| Method | disassembly of the pause screen's REGION: line; the file offsets by matching the loaded tables to `MapData`; the owner's readings of the pause screen: X37 Y18 in Pulsava, and X22 Y7 in Guardia, both what the lookup gives |
| Build | B1 (`MapData` sha256 `79a0510f4dbbee0f…`, `Text` `3bf8cd5e07ede18f…`) |
| Evidence | `lab/data/6d8a94bd4d64/MapData` and `Text`; the owner's readings in the `live15` seed, 2026-10-23 |

## The world's data is 1.22's (B4)

`worlds/zexion/data.py` and `logic.py` are B4's ([`builds.md`](builds.md)); what changed in the
game is in [`randocells.md`](randocells.md), "1.22 (B4) against B1". The other facts on this page
were measured on B1 and name it, its region numbers included. No release of the mod works with
B4 yet; what has run in the game on it is in [`builds.md`](builds.md), "B4 in the game".

| Field | |
|---|---|
| Value | **The locations are B1's:** the list (154, and the 155th), the names, the areas and the 34 start rooms. 62 of the 154 have their own item rule: (44, 47), X47 Y44, gained one, a combat tier of 4. Location (23, 5) is the one behind the tier 16 passage. |
| | **The graph,** X Blocks' and Secret Shuffle's cells included, holds 1,648 cells in 452 regions with 1,092 region links (1,117 ways); B1's held 1,649 (the difference is (24, 6), behind a wall now) in 453 regions with 1,094 links (1,119 ways). Region numbers moved: X Blocks' way runs from region 171 to 172 by the graph's own way, and through 173 (by code 68 tier 31) and 174; Secret Shuffle's location is in region 450, entered from 382 (by code 68 tier 37) through 447 to 449. |
| | **Scavenger Mode** is Custom mode's own option (`scavenger_mode`, off in every preset), the game's t44. The pool is the same; the logic caps what the missiles and bombs count (`randocells.md`, "1.22 (B4) against B1"). With every item of each preset's pool, under every Safety and with or without the X-Missile, a seed reaches the same locations and goal with it on as off, but Secret Shuffle's 155th: its two ways ask for the Plasma Burst and ten Missile Containers, or for the Lance, the Javelin Missiles and fifty, so the seed leaves it out, as the game's logic never counts it reached. With items excluded, up to two at a time on each Custom base with Secret Shuffle off, more can be lost, from some or all of the start rooms. With Guns First on, only 65 (Guardia 29,9; its own rule asks for the Jump Booster with 12 Missile Containers or the Arc Plasma), without the Arc Plasma and the Plasma Burst. With it off, Guardia 29,9 without the Arc Plasma alone; without the Zenith Thrusters too, Exodia 20,0, 22,1, 27,0 and 29,1; without the X-Missile too, R'Talva 36,37; and without the Snake too, R'Talva 36,44 and 36,45. The game's logic never counts them reached, and the world leaves them out. |
| | **Ammunition is treated as permanent.** A way asks for a number of Missile Containers or Mega Bombs held (a box counts only in the combat tier and in code 69's weapon test), never for what is left to fire, on the assumption that a player can always refill (from enemy drops: not measured). With Scavenger Mode the ordinary missile and bomb drops are gone and few sources are left, but a save tops the counts up to what the logic's caps count, 1 missile (5 with the X-Missile) and 1 bomb (seen in play, 2026-12-31: `randocells.md`, "What refills ammunition with Scavenger Mode"), so a player can get that much back at a save terminal; that it is enough for every way the logic counts is assumed. Two rare routes cost more than one top-up from the nearest known save room, and so count on a broken block staying broken, as one missile block did after a save and a load (2027-01-01, `builds.md`, "B4 in the game"; these two routes' own blocks were not tried): Pulsava 38,11 without the X-Missile (2 missiles against 1) and Guardia 43,20 with it (6 against 5). Those two are a review's count over the data, 2026-12-31, not derived again since. The world also keeps some Scrap in the pool ("Where the world departs from the game", "Scrap kept with Scavenger Mode"). A known limit there: this world's own Scrap Energy and Scrap Chunk are written as Scrap Metal (47 and 48 mean a stand-in), so they refill as a Scrap Metal does, with no Mega Bomb.
| | **The start rooms** are those of B1's `start-candidates.json`, **assumed unchanged**: B4 fills the table while it runs, so it cannot be read from the exe copy. B1's rule for the table applied to B4's `MapData` gives the same 34 rooms (`randocells.md`, "1.22 (B4) against B1"). |
| Status | measured offline (the data's generation from B4's `RandoCells` and exe copies with the three fresh 1.21 saves, whose preset rows the tool checked against them; the graph's counts, from `data.py`; Scavenger Mode's reach, by `worlds/zexion/reach.py`); assumed (the start rooms); tested only (the world's tests and 600 filled Custom seeds with Scavenger Mode on, random settings, all beatable); seen in game on 2026-12-31 (`builds.md`, "B4 in the game"): seeds played with checks sent, one from a random start, Scavenger Mode's top-up, and two yellow pings where `logic.py` reaches only with Safety ignored; on 2027-01-01, a broken missile block still broken after a save and a load. Not run: the tier 16 passage (X6 Y23), the item at X47 Y44 and the graph's reach |
| Method | `tools/gen_world_data.py`, which takes the presets' rows from the B4 exe and checks each mode's fresh save against them; `reach.py` over the generated data; `worlds/zexion/test/test_scavenger.py`, and scratch scripts (not kept) filling 600 Custom seeds and comparing the reach with Scavenger on and off on each Custom base, with Guns First on and off, under every Safety, for every exclusion of up to two items, from every start room whose starting items reach a location with it on, and, on OHKO's base with Guns First off, for the exclusions above with every second target |
| Build | B4; the fresh saves were made on B3, whose preset rows are byte for byte B4's |
| Evidence | `lab/data/ddf529305701/`, `lab/backups/20261218-183102/Save Game 7.sav` (Easy), `8` (Standard) and `9` (OHKO), 2026-12-31. |

## Regions are cells joined by open passages

| Field | |
|---|---|
| Value | Cells reached from a start with every item are grouped into regions: the strongly connected components of the passages that are always open (passage byte 0). Each conditional passage (byte 1) between two regions becomes an entrance whose rule is the requirement list of the cell it leaves from, checked with that cell as "where" (codes 64 to 69). A rule with codes 64 to 67 depends on whether a neighboring cell is reached; the world checks that with `can_reach_region` on the neighbor's region and registers it as an indirect condition. Where an always-open passage joins two regions, conditional passages between the same two are dropped. With the default preset this gives 446 regions and 1,081 region links (1,106 ways through). |
| Status | measured (the counts, for build B1's `RandoCells`) |
| Method | `tools/gen_world_data.py` |
| Build | B1 |
| Evidence | Generator output, 2026-10-21. |

## The world works out what a seed reaches when it is generated

| Field | |
|---|---|
| Value | `worlds/zexion/reach.py` floods the region graph (`CELL_REGION`, `ENTRANCES`) from the seed's start, or its start and second teleport target together, with an inventory and the seed's `logic.Settings` (the Energy total, code 69's mode, the 64 option bytes code 68 reads, Scavenger Mode, and Gates Open, under which the flood goes on from the gate cells once one counts as reached; a flagged second teleport target counts only from a useful-item score of 27, `logic.second_counts`, since 2026-10-28): a way passes when its list does (`logic.satisfied`, checked at the cell it leaves from); a list with codes 64 to 67 is checked as the flood goes, which repeats until nothing new is reached, as `tools/randocells.py`'s cell-by-cell flood does. A location counts when its region is reached and its own list, if any, passes. With every item (the starting items, then the pool collected as the game's generator counts it: `logic.collect`) this gives the regions the world creates and the locations it keeps; with the starting items alone, what the start rooms are judged by ("Which start rooms the world offers"). The starting items are every item the player starts with as Archipelago counts it: the mode's own and those of `start_inventory` and `start_inventory_from_pool`, the latter taken out of the pool, as Archipelago takes them out after `create_items` (`ZexionWorld.reach_of_items`, since 2026-10-28; before, the mode's own alone). Each result is cached by settings, inventory and starts, the every-item inventory without the filler no rule reads (`reach.UNREAD`, codes 46 to 50: "The OS Install Disks goal: the disks, then the ending"), so seeds that drew different filler share one (since 2026-10-30, `test_reach.py`, `TestTheCache`). `data.MODES` keeps what `tools/gen_world_data.py` computed cell by cell for each mode, for the tests: its fresh save's items, one draw of each preset's (since 2026-10-30 a preset seed draws its own: "Where the world departs from the game"). |
| Status | measured (equal to the cell-by-cell results for every mode from each of the 34 rooms: the regions and locations every item reaches, and the locations the starting items reach, since 2026-10-29 (before, the rooms the earlier rule offered, and the starting items' locations in OHKO only); in OHKO, every item's regions and locations from each of the 1,122 ordered pairs of rooms); the starting items with `start_inventory` and `start_inventory_from_pool`: tested only, by unit tests of the world (2026-10-28); the presets' drawn items, 2026-10-30: equal to the cell-by-cell flood over `RandoCells` from each of the 34 rooms, the starting items of each of Standard's four guns and of Easy and OHKO, and every item of 30 drawn seeds per preset (3,060 rooms and 204 starting-item floods, no difference); not run in game |
| Method | `worlds/zexion/test/test_reach.py` against `data.MODES`; for `start_inventory` and `start_inventory_from_pool`, `worlds/zexion/test/test_start_inventory.py` (`TestStartFromPool`), with Archipelago's precollecting and taking out of the pool done as its `Main.py` does (`test/bases.py`, `ZexionStartTestBase`) |
| Build | B1 |
| Evidence | The tests, 2026-10-27; `test_start_inventory.py`, 2026-10-28; `test_reach.py`, every mode from all 34 rooms, 2026-10-29; the presets' draws, 2026-10-30: a scratch script (not kept) running `generate_early` for seeds 0 to 29 of each preset (`fake_world`, then in `test_world.py`, now `bases.py`; `random.Random(seed)`) and comparing `reach.Seed.every` and `sphere0` with `tools/randocells.py`'s `reached` over `lab/data/6d8a94bd4d64/RandoCells`. |

## The region graph holds what the settings reach

| Field | |
|---|---|
| Value | The graph's cells are those every item of one of the three modes reaches from some start room, since 2026-10-27 with X Crystals and X Blocks on, which only add ways (`tools/gen_world_data.py`, `opened_cells`: 1,641 cells without them, 1,643 with X Blocks' two), and since 2026-10-28 with Secret Shuffle on (1,649 with its six, regions 448 to 452, numbered after every other region so those the presets reach keep their numbers: `components_after`) ("Regions are cells joined by open passages"). Flooded cell by cell from all 34 start rooms with every item of the Easy and Standard pools together over Standard's starting items, under each code-69 mode (0 to 3), Energy totals 0, 1, 5, 10, 20, 40, 99 and 200, and every combination of X Crystals, X Blocks and Secret Shuffle (settings 30, 31, 37), the cells reached outside the graph are only X Blocks' (6, 26) and (7, 26), entered from (7, 27) by a list of code 68 tier 31 alone, and Secret Shuffle's (20, 46) to (21, 48), entered from (19, 46) by code 68 tier 37 alone, which hold its 155th location at (20, 48) (`randocells.md`, "The pool"). Abridged Finale (setting 32) adds the core's 17 cells ("The core goal is Zexion's cell in the core"). None of the 154 locations is among these cells. But X Blocks' two cells are a way through, not a pocket: (7, 27) → (7, 26) (code 68 tier 31) → (6, 26) (item 5, the Snake, alone) → (6, 27) (open), from region 172 into region 173, where the graph's own way asks for X-Missile and the Snake together, the Zenith Thrusters or item 15. So with X Blocks on, the world's rules there would be stricter than the game's (never looser) until those cells join the graph. Secret Shuffle's six lead nowhere else. So the world can work out a seed's reach over the graph under Safety, the Energy total, X Crystals and, with its two cells now in the graph (region 174 from region 172 by code 68 tier 31, then region 175 by the Snake: `worlds/zexion/test/test_reach.py`), X Blocks as the game does; and Secret Shuffle, its six cells in the graph too (its 155th location in region 451, entered from region 383 by code 68 tier 37: `worlds/zexion/test/test_reach.py`). Gates Open's gate travel joins regions already in the graph (`randocells.md`, "What each setting does in the game"): the three cells it floods from are in it, and every cell a start reaches by foot or by gate is reached from a start by foot with every item, so the travel adds ways between regions and no cells (in 6,120 random inventories of the three presets from every start, 2026-10-28, `tools/randocells.py`'s flood with Gates Open reached no cell outside the graph, and `worlds/zexion/reach.py`'s regions equaled its cells' regions in every one). |
| Status | measured (by the flood fill, for the settings listed and that inventory); not measured: other pools, OHKO's among them, and any with more copies of an item |
| Method | `tools/randocells.py`'s `reachable_cells` over `RandoCells`, compared with `data.CELL_REGION` |
| Build | B1 |
| Evidence | `lab/data/6d8a94bd4d64/RandoCells`, 2026-10-27; the script was in the session's scratchpad and was not kept (rerun with the method above). |

## The translation matches the game's logic on every start

| Field | |
|---|---|
| Value | For each of the 9 valid start rooms, Archipelago generated a single-player game, and its placement, replayed through `tools/randocells.py`'s flood fill from that start with the starting inventory (the game's own algorithm, which uses no regions), reached all 154 locations and all four keys. So every placement the world accepts is completable under the game's rules. The opposite direction (that the world rejects no placement the game would accept) is not checked. Archipelago's general world tests and the world's own tests pass, and a nine-player game with one player per start room generated in about 4 s. |
| Status | measured (9 placements, one per start, seeds 100 to 108) |
| Method | `Generate.py --spoiler 1`, the spoiler's placement parsed and passed to `randocells.sweep`; `AP_TEST_WORLDS=zexion pytest worlds/zexion test/general` in the pinned checkout |
| Build | B1 |
| Evidence | None kept: the spoilers and replays were in the session scratchpad, 2026-10-21, and were not saved (rerun with the method above). |

## Which start rooms the world offers

| Field | |
|---|---|
| Value | **Since 2026-10-27, the world takes a room as the game does**: any of the 34 from which the seed's starting items collect at least one location, as the game asks (since 2026-10-28 with `start_inventory`'s and `start_inventory_from_pool`'s, which Archipelago's fill starts with too: "The world works out what a seed reaches when it is generated"; the game's START GAME judges its menu's alone), and every item reaches the goal: with the core goal the core's door, passing the core's own lists, and with the OS Install Disks goal (since 2026-10-30) the Landing Pod's region, where the player returns home ("The OS Install Disks goal: the disks, then the ending") (`ZexionWorld.passes`, `reaches_the_goal`); with Double Teleport, a room with a second target with which the starting items collect at least one location, the target counted as the game's logic counts it: an unflagged room at once, a flagged one only from a useful-item score of 27 (`reach.second_starts`, since 2026-10-28; before it, at least 3 locations with the target always counted). Random Start draws by the game's rule (`custom.random_start`) among those. It is `start_room`'s default since 2026-11-29, as the game's menu showed it with each mode picked and the fresh B1 randomizer saves hold it (`randocells.md`, "The randomizer menu's settings"; that the menu opens on it is the owner's report); before, the default was `automatic`, Landing Pod where it suited the seed, else a random start, an option retired the same day. The locations every item does not reach from the room are left out (Scrap), as OHKO's are. Easy then takes 17 rooms and OHKO 34, with either goal; **Standard's follow the gun its seed draws** (since 2026-10-30, "Where the world departs from the game"): 17 with the Machine Gun or the Snake (the same 17 as Easy's: rooms 0, 1, 3, 4, 6 to 11, 14, 15, 17, 23, 25, 27 and 32), 19 with the Force Blaster (those and rooms 2 and 30) and 20 with the Lance (the 17 and rooms 22, 24 and 30; the draw of the fresh Standard save `data.MODES` holds since B4's data); Landing Pod (room 6), the default start until 2026-11-29 (`automatic`, retired), with each, its starting items reaching 3 locations. A named room outside the 17 gets a gun it suits (since 2026-11-04; before, a seed that drew another gun was refused, 21 of 24 seeds for Below Junkyard): a draw from which the room does not suit the seed is drawn again with the seed's random numbers, up to 64 times (`world.DRAWS`, `ZexionWorld.draw_items`), and the seed is refused only when none suits it. That keeps the game's rule: for a named room the game's START GAME runs its placement and winnability check once, and from a room whose starting items collect no location (the cause for each of Standard's guns and those rooms, 2026-11-04) the check cannot count the four keys, which Standard does not start with, so the game offers only PLAY ANYWAY and starts that room with another gun only from another seed text (`randocells.md`, "Starting Location and the second teleport target" and "The placement and the winnability check"; by the check's rule, not tried in game). With every item, each of the 34 rooms reaches the Landing Pod's region in all three presets, alone and with every other room as second target (2026-10-30), so the disks goal's rule refuses no room of theirs; it can refuse rooms or settings in Custom mode. **From a room whose starting items reach one location, Archipelago's fill could fail (until 2026-11-03):** it did in 1 to 5 of 20 solo generations for six of Standard's ten such rooms, and in those runs (2026-10-27) never from a room with 2 or more, which later runs disproved (below); the owner chose the game's rule and an occasional failed generation over a minimum of 3 (2026-10-27). Those failure counts are from Standard seeds that all started with the Force Blaster; the other guns' one-location rooms were not counted. On the tests' fixed seeds, Archipelago's fill succeeded and the seed could be beaten from each room of Standard (since 2026-10-30 with each of its four guns) and OHKO whose starting items reach 3 or more (`worlds/zexion/test/test_custom.py`, `EveryStartFills`, on its fixed seeds since 2026-10-30, each OHKO room with the first of seeds 1 to 10 whose pair reaches 3: all 34 rooms; since 2026-11-03 every room Easy, Standard with each gun and OHKO take, those reaching 1 or 2 included, on seed 1 or the gun's seed). **But the fill could also fail from such a room, rarely (until 2026-11-03):** in one CI run (2026-10-30, PR #70), OHKO from Machinus Entry (room 18), its pair reaching 3 or more on a random seed the test did not log, stopped with "No more spots to place 111 items"; locally, 0 of 1,226 fills from that room failed (seeds 1 to 1,000 with the drawn pool, 606 reaching 3 or more, and with the fresh save's, 620), the same under six Python hash seeds (seeds 1 to 300, identical results), so the draws of PR #70 did not make it likelier as far as measured. **Why, and one opener early** (2026-11-03): Archipelago's fill swaps an item out for one it cannot place at most twice per item name, and most of a pool's progression is copies of a few names (an OHKO seed's with the disks goal: 72 Missile Containers, 16 OS Install Disks, 12 Mega Bombs and 8 Missile Boxes of 133); once the few locations the starting items reach hold Missile Containers, an item that opens the way out can no longer be swapped in, the fill falls back to swaps it cannot check, and its last check finds the rest unreachable. It did so from a room reaching 7: OHKO with the disks goal from Tower Gauntlet (room 4), Kresezoa Cave (room 12) the second target, seed 187, "No more spots to place 124 items", Missile Containers in 6 of the 7; and CI run 41698877558 (2026-11-03, PR #92, `test_client_agrees.py`, OHKO, the disks goal, a seed it did not log) stopped with all 10 locations its pair's starting items reach holding Missile Containers. So 2 or more locations are not enough. From 2026-11-03 (PR #93) one opener was an early item; since 2026-11-03 the world opens the start in Archipelago's fill instead ("Where the world departs from the game"; below). Failed fills without and with PR #93's opener, on the same seeds (AP 0.6.8, solo): OHKO with the disks goal, every room, seeds 1,000 to 1,099: 19 and 3 of 3,400 (the three: room 4, seeds 1,098 and 1,099, and room 25, seed 1,013); OHKO with the core goal, the same: 3 and 0 of 3,400; Easy, every room it takes, seeds 0 to 39: 23 and 9 of 680; Standard, every room each seed's gun takes, seeds 0 to 39: 19 and 9 of 728; Standard's rooms whose starting items reach one location (3, 7, 15, 25, 27 and 32, with seed 0's gun), seeds 0 to 99: 48 and 22 of 600. Placing the supplies and the disks after the other progression (as Sonic Adventure 2 Battle's world orders its Emblems) was tried in their place and helped less: 10 of 3,400 and 42 of 600; both together, 8 and 25. Those counts are one seed range. An independent review (2026-11-03, the same steps as Main.py, solo, then checked beatable and fully accessible) found, base and with the opener: OHKO, both goals, every room, seeds 2,000 to 2,049: 5 and 5 of 3,400; seeds 3,000 to 3,149: 26 and 10 of 10,200; Easy and Standard, both goals, every room each takes, seeds 500 to 529: 77 and 45 of 2,148; Custom with random settings, seeds 0 to 1,499: 6 and 2; each preset and goal with `automatic` (Landing Pod), seeds 0 to 299: 0 and 0 of 1,800; and 300 multiworlds: 0 and 0. Per seed the opener changes the fill's path, so some seeds that filled without it fail with it (in that review, 3 + 3 + 7 in OHKO against 22 + 3 + 23 fixed; 23 in Easy and Standard against 55; 2 in Custom against 6); the three failures above all filled without it. **With the opener alone the fill still failed, and from some rooms often:** seeds 4,000 to 4,039, every room, both goals: Easy 38 of 1,360, Standard 19 of 1,478, OHKO 2 of 2,720; most from Below Machinus (room 25: in Easy 14 and 10 of 40 for the core and disks goals, in Standard 6 and 2 of 40, in OHKO 1 and 1), then Vulknor Entry and Below Arena (rooms 32 and 3: in Easy 3 of 40 for each goal), every other room 2 of 40 or fewer; the review measured Easy from Below Machinus at 19 of 30 without the opener and 10 of 30 with it (core), 11 and 8 of 30 (disks), and Standard 14 and 5 of 60. Below Machinus is flagged, so Random Start never draws it; only a seed that names it starts there. (The `start_room` option's text and the game page gave these rates until the start was opened.) **With the start opened (PR #96's code), no fill has failed where an item that opens the start can be placed in it** (`ZexionWorld.open_the_start`, since 2026-11-03: "Where the world departs from the game"). It cannot be where the player's own settings keep every such item out (`non_local_items`) or leave no start location to take one (all excluded, or filled by plando): the world warns, and the fill can fail as before (two Easy players from Below Machinus, each with its four single openers in `non_local_items`: 74 of 300 failed, every one after the warning; 2026-11-03). Measured: about 62,600 generations, 2026-11-03, the same steps as Main.py (plando, item links, early items, exclusion and locality rules, the from-pool swap, the fill, progression balancing in a multiworld), each then checked beatable (`can_beat_game`) and fully accessible (`fulfills_accessibility`): none failed or came out otherwise. Solo, each preset with each goal, the rooms each seed's world takes (Standard's by its gun): Easy 4,520 per goal (each of its 17 rooms 160, Below Machinus, Tower Gauntlet, Vulknor Entry and Below Arena 610), Standard 4,719 per goal (each of the 17 rooms every gun takes 160, those four 610, Below Junkyard 29, Crysmoon Entry and White Crysmoon 47, Phobyss Entry 76), OHKO 14,040 per goal (each of its 34 rooms 360, those four 810), over seeds 0 to 59 and 500 to 599 (OHKO: 0 to 59, 1,000 to 1,099, 2,000 to 2,049, 3,000 to 3,149) for every room and 1,000 to 1,299 and 5,000 to 5,149 for those four; `automatic` (Landing Pod), seeds 0 to 299, 300 per preset and goal; 3,152 random Custom settings (base, goal, room, Guns First, Random Gun, the bulk and box settings, Double Teleport, X Crystals and Blocks, Secret Shuffle, Gates, Safety, Hints, Start Keys, Area Map Hints, item states, amounts), and every room with Custom's Guns First off, Secret Shuffle on, Gates Off, and Gates Vanilla with the disks goal, 1,032 each; `start_inventory` (OHKO, two Energy Tanks: 680) and `start_inventory_from_pool` (Easy, Slide Mod and five Missile Containers: 460; Standard with the disks goal, the Phaser: 380); a start already wide (Custom starting with the Zenith Thrusters and the Gravity Harness: 200, nothing placed); plando (the Gravity Harness forced far off, Scrap Metal forced into the start: 200 each); 2 of Landing Pod's 3 start locations excluded (Easy and Standard: 600 each, and 200 each before excluded locations stopped counting toward the 20). Multiworlds: 3,242, among them two to three Zexion players with Random Start or `automatic`, Zexion with ChecksFinder, progression balancing 99, item links (Missile Containers between two OHKO players; Slide Mod and the Gravity Harness between two Easy players from Below Machinus), excluded start locations, and three random Custom players. The world placed 0 to 9 items to open the start, most often 2 or 3. After the start's items that an item link shares came to count, and items no start location can take stopped being drawn (2026-11-03), on that code: the four single openers of Below Machinus linked between two Easy players there, 0 of 300 failed (34 of 200 on that day's earlier code, which did not count the links' items: the independent review of PR #96, its write-up); the Gravity Harness alone in `non_local_items`, 0 of 300; the Gravity Harness linked and the Zenith Thrusters non-local, 0 of 300; and, apart from those 900, again: every room of every preset with each goal (seeds 8,000 to 8,039: Easy 680, Standard 739 and OHKO 1,360 per goal), those four rooms in every preset with each goal (8,100 to 8,299: 800 each), 1,570 random Custom settings (of 2,000 drawn; the rest refused) and 450 multiworlds (of 600 drawn; three random Custom players refused 150): 0 of 12,378 failed, and none stopped short with the warning. An independent review of PR #96 (2026-11-03, seeds 7,000 to 12,000 and 20,000 to 30,300, its own fill driver): 0 of 42,125 solo fills failed, every preset, goal and room, the four rooms 600 each, random Custom, Guns First off, Secret Shuffle, Gates Off and Vanilla with the disks goal, the start options and priority locations, each beatable and fully accessible; without the opened start, 2.1% of the same seeds failed (52 to 56 of 100 from Easy's Below Machinus). **The earlier rule** (to 2026-10-27, and the tests' check of `reach.py` to 2026-10-29) offered the 9 rooms from which every item reaches all 154 locations and the mode's starting items at least 3, the same 9 in Easy and Standard, and from each, in each mode, an Archipelago placement replayed through `randocells.sweep` reached 154/154 (18 games, seeds 300 to 308, 2026-10-21). |
| Status | measured (by the flood fill); working in game, 2026-10-27 (the game's rule: a named room in Easy, Vallahar, and in Custom, Landing Pod; Random Start with Double Teleport in Custom on OHKO's base, Top of Pulsava with Vallahar as the second room, both offered by the pause menu; seed `lab/ap/live37`); measured, not reproducible (the fill failures from one-location rooms: the script was not kept); measured false, 2026-11-03 (that 2 or more locations in sphere 0 are enough for Archipelago's fill: OHKO seed 187 from Tower Gauntlet, 7 locations); measured, 2026-11-03 (the early opener's effect and the rates by room with it: the counts above; the opener changes each seed's fill, so per-seed outcomes differ); measured, 2026-11-03 (no failed fill with the start opened, on the sets above, the item-link and non-local cases among them; the fill can fail where the player's settings leave no opener that can be placed, after the warning); tested only (the opened start: `test_world.py`, `TestTheStartIsOpened`, on six seeds that fail without it as the tests set the world up, a multiworld, an item link, excluded start locations (none counted toward the 20), its pair step, and the warning for four of its causes; `test_custom.py`, `EveryStartFills`, every room on fixed seeds, a smoke test), not run in game; Standard's rooms by gun: measured by the flood fill (2026-10-30, "The world works out what a seed reaches when it is generated") and tested (`test_world.py`, `TestStartRooms`), not run in game; the redraw for a named room: tested only (`TestStartRooms`, `test_a_room_only_some_guns_suit_is_drawn_again_for_one_of_them`), not run in game, and measured, 2026-11-04 (each of the 34 rooms, `automatic` and `random_start`, the three presets, both goals, seeds 0 to 23: every one of the 3,618 of 5,184 cases that generated before generates the same draw, start and locations after, and the 126 refused for Standard's gun all generate; full fills, the same grid on seeds 0 to 2 and 20 three-player multiworlds: every one of the 464 of 668 that filled before places every item the same after, and the 24 refused for Standard's gun fill); measured, 2026-11-29 (the default `random_start`: every preset with each goal, seeds 1 to 200 solo and 1 to 50 with two Zexion players, 2,000 generations: all generated, beatable and fully accessible, with no warning, as with `automatic` on `develop` before; the starts spread over 13 rooms in Easy, 15 in Standard and Custom and 26 in OHKO, none flagged; tested: `TestDefaultStart`, `TestStartRooms`), not run in game |
| Method | `tools/gen_world_data.py`; at generation time, `worlds/zexion/world.py` (`choose_starts`) over `worlds/zexion/reach.py`, and `open_the_start` in the fill; the fill counts, Archipelago 0.6.8's `Fill.distribute_items_restrictive` on solo worlds, the swap limit read from its `fill_restrictive` (`swapped_items`, at most two swaps per player, item name and kind) and seen in the traces |
| Build | B1 |
| Evidence | Generator output, 2026-10-21; `test_reach.py`, 2026-10-27; `test_custom.py` and `test_world.py` (`TestStartRooms`), 2026-10-27; the Landing Pod from every room and pair, 2026-10-30: a scratch script (not kept) over `reach.Seed.every_from` with each preset's `data.MODES` pool, every room alone and with each of the other 33 as second target; the fill-failure counts, 2026-10-27: a scratch script (not kept) generating Standard solo with AP 0.6.8, 20 seeds (0 to 19) per room, each room's `start_room` and every other option at its default; Standard's rooms by gun, and the Landing Pod from every room and OHKO pair with drawn pools (seeds 0 to 29 per preset, the pairs for seeds 0 to 4), 2026-10-30: scratch scripts (not kept) over `generate_early` and `ZexionWorld.passes`; the OHKO fill failure, 2026-10-30: the CI log of run 41125733419 (job "Archipelago world tests", `EveryStartFills`, subtest mode ohko, room 18), and a scratch script (not kept) running `world_setup(seed)` and `distribute_items_restrictive` from room 18 for seeds 1 to 1,000, with the drawn pool and with `data.MODES`' pool and starting items patched in, then the drawn pool for seeds 1 to 300 under `PYTHONHASHSEED` 1 to 6; the cause and the early opener, 2026-11-03: the CI log of run 41698877558 (attempt 1, job "Archipelago world tests"), and scratch scripts (not kept) running `world_setup(seed)` and `distribute_items_restrictive` with each room's `start_room` (the counts above; the swaps traced through `Fill._RestrictiveFillBatcher.update_for_swap`), and over `reach.reach` for the pairs whose starting items reach the 10 locations the CI run left filled.; the rates by room with the opener, 2026-11-03: the same scratch scripts on the PR #93 branch, seeds 4,000 to 4,039 for every room, mode and goal; the independent review of PR #93, 2026-11-03: its write-up and fill driver (Main.py's steps, `can_beat_game` and full accessibility after each fill) in a session scratchpad, not kept; the opened start, 2026-11-03: scratch scripts (not kept), a fill driver taking Main.py's steps, the sets above, and the per-room counts from each seed's world (`passes`), Standard's gun drawn before the start room; the item-link and non-local runs and the warnings, the same driver; the independent review of PR #96: its write-up and fill driver in session scratchpads, not kept; the redraw for a named room, 2026-11-04: the round 4 review's 24 seeds for Below Junkyard, and a scratch script (not kept) running `generate_early` alone on `develop` 70dae4f and on the change, comparing a hash of each case's start, second target, starting items, pool, kept locations and next random number, and a scratch fill driver (not kept: Archipelago's generation steps through `pre_fill`, then `distribute_items_restrictive`) on both, comparing a hash of every placement; the default `random_start`, 2026-11-29: a scratch generation driver (not kept: Main.py's steps through the fill and progression balancing, then `fill_slot_data`, `can_beat_game` and `fulfills_accessibility`), run on `develop` 6043727 and on the change. |

## One-way pockets are escaped by teleporting to the start

| Field | |
|---|---|
| Value | Neither the world nor the game's own flood fill checks that a player can get back from where they go. Some passages lead into pockets whose way out needs an item: from Landing Pod (13, 16), the open passage from (22, 26) to (23, 26) (x + 1: from X26 Y22 one cell down on screen) has an empty requirement list on the way back, and the pocket's only other exit, past location "Machinus 27,24", needs Slide Mod. Collecting that location without Slide Mod would cut the player off from the start's other early locations. With only the starting items, 3 to 204 reachable cells per start are such pockets; with every item, 23 cells still have no way back (for example (21, 8) and (24, 6), X8 Y21 and X6 Y24), and with Secret Shuffle on also its six, (20, 46) to (21, 48), entered from (19, 46) and with no passage back (`RandoCells`, read 2026-10-28; not walked in game). The game's own seeds have the same pockets, and the game provides the escape: the pause menu offers a teleport back to the start from anywhere (the owner's report). So the pockets are not soft-locks, and the logic needs no change: the teleport only adds a way back to the start, which is already reachable. It goes to the seed's start as the save records it, a patched start included: in the patched slot 26 (start moved to (23, 22)), teleporting from a few rooms away put the owner back in that save room. |
| Status | measured (the pockets, from the data); working in game (the teleport from the pause menu, from anywhere, and to a patched start: slot 26, 2026-10-21) |
| Method | the `logic-reviewer` subagent's route search over `worlds/zexion/data.py` and the cell-by-cell flood fill; the owner's account of using the teleport |
| Build | B1 |
| Evidence | 2026-10-21. The route search's and the flood fill's output were not kept (rerun from `data.py`); the teleport, the owner's account (no file); the patched start in slot 26, `lab/work/slot28-fresh-start-23-22.sav` (`save-format.md`, "The continue point and the seed's start"). |

## The core goal is Zexion's cell in the core

| Field | |
|---|---|
| Value | With the Goal option's default, core (the OS Install Disks goal is below), the world's goal is an event in a region of its own, "The Core", holding Zexion's cell (36, 42), X42 Y36, entered from cell (26, 42), X42 Y26, through an entrance whose rule is the requirement lists on the way in; the event itself needs all four keys. The game's main ending starts when Zexion is grabbed there, and the keys open the core (the owner's account): the cell before the passage in, (26, 42), holds four key slots that test the keys' inventory bytes and read no setting, so the core takes the four keys under every Gates value (`memory.md`, "Keys, the gates and the key markers"; that a game without Abridged Finale enters the core by the same passage is assumed: Status) (`memory.md`, "The goal: Zexion's inventory byte at the grab"). `tools/gen_world_data.py` derives the cells and lists from the game's files into `data.CORE` and refuses a map where they are not one door and one way through. The key rule is the world's own addition, from the owner's account; the game's winnability check needs all four keys too (`randocells.md`, "The placement and the winnability check"). The client sends the goal when the ending that follows the grab begins: flag 250 set with flag 211 clear, with this seed's section loaded (`client/session.py`, `ENDING_FLAG` and `FINALE_FLAG`; `memory.md`, "The ending: flag 250"). |
| | **The three cells.**<br>&nbsp;&nbsp;– **(36, 42), X42 Y36: Zexion in the core.** MapData's item byte (field `+0x3A` of the cell records at `0x3E5701`) is 31, Zexion; its area is 287, THE CORE (`Text` entry 21). The core is 17 cells of area 287: (27, 42) to (37, 42), a corridor down the screen at X42, and the three by three (35, 41) to (37, 43) around Zexion. The player's cell read (36, 42) before and through the grab (`memory.md`, "The goal: Zexion's inventory byte at the grab").<br>&nbsp;&nbsp;– **(1, 42), X42 Y1: the ship.** Item byte 31 too, area 288 (GUARDIA), a single cell inside area 194. The escape skip's YES moves the respawn to row 844, column 27, which is this cell, and reloads at the ship (`memory.md`, "The escape skip"; tiles: `save-format.md`, "The continue point and the seed's start"). It has a region (344), entered from region 304 through lists that ask for code 52, 54 or 51.<br>&nbsp;&nbsp;– **(32, 45), X45 Y32: a Crysmoon room, not the core.** Item byte 255 (none), area 89 (CRYSMOON), not a location; region 378 with (32, 46), its only open side, the other three walls. It holds the X Blocks setting's object of type 2095 ("What each setting does in the game", `randocells.md`). The world's goal stood here until 2026-10-27, from an early reading of the player's position (`randocells.md`, "Grid order", Evidence). |
| | **The way in, and why the core has no region.** In `RandoCells` the only passage into the core from any other cell is from (26, 42) (GUARDIA, region 199) to (27, 42) (one cell down on screen), and its list is code 68 with tier 32: it passes only with **Abridged Finale** on (`randocells.md`, "Codes 64 to 69 depend on the cell, the options and energy"). Every other side of the core is a wall both ways. Inside, one passage is conditional, (27, 42) to (28, 42): code 51 or item 22 (the Jump Booster), each enough alone; code 51 is the Wall Jump Boots with the G-Diffuser or Gravity Harness, or the Zenith Thrusters. The rest of the core is open. No mode's settings have Abridged Finale, so the generator's flood with every item never enters the core, and its cells get no region. The world's way in is that passage with no rule of its own in place of code 68, then the list at (27, 42); the keys are on the goal event. |
| | **Against the old goal cell.** Reaching (32, 45) neither needs nor implies reaching the core: in 20,800 random inventories (every start of the three modes, each start's pool sampled 400 times), 241 reached (32, 45) without meeting the core's way in, and 4,337 met the core's way in without reaching (32, 45). The core's way in as the world now has it (the keys aside) agreed, in every one of another 15,600 random inventories (300 per start), with the game's own flood with Abridged Finale turned on reaching (36, 42). Three AP seeds that reached the ending (`live4`, `live6`, `live7`) saved the core's 17 cells explored (map value `0x18` and up) and (32, 45) only revealed (`0x0C`), so their players grabbed Zexion without entering (32, 45). |
| | **The escape soft-lock.** The escape after the grab needs items no rule asks for (the owner: one of several combinations, the Zenith Thrusters alone being one; `memory.md`, "The goal: Zexion's inventory byte at the grab"), so a seed can trap the player in the core after the grab. From 2026-10-23 the helper's escape skip offer avoided it (SKIP ESCAPE AND FINAL BATTLE? in any game, YES going to the ship, whose ending sends the goal: `memory.md`, "The escape skip"); the owner retired that offer, 2026-10-27, so the escape and the final battle are the player's, as in the game's own randomizer, and only the game's Abridged Finale ends the game at the grab. The soft-lock is a known consequence of that decision, about which the world says nothing more (the owner, 2026-10-27): the world still does not ask for the escape's needs. Without Abridged Finale, the game's own winnability check can pass only at the ship's cell, (1, 42), since its flood never enters the core; the ship is harder to reach than the core's way in (with every item, both are reached from every start; of those 15,600, 1,020 met the core's way in but did not reach the ship, and none the other way round). That the ship's lists stand for the escape's needs is assumed: they ask for codes 51, 52 and 54, which the Zenith Thrusters each meet alone, as the owner says of the escape, but no escape has been run against them. The world does not ask for the ship. |
| Status | measured (the cells' item bytes, areas and passages, from the game's files; the way in and its lists; the old cell's comparisons and the AP saves' maps; the player's cell at the grab, in game: `memory.md`); measured, the owner's report (the keys; the escape's combinations of items); working in game (the goal on flag 250, 2026-10-22; through the helper's escape skip offer, since retired, from a first playthrough, 2026-10-23); measured from the data files, 2026-10-28 (the core's key slots at (26, 42), `memory.md`); assumed (that the slots open the passage from (26, 42) once all four are triggered: what opens it was not traced; that the ship's lists stand for the escape); not run in game with the world's new rule |
| Method | `tools/gen_world_data.py` (`item_cells`, `core_goal`) and scripts over `RandoCells`, `MapData` and `Text` (the item byte, the areas, every passage of the core's cells); `tools/randocells.py`'s flood fill from every start of `data.MODES` over random subsets of each mode's pool (per start, `random.Random(1)`, 400 samples, each `rng.sample(pool, rng.randint(0, len(pool)))` collected over the starting inventory; the second comparison `random.Random(2)`, 300 samples), with and without Abridged Finale (setting byte 32); the map grid at file `0x877F` of the saves below; the player's cell bytes in seed A's recording |
| Build | B1 |
| Evidence | `lab/data/6d8a94bd4d64/RandoCells`, `MapData` and `Text`, 2026-10-27. The comparisons: scripts in the session's scratchpad, not kept (rerun with the method above). The AP saves after the ending: `lab/work/slot9-live4.sav`, `slot12-live6.sav`, `slot13-live7.sav`; the owner's finished normal saves `slot1-for-core.sav` and `slot25-after-zexion.sav` mark every one of the cells above explored. Seed A: `lab/mem/cm-seedA.log`, the cell bytes going (11, 42), (12, 42) … (26, 42) at 18:54:34, (27, 42) at 18:54:56, on to (36, 42) at 18:55:13, and Zexion's byte 1 there at 18:56:12. The grab and the ending: `memory.md`, "The goal: Zexion's inventory byte at the grab" and "The ending: flag 250"; the escape skip, "The escape skip" (`lab/ap/live7/`, 2026-10-23); the keys and the escape, the owner's account (no file). |

## The OS Install Disks goal: the disks, then the ending

| Field | |
|---|---|
| Value | With the Goal option's OS Install Disks, the world has no core event: the keys are left out of the pool (their places become Scrap Metal), OS Install Disks (the game's Data Disc, item 44) are added in their number, each taking the place of, in order, Scrap Metal, Scrap Energy, Scrap Chunk, Area Map, Energy Shield (with Scavenger Mode another order: "Where the world departs from the game", "Scrap kept with Scavenger Mode"), and the completion condition is having the number required **and the Landing Pod's region reached** (`ZexionWorld.set_rules`, since 2026-10-30; before, the disks alone): the ending is offered only after a save at the Landing Pod's save point, whichever room the seed starts in. Generation refuses a disks seed whose regions, what every item reaches from the start (and second target), lack it, as it refuses a core seed without the core's door, and `choose_starts` skips or refuses such rooms ("Which start rooms the world offers"). No location or passage rule reads any of these items or the keys (codes 27 to 30, 44, 46 to 50 and the Intel Chip's 101 among item codes; rule codes from 50 up are derived ones, `logic.derive`), so the pool's logic is unchanged but for the completion condition's region. Room per mode (after left-out locations): Easy 31, Standard 31, OHKO 32 (41 until 2026-10-30, with the fresh save's 9 more Scrap metal from the game's compression: "Where the world departs from the game"; the same in each of 30 drawn seeds per preset, 2026-10-30: Method); the options stop at 30 (the owner's cap), which the world's tests generate in every mode, with defaults of 16 placed and 12 required, which fit in Standard's Scrap and the keys' places in most seeds (since 2026-10-30 the filler is drawn per seed, each of Standard's 27 filler draws Scrap with probability 10/16, so 12 or more Scrap, enough for 16, in about 98% of seeds by the binomial odds: "Where the world departs from the game"; with the fresh save's 12 Scrap, always). Nothing places an item behind the game's secret boss: its passage (cell (22, 48)) leads to a map of its own, and none of the 154 locations is there. The client sends the goal once the loaded save has reached the game's ending (flag 250; one it did not see begin, or a save already past it, counts) with the player holding enough disks (`memory.md`, "The mission prompt"): once they have them and save at the Landing Pod's save point (cell (13, 16), Kresezoa X16 Y13, tiles 191 and 329: `client/discs.py`, `HOME`; until 2026-10-30 the seed's start room's save point instead), the helper offers RETURN HOME WITH THE DISKS?, whose YES starts the ending. With the Area Map Hints option on (the default), each Area Map left after those replacements becomes an Intel Chip (code 101, `worlds/zexion/items.py`): an Archipelago-only item, filler as the Area Map is, which `location_items` gives the game as the Area Map (49, `DRAWN_AS`); no rule reads it either. Where the pool has too little filler for the disks and the locations left out (a Custom pool, or a start that leaves many out), ten Missile Containers or Mega Bombs become a Missile or Bomb Box and nine Scrap Metal first, as the game's placement makes filler (`randocells.md`, "The placement and the winnability check"; `worlds/zexion/custom.py`, `compress`), since 2026-10-27. |
| | **The filler a disks seed draws** (what the OS Install Disks option's text gives players, and the game page defers to): over seeds 0 to 2,999 per preset, Easy and Standard each draw 27 filler items, on average 16.8 Scrap (7 to 25), 5.1 Area Maps (0 to 14) and 5.1 Energy Shields (0 to 13), and OHKO 32, on average 20.0 Scrap, 6.0 Area Maps and 6.1 Energy Shields, 4 of them in the 4 locations it leaves out. Excluded locations can take only filler: the Scrap and Area Maps, since 2026-11-20 the Energy Shields too (`items.FILLER`: "Where the world departs from the game", "Energy Shield is filler"), and the keys' four places, less the disks: 31 before the disks in Easy and Standard and 32 in OHKO (after its four left-out locations), in every seed, 300 seeds per preset, measured 2026-11-20 (Method). Before that the shields were useful, which excluded locations cannot take, so they had 25.9 on average in Easy and Standard (as few as 19 and 18) and in OHKO 29.9 (as few as 21) before its four left-out locations took four of them, about 26 (as few as 17) after; measured 2026-11-04, by `generate_early` on the drawn pools (Method; the ranges are over Easy and Standard together). |
| | **The goal needs the helper:** without it nothing offers the ending, and with no keys the core stays closed under every Gates value, by the game's data files: its door is four key slots that read only the keys (`memory.md`, "Keys, the gates and the key markers", 2026-10-28; what opens the door was not traced, and the core has not been tried without keys). |
| | **Gates Vanilla becomes Unlocked** (`ZexionWorld.read_menu`, since 2026-11-01, the owner's choice over refusing Vanilla; starting or placing keys was ruled out, since the keys also open the core's door): Vanilla's hyperspace gates pass their key check only with all four key bytes, and Unlocked's with none, once two gates are visited (`memory.md`, "Keys, the gates and the key markers", by disassembly), so with no keys placed Vanilla's gates work only for a seed that starts with all four keys, from Custom's Start Keys, `start_inventory` or `start_inventory_from_pool` (which the disks goal allows, its pool holding no keys). The change is made whatever keys the seed starts with, the owner's decision (2026-11-01): one rule, so a seed starting with all four keys waits for two gates visited where Vanilla would have opened them at once. OHKO's preset has Vanilla (`randocells.md`, "The randomizer's modes"), and so can a Custom seed; Off, Unlocked and Open are kept, and the core goal keeps Vanilla. The one menu state carries it to the slot data's `options` and `menu.settings`, so the client's `expect` lines check the new game for Unlocked. The logic travels by gate only under Open (`logic.Settings.gates_open`), so the seed's reach is the same. The generator logs it, a warning where the YAML set `gates: vanilla` and info for a preset's own, and the spoiler header names it. The game's mode check then reads an OHKO seed as Custom (`randocells.md`, "The randomizer's modes"), in the pause menu's RANDO SETTINGS too; nothing in the client or the helper reads that mode. The mode check has five callers and no other reference, by disassembly on B1, 2026-11-01: three in the randomizer menu's function `0x1458C0` and two in the ending routine, for the Chaos Rusher and Untouchable Feats, which AP saves never earn (`randocells.md`, "The randomizer's modes"; `memory.md`, "Feats and achievements"). No gameplay code reads the mode. Tested only (`test_teleport_gates.py`, `TestGatesWithTheDisksGoal` and `OHKODisksGates`; `test_client_agrees.py`), 2026-11-01. Seen in game 2026-11-02 (B1, `zexion_ap.dll` `1c286c57…`, an OHKO seed with the disks goal, `lab/ap/live50`): the generator's info line and the spoiler's `Gates: Unlocked`; RANDO SETTINGS with CUSTOM MODE checked, OHKO's 00/03/00 and 00/152/12, and under VIEW OPTIONS Gates: Unlocked and Start Keys: 0. Working in game, a gate used without keys, 2026-11-02, B1, `zexion_ap.dll` `946b08a1…`, `lab/ap/live52` (player Alice: a Custom seed with `gates: vanilla` and the disks goal, started at Ocean Cliff with Double Teleport's second target at Top of Pulsava), the owner's report: the gate near Ocean Cliff only lit up when visited, the gate near Top of Pulsava brought up the warp once visited, and the warp took the player back to the first gate (that these were the gates at (14, 2) and (12, 30), the nearest to those rooms, is assumed: the cells were not read). The generator's warning for the YAML's `gates: vanilla`, and the spoiler's `Gates: Unlocked`, seen the same day. |
| Status | measured, 2026-11-20 (the filler excluded locations can take, 31 in Easy and Standard and 32 in OHKO in each of 300 seeds per preset: the Value row; generation only, not run in game); measured, 2026-11-04 (the filler a disks seed draws, over 3,000 seeds per preset; not run in game); measured by the world's tests (Gates Vanilla made Unlocked, the row above: `test_world.py`, since 2026-11-01); working in game, 2026-11-02, B1 (its RANDO SETTINGS view, and a gate used without keys after two were visited, `lab/ap/live52`); measured (from the world's data: the rule codes, the pools, the room; since 2026-10-30 the room with drawn pools, computed over 30 seeds per preset, measured by the world's tests, not run in game; generated and filled by Archipelago's tests in all three modes); working in game (a Standard seed of 3 of 20 disks: the goal sent at the ending reached from the prompt's YES, NO and the question again on the next load, 2026-10-24; the offer after a save at the landing pod, and YES to the goal, 2026-10-25; starting disks counted, and the goal sent by a client opened after the ending began, with the server down at YES so no client could send it then, 0.30.0, 2026-10-26; every one of these runs started at the Landing Pod); tested only (the completion condition's Landing Pod and the refusals, `test_world.py`, `TestDiscHuntAwayFromThePod` and `TestStartRooms`, 2026-10-30); working in game, 2026-11-02 (an OHKO seed started at Open Cave, B1, `zexion_ap.dll` `1c286c57…`, `lab/ap/live50`: none after a save in the start room, the prompt after a save at the Landing Pod, NO, YES to the goal) |
| Method | `worlds/zexion/test/test_world.py`; Archipelago's general tests; the live runs; the room per mode with drawn pools, 2026-10-30: a scratch script (not kept) running `generate_early` with the disks goal for seeds 0 to 29 per preset (`fake_world`, then in `test_world.py`, now `bases.py`; `random.Random(seed)`), counting `DISC_REPLACES` in the pool, plus the keys' 4, less the locations left out; the filler a disks seed draws, 2026-11-04: a scratch script (not kept) running `generate_early` the same way from the Landing Pod (`start_room` at its default then, `automatic`) for seeds 0 to 2,999 per preset, counting codes 46 to 48 (Scrap), 49 (Area Map) and 50 (Energy Shield) in `pool_codes` and the locations left out; the filler excluded locations can take, 2026-11-20: the same script for seeds 0 to 299 per preset with 16 disks, counting codes 46 to 50 in `pool_codes` plus the keys' 4, less the locations left out (`len(location_cells) - len(kept_locations)`) |
| Build | B1 |
| Evidence | `lab/ap/live22/`, `lab/ap/live23/` (the seeds, their spoilers, the client and server logs; the question first worded END THE MISSION?, then RETURN HOME WITH THE DISKS?, helper 0.17.1), 2026-10-24; `lab/ap/live26/` (the landing pod, helpers 0.22.1 and 0.23.1: `memory.md`, "The mission prompt"), 2026-10-25; `lab/ap/live31/` (1 disk in start_inventory: the equipment screen showed 1) and `lab/ap/live32/` (3 of 3 in start_inventory: the reminder at once; the server stopped at the prompt, YES, the client closed during the ending, the server started again: `server3.log` holds the goal, from the reopened client's "This save reached the ending with 3 of 3 OS Install Disks: goal sent." at 19:52:44), 2026-10-26; a gate used without keys: `lab/ap/live52/` (`players/alice.yaml`, `generate.log`, `seed/`, `alice.log`), 2026-11-02, B1, `zexion_ap.dll` `946b08a1…`, the owner's report |

## OHKO: two starts, and only the locations they reach

| Field | |
|---|---|
| Value | **Which locations.** An OHKO seed starts in one room and can teleport to a second (`save-format.md`, "The continue point and the seed's start"), and some of its locations are unreachable (`randocells.md`, "The randomizer's modes"). For OHKO the generator records every one of the 34 candidates with the locations every item reaches from it alone and those its starting items (3 Missile Containers and the Machine Gun) reach: every candidate reaches the same 150 locations with every item, and 0 to 9 with the starting items. The world creates only the locations every item reaches from its two rooms, flooded from both at once, and removes as many filler items from the pool (Scrap Metal first), as the game fills unreachable locations with Scrap. |
| | **Which second room.** The world takes the first room from the Starting Location option (`start_room`; `ZexionWorld.choose_starts`) and draws the second from the other 33 rooms, as the game does but for one guard below, keeping those with which the pair suits the seed (`ZexionWorld.partners`): with the first, the starting items collect a location, and every item reaches the goal (the core, or the Landing Pod with the OS Install Disks goal). Since 2026-10-28 the second room joins the logic as the game's logic counts it: an unflagged room from the start, a flagged one (8 of the 34) only once the useful-item score reaches 27, a rule on its entrance (`randocells.md`, "Starting Location and the second teleport target"). The pause menu offers the teleport whenever Double Teleport is on, so in play the room can be reached at once; the score is the logic's rule, not a lock. That an unflagged second target counts from the first moment is also the game's own text (`LargeText.txt` entry 283, OHKO: "No energy tanks at all. Can teleport to two locations.") and the real OHKO seed, whose first start alone reaches no location. **A flagged room only when it counts from the start** (a guard the game does not have; decided, the owner, 2026-10-28): a flagged room the logic counts only later adds nothing to sphere 0, and Archipelago's fill then failed often. Of 300 OHKO seeds with every option at its then default (seeds 0 to 299, AP 0.6.8, Landing Pod), 70 drew a flagged room and 3 of those failed to fill; with the draw forced, 20 seeds per start room (seeds 0 to 19), of 360 OHKO generations with a flagged room drawn, 28 failed to fill (13 of 20 from White Crysmoon, 7 of 20 from Magma Chamber, whose starting items reach one location), and none of 680 with an unflagged room. So the world takes a flagged room only when the starting items' useful-item score is 27 or more (`reach.second_starts`), which no preset's is: Easy, Standard and OHKO never draw one. With it, 200 OHKO seeds with Random Start (seeds 0 to 199) all filled. |
| | **What the pair reaches.** For the locations and regions the world floods from both rooms at once; that gives what each room gives alone: every candidate reaches the same 443 regions and 150 locations with every item, and so does every one of the 1,122 ordered pairs (`worlds/zexion/test/test_reach.py`; `worlds/zexion/data.py` holds them once for the mode, as it holds Easy's and Standard's, which every start of each shares too; `tools/gen_world_data.py` refuses data where a mode's starts differ). For choosing the second room the pair is flooded together too, with the starting items (`reach.Seed.sphere0_from`), the second counted as above. |
| | **Gates Vanilla** does not loosen anything: the gates can be switched off entirely (entries 349 to 352) while `RandoCells` stays the same file, so the logic does not count on gate travel (the game's generator does only under Gates Open, which no preset uses: `randocells.md`, "What each setting does in the game"); and the goal's key rule matches Vanilla's "require the four keys". With the OS Install Disks goal an OHKO seed has Gates Unlocked instead ("The OS Install Disks goal: the disks, then the ending"). |
| Status | measured (computed with `tools/randocells.py`: the 150 locations; the 1,122 pairs, flooded together by `worlds/zexion/reach.py`, in `test_reach.py`, 2026-10-27; twelve OHKO games with random start rooms, seeds 400 to 411, replayed through `randocells.sweep` from both their starts with the left-out locations as Scrap, reaching all 150 placed locations and all four keys, before 2026-10-28; the fill failures with a flagged second room, 2026-10-28, `lab/custom-step-d/failrate.py`, `fail300.txt`, `perroom.py`, `perroom.txt`, `guard200.txt`); working in game (a second target written at `0x12EE0`: a patched OHKO save in slot 6 teleported the owner to the patched room, 2026-10-21, `save-format.md`; an OHKO seed started from ARCHIPELAGO, its second target found on the pause screen at Pulsava 29,17, 2026-10-23, `memory.md`, "The game-mode panel: NORMAL / RANDOMIZER"); open (an OHKO seed played through) |
| Method | `tools/gen_world_data.py` with the fresh OHKO save; `Generate.py --spoiler 1`, the start rooms read from the spoiler header the world writes |
| Build | B1 |
| Evidence | `lab/work/slot5-ohko-fresh.sav`; generator output and replays, 2026-10-21; the OHKO start, `lab/ap/live8/`, 2026-10-23. |

## What the world needs from the client

- **Items lost on death.** A grant the game has not saved is gone after a death
  (`memory.md`, "Granting each kind of item, and what keeps it"). The world treats every item
  as permanent once received, so the client must give items again after a reload.
- **The starting inventory and settings.** The world's logic assumes the seed's starting
  inventory and settings: a preset mode's (`worlds/zexion/data.py`, `MODES`), or Custom's
  (`worlds/zexion/custom.py`), sent as `mode`, `amounts`, `options` and `menu` in the slot
  data. The new game must hold exactly those, or sphere 0 is wrong; with Double Teleport also
  the second teleport target (`second_start`), and Scrap at every location the world left out
  (those not in `kept_locations`). The helper writes the seed into a new game only after
  checking that its randomizer section holds the seed's location list (`locations`, in the
  game's order), amounts and checked settings (`expect`, `client/newgame.py`; `memory.md`,
  "Starting a new game"; `native/README.md`, "New games").
- **What the slot data gives the client for that.** `location_items`: for each of the 154
  locations (155 with Secret Shuffle), by location index, the game's item ID to place
  there, which the client writes in the game's list order (`client/save_patch.py`,
  `game_order`): this world's own item (a progressive weapon as
  the weapon, which with Guns First the game turns into the upgrade on a second copy,
  `randocells.md`; with Guns First off an upgrade as itself, which the game hands out as
  itself, `randocells.md`, "The evaluator works on a table of 64 counts"; an Intel
  Chip as the Area Map, 49; this world's own Scrap Energy and Scrap Chunk as Scrap Metal), a
  stand-in where another world's item is: Scrap Energy (47), or Scrap Chunk (48) for a
  progression item (not another Zexion player's supplies, which stay 47, minor on the map as the
  game marks this player's own: `world.important_elsewhere`) and for this world's own OS
  Install Disk, which the game must not hand out, and for this world's own trap and any trap of
  another world's (a trap looks important: the owner's choice, 2026-11-11)
  (`client/ids.py`'s `STAND_IN` and `STAND_IN_PROGRESSION`; the helper shows them as Archipelago items,
  `memory.md`, "Other players' items"), and Scrap Metal (46) where the location was left out.
  `trap_locations` lists this world's own traps in its own locations (index and item code), which
  the helper sets off at each pickup, from the seed's file the client writes (`native/README.md`,
  "Traps"); `trap_looks` the Zexion item
  each Zexion trap in this world's locations is shown as (any Zexion player's), drawn from the
  trap's owner's upgrades, keys and OS Install Disks that lie in the seed's locations
  (`items.LOOKS`), none twice until they run out (with none in the seed, any of the 16
  upgrades); a seed from before the traps lacks them, and the client reads none.
  `start_items`: inventory bytes for everything the player starts with, the mode's items and
  any `start_inventory` or `start_inventory_from_pool` (with Guns First, a second copy of a
  progressive weapon as its upgrade; without it, each upgrade as itself). The world
  refuses (once no draw of the mode's own fits them: "Where the world departs from the game")
  starting items the client does not give through a new game, and a `start_inventory`
  copy of an item held once that the pool holds too (the limits and their reasons:
  `worlds/zexion/starting.py`). **`start_inventory_from_pool` working in game** (B1,
  2026-10-28, `lab/ap/live45/`: a Standard seed starting with a Slide Mod, a Progressive Snake
  and 2 Missile Containers from the pool and 1 Energy Tank from `start_inventory`, the pool's
  other Snake plando'd at Kresezoa 25,25; the client and helper 0.30.0, a new game from
  ARCHIPELAGO in slot 4): the spoiler held no Slide Mod at a location and one Snake; the start's
  bytes, read with `grant.py show`, were Energy Tank 4, Missile Container 5, Force Blaster 1
  (Standard's, then always the fresh save's), Snake 1, Slide Mod 1 and no Tunneler; the Snake
  picked up at Kresezoa 25,25 gave the Tunneler (byte 15 at 1, the Snake still 1), the check sent
  once. The same YAML with a `start_inventory` Slide Mod stopped Archipelago's `Generate.py` with the `pool_duplicates`
  error (`lab/ap/live45/refused/generate.log`). **Item plando (`plando_items`) working in
  game**, through Archipelago's own plando (AP 0.6.8, generated with its items plando on: the
  default `plando_options` leave it off, and a first try of `live55` without it ignored the
  plando, `lab/pr118-ingame-checks.md`): besides `live45`'s Snake above, on B1, 2026-11-04
  (`lab/ap/live53/`, develop 345fea7's client and helper, `lab/round5-ingame-checks.md`), in an
  Easy disks-goal seed with another Zexion player (Bob) and a DLCQuest player (Alice), every
  block `from_pool: true` and `force: true`: Alice's Movement Pack at Rex's Kresezoa 25,25 showed
  the logo and "for Alice", Bob's Gravity Harness at Rex's Machinus 24,29 its icon and "for Bob",
  Rex's own OS Install Disk at Machinus 27,24 its stand-in, and Rex's own Intel Chip at Kresezoa
  25,19 its name and its hint; Rex's Missile Box at Bob's Machinus 27,24 arrived with its popup
  ("from Bob", sent with the server's `/send_location`); and on 2026-11-08 (`lab/ap/live55/`,
  PR #118's c0be163, `lab/pr118-ingame-checks.md`) all six of Rex's disks and two Intel Chips
  plando'd into Bob's world arrived, each disk with its count, through `/send_location`. What
  plando may give a player is checked at generation ("Where the world departs from the game").
  `amounts` and
  `options`: the seed's six Energy, missile and bomb amounts and the settings the logic depends
  on (Guns First 10, code 68's tiers 30, 31, 32 and 37, Double Teleport 33, Safety 42 and 43,
  Gates 72 and 73, Scavenger Mode 44; `custom.CHECKED`), for the client to compare with the player's new game.
  `menu`: the randomizer menu as the seed's settings, its Starting Location the world's start
  room.
  The Energy Shield can be placed in any world: it is no inventory byte (its pickup counts as
  Scrap Metal and spawns the shield), so a received one is counted as Scrap Metal and spawned by
  the client's helper (`memory.md`, "Received Energy Shields").

## Where the world departs from the game

The world follows the game's own rules and adds no protection the game does not have (the
owner's principle, `../DEVELOPING.md`, "How it fits together"), but for these, each recorded
where its subject is:

- **The presets** are built as Custom is, from the preset's menu (`custom.Menu.preset`), as the
  game builds each new game's, by the same rule (`custom.resolve`, `custom.pool_items`; since
  2026-10-30, the owner's choice of that over
  drawing only Standard's gun; before, each preset was one fresh save's pool and starting items,
  so every Standard seed started with that save's Force Blaster). What the rule draws in a
  preset is Standard's gun, among the Machine Gun, Force Blaster, Snake and Lance (`randocells.md`,
  "The pool", step 2), and every preset's filler (step 6): no coin flip is left to draw, as
  Standard's Arc Plasma, its only item set both ways, is settled by Random Gun and always pooled,
  and Easy's and OHKO's menus set no item both ways (`data.MODES` menu arrays, read 2026-10-30);
  and each preset's bombs are below 20, so
  its boxes are all Missile Boxes in a fixed number (Easy 17, Standard 6, OHKO 8). Standard's
  start rooms follow the gun ("Which start rooms the world offers"). Where no draw applies the
  items are the fresh saves': Easy's and Standard's but filler exactly, OHKO's but its supplies,
  which the game's placement compresses once more where Archipelago's fill replaces it: 72
  Missile Containers and 8 Missile Boxes where the fresh save had 62 and 9, and 9 fewer Scrap
  (`randocells.md`, "The pool", Checked; `worlds/zexion/test/test_custom.py`,
  `TestThePresetsDraw`; tested only, 2026-10-30; generated 2026-11-02, 8 Standard seeds from
  `develop` 2e3b94e: the Force Blaster twice, the Lance three times, the Snake twice and the
  Machine Gun once, `lab/ap/live51`; not run in game: a preset seed drawn this way, Standard
  with another gun than the Force Blaster).
- **Draws that do not fit the start options are drawn again** (`ZexionWorld.draw_items`, since
  2026-10-30; a guard the game does not need, its menu having no such options): in every mode,
  a draw whose starting items, with `start_inventory`'s and `start_inventory_from_pool`'s, the
  client could not give, such as Standard's Snake drawn for a YAML taking two Progressive Snakes
  from the pool (three, where a new game holds two), is drawn again, up to 64 times
  (`world.DRAWS`), and the seed is refused only when none fits. This weights the game's odds
  toward the draws that fit; the counts are otherwise the game's (`test_world.py`,
  `TestDrawsFitTheStartOptions`; tested only, 2026-10-30; not run in game).
- **Start rooms:** a room from which the starting items reach no location, or from which every
  item does not reach the core (with the core goal) or the Landing Pod (with the OS Install Disks
  goal), is refused or not drawn, where the game would offer PLAY
  ANYWAY; a named room that does not suit the seed's draw (Standard's gun, or a Custom seed's
  coin flips and Random Gun) has its items drawn again first, as the draws above (since
  2026-11-04; "Which start rooms the world offers"). Random Start's score counts the seed's own starting items, not
  `start_inventory` or `start_inventory_from_pool`, as the game counts only its menu's
  (`ZexionWorld.choose_starts`, by the code).
- **Double Teleport:** the second target is drawn among the rooms with which the pair suits the
  seed, and a flagged one only when it counts from the start (a guard, decided by the owner
  2026-10-28: "OHKO: two starts, and only the locations they reach"). With Random Start the
  world draws the start, then the second target, and does not copy the game's draw of the second
  in place of the start (`ZexionWorld.choose_starts`, by the code; the game's:
  `randocells.md`, "Starting Location and the second teleport target").
- **The start opened in the fill** (`ZexionWorld.open_the_start`, from Archipelago's `fill_hook`,
  since 2026-11-03; earlier the same day, from PR #93, one such item as an Archipelago early
  item instead): while the starting state (the starting items and the items placed so far) reaches
  fewer than `START_REACH` (20) of the player's locations that are not excluded (excluded ones
  take no progression), Archipelago's fill, after plando and early items and before it places
  progression, has the world draw at random one of the progression items still in the pool,
  the player's or an item link's the player is in, that, collected, reaches more of them and that
  an empty location of the player's the state already reaches can take (Archipelago's
  `can_fill`: excluded locations, item rules and `non_local_items` hold), or, where none does
  alone, a pair that does together, in two such locations, and locks it there. Archipelago's
  main fill then starts from that reach. Where no such item or pair is left below the target,
  the world stops and logs a warning naming the player and which cause it is: every location
  the starting items reach is excluded or filled by plando; every item that opens the start
  alone is kept out by the player's `non_local_items` (or an item rule); none opens it alone and
  every two that do together are kept out the same way; none opens it alone and too few of those
  locations are free for two that do together; or nothing in the pool opens it. Then the fill
  can fail as before (below). The game's generator gets there
  another way: its LOGIC CHECK, when nothing it wants is reachable, swaps a wanted item it cannot
  reach into a location it has reached (`randocells.md`, "The placement and the winnability
  check"); Archipelago's fill has no such repair. Each item goes where the state already reaches
  it, so the placed items can always be collected, and the pool, the starting items, the start
  rooms and the settings stay the game's; what changes is where those first items lie: the world
  draws them, a few (0 to 9 over the measured sets, most often 2 or 3: "Which start rooms the
  world offers"), always in the player's own locations, in a multiworld
  too (the owner's choice, 2026-11-03: "Always, every game"; the `start_room` option's text and
  the game page say so). A seed that can be won holds, where
  the starting items reach, an item that opens more or a set that opens together though none
  does alone. Such pairs open 7 of Easy's 17 rooms, 9 of Standard's 19 and 276 of OHKO's 663
  start pairs (rooms 3, 7, 10, 15, 25, 27 and 32 in Easy; 2, 3, 7, 10, 15, 25, 27, 30 and 32 in
  Standard; in OHKO, every first room with some second rooms), alongside items that open alone,
  for example Slide Mod with S-Blade, the Wall Jump Boots with the G-Diffuser, the Magnus Armor
  with a Power Core, or two Arc Plasmas (the weapon and its upgrade): measured, 2026-11-03, from
  the presets' data (`data.MODES`' pools and starting items, every taken room and, in OHKO, every
  unflagged second room), every pair of progression items neither of which opens alone, by a
  scratch script (not kept) over `reach.reach`; drawn pools differ. Every preset's start has an
  item that opens alone (seeds 1 to 3 per room and preset, 2026-11-03, a scratch script, not
  kept), so the first step draws a pair only under Custom's settings; later steps can. Where a
  single item opens more, the world draws one, so a seed whose start holds only pairs that
  open it, though the pool has an item that opens it alone, is no longer made; where none does,
  the world draws a pair and such seeds are made. It is there for
  Archipelago's fill, which failed often without it and has not failed with it where an item
  that opens the start can be placed there, in about 75,900 generations of this repo's runs, besides the review's 42,125 ("Which start
  rooms the world offers").
- **Gates Open:** the logic travels by gate as the game's does, but never from R'Talva's gate at
  (51, 34), which the game's logic counts though the gate cannot be used then (a guard, decided
  by the owner 2026-10-28, since a seed that counted it could not be beaten if the gate cannot be
  used: `reach.GATE_TRIGGERS`; the game's side and the run in game: `randocells.md`, "What each
  setting does in the game", Gates).
- **Gates Vanilla with the OS Install Disks goal** becomes Unlocked, OHKO's preset included,
  since that goal places no keys and Vanilla's gates take all four (decided by the owner,
  2026-11-01: "The OS Install Disks goal: the disks, then the ending").
- **Guns First on:** an upgrade started without its gun is started as the gun, since the world
  holds each gun and its upgrade as one progressive item; the game starts it as itself
  (`custom.starting_items`). With it off each upgrade is its own item, as the game counts it.
- **Refused at generation, not clamped** (`custom.problems`): a state the game's menu cannot hold;
  one it allows whose pool can be longer than its places for some coin flip or box draw
  (`custom.most_entries`), which the game would cut at random, keys and items among them
  (`randocells.md`, "The pool", step 7); Abridged Finale with the OS Install Disks goal (decided
  by the owner, 2026-10-27); starting Mega Bombs, until the client can give them
  (`worlds/zexion/starting.py`); and more than 99 OS Install Disks, placed and starting, the most
  the helper's counts show (`world.MAX_DISKS`; the game has no disk count). A pool's keys, items
  and Energy Tanks alone are never more than its places (4 + 27 + 40 at most, of 154).
  Archipelago's own refusal is named too: where a Zexion player's excluded locations outnumber
  their filler (Scrap, traps, Area Maps or Intel Chips, and Energy Shields, whose places the OS
  Install Disks take last: `world.DISC_REPLACES`, or with Scavenger Mode as "Scrap kept with
  Scavenger Mode" says; the traps take some of the Scrap left after
  that, one for one) and the other players' filler does not make up the difference (filler in its
  player's `local_items`, such as Area Maps with Area Map Hints off, counted for that player
  alone; the message says how much other players' filler stays in their own worlds so, such as a
  Zexion player's Area Maps with Area Map Hints off), counted over the whole multiworld after
  plando and every world's `pre_fill`, the seed is refused with the options to change, in place of
  the fill's "Not enough filler items for excluded locations" (`ZexionWorld.stage_pre_fill`, since
  2026-10-26; tested only: `test_world.py`, `TestExcludedLocationsNeedFiller` and
  `TestExcludedLocationsNameThePlayerOver`).
- **Item plando past what the game holds is refused** (`worlds/zexion/plando.py`, from
  `ZexionWorld.pre_fill`, since 2026-11-08): where Archipelago's plando gives the player more of
  an item than the world and its item links made (counted from `generate_basic`), past the
  limits of the starting items where they apply to items found too (`worlds/zexion/starting.py`).
  The limits, and what is not refused, are in `plando.py`'s docstring. It warns, from
  `generate_basic`, where a plando names one of its locations the seed does not have (left out,
  or Secret Shuffle's without it) and no other world of the plando has, which Archipelago alone
  reports only as items it could not place. Tested only (`worlds/zexion/test/test_plando.py`); a
  refused seed never reaches the game.
- **Area Maps stay in their own world** with Area Map Hints off (`ZexionWorld.generate_early` adds
  Area Map to the player's `local_items`, which Archipelago's locality rules turn into an item rule
  on every other player's locations; since 2026-11-09, decided by the owner the same day: "the area
  maps should only be shuffled within the player's own world due to their nature"), **and placed
  there first** (`ZexionWorld.place_area_maps`, from Archipelago's `fill_hook` after
  `open_the_start`, through Archipelago's own `remaining_fill`), in the player's own empty locations
  in this order: excluded ones (only filler goes there), those the starting state
  (`open_the_start`'s, its items placed) does not reach, those it does, and priority ones last, so
  the last three are left to progression in that order (the reason for the order, not measured).
  Left to the fill's last step (`remaining_fill` over every player's filler, in a shuffled order),
  one could find only other players' locations left, and its two swaps per item name run out: "No
  more spots to place". The planning session's round 7 reviews, 2026-11-09, their notes
  `round7/world.md` and `round7/recheck.md` outside the repo, ran seeds through Archipelago 0.6.8's
  `Generate.main` and `Main.main`: beside a player with 30 disks and 16 excluded locations, 11 of 24
  seeds failed so with the Area Maps local and without `place_area_maps`, against 0 of 24 on
  `develop` before they were kept local; with `place_area_maps` (at 920e36b, where the order was
  excluded first and priority last only), none of 1,358 seeds failed so (the only "No more spots"
  left, 10 seeds of a player whose own `non_local_items` holds the filler, fail the same on
  `develop`); the same 1,358 at 4eb50a8, with this order and `remaining_fill`, through the same
  harness (`round7/wrev/gen.py`) in a copy of Archipelago 0.6.8 with no links, each gave the result
  it gave at 920e36b, but for the refusal's reworded message; `test_world.py`,
  `test_the_fill_does_not_strand_one_beside_a_player_short_of_filler` (seed 3 of the tests' harness)
  fails without it, and `test_area_maps_take_excluded_then_unreached_and_leave_priority_last` checks
  the order. The game's pickup reveals the map around the square the Area Map lay in, and a received
  one has none in this world (`memory.md`, "Intel Chips"); the game's randomizer is single-player,
  so its own Area Maps are always its own. Plando goes through the same rule: one put in another
  world is not placed, the world warning why from `generate_basic` (`plando.area_maps_away`; not
  with `force: silent`), and with `force: true` generation stops. Intel Chips (the option on) reveal
  nothing and go anywhere. One Area Map still arriving from elsewhere (the server's console) reveals
  nothing, as before. **Not kept by an item link:** Archipelago reads a group's locality from the
  link's own settings, not its members' `local_items`, so Area Maps in an `item_links` pool can land
  in another member's world and arrive there revealing nothing (by the code; left as it is, as a
  link's items are the players' choice). Tested (`test_world.py`,
  `TestAreaMapsStayInTheirOwnWorld`; `test_plando.py`); working in game, 2026-11-09, B1, develop
  4205871 (`lab/ap/live58`, slot 5, three Zexion players in Easy, two with Area Map Hints off and
  the played one's start Lower Tower with an Area Map plando'd at Guardia 43,22: the spoiler held
  its 8 Area Maps and the other hints-off player's 3 all in their own worlds, the hints-on player's
  7 Intel Chips spread over all three; the two Area Maps picked up, at Guardia 43,22 and 41,7,
  each showed the one usual Area Map popup, revealed the minimap and the map around its square
  and sent one check, the owner's report: `memory.md`, "Intel Chips"). Not run in game: the other
  players' sides (not connected), an Area Map received with the option off, and an item link.
- **Filler:** where the pool has too little filler for the locations left out and the disks,
  ten Missile Containers or Mega Bombs become a box and nine Scrap Metal, as the game's placement
  does, in every mode; with no ten left the seed is refused ("The OS Install Disks goal: the
  disks, then the ending").
- **Energy Shield is filler** (`items.FILLER`, since 2026-11-20, the owner's choice of that
  partial fix), and **a failure remains** with the OS Install Disks goal. Archipelago's
  `Fill.inaccessible_location_rules` (0.6.8), once progression is placed, puts a rule on the
  empty locations of the multiworld that the placed items cannot reach, and forbids important
  items (progression and useful) of a player not on `accessibility: minimal` there; only filler,
  traps and a minimal player's own items can go in them. How many are empty and unreachable
  varies: none in most seeds, and in the others 1 to 35 (the logic review's wrap of
  `inaccessible_location_rules`, seeds 100 to 199, 2 Zexion players: at 30 disks 27 of 97 seeds
  had any, at most 35, and 5 to 123 locations were unreachable counting the filled ones; at 16
  disks 19 of 100 had any, at most 34). With the disks goal on `accessibility: full` the disks
  take the filler those locations need, and the full player's useful items (the Navcore, and
  the Energy Shields while they were useful) are left with no legal place: "No more spots to
  place N items", or "Unable to fill all locations" or "Not enough locations for progression
  items". Nothing reads the shield's classification (no rule or hint) but
  `items.classification`, which sets it, and `stage_pre_fill`'s count of filler through
  Archipelago's `advancement` and `useful`; the code 50 is read, not its classification, by
  `custom.FILLER_ODDS` (the draw), `world.DISC_REPLACES`, `world.filler_needed`'s `spare` (the
  disks' room), `plando.MANY` (counts a plando may make), `starting.py`'s refusal to start with one and
  `reach.UNREAD` (kept out of a seed's inventories). The client reads only a scouted item's
  progression and trap flags (`client/aplabels.py`), so only Archipelago's fill sees the
  change; the item the game and the client give is the same. The Navcore (32) stays useful, so
  the limit remains. Failures out of 100 seeds before and after the change, measured 2026-11-20
  with Archipelago 0.6.8 (seeds 100 to 199, a Zexion player with `accessibility: full` and one
  with `minimal`, both Easy, Standard and OHKO weights 1:1:1; Method, below):

  | Case | Before | After |
  |---|---|---|
  | both on 16 disks (12 required; the options' defaults) | 3 | 1 |
  | both on 30 disks | 29 | 28 |
  | full on 30 disks, minimal on the core goal | 5 | 5 |
  | full on 30 disks, other player on `accessibility: items` | not run | 0 |
  | two players on full, 30 disks | not run | 0 |
  | full on the core goal, minimal on 16 or 30 disks; both on the core goal; default options; two minimal players; a minimal player alone; a minimal player with a Hollow Knight player | 0 | 0 |

  The before failures at 16 disks were seeds 100, 110 and 165, the after one 110 (a Navcore); at
  30 the unplaced items before were the Navcore and up to two Energy Shields (in the 16 disks
  seeds, up to six), after the Navcore alone (17 seeds), "Unable to fill all locations" (8) or
  "Not enough locations for progression items" (3): the shields only mattered at 16 disks, and
  with 30 the multiworld has about 2 filler items (31 + 31 less 60) for up to about 35 empty
  restricted locations, which no classification of an item the game gives fixes. Not made worse by the change, over seeds 0 to 299 (the same
  seeds before and after, the same failures): one Zexion player drawing every option at random
  (the presets' menus: 294 generated and 6 refused; Custom: 246 generated and 54 refused, 51 of
  them for Abridged Finale with the disks goal); two such Custom and preset players (240
  generated, 58 refused, 2 failed, both before and after: seed 48's "Not enough locations for
  progression items" and seed 108's "Unable to fill all locations"); two preset players (279
  generated and 4 failed before, seeds 19, 198, 231 and 293, all this failure with shields
  among the unplaced items; 280 and 3 after, seeds 19 and 293 a Navcore left and seed 198
  "Unable to fill all locations"). What would fix it is not decided ("Not yet decided").
  Status: measured, 2026-11-20, with Archipelago 0.6.8 (generation only; not run in the game,
  where the item is unchanged). Build: none (the world's own fill; Archipelago 0.6.8). Method:
  `Generate.main` and `Main.main` with `--spoiler_only` over the seeds above, the "after" on this
  change and the "before" on the world at `develop` 012ebab (a second Archipelago checkout), the
  player files and the batch script kept local in `lab/r7-world/`, which is not in the repo; the
  empty restricted locations from the logic review's wrap of `Fill.inaccessible_location_rules`
  (`lab/r7-world/review/`). Evidence: the failures' text in the runs; `lab/r7-world/results/`;
  `worlds/zexion/test/test_world.py`, `test_the_energy_shield_is_filler_and_the_navcore_is_not`.
- **The draws** (coin flips, Random Gun, boxes, filler) use the world's own random numbers: the
  game's counts and odds, not its exact draws; Archipelago's fill replaces the game's placement
  (`worlds/zexion/custom.py`).
- **Missile and Bomb Boxes in the rules** are counted as the game's generator counts them
  (`randocells.md`, "The evaluator works on a table of 64 counts", read again 2026-10-29): a held
  box never counts toward Missile Containers or Mega Bombs (codes 1 and 2) in a list's needs, nor
  toward the X-Missile's five containers, so with Bulk Missiles a Custom seed can leave out
  locations whose lists need ten or more containers ("??? 48,20" under Secret Shuffle, by regions
  450 and 452 to 451), as the game's own logic does; a box entry in a list, which would raise
  another entry's need, is not modeled, and no B1 list has one. **One difference, stricter than
  the game:** the generator counts a Custom seed's starting missiles as that many Missile
  Containers (`0xE5450`), while the world holds them as boxes of ten and the rest as containers
  (`custom.starting_items`, as the new game gives them), so from 10 starting missiles the world's
  rules count fewer containers than the game's. No preset starts with 10 or more.
- **Traps** (`trap_percentage`, 15 by default, and a weight for each) are not the game's: the
  game's randomizer places none. They take the place of the pool's Scrap left after the locations
  left out and the disks have taken theirs (`ZexionWorld.add_traps`; with Scavenger Mode only the
  Scrap past the kept 10: below), never an Area Map or an
  Energy Shield, and no rule reads them or the Scrap, so the logic is unchanged. Each copies an
  enemy's touch the game already has (`memory.md`, "The Phazo's disruption", "The Balorb's
  disorienting wave"), longer, past a shield and AILMENTS, and looking important (a Zexion trap
  as one of its owner's upgrades, keys or OS Install Disks), kept by the owner's decisions,
  2026-11-11.
- **Scrap kept with Scavenger Mode** is not the game's: the game's randomizer draws its filler
  and keeps what it drew. With Scavenger Mode, scrap is the main thing that
  refills ammunition past what a save tops up and what each container and box adds once
  (`randocells.md`, "What refills ammunition with Scavenger Mode"), and the disks and the traps
  would otherwise take it, so at least 10 of the player's pool items stay Scrap, 46 to 48, the
  keys' places made Scrap Metal counted (`world.SCAVENGER_SCRAP`; 10 is the owner's choice,
  2026-12-31, not a game rule). A location left out takes Scrap only past them, then an Area Map;
  the disks take Area Maps first, then Energy Shields, then the Scrap past them; the traps take
  only Scrap past them (`goal_pool`, `add_traps`, `filler_needed`). Where the pool has too little
  filler for that, ten Missile Containers or Mega Bombs become a box and nine Scrap Metal, as
  elsewhere, and where that cannot make enough either, generation stops and names the most OS
  Install Disks that fit; the count is never lowered for the player. So with 12 or more disks
  expect no Area Map or Intel Chip, and usually no Energy Shield: of 2,000 drawn pools a base,
  none had an Area Map left at 16 disks (at 12, 5 in OHKO and none in Easy or Standard), and 9 to
  98 an Energy Shield at 16. Measured by generation,
  2026-12-31, Custom mode from each base with the disks goal, random starts, scratch scripts not
  kept: the default 16 disks fit in all of 400 seeds a base, needing no more compression (at most
  21 did in Easy and Standard and 22 in OHKO without it), and the option's 30 in all of 200 seeds
  a base, at 0 and 100% traps. Scrap received from another world drops as the game's own does,
  through the helper (`memory.md`, "Received scrap": seen in game on B1; on B4 a received Scrap Metal, 2026-12-31,
  the other two not).
  Kept Scrap does not make a supply that cannot run out.
  Known limits. Item plando that makes new items can leave fewer than 10 in the seed: Archipelago
  leaves the excess filler out (8 Intel Chips the pool no longer held, with 30 disks: 2 Scrap
  placed, in each of five seeds). The minimum does not protect the very start: from the Landing
  Pod on Easy's or Standard's starting items, all three locations in reach need missiles. And
  naming Scrap in `local_items` or `non_local_items` can stop Archipelago's fill, as Scrap may
  be all the filler left: with two Zexion players on the disks goal, both naming all three, 7 of
  60 seeds stopped at 16 disks and 32 of 60 at 30 (one naming them: 3 to 7, and 14 to 18); none
  with Scavenger Mode off.
- **The ASSIST lock** (`allow_assists`, off by default) is a protection the game does not have
  (the game's randomizer menu has no assist setting: `randocells.md`, "The randomizer menu's
  settings"), kept by the owner's decision, 2026-10-27.
- **No Guarantee** is not offered: B1's menu cannot set it (`randocells.md`, "The randomizer
  menu's settings"); Archipelago's `accessibility: minimal` is the nearest thing.

## Not yet decided

- **The OS Install Disks goal with another player on `accessibility: minimal`:** the fill can
  still stop (a Navcore with no legal place, or too little filler: "Where the world departs from
  the game", "Energy Shield is filler"), 28 of 100 seeds at 30 disks. Not decided: a refusal
  before the fill that names the options (the world cannot know which seeds fail: where the
  locations lie depends on the placement), or fewer disks for the options' range when another
  player is on minimal. Documented in the OS Install Disks option's text and the game page.
  A proposal from the logic review of PR 193, not implemented: have `fill_hook` place the full
  player's own Navcore in one of their own non-excluded empty locations before the main fill
  (as `open_the_start` places items there), so the Navcore never needs a place the minimal
  rule forbids. It would fix the Navcore failures (17 of the 28 at 30 disks), not the too-little
  filler ones (11 of 28). The trade-off: a new departure from Archipelago's fill, which places
  the Navcore where the fill puts it, with one item's place decided by the world; the owner
  decides.
- **Gun names in Guns First off seeds:** each gun item is one copy, the gun alone, but keeps
  its "Progressive" name (Progressive Machine Gun and the like, `worlds/zexion/items.py`).
  Whether to name them as the game does is not decided.
