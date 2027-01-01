"""The client's state, grouped by how long each part lasts (client/zexion_client.py keeps one of
each, or None).

- ``Connection``: one per Connected, from the seed's slot data; None while disconnected.
- ``HelperState``: what one attached helper has been told; a new one each time a helper is
  attached, so a helper still loaded from before is told everything again.
- ``SeedState``: what carries over reconnections to the same seed and slot (the session, the
  save dressed, the received Energy Shields, the Area Map hints this client stored, DeathLink's
  queue); started afresh for another seed or slot.
- ``LoadState``: what the polls found of the loaded save of this seed; mostly started afresh
  when no save of the seed is loaded, or when the game closes.

Also the decisions the game loop makes from that state, as pure functions: the count of
received items' popups handed over, kept on the server (``announced_start``), the server's
count of Energy Shields given (``shield_count``), ``SayOnce`` for messages that would repeat
each poll, and the player's lines when the game or the mod can't be used (``attach_failed``,
``helper_failed``, ``reload_reply``, ``FeatsCheck``). No Archipelago imports, so the tests
build them from slot data.
"""

from __future__ import annotations

import enum
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from . import (
    aplabels,
    deathlink,
    discs,
    game,
    ids,
    native,
    patterns,
    save_patch,
    session,
    shields,
)


class UnsupportedSeed(ValueError):
    """The slot data is not what this client reads: a seed from another version of the world."""


class NewGame(enum.Enum):
    """The AP new game (client/newgame.py): armed in the helper, or what became of it."""

    ARMED = "armed"
    DONE = "done"  # a new game holds the seed; armed again once its save is in play
    UNAVAILABLE = "unavailable"  # the seed's starting items cannot make one


@dataclass
class Connection:
    """This connection's seed, from its slot data, and what is tied to the connection."""

    team: int
    slot: int
    mode: str  # the seed's mode, as the world names it
    plan: save_patch.SeedPlan
    kept: frozenset[int]  # the location indices the world created
    # Other players' items (client/aplabels.py): this world's locations holding one.
    foreign: list[int]
    # Area Maps as hints (client/hints.py): where this player's progression items are.
    hint_targets: list[list[int]]
    lock_assists: bool  # the seed disallows assists (until Assist Unlock is received)
    intel_chip: bool  # the seed's Area Maps are Intel Chips
    death_link_on: bool
    hunt: discs.DiscHunt | None  # the OS Install Disks goal, or None for the core goal
    # This world's own traps in its own locations, by location index: the trap's item code
    # (the helper sets each off at its pickup, from the seed's file: ticks.offline_seed). Empty
    # for a seed from before the traps.
    traps: dict[int, int] = field(default_factory=dict)
    # The item each Zexion trap in this world's locations is shown as, by location index (the
    # world's draw: client/aplabels.py, trap_label).
    trap_looks: dict[int, int] = field(default_factory=dict)
    # This world's locations whose item belongs to another player (or an item link's group):
    # the stand-ins but this player's own OS Install Disks and traps. Kept collected in the
    # save once the server has them as checked (others_gone; session.Session.mark).
    others: frozenset[int] = frozenset()
    # The start of the SHA-256 of the exe whose data the seed's world used (patterns.same_data):
    # 1.20's for a seed from before the slot data named it.
    data_build: str = patterns.OLD_DATA_BUILD
    # The server's full item list has come (the packet after Connected may be it).
    items_listed: bool = False
    awaiting_backlog: bool = True
    # Received items' popups (announced_tick): the count last stored, and the waiting held traps
    # last stored, or read from the server's record at the connection's first read (None: not
    # yet).
    announced_sent: int | None = None
    held_sent: list[int] | None = None
    # This connection has stored the held traps' record once: later stores replace it, even
    # before the server's reply says so (announced_tick).
    held_stored: bool = False
    found_sent_at: float = 0.0  # when the locations found were last stored (store_found)
    # The stored hints' CreateHints sent again (hints_tick); cleared when a send of new ones
    # fails, so all are created again.
    hints_recreated: bool = False
    choice_refused: bool = False  # the game's start table differed: no ARCHIPELAGO
    newgame: NewGame | None = None  # None: to arm
    # Whose "To play" lines were made (ARCHIPELAGO's or RANDOMIZER's: once a connection), and
    # those not said yet: held until a poll finds no save of this seed loaded (how_to_play).
    newgame_said: bool | None = None
    newgame_lines: tuple[str, ...] = ()
    # The seed's Player Sprite wasn't set up: what to tell the player, said with newgame_lines,
    # and whether it was made already (ticks.seed_sprite: once a connection).
    sprite_line: str = ""
    sprite_said: bool = False
    newgame_polled_at: float = 0.0
    newgame_retry_at: float = 0.0  # when to arm again after the helper refused (newgame_tick)
    warned: set[int] = field(default_factory=set)  # received items said to be no Zexion item

    @classmethod
    def from_slot_data(cls, slot_data: Mapping, team: int, slot: int) -> Connection:
        """The connection for a seed's slot data; UnsupportedSeed if this client cannot read it
        (a key missing or of another form: a world of another version)."""
        try:
            plan = save_patch.plan_from_slot_data(slot_data)
            kept = frozenset(slot_data["kept_locations"])
            foreign = aplabels.foreign_locations(slot_data["location_items"], kept)
            hunt = discs.from_slot_data(slot_data)
            traps = own_traps(slot_data.get("trap_locations", []))
            # Never an own disk, whatever the goal (the slot data lists them for every one).
            own = set(traps) | {int(i) for i in slot_data["disc_locations"]}
            return cls(
                team=team,
                slot=slot,
                mode=str(slot_data["mode"]),
                plan=plan,
                kept=kept,
                foreign=foreign,
                hint_targets=[list(t) for t in slot_data["hints"]],  # empty with the hints off
                lock_assists=not slot_data["allow_assists"],
                intel_chip=bool(slot_data["intel_chip"]),
                death_link_on=bool(slot_data["death_link"]),
                hunt=hunt,
                traps=traps,
                trap_looks=trap_looks(slot_data.get("trap_looks", [])),
                others=frozenset(foreign) - own,
                data_build=str(slot_data.get("data_build", patterns.OLD_DATA_BUILD)),
            )
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise UnsupportedSeed(
                f"this seed's slot data is not what this client reads ({exc!r}): the seed is "
                "from a version of the Zexion world this client does not support"
            ) from exc

    def key(self, name: str) -> str:
        """This slot's data storage key for ``name`` (per team and slot)."""
        return f"zexion_{name}_{self.team}_{self.slot}"

    def __post_init__(self) -> None:
        # This slot's data storage keys: received Energy Shields counted as given (client/
        # shields.py); this world's locations found in game, in any save of the seed
        # (own_found: a release, which checks every location on the server, never writes it);
        # the hints shown for this world's own Area Maps found, by location index; how many
        # received items have had their popup (announced_tick); which entry each Area Map
        # used (client/hints.py).
        self.shield_key = self.key("shields")
        self.found_key = self.key("found")
        self.popped_key = self.key("popped")
        self.announced_key = self.key("announced")
        # The traps held at the slot's first connection still to pop up (held_traps), so a
        # reconnect or a restarted client keeps them.
        self.held_key = self.key("held")
        self.hints_key = self.key("hints")


def others_gone(conn: Connection, checked: Iterable[int]) -> set[int]:
    """The locations to keep collected in this seed's saves (session.Session.mark), by index:
    other players' items in this world (``Connection.others``) that the server has as checked
    (``checked``: its location ids), whoever checked them: this player in any save of the seed,
    the item's owner with ``!collect``, or this player's ``!release``. Never one of this
    world's own items, which follow the save."""
    return {loc - ids.LOCATION_ID_BASE for loc in checked} & conn.others


def own_traps(entries: list) -> dict[int, int]:
    """The slot data's ``trap_locations`` ([location index, item code] each) by location index;
    ValueError for one this client does not know (UnsupportedSeed)."""
    out: dict[int, int] = {}
    for index, code in entries:  # TypeError for another form
        if code not in ids.TRAPS or not 0 <= index < ids.MAX_LOCATIONS:
            raise ValueError(f"trap_locations entry {[index, code]}")
        out[int(index)] = int(code)
    return out


def trap_looks(entries: list) -> dict[int, int]:
    """The slot data's ``trap_looks`` ([location index, item code] each) by location index;
    ValueError for an entry this client does not know (UnsupportedSeed)."""
    out: dict[int, int] = {}
    for index, code in entries:  # TypeError for another form
        if code not in ids.GAME_ITEMS or not 0 <= index < ids.MAX_LOCATIONS:
            raise ValueError(f"trap_looks entry {[index, code]}")
        out[int(index)] = int(code)
    return out


def goal_reached(ended: bool, required: int | None, have: int) -> bool:
    """Whether the loaded save of this seed holds the goal: its ending (``ended``: the
    session's goal), and with the OS Install Disks goal (``required``) only with enough disks
    (``have``). Whether or not the client saw that ending begin: one it missed (closed during
    it, or the save played without it) is the goal all the same, sent as such a save loads, not
    only if the player plays the ending again (RETURN HOME is offered past the ending too).
    An ended save short of disks can only come from 1.1.0, whose count every save of the seed
    shared: under this goal the keys are not in the seed and RETURN HOME needs enough disks
    (when the ending writes its save was not measured). In such a save the goal is sent as
    its last disk is picked up, before the game saves the pickup (kept so: native/README.md,
    "The OS Install Disks goal")."""
    return ended and (required is None or have >= required)


def stored_count(raw: object) -> int | None:
    """A count read from data storage, or None when absent or not a count (any client in the
    room can write the key).

    The server keeps how many received items' popups have been handed over (announced_key:
    Session.announced), so items received offline still pop up and a reconnect replays none.
    Popups still queued when the game closes or the helper unloads are lost (the items are
    given; a trap waiting in the save loaded holds the unload back, one for another save is lost
    with its popup); a client closed between handing some over and storing the count shows them
    twice."""
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0:
        return raw
    return None


def shield_count(raw: object) -> int | None:
    """The server's count of Energy Shields given (client/shields.py): 0 when none is stored,
    None when the key holds something other than a count. The key is open to any client in the
    room, and a bad value must not read as 0, which would give every received shield again: the
    shields wait instead."""
    if raw is None:
        return 0
    return stored_count(raw)


def announced_start(raw: object, held: int, handed: int) -> int:
    """How many received items the session counts as handed over once a connection has read the
    server's count: that count (at most the ``held`` items), or, with none stored (or its data
    lost), every item held: no flood of old popups. Never below what the session handed over
    itself (``handed``) before a reconnect, which may not have reached the server."""
    stored = stored_count(raw)
    start = held if stored is None else min(stored, held)
    return max(start, min(handed, held))


def held_traps(raw: object, codes: list[int], handed: int) -> list[int]:
    """The indices of the traps among ``codes`` (the received items) that announced_start counts
    as handed over with no popup: those past what the session handed over itself (``handed``),
    where the server has no count stored (a slot's first connection). A trap rides on its popup
    (native/README.md, "Traps"), so these still get theirs (Session.held_traps)."""
    if stored_count(raw) is not None:
        return []
    return [i for i in range(min(handed, len(codes)), len(codes)) if codes[i] in ids.TRAPS]


def stored_held(raw: object, codes: list[int]) -> list[int]:
    """The waiting held traps the server's record (``held_key``) lists: indices into ``codes``
    (the received items) that are traps. The key is open to any client in the room: anything
    else is skipped."""
    if not isinstance(raw, list):
        return []
    out = {
        i
        for i in raw
        if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(codes)
        if codes[i] in ids.TRAPS
    }
    return sorted(out)


def announced_to_store(handed: int, raw: object, sent: int | None) -> int | None:
    """The count to store on the server now (as a maximum), or None: ``handed`` when it is above
    both the server's count and what this client last stored; and, while the server has none
    and this client has stored none, ``handed`` as it is, so the key exists. A store that fails
    leaves ``sent`` as it was, so it is sent again on the next poll."""
    stored = stored_count(raw)
    if stored is None and sent is None:
        return handed
    if handed > max(stored or 0, sent or 0):
        return handed
    return None


class SayOnce:
    """Messages said once each until they change, by topic."""

    def __init__(self) -> None:
        self._last: dict[str, str] = {}

    def __call__(self, topic: str, message: str) -> bool:
        """True if ``message`` is not what was last said for ``topic`` (and so is to be said)."""
        if self._last.get(topic) == message:
            return False
        self._last[topic] = message
        return True

    def clear(self, *topics: str) -> None:
        """The next message for each topic is said, whatever it is (it went well meanwhile)."""
        for topic in topics:
            self._last.pop(topic, None)


@dataclass
class Toggle:
    """A request the helper is kept told (ticks.tell): what it last took (None: nothing yet,
    and a helper may hold an earlier client's), and when to ask again after a refusal."""

    sent: object = None
    retry_at: float = 0.0


@dataclass
class HelperState:
    """What one attached helper has been told."""

    assists: Toggle = field(default_factory=Toggle)  # the ASSIST lock
    intel: Toggle = field(default_factory=Toggle)  # the Area Map named INTEL CHIP
    # The OS Install Disks: the discs request (discs.request or discs.OFF); what the equipment
    # screen last showed, and when it is asked.
    discs: Toggle = field(default_factory=Toggle)
    discs_status: str = ""
    discs_status_at: float = 0.0
    # The labels: whether it may hold some (this client's, or an earlier client's), the
    # seed and slot whose labels it holds, whether it refused them (not asked again).
    labels_held: bool = True
    labels_for: SeedState | None = None
    labels_sent: dict[tuple[int, int], str] | None = None  # those it took for labels_for
    labels_refused: bool = False
    labels_retry_at: float = 0.0
    client_back_sent: bool = False  # asked once (client_back_tick)
    other_save_sent: bool = False  # told of another seed's save, this load
    other_save_seen: bool = False  # the poll before saw it too (other_save_tick)
    offline_sent: dict[str, str] = field(default_factory=dict)  # what it last kept, by kind
    offline_at: float = 0.0
    language_at: float = 0.0  # when to ask its hello's language next (ticks.language_tick)


@dataclass
class SeedState:
    """What carries over reconnections to one seed and slot: a dropped connection, or a
    Disconnect and Connect, carry on with the same."""

    identity: tuple  # (seed name, team, slot)
    session: session.Session  # the seed's polls of the game (client/session.py)
    # Whether the helper should dress this seed's save, the labels and the disk count: only
    # while it is loaded, as the last poll that could tell found it (aplabels.labels_wanted), so
    # other saves keep Scrap Energy and the scanner's message as the game's own. Unlike
    # LoadState.seed_loaded, it holds over a reconnect: a drop takes nothing away to send it
    # again (a Disconnect takes it back).
    dressed: bool = False
    # Whether this seed's save has had the scanner's message (the disks needed are known).
    discs_told: bool = False
    shields: shields.Shields = field(default_factory=shields.Shields)  # received Energy Shields
    # The entry each Area Map used that this client stored (ahead of the server's until it is
    # echoed back), and when it was last stored.
    hints_mine: dict[str, tuple[int, int]] = field(default_factory=dict)
    hints_sent_at: float = 0.0
    # The follow-up popups this client showed for this world's own finds, by location index
    # (ahead of the server's record until it has them), and when they were last stored.
    popped_mine: set[int] = field(default_factory=set)
    popped_sent_at: float = 0.0
    deaths: deathlink.DeathLink = field(default_factory=deathlink.DeathLink)
    death_retry_at: float = 0.0

    def end_load(self) -> None:
        """The load of this seed's save has ended (its save left, or the game closed), found
        while no connection steps (Session.look_away) or by a step raising GameNotRunning: the
        session leaves the load, and the save is undressed, so the helper takes back the labels
        and the disk count from any save loaded next."""
        self.session.leave()
        self.dressed = False


FEATS_ASK_SECONDS = 5.0  # between asks whether the Feats guard is on for this load
# This seed's save in play this long with the guard still off: it is not coming (the helper
# turns it on in the first frame call that finds an AP save loaded).
FEATS_OFF_SECONDS = 10.0


@dataclass
class FeatsCheck:
    """Whether the helper keeps Feats and Steam achievements out of the loaded save of this
    seed (its hello's ``feats``; native/README.md, "Feats and achievements in AP saves"), for
    one load and one helper (ticks.feats_tick asks; this decides)."""

    known: bool = False  # on, or on with why not all of it: not asked again
    ask_at: float = 0.0  # when to ask next
    off_since: float | None = None  # first read off with the save in play

    def due(self, now: float) -> bool:
        """Whether to ask the helper now (and if so, not again for FEATS_ASK_SECONDS)."""
        if self.known or now < self.ask_at:
            return False
        self.ask_at = now + FEATS_ASK_SECONDS
        return True

    def seen(self, feats: str, in_play: bool, now: float, said: SayOnce) -> tuple[str, str] | None:
        """The helper's ``feats`` read now (``in_play``: this seed's save in play): the
        player's line and the log's detail to say, or None. Each warning is said once, and
        again only after a load where the guard was all in place."""
        if feats == "on":
            self.known = True
            said.clear("feats")
            return None
        if feats.startswith("on:"):  # on, and why not all of it, its spaces as underscores
            self.known = True
            line, detail = FEATS_UNGUARDED, f"not all in place: {feats.removeprefix('on:')}"
        else:  # off: not yet, or not for this save (the helper does not take it for an AP save)
            if not in_play:
                return None
            if self.off_since is None:
                self.off_since = now
            if now - self.off_since < FEATS_OFF_SECONDS:
                return None
            line, detail = (
                FEATS_OFF,
                f"still {feats or 'not reported'} after {now - self.off_since:.0f} s in play",
            )
        return (line, detail) if said("feats", line) else None


@dataclass
class LoadState:
    """What the polls found of the loaded save of this seed."""

    seed_loaded: bool = False  # the last poll found this seed's save loaded
    in_play: bool = False  # and found it in play (ticks.client_back_tick)
    save_collected: set[int] = field(default_factory=set)  # its collected locations
    # This world's own OS Install Disks in it whose count notice is not owed (discs.counted);
    # None until the load's second look (a first one may be of a load half way).
    disks_counted: set[int] | None = None
    disks_slot: bytes = b""  # the save slot they are of (the stamp's first four bytes)
    # The landing-pod reminder and RETURN HOME WITH THE DISKS? for this load (mission_tick).
    return_home: discs.ReturnHome = field(default_factory=discs.ReturnHome)
    # RETURN HOME queued on this save past its ending: its YES plays the ending again, which flag
    # 250, set already, does not show (ticks.replay_tick asks the helper). Kept over a reconnect
    # or a helper attached again, which start return_home afresh.
    replay: bool = False
    # Whether the helper should lock ASSIST, and name the Area Map INTEL CHIP, now.
    assists_want: bool = False
    intel_want: bool = False
    # An ending without enough OS Install Disks (yet), said once a load.
    goal_withheld: bool = False
    # The helper's Feats guard for this load (ticks.feats_tick).
    feats: FeatsCheck = field(default_factory=FeatsCheck)

    def leave(self) -> None:
        """No save of this seed is loaded: the next load starts afresh (every field as new)."""
        self.__init__()


class Reattach(enum.Enum):
    """Why the poll attaches the Windows helper again before its next step (``GameRun.reattach``):
    a step with no helper writes the items owed with no popup."""

    NONE = "none"
    LET_GO = "let go"  # while no connection stepped (zexion_client.leave_helper_tick)
    LOST = "lost"  # in a side tick, or giving the step's items (zexion_client.helper_error)


@dataclass
class GameRun:
    """What the client keeps of one attached game's helper, started afresh when that game closes
    (zexion_client.game_closed): the next game's helper is attached with none of it."""

    # When a helper dropped may be attached again (30 s after the drop), and whether it turned
    # out not to match this client (said, and left alone until Zexion restarts).
    helper_retry_at: float = 0.0
    mismatched: bool = False
    reattach: Reattach = Reattach.NONE
    # When a failing attach after ``reattach`` stops holding back the step.
    helper_back_by: float = 0.0
    # A helper of another version refused to unload (native.NotUnloaded): not asked again before
    # then, as each try has it put things back (ticks.attach_helper).
    attach_again_at: float = 0.0
    # An old helper refused to unload and none is attached since, whatever the refusals after it
    # (a menu, a trap, no answer): the traps received meanwhile are kept for the helper that
    # replaces it, not dropped with the direct writes once the hold is over. Cleared when a helper
    # attaches or the game closes.
    swap_pending: bool = False
    # The last step in play that had a helper found it failing, or waited for one lost just before
    # it: one failing again is not attached again before the next step (after_step).
    step_failed: bool = False
    reload_mod_pending: bool = False  # /reload_mod: the game loop unloads it, then loads it again
    disarm_pending: bool = False  # the game loop, the helper's only user, disarms a new game
    # The Linux helper's: when its loss, or its wait to be configured once attached, stops holding
    # back the step (ticks.linux_mod_lost, plan_give), and the steps it failed in a row.
    linux_back_by: float = 0.0
    linux_failed: int = 0
    # (Not here: ZexionContext.linux_configured_on, which outlives the game on purpose.)


# The steps in a row that fail with a real error (an unexpected reply, or one lost: a ``refused``
# is no failure and is not counted), each on a Linux helper configured afresh (a failed step
# drops it, ticks.linux_mod_lost), after which the next step's items are written directly, even if
# that poll configured a fresh one: a helper that answers ``config`` but fails ``apply`` would else
# hold the items back for good. Fewer failures than that, the step goes through the helper
# configured afresh, so its traps and popups are not lost to a direct write; and that step going
# through (or the direct one) ends the count.
LINUX_DIRECT_AFTER = 3


class Grants(enum.Enum):
    """What a poll's step gives the items owed through (``plan_give``)."""

    HELPER = "the Windows helper"
    MOD = "the Linux helper"
    DIRECT = "direct writes, with no popups"


@dataclass(frozen=True)
class GivePlan:
    """How one poll's step gives what is owed, from the state of the helpers (``plan_give``)."""

    grants: Grants
    give: bool  # False: nothing is given this poll, a helper is waited for
    keep_traps: bool  # direct writes keep the received traps for the helper to come
    waiting: bool  # a lost Windows helper is waited for
    linux: bool  # the game's Linux build, with no Windows helper
    linux_waiting: bool  # the Linux helper, lost or not configured yet, is waited for
    reattach: Reattach  # the run's, after the one hold a failing step allows


def plan_give(run: GameRun, *, helper: bool, mod: bool, linux_game: bool, now: float) -> GivePlan:
    """What a poll's step gives through, whether it gives at all, and the traps it keeps, from
    ``run`` and which of the Windows ``helper`` and the Linux ``mod`` are there (``linux_game``:
    the game is the Linux build). A lost Windows helper holds the step back once: if the last
    step already failed or waited, the hold is let go (``reattach`` back to NONE) and the items go
    directly. The Linux helper, lost or not yet configured, holds it until ``run.linux_back_by``;
    after LINUX_DIRECT_AFTER real failures in a row its steps are direct writes once."""
    reattach = run.reattach
    waiting = not helper and reattach is Reattach.LOST
    if waiting and run.step_failed:
        waiting, reattach = False, Reattach.NONE
    linux = not helper and linux_game
    if helper:
        grants = Grants.HELPER
    elif mod and not (linux and run.linux_failed >= LINUX_DIRECT_AFTER):
        grants = Grants.MOD
    else:
        grants = Grants.DIRECT
    linux_waiting = linux and not mod and now < run.linux_back_by
    return GivePlan(
        grants=grants,
        give=not (waiting or linux_waiting),
        keep_traps=not helper and run.swap_pending,
        waiting=waiting,
        linux=linux,
        linux_waiting=linux_waiting,
        reattach=reattach,
    )


class Failure(enum.Enum):
    """Whose failure a step's ``helper_error`` was (``after_step``)."""

    LINUX_MOD = "the Linux helper"  # dropped, and configured again next poll
    HELPER = "the Windows helper"  # attached again before the next step, once


@dataclass(frozen=True)
class AfterStep:
    """What the poll records of a step (``after_step``)."""

    failure: Failure | None
    forgive_lost: bool  # a Windows helper that failed the step again is not attached again
    step_failed: bool
    linux_failed: int


def after_step(
    plan: GivePlan, run: GameRun, *, error: bool, helper: bool, in_play: bool
) -> AfterStep:
    """The records a step leaves, from the ``plan`` it ran under: the failure to handle (a step's
    helper error nothing was given after: ``error``), and the run's ``step_failed`` and
    ``linux_failed`` counts. ``helper``: the Windows helper is attached after the step. The Linux
    helper's real failures in a row are counted; a step that goes through it, or is written
    directly, ends the count, but a step held back for the Linux helper does not."""
    step_failed, linux_failed = run.step_failed, run.linux_failed
    failure, forgive = None, False
    if error and plan.linux and plan.grants is Grants.MOD:
        failure, linux_failed = Failure.LINUX_MOD, linux_failed + 1
    elif error:
        # Attached again before the next step, once: one that fails the step again (a request it
        # keeps refusing) is left to the usual retry, the items written directly meanwhile, so
        # nothing it refuses can hold them back for good.
        failure, forgive, step_failed = Failure.HELPER, step_failed, True
    elif plan.waiting:
        step_failed = True
    elif helper and in_play:
        step_failed = False
    if plan.linux and not error and in_play and not plan.linux_waiting:
        linux_failed = 0  # given (or refused) through it, or written directly once
    return AfterStep(failure, forgive, step_failed, linux_failed)


REPORT = "https://github.com/mcawful/zexion-ap/issues"
SAVE_CLOSED = "You left this seed's save. Items sent to you wait until you load it again."
OTHER_SAVE = (
    "This save is from another seed: its checks aren't sent, and items sent to you wait until "
    "you load this seed's save."
)


def seed_build_line(data_build: str, build: patterns.Build | patterns.LinuxBuild) -> str | None:
    """What the client says of a seed made with another game version's data than ``build``'s, or
    None for one that fits. Such a seed is not started as a new game (ticks.newgame_tick): the
    map differs, so its logic may not hold. A save of it already made goes on as usual, items
    and checks and all, since holding them back would strand it."""
    if patterns.same_data(data_build, build):
        return None
    seed = patterns.data_version(data_build)
    made = f"for Zexion {seed}" if seed else "for a Zexion this client doesn't know"
    older = next(
        (r for r in patterns.RETIRED_BUILDS if r.sha256 == build.data_sha256), None
    )  # a game this release still runs on for older seeds: 1.20's Linux build
    if not seed:
        advice = "Look for a newer release of the Zexion client."
    elif older is not None:
        advice = f"For a new game here, use a seed made with Zexion AP {older.release}'s APWorld."
    else:
        advice = (
            "For a new game, the multiworld has to be generated again with this release's "
            "Zexion APWorld."
        )
    return (
        f"This seed was made {made} and this game is Zexion {build.version}, whose map may "
        f"differ, so it won't be started as a new game. A save of it you already have goes on "
        f"as before, though the seed's logic may not fit. {advice}"
    )


def attach_failed(exc: game.GameError) -> str:
    """The client's line when attaching to the game failed (the details go to the log)."""
    if isinstance(exc, game.UnknownBuild):
        return exc.player
    if isinstance(exc, game.PatternError):
        return (
            "Can't find what the client needs in this version of Zexion: please report it at "
            f"{REPORT}."
        )
    if isinstance(exc, game.AccessDenied):
        return (
            "Zexion is running as administrator, so the client can't reach it: run Zexion "
            "normally, or run the Archipelago Launcher as administrator too."
        )
    return "Can't reach the running game; trying again (details in the log)."


FEATS_UNGUARDED = (
    "The Zexion mod couldn't fully turn off Feats and Steam achievements for this Archipelago "
    "save (details in the log): some of them may still be earned in it."
)
FEATS_OFF = (
    "The Zexion mod doesn't recognize this save as an Archipelago save, so Feats and Steam "
    "achievements aren't turned off (details in the log): achievements may be earned in this "
    "save."
)


LANGUAGE_ASK_SECONDS = 5.0  # between asks which language the game shows
# The languages the mod's text is made for (hello's ``lang``, native/README.md): "-" the game's
# default English, and the English(HD) translation.
SUPPORTED_LANGUAGES = frozenset({"-", "English(HD)"})


def language_line(lang: str) -> str | None:
    """The player's line for the language the game shows, from the helper's hello ``lang``
    (its folder's name, spaces as underscores): None for a supported one, or one not known
    ("?": no translation keys; "": a helper without the field)."""
    if lang in SUPPORTED_LANGUAGES or lang in ("", "?"):
        return None
    return (
        f"Zexion is set to {lang.replace('_', ' ')}: the mod's own text shows in English there, "
        "and some of it may not show. The mod is made for the game's default English and for "
        "English(HD) (OPTION, Video, Language)."
    )


# The helper's refusal of an unload while it holds achievements back (kFeatsHeldRefusal).
FEATS_HELD = "achievements are held: load a save, or restart Zexion"


def reload_reply(reply: str | None) -> tuple[bool, str]:
    """/reload_mod: whether the mod is to be loaded again, from its ``unload`` reply
    (native.Helper.unload; None: the request failed, its pipe broken, so it unloads itself),
    and the client's line. A refusal (``error <why>; not unloading``) leaves it loaded and
    working."""
    if reply is None:
        return True, "The Zexion mod didn't answer; loading it again."
    if reply == "bye":
        return True, "The Zexion mod was unloaded; loading it again."
    why = reply.removeprefix("error ").removesuffix("; not unloading")
    if why == "a menu is open":
        return False, "The Zexion mod can't be reloaded with a menu open: close it and try again."
    if why == FEATS_HELD:
        return False, (
            "The Zexion mod can't be reloaded yet: it is keeping your Archipelago ending's "
            "achievements from Steam until a save is loaded. Load a save and try /reload_mod "
            "again, or restart Zexion."
        )
    return False, (
        f"The Zexion mod can't be reloaded right now ({why}). Try /reload_mod again in a "
        "moment, out of any menu; if it keeps refusing, restart Zexion."
    )


def helper_failed(exc: native.HelperError) -> str | None:
    """The client's line when the mod could not be used (the details go to the log), or None
    when the game has just closed. A mod that doesn't match the client (native.ModMismatch) is
    said to be so, and any other cause the player can fix (native.ModFixable) as it is; any
    other gets one plain line."""
    if isinstance(exc, native.GameExited):
        return None
    if isinstance(exc, native.ModDisabled):
        return str(exc)
    meanwhile = "new games of this seed can't be started, and items arrive without popups."
    if isinstance(exc, native.ModMismatch):
        return f"The Zexion mod and this client don't match: {exc}. Until they do, {meanwhile}"
    if isinstance(exc, native.ModFixable):
        return f"The Zexion mod isn't working: {exc}. Until it is, {meanwhile}"
    return (
        "The Zexion mod didn't start (details in the log); trying again. If it keeps happening, "
        "restart Zexion, or close it and copy this release's zexion_ap.dll and version.dll "
        f"into its folder again. Until it starts, {meanwhile}"
    )


def save_loaded(stamp: bytes) -> str:
    """The client's line when a save of this seed is loaded, with its slot as the game numbers
    it (the save stamp starts with current_slot, from 0: client/game.py, save_stamp)."""
    slot = int.from_bytes(stamp[:4], "little") + 1 if len(stamp) >= 4 else 0
    where = f" (slot {slot})" if 1 <= slot <= 30 else ""
    return f"This seed's save is loaded{where}: items and checks go through."
