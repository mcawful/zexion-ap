"""client/state.py: the client's state built from slot data, and what each part resets (no AP)."""

from __future__ import annotations

import pytest
from fakes import connection, slot_data

from client import discs, game, ids, native, patterns, session, state


def test_the_waiting_held_traps_record_is_read_for_traps_only() -> None:
    codes = [17, ids.DISRUPTION_TRAP, ids.DISORIENT_TRAP]
    assert state.stored_held([2, 1, 1], codes) == [1, 2]
    assert state.stored_held([0, 9, True, "1", -1], codes) == [], "only traps, in range"
    assert state.stored_held(None, codes) == [] and state.stored_held({"1": 1}, codes) == []


def test_the_traps_held_at_a_first_connection() -> None:
    codes = [17, ids.DISRUPTION_TRAP, ids.DISORIENT_TRAP]
    assert state.held_traps(None, codes, 0) == [1, 2]
    assert state.held_traps(None, codes, 2) == [2], "not those the session handed over itself"
    assert state.held_traps(1, codes, 0) == [], "a stored count: they pop up as new items"


def test_this_worlds_own_traps_come_from_the_slot_data() -> None:
    assert connection().traps == {}, "a seed from before the traps lists none"
    conn = connection(trap_locations=[[3, ids.DISRUPTION_TRAP], [40, ids.DISORIENT_TRAP]])
    assert conn.traps == {3: ids.DISRUPTION_TRAP, 40: ids.DISORIENT_TRAP}
    for bad in ([[3, 46]], [[200, ids.DISRUPTION_TRAP]], [3], "x"):
        with pytest.raises(state.UnsupportedSeed):
            state.Connection.from_slot_data(slot_data(trap_locations=bad), 0, 1)


def test_the_trap_looks_come_from_the_slot_data() -> None:
    assert connection().trap_looks == {}, "a seed from before the looks lists none"
    conn = connection(trap_looks=[[3, 24], [40, ids.DATA_DISC]])
    assert conn.trap_looks == {3: 24, 40: ids.DATA_DISC}
    for bad in ([[3, ids.DISRUPTION_TRAP]], [[3, 250]], [[200, 24]], [3], "x"):
        with pytest.raises(state.UnsupportedSeed):
            state.Connection.from_slot_data(slot_data(trap_looks=bad), 0, 1)


def test_a_connection_reads_the_seed_from_its_slot_data() -> None:
    conn = state.Connection.from_slot_data(
        slot_data(
            hints=[[1, 3392510_520, 16]],
            allow_assists=False,
            intel_chip=True,
            death_link=True,
            goal="os_install_disks",
            discs_required=3,
            discs_placed=5,
            disc_locations=[12],
        ),
        team=0,
        slot=2,
    )
    assert conn.mode == "Standard" and conn.plan.start == (5, 326, 449)
    assert conn.foreign == [3], "location 9 is not kept"
    assert conn.hint_targets == [[1, 3392510_520, 16]]
    assert conn.lock_assists and conn.intel_chip and conn.death_link_on
    assert conn.hunt == discs.DiscHunt(3, 5, 0, frozenset({12}))
    assert not conn.items_listed and conn.awaiting_backlog
    assert conn.newgame is None


def test_the_options_off_set_none_of_them() -> None:
    conn = connection()
    assert conn.hint_targets == []
    assert not conn.lock_assists and not conn.intel_chip and not conn.death_link_on
    assert conn.hunt is None


@pytest.mark.parametrize(
    "key", ["hints", "intel_chip", "location_items", "menu", "goal", "mode", "locations"]
)
def test_slot_data_this_client_cannot_read_is_an_unsupported_seed(key) -> None:
    slot = slot_data()
    del slot[key]
    with pytest.raises(state.UnsupportedSeed, match="version of the Zexion world"):
        state.Connection.from_slot_data(slot, team=0, slot=1)


@pytest.mark.parametrize(
    "changes", [{"goal": "boss"}, {"menu": []}, {"start_items": []}, {"options": {"42": 2}}]
)
def test_slot_data_values_this_client_cannot_read_are_an_unsupported_seed(changes) -> None:
    # A goal it does not know, or a value of another kind.
    with pytest.raises(state.UnsupportedSeed):
        state.Connection.from_slot_data(slot_data(**changes), team=0, slot=1)


def test_the_data_storage_keys_are_per_team_and_slot() -> None:
    conn = state.Connection.from_slot_data(slot_data(), team=1, slot=4)
    assert conn.key("found") == conn.found_key == "zexion_found_1_4"
    keys = {conn.shield_key, conn.found_key, conn.popped_key, conn.announced_key, conn.hints_key}
    assert len(keys) == 5 and all(k.endswith("_1_4") for k in keys)


def test_a_new_helper_is_told_everything_again() -> None:
    told = state.HelperState()
    assert told.assists.sent is None and told.intel.sent is None
    assert told.discs.sent is None and told.offline_sent == {}
    # It may hold an earlier client's labels: taken back unless this seed's are sent.
    assert told.labels_held and told.labels_for is None and not told.labels_refused
    assert not told.client_back_sent and not told.other_save_sent


def test_leaving_the_seeds_save_starts_the_next_load_afresh() -> None:
    load = state.LoadState(seed_loaded=True, save_collected={1, 2}, goal_withheld=True)
    load.return_home.reminded = True
    load.assists_want = load.intel_want = load.feats.known = True
    load.leave()  # the goal withheld is said again; the feats guard asked afresh
    assert load == state.LoadState()


# --- received items' popups -----------------------------------------------------------------


def test_with_no_count_stored_everything_held_counts_as_handed_and_is_stored_at_once() -> None:
    for absent in (None, "x", -1, True):
        assert state.announced_start(absent, 5, 0) == 5
        assert state.announced_to_store(5, absent, None) == 5, "the key is made at once"
    assert state.announced_start(None, 0, 0) == 0
    assert state.announced_to_store(0, None, None) == 0, "even with nothing held"


def test_a_stored_count_starts_the_session_capped_at_the_items_held() -> None:
    assert state.announced_start(3, 5, 0) == 3
    assert state.announced_start(9, 5, 0) == 5
    assert state.announced_to_store(3, 3, None) is None, "nothing new: nothing stored"


def test_a_shield_count_that_is_not_a_count_pauses_shields_rather_than_reading_as_none() -> None:
    assert state.shield_count(None) == 0, "none stored: none given"
    assert state.shield_count(0) == 0 and state.shield_count(4) == 4
    for bad in ("x", -1, True, 2.5, [1]):
        assert state.shield_count(bad) is None, "every received shield would be given again"


def test_a_reconnect_does_not_hand_over_again_what_the_session_did_before() -> None:
    # Its last count may not have reached the server before the connection ended.
    assert state.announced_start(3, 5, handed=5) == 5
    assert state.announced_start(3, 5, handed=9) == 5
    assert state.announced_start(3, 5, handed=2) == 3


def test_new_popups_handed_over_are_stored_and_a_failed_store_is_sent_again() -> None:
    assert state.announced_to_store(5, 3, None) == 5
    assert state.announced_to_store(5, 3, 4) == 5
    # The store failed: sent stays as it was, so the next poll sends it again.
    assert state.announced_to_store(5, 3, None) == 5
    # It went through; the server's echo is not here yet: not sent again.
    assert state.announced_to_store(5, 3, 5) is None
    assert state.announced_to_store(5, None, 5) is None
    assert state.announced_to_store(4, 5, None) is None, "another client of the slot is ahead"


# --- what is said once ------------------------------------------------------------------------


def test_a_message_is_said_once_until_it_changes() -> None:
    said = state.SayOnce()
    assert said("helper", "a") and not said("helper", "a")
    assert said("game", "a"), "topics are apart"
    assert said("helper", "b") and said("helper", "a")
    said.clear("helper")
    assert said("helper", "a")
    assert said("read", "x") and said("read detail", "y")
    said.clear("read", "read detail")  # a read that worked, or the game closed
    assert said("read", "x") and said("read detail", "y")


def test_the_save_loaded_line_names_the_games_slot() -> None:
    assert state.save_loaded((4).to_bytes(4, "little") + bytes(10)) == (
        "This seed's save is loaded (slot 5): items and checks go through."
    )
    assert "(slot" not in state.save_loaded(b"")  # no stamp read: the slot left out
    assert "(slot" not in state.save_loaded((0xFFFFFFFF).to_bytes(4, "little"))


def test_a_seed_that_names_no_data_is_120s_and_fits_only_120s_games() -> None:
    old = slot_data()
    del old["data_build"]
    conn = state.Connection.from_slot_data(old, team=0, slot=1)
    assert conn.data_build == patterns.OLD_DATA_BUILD
    windows, linux = patterns.KNOWN_BUILDS[0], patterns.KNOWN_LINUX_BUILDS[0]
    assert state.seed_build_line(conn.data_build, linux) is None
    line = state.seed_build_line(conn.data_build, windows)
    assert "made for Zexion 1.20 and this game is Zexion 1.22" in line
    assert "won't be started as a new game" in line and "goes on as before" in line
    assert "generated again with this release's Zexion APWorld" in line


def test_a_122_seed_on_the_120_linux_build_is_not_for_it() -> None:
    conn = state.Connection.from_slot_data(slot_data(), team=0, slot=1)
    assert state.seed_build_line(conn.data_build, patterns.KNOWN_BUILDS[0]) is None
    line = state.seed_build_line(conn.data_build, patterns.KNOWN_LINUX_BUILDS[0])
    assert "made for Zexion 1.22 and this game is Zexion 1.20" in line
    assert "Zexion AP 2.0.0's APWorld" in line


def test_a_seed_of_data_the_client_does_not_know_asks_for_a_newer_client() -> None:
    line = state.seed_build_line("f" * 12, patterns.KNOWN_BUILDS[0])
    assert "doesn't know" in line and "newer release" in line
    assert state.seed_build_line("", patterns.KNOWN_BUILDS[0]) is not None  # names nothing


def test_a_game_the_client_cannot_use_is_said_plainly() -> None:
    unknown = state.attach_failed(game.UnknownBuild("timestamp 0x1234 and image size 0x5678"))
    assert "isn't supported yet" in unknown and "0x" not in unknown
    assert state.REPORT in state.attach_failed(game.PatternError("pattern matched 2 times"))
    assert "0x" not in state.attach_failed(game.GameError("read at 0x1000 failed"))
    denied = state.attach_failed(game.AccessDenied("opening Zexion.exe failed: (error 5)"))
    assert "administrator" in denied and "error 5" not in denied


def test_the_mod_failing_is_said_plainly_unless_the_player_can_fix_it() -> None:
    fixable = state.helper_failed(native.ModFixable("it isn't installed; copy the two files"))
    assert "it isn't installed; copy the two files" in fixable
    off = native.ModDisabled("The mod is turned off.")
    assert state.helper_failed(off) == "The mod is turned off."
    internal = state.helper_failed(native.HelperError("no reply within 2.0 s"))
    assert "no reply" not in internal and "didn't start" in internal
    assert "zexion_ap.dll and version.dll" in internal
    assert state.helper_failed(native.GameExited("the game has exited")) is None


def test_a_mod_that_doesnt_match_the_client_is_said_to_be_so() -> None:
    line = state.helper_failed(native.ModMismatch("the mod is version 1, this client 2; copy"))
    assert line.startswith("The Zexion mod and this client don't match: the mod is version 1")
    assert "Until they do, new games" in line


def test_leaving_this_seeds_save_says_items_wait() -> None:
    # The server still sends items: they are given once this seed's save is loaded again.
    for line in (state.SAVE_CLOSED, state.OTHER_SAVE):
        assert "wait until" in line and "received" not in line


# --- reconnects, a lost helper, the goal ------------------------------------------------------


def test_reload_mod_says_whether_the_mod_unloaded() -> None:
    unloaded, line = state.reload_reply("bye")
    assert unloaded and "loading it again" in line
    unloaded, line = state.reload_reply(None)  # the request failed: it unloads itself
    assert unloaded and "didn't answer" in line
    unloaded, line = state.reload_reply("error a menu is open; not unloading")
    assert not unloaded and "with a menu open" in line
    unloaded, line = state.reload_reply(f"error {state.FEATS_HELD}; not unloading")
    assert not unloaded and "Load a save and try /reload_mod again" in line
    reply = "error the frame hook was replaced by something else; not unloading"
    unloaded, line = state.reload_reply(reply)
    assert not unloaded and "(the frame hook was replaced by something else)" in line
    assert "restart Zexion" in line, "advice that does not hinge on a menu"


def test_the_goal_is_the_ending_with_enough_disks_seen_begin_or_not() -> None:
    assert state.goal_reached(True, None, 0), "the core goal: the ending"
    assert state.goal_reached(True, 3, 3)
    assert not state.goal_reached(True, 3, 2), "too few disks"
    assert not state.goal_reached(False, 3, 9), "no ending"


def test_the_feats_guard_is_asked_every_few_seconds_until_it_is_on() -> None:
    check, said = state.FeatsCheck(), state.SayOnce()
    assert check.due(0.0) and not check.due(4.9) and check.due(5.0)
    assert check.seen("off", True, 5.0, said) is None, "not on yet: no frame has found it"
    assert check.seen("on", True, 6.0, said) is None and check.known
    assert not check.due(100.0), "on: not asked again this load"


def test_a_guard_on_without_all_of_it_is_said_once() -> None:
    said = state.SayOnce()
    check = state.FeatsCheck()
    line, detail = check.seen("on:the_slot_could_not_be_written", True, 0.0, said)
    assert line == state.FEATS_UNGUARDED
    assert detail == "not all in place: the_slot_could_not_be_written"
    assert "some of them may still be earned" in line
    assert check.known and not check.due(10.0)
    # The next load (a new check), the same again: not said twice.
    assert state.FeatsCheck().seen("on:the_slot_could_not_be_written", True, 0.0, said) is None
    # A load with all of it in place, then one without: said again.
    assert state.FeatsCheck().seen("on", True, 0.0, said) is None
    assert state.FeatsCheck().seen("on:x", False, 0.0, said) is not None, "in a menu too"


def test_a_guard_still_off_in_play_is_said_once() -> None:
    # A save the helper never takes for an AP save.
    said = state.SayOnce()
    check = state.FeatsCheck()
    assert check.seen("off", False, 0.0, said) is None, "a menu does not start the wait"
    assert check.seen("off", True, 1.0, said) is None
    assert check.seen("off", False, 20.0, said) is None, "said only with the save in play"
    assert check.seen("off", True, 10.9, said) is None
    line, detail = check.seen("off", True, 11.0, said)
    assert line == state.FEATS_OFF and "after 10 s in play" in detail
    assert "achievements may be earned in this save" in line
    assert not check.known and check.seen("off", True, 16.0, said) is None, "once"
    # It comes on after all: known, and the warning may come again on a later load.
    assert check.seen("on", True, 21.0, said) is None and check.known
    later = state.FeatsCheck()
    later.seen("off", True, 0.0, said)
    assert later.seen("off", True, 10.0, said) is not None
    assert state.FeatsCheck().seen("", True, 0.0, said) is None, "no field: as off"


def test_a_load_ended_while_away_ends_the_hold_and_undresses() -> None:
    # The connection dropped with this seed's save loaded, and the player went back to the
    # title (Session.look_away, in a thread): the ending's hold, the labels and the disk count
    # go, for the next connection to the seed too (it carries on with the same SeedState).
    seed = state.SeedState(("seed", 0, 1), session.Session(connection().plan), dressed=True)
    seed.session.holding, seed.session._goal_before = True, True
    seed.discs_told, seed.session.announced = True, 4
    seed.end_load()
    assert not seed.dressed and not seed.session.holding and seed.session._goal_before is None
    assert seed.discs_told and seed.session.announced == 4, "the seed's, not the load's"


def test_the_language_is_said_outside_the_default_english_and_english_hd() -> None:
    # hello's lang (native/README.md): "-" the default English, a translation's folder name.
    assert state.language_line("-") is None
    assert state.language_line("English(HD)") is None
    assert state.language_line("?") is None, "not known (an offline cache without the keys)"
    assert state.language_line("") is None, "a helper without the field"
    line = state.language_line("Brazilian_Portuguese")
    assert line is not None and line.startswith("Zexion is set to Brazilian Portuguese:")
    assert "default English" in line and "English(HD)" in line
    assert state.language_line("Japanese") is not None


def test_the_others_are_the_stand_ins_but_the_own_disks_and_traps() -> None:
    items = [46] * 154
    items[3], items[20], items[30], items[40], items[9] = 47, 48, 48, 48, 48
    conn = state.Connection.from_slot_data(
        slot_data(
            location_items=items,
            goal="os_install_disks",
            discs_required=1,
            discs_placed=1,
            disc_locations=[20],
            trap_locations=[[30, ids.DISRUPTION_TRAP]],
        ),
        team=0,
        slot=1,
    )
    assert conn.foreign == [3, 20, 30, 40], "location 9 is not kept"
    assert conn.others == {3, 40}, "the own disk (20) and the own trap (30) follow the save"


def test_an_own_disk_is_never_among_the_others_whatever_the_goal() -> None:
    items = [46] * 154
    items[3], items[20] = 47, 48
    conn = state.Connection.from_slot_data(
        slot_data(location_items=items, goal="core", disc_locations=[20]), team=0, slot=1
    )
    assert conn.hunt is None and conn.foreign == [3, 20]
    assert conn.others == {3}, "the slot data's own disks follow the save with the core goal too"


def test_only_the_others_the_server_has_checked_are_kept_collected() -> None:
    items = [46] * 154
    items[3], items[20], items[40] = 47, 48, 48
    conn = connection(
        location_items=items,
        goal="os_install_disks",
        discs_required=1,
        discs_placed=1,
        disc_locations=[20],
    )
    base = ids.LOCATION_ID_BASE
    # A release checks every location: the others' are kept collected, the rest are not.
    assert state.others_gone(conn, {base + i for i in range(154)}) == {3, 40}
    assert state.others_gone(conn, {base + 3, base + 20, base + 7}) == {3}
    assert state.others_gone(conn, set()) == set()


# --- how a poll's step gives, and what it records (plan_give, after_step) -----------------------

NONE, LET_GO, LOST = state.Reattach.NONE, state.Reattach.LET_GO, state.Reattach.LOST
HELPER, MOD, DIRECT = state.Grants.HELPER, state.Grants.MOD, state.Grants.DIRECT
NOW = 1000.0


@pytest.mark.parametrize(
    ("case", "helper", "mod", "linux", "run", "expected"),
    [
        # What it gives through, give, keep_traps, waiting, linux_waiting, the run's reattach after.
        ("Windows helper", True, False, False, {}, (HELPER, True, False, False, False, NONE)),
        ("no helper", False, False, False, {}, (DIRECT, True, False, False, False, NONE)),
        (
            "lost helper held for",
            False, False, False, dict(reattach=LOST),
            (DIRECT, False, False, True, False, LOST),
        ),
        (
            "lost helper held for once only: the last step failed or waited",
            False, False, False, dict(reattach=LOST, step_failed=True),
            (DIRECT, True, False, False, False, NONE),
        ),
        (
            "let go helper is attached again by the poll, not waited for here",
            False, False, False, dict(reattach=LET_GO),
            (DIRECT, True, False, False, False, LET_GO),
        ),
        (
            "swap pending keeps the traps for the helper to come",
            False, False, False, dict(swap_pending=True),
            (DIRECT, True, True, False, False, NONE),
        ),
        (
            "swap pending, helper there: nothing to keep for",
            True, False, False, dict(swap_pending=True),
            (HELPER, True, False, False, False, NONE),
        ),
        ("Linux helper configured", False, True, True, {}, (MOD, True, False, False, False, NONE)),
        (
            "Linux helper after failed steps, fewer than LINUX_DIRECT_AFTER",
            False, True, True, dict(linux_failed=state.LINUX_DIRECT_AFTER - 1),
            (MOD, True, False, False, False, NONE),
        ),
        (
            "Linux helper after LINUX_DIRECT_AFTER failed steps: written directly",
            False, True, True, dict(linux_failed=state.LINUX_DIRECT_AFTER),
            (DIRECT, True, False, False, False, NONE),
        ),
        (
            "Linux helper lost or not configured yet, the hold running",
            False, False, True, dict(linux_back_by=NOW + 5),
            (DIRECT, False, False, False, True, NONE),
        ),
        (
            "Linux helper not configured, the hold over: written directly",
            False, False, True, dict(linux_back_by=NOW - 1),
            (DIRECT, True, False, False, False, NONE),
        ),
        (
            "Linux helper not configured after LINUX_DIRECT_AFTER failures, the hold running",
            False, False, True, dict(linux_failed=state.LINUX_DIRECT_AFTER, linux_back_by=NOW + 5),
            (DIRECT, False, False, False, True, NONE),
        ),
        (
            "Linux helper configured, a hold that is left over does not matter",
            False, True, True, dict(linux_back_by=NOW + 5),
            (MOD, True, False, False, False, NONE),
        ),
        (
            "the Linux build's hold is not the Windows helper's",
            False, False, True, dict(reattach=LOST, linux_back_by=NOW - 1),
            (DIRECT, False, False, True, False, LOST),
        ),
    ],
)  # fmt: skip
def test_a_polls_step_gives_through_what_the_helpers_state_says(
    case, helper, mod, linux, run, expected
) -> None:
    plan = state.plan_give(state.GameRun(**run), helper=helper, mod=mod, linux_game=linux, now=NOW)
    grants, give, keep, waiting, linux_waiting, reattach = expected
    assert plan == state.GivePlan(grants, give, keep, waiting, linux and not helper, linux_waiting,
                                  reattach), case  # fmt: skip


def planned(**changes) -> state.GivePlan:
    fields = dict(
        grants=DIRECT, give=True, keep_traps=False, waiting=False, linux=False,
        linux_waiting=False, reattach=NONE,
    )  # fmt: skip
    fields.update(changes)
    return state.GivePlan(**fields)


# The expected of each case is (the failure to handle, whether a lost Windows helper is forgiven,
# step_failed, linux_failed) after the step.
FAILURES = state.Failure


@pytest.mark.parametrize(
    ("case", "plan", "run", "error", "helper", "in_play", "expected"),
    [
        (
            "the Windows helper fails the first step",
            planned(grants=HELPER), {}, True, True, True,
            (FAILURES.HELPER, False, True, 0),
        ),
        (
            "the Windows helper fails the step again: left to the usual retry",
            planned(grants=HELPER), dict(step_failed=True), True, True, True,
            (FAILURES.HELPER, True, True, 0),
        ),
        (
            "the Linux helper fails a step: dropped, one more in a row",
            planned(grants=MOD, linux=True), dict(linux_failed=1), True, False, True,
            (FAILURES.LINUX_MOD, False, False, 2),
        ),
        (
            "a held step for a lost Windows helper",
            planned(waiting=True, give=False), {}, False, False, True,
            (None, False, True, 0),
        ),
        (
            "a step that goes through the Windows helper in play ends the failures",
            planned(grants=HELPER), dict(step_failed=True), False, True, True,
            (None, False, False, 0),
        ),
        (
            "a step through the Windows helper not in play does not",
            planned(grants=HELPER), dict(step_failed=True), False, True, False,
            (None, False, True, 0),
        ),
        (
            "a step written directly with no Windows helper leaves the count",
            planned(), dict(step_failed=True), False, False, True,
            (None, False, True, 0),
        ),
        (
            "a step through the Linux helper in play ends its failures in a row",
            planned(grants=MOD, linux=True), dict(linux_failed=2), False, False, True,
            (None, False, False, 0),
        ),
        (
            "the direct step after LINUX_DIRECT_AFTER failures ends them too",
            planned(linux=True), dict(linux_failed=state.LINUX_DIRECT_AFTER), False, False, True,
            (None, False, False, 0),
        ),
        (
            "a Linux step not in play leaves them",
            planned(grants=MOD, linux=True), dict(linux_failed=2), False, False, False,
            (None, False, False, 2),
        ),
        (
            "a step held back for the Linux helper is no step that went through",
            planned(linux=True, linux_waiting=True, give=False), dict(linux_failed=2),
            False, False, True,
            (None, False, False, 2),
        ),
    ],
)  # fmt: skip
def test_what_a_step_leaves_in_the_run(case, plan, run, error, helper, in_play, expected) -> None:
    after = state.after_step(
        plan, state.GameRun(**run), error=error, helper=helper, in_play=in_play
    )
    failure, forgive, step_failed, linux_failed = expected
    assert after == state.AfterStep(failure, forgive, step_failed, linux_failed), case


def test_a_new_game_run_starts_with_no_hold_no_retry_and_no_mismatch() -> None:
    # game_closed puts one in place of the run: the next game's helper is attached with none of
    # the last one's holds, failures or retries.
    fresh = state.GameRun()
    assert fresh.reattach is NONE and not fresh.mismatched and not fresh.swap_pending
    assert fresh.helper_retry_at == fresh.helper_back_by == fresh.attach_again_at == 0.0
    assert fresh.linux_back_by == 0.0 and fresh.linux_failed == 0 and not fresh.step_failed
    assert not fresh.reload_mod_pending and not fresh.disarm_pending
