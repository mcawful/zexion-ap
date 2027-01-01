"""The game loop's side tasks with the in-game helper: attaching it, and telling it what this
seed's save needs (the labels, the ASSIST lock, INTEL CHIP, the OS Install Disks and their
popups, the new game, received Energy Shields and DeathLinks, the offline files, and the
notices for another seed's save, the client coming back, the Feats guard not in place, or a
language the mod's text is not made for).

Each tick asks the helper only when something changed or a retry is due, and keeps what it
told in client/state.py (``HelperState``, mostly). client/zexion_client.py runs them (its
``poll``, through ``side_tick``, so a failing one never stops items or checks) through the helper
there is (``helper_link``): the Windows helper, or with the game's Linux build the Linux helper
(``configure_linux``, and ``linux_seed_tick``, which only it has), the same tick for both except
where it is said. offline_tick (the Windows helper's), shields_tick and deathlink_tick check
for themselves, and linux_keepalive_tick is run by zexion_client's ``keepalive_loop`` as a task
of its own.
"""

from __future__ import annotations

import asyncio
import logging
import os
import stat
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from . import (
    aplabels,
    discs,
    game,
    ids,
    linux_helper,
    native,
    newgame,
    offline,
    patterns,
    reconcile,
    shields,
    sprites,
    state,
)
from .ids import ITEM_ID_BASE, LOCATION_ID_BASE
from .storage import hint_note, hints_used, popped, store, store_popped

if TYPE_CHECKING:
    from . import session
    from .zexion_client import Poll, ZexionContext

logger = logging.getLogger("Client")  # CommonClient's: the client's window shows it
# Technical detail behind a window message (exception text, addresses, replies): the log file
# and the console, not the window (Archipelago's window shows the "Client" logger only).
log = logging.getLogger("Zexion")
OFFLINE_FAILED = (
    "Couldn't save this seed's file for the mod (details in the log): playing without the "
    "client won't have it, and if the mod didn't get it at all, the file select's disk counts "
    "and your own traps won't work either."
)
# The same on Linux, where the mod took the seed for this run but couldn't keep it.
LINUX_OFFLINE_FAILED = (
    "Couldn't save this seed's file for the mod (details in the log): your own traps and disks "
    "work in this run of the game, but not in a later one started without the client."
)

# The client's window shows what the player acts on (the connection, the mod, ARCHIPELAGO,
# warnings); what it sets up in the game for the seed is a detail, shown with --verbose.
VERBOSE = False


def detail(message: str) -> None:
    """A setup note: in the window and the log with --verbose, else at debug level."""
    (logger.info if VERBOSE else logger.debug)(message)


NEWGAME_POLL_SECONDS = 1.0
REFUSED_RETRY_SECONDS = 5.0  # before asking the helper again after it refused a request
OFFLINE_WRITE_SECONDS = 5.0  # between looks at what the helper needs without the client
DEATH_RETRY_SECONDS = 1.0  # before asking the helper again to deal a received death
SPRITE_LOOK_SECONDS = 5.0  # for the installed sprites' folders (seed_sprite)
# How long a helper dropped may be attached again after, and how long a step is held back for one
# lost or let go: the Windows helper until it attaches (poll), the Linux helper until it is
# configured (linux_mod_lost, plan_give), as most failures pass (no frame while the game is in
# the background, a socket that closed).
HELPER_RETRY_SECONDS = 30.0


@dataclass(frozen=True)
class Link:
    """The helper a poll's ticks talk to, and what it was told: the Windows helper (``ctx.helper``,
    ``ctx.told``) or, with the game's Linux build, the Linux helper (``LinuxMod``, with its own
    ``told``)."""

    helper: native.Helper | linux_helper.LinuxMod
    told: state.HelperState
    linux: bool


def helper_link(ctx: ZexionContext) -> Link | None:
    """The helper a tick may use now, or None. The Windows helper once it is attached. The Linux
    helper only on the connection it was configured on (``LinuxMod.current``), for every tick: a
    request on one made since (a closed connection is made again by the next read) reaches a
    helper that has no client on it, which would keep what it is told past that connection's
    close; the next poll configures it again (``configure_linux``) before any tick."""
    if ctx.helper is not None:
        return Link(ctx.helper, ctx.told, False)
    mod = ctx.linux_mod
    if mod is not None and mod.current():
        return Link(mod, mod.told, True)
    return None


async def attach_helper(ctx: ZexionContext) -> bool:
    """Load and configure the native helper in the attached game, or carry on without it.
    Returns whether trying again soon may attach it, so the step is held for it a while: for a
    helper that may still come (no reply, no frame yet, a failed load), and one of another
    version that didn't unload to make way (native.NotUnloaded). Not held for the rest of
    native.ModFixable: a helper the player must fix (missing, not matching) or, only with a
    developer's own build (native/build, ZEXION_DLL), the game folder's copy of another version
    loaded by the proxy meanwhile, replaced with the client's build on a later attach once it
    unloads; nor for one turned off (native.ModDisabled)."""
    if game.on_linux(ctx.game_conn):
        # No Windows helper there, ever, while this game runs, and nothing to say: the Linux
        # helper runs every part. Nothing dropped (drop_helper would reset the new game the
        # Linux helper holds: configure_linux).
        return False
    dll = native.default_dll()  # used when the game has none loaded (no proxy in its folder)
    notes: list[str] = []
    try:
        helper = await asyncio.to_thread(native.attach, ctx.game_conn, dll, notes)
    except native.HelperError as exc:
        mismatch = isinstance(exc, native.ModMismatch)
        if mismatch and not dll.is_file() and not isinstance(exc, native.NotUnloaded):
            # Only the player can fix it, with Zexion closed: not tried again until it restarts.
            ctx.mismatched(exc)
            return False
        # Tried every 30 s, or every REFUSED_RETRY_SECONDS while the step is held for an old
        # helper that refused to unload (a rebuild of the client's own build, or an old helper
        # that unloads on a later try, fixes a mismatch): each line said again only when it
        # changes.
        line = state.helper_failed(exc)
        if line is not None and ctx.said("helper", line):
            logger.warning(line)
        if ctx.said("helper detail", str(exc)):
            log.warning(f"The helper could not be used: {exc!r}")
        ctx.drop_helper()
        run = ctx.run
        if exc.old_gone:
            run.swap_pending = False  # nothing left to wait for: the old helper is gone
        # One that didn't unload (a menu open, a trap waiting or running) may on a later try:
        # worth waiting for, as for a helper lost, but asked only every REFUSED_RETRY_SECONDS
        # (each try has the old helper put back what a client going away does).
        if isinstance(exc, native.NotUnloaded):
            run.attach_again_at = time.monotonic() + REFUSED_RETRY_SECONDS
            run.swap_pending = True  # stays until a helper attaches or the game closes
            return True
        return not isinstance(exc, (native.ModFixable, native.ModDisabled))
    ctx.said.clear("helper", "helper detail")
    ctx.run.swap_pending = False
    # A helper still loaded from before may hold a lock, labels (taken back unless this seed's
    # save is loaded, where this seed's are sent over them) and so on: it is told everything
    # again, and told the client is back if the save was played offline.
    ctx.helper = helper
    ctx.told = state.HelperState()
    ctx.load.return_home = discs.ReturnHome()  # and any reminder or prompt of the one before
    # A disk picked up while a helper in the game had no client was that helper's to count
    # (its own notice), however many polls ran without it meanwhile: the next look takes the
    # disks the save holds for counted (ZexionContext.drop_helper's reset lasts one poll only,
    # as a poll with no helper fills the set again). Not when this attach loaded the helper
    # itself (after /reload_mod, or a load that failed before): none was in the game to count,
    # so a disk picked up meanwhile is still the client's to show.
    if not helper.loaded_here:
        ctx.load.disks_counted = None
    for note in notes:
        # Where the helper came from is a detail; a copy to update is not.
        (detail if note.startswith("The helper was loaded with the game") else logger.info)(note)
    logger.info(f"The Zexion mod {native.VERSION} is running.")
    return True


# The settings the helper is told to turn on or off while this seed's save is loaded: its
# requests and the replies that say it took them (off, on), and what is said when it does.
ASSISTS = (
    ("assists free", "assists lock"),
    ("free", "locked"),
    ("The assist menu is unlocked.", "The assist menu is locked for this seed."),
)
INTEL = (
    ("intel off", "intel on"),
    ("intel off", "intel on"),
    (None, "The Area Maps are Intel Chips for this seed."),
)


async def tell(
    helper: native.Helper, told: state.Toggle, want: object, request: str, ok: str
) -> bool:
    """Send ``request`` (for ``want``) unless the helper last took that very ``want`` (``told``),
    or a refusal's wait is on; True once it takes it now (its reply ``ok``)."""
    if want == told.sent or time.monotonic() < told.retry_at:
        return False
    if await asyncio.to_thread(helper.request, request) != ok:
        told.retry_at = time.monotonic() + REFUSED_RETRY_SECONDS
        return False
    told.sent = want
    return True


async def toggle_tick(toggle: state.Toggle, want: bool, spec: tuple, helper) -> None:
    """Tell the helper to turn a setting on or off (ASSISTS: the options menu's ASSIST entry
    locked, docs/re/memory.md "The assist menu"; INTEL: the game's Area Map named INTEL CHIP,
    its map reveal off, "Intel Chips"). Sent when that changes (``toggle``: what it last took),
    or to a new helper."""
    requests, replies, notes = spec
    if await tell(helper, toggle, want, requests[want], replies[want]) and notes[want]:
        detail(notes[want])


async def discs_helper_tick(ctx: ZexionContext, p: Poll, helper, told: state.HelperState) -> None:
    """With the OS Install Disks goal, give the helper (``told``: what it was told) the count and
    the scanner's line while this seed's save is loaded (docs/re/memory.md, "The scanner"), and
    take them back otherwise. Sent when that changes, or to a new helper."""
    conn = ctx.conn
    hunt = conn.hunt if conn is not None else None
    seed = ctx.seed_state
    if hunt is not None and seed.dressed:
        if not conn.items_listed:
            return  # the items not listed yet, or a dropped connection: the count waits
        # The loaded save's own count: it drops with a reload that put a disk back.
        have = discs.owned(hunt, p.codes, ctx.load.save_collected)
        want = discs.request(have, hunt.required, seed.discs_told)
    else:
        want = discs.OFF
    before = told.discs.sent
    if await tell(helper, told.discs, want, want, "discs off" if want == discs.OFF else "discs on"):
        if want == discs.OFF and before not in (None, discs.OFF):
            detail("Not this seed's save: the scanner's message is the game's again.")
        elif want != discs.OFF and before in (None, discs.OFF):
            detail("The scanner's message names the OS Install Disks needed.")
    elif want == before and want != discs.OFF and time.monotonic() >= told.discs_status_at:
        # Whether the equipment screen showed the count when last opened (logged on change).
        told.discs_status_at = time.monotonic() + REFUSED_RETRY_SECONDS
        status = await asyncio.to_thread(helper.request, "discs_status")
        if status != told.discs_status:
            told.discs_status = status
            detail(f"The equipment screen's OS Install Disk count: {status}.")


def foreign_labels(ctx: ZexionContext) -> tuple[dict[tuple[int, int], str], int] | None:
    """The label of each map cell holding another player's item (or this player's own disk or
    trap), and how many are this player's own disks; None until the server has said what each
    holds. Another player's item the server has as checked, in a room that waits for its
    pickup (ids.PICKUP_ROOMS: never marked collected, client/session.py), is labeled as the
    game's Scrap Metal, for no one: what is left there is only the pickup the room needs."""
    conn = ctx.conn
    if conn is None:
        return None
    checked = state.others_gone(conn, ctx.checked_locations) if conn.items_listed else set()
    infos = [ctx.locations_info.get(LOCATION_ID_BASE + i) for i in conn.foreign]
    if any(info is None for info in infos):
        return None
    labels: dict[tuple[int, int], str] = {}
    own = 0
    for i, info in zip(conn.foreign, infos, strict=True):
        player = ctx.player_names.get(info.player, "")
        slot = ctx.slot_info.get(info.player)
        code = info.item - ITEM_ID_BASE
        zexion_trap = code in ids.TRAPS and (
            info.player == ctx.slot or (slot is not None and slot.game == ctx.game)
        )
        look = conn.trap_looks.get(i)
        if i in checked and conn.plan.cells[i] in ids.PICKUP_ROOMS:
            text = aplabels.own_label(ids.SCRAP_METAL)
        elif zexion_trap and info.player == ctx.slot:
            text = aplabels.trap_label(look, code)  # this player's own trap, disguised
        elif info.player == ctx.slot and code in ids.GAME_ITEMS:
            text = aplabels.own_label(code, discs.NAME)  # this player's own OS Install Disk
            own += 1
        elif zexion_trap:
            text = aplabels.trap_label(look, code, player)  # another Zexion player's, disguised
        elif slot is not None and slot.game == ctx.game and (look := aplabels.zexion_look(code)):
            # Another Zexion player's own item, whatever that player's settings.
            item, name = look
            text = aplabels.zexion_label(item, player, name)
        else:
            # Another game's trap looks like its progression items (world.important_elsewhere).
            important = bool(info.flags & (aplabels.PROGRESSION | aplabels.TRAP))
            text = aplabels.label(important, player)
        labels[conn.plan.cells[i]] = text
    return labels, own


def config_file(g: game.Game) -> str:
    """The config file for the attached game's build (client/offline.py): the addresses, and
    the first bytes of each function among them, read from the game."""
    keys = [k for k in native.CONFIG_KEYS if k not in offline.NOT_CHECKED]
    return offline.config_text(
        native.config_text(dict(g.rva)), g.code_checks(keys, offline.CHECK_BYTES)
    )


async def offline_config(ctx: ZexionContext) -> str | None:
    """The config file, built once per attach to the game (in a thread: it reads dozens of
    places in the game); None while no game is attached, or if building it failed (tried again)."""
    g = ctx.game_conn
    if g is None:
        return None
    if ctx.offline_config is not None and ctx.offline_config[0] is g:
        return ctx.offline_config[1]
    try:
        text = await asyncio.to_thread(config_file, g)
    except (native.HelperError, game.GameError):
        return None
    ctx.offline_config = (g, text)
    return text


def seed_parts(ctx: ZexionContext, p: Poll, conn: state.Connection) -> tuple:
    """What a seed's file holds beside its table, start and Intel Chips (offline.seed_text's
    ``lock``, ``disc_info`` and ``traps``), the same for the whole file (offline_seed) and the slot
    data's alone (linux_seed). Assist Unlock lifts the lock in every save of the seed, loaded in
    this connection or not (``conn.lock_assists`` is the slot data's until this seed's save is
    seen). With the OS Install Disks goal and the items listed: what every save of the seed
    shares, and this world's own disks' cells, from which the helper counts each save's own from
    its map (the file select's entries, and a save loaded with no client), as the client counts
    the loaded one's (discs.owned)."""
    hunt = conn.hunt
    disc_info = None
    if hunt is not None and conn.items_listed:
        shared = discs.owned(hunt, p.codes, ())
        own = offline.grid_cells(conn.plan.cells, hunt.locations)
        disc_info = (shared, hunt.required, discs.scan_line(hunt.required), own)
    cells = conn.plan.cells
    traps = [(cells[i][1] * ids.MAP_SIZE + cells[i][0], code) for i, code in conn.traps.items()]
    return conn.lock_assists and not ctx.assists_unlocked(), disc_info, traps


def offline_seed(ctx: ZexionContext, p: Poll) -> str | None:
    """This seed's file for the helper to dress its saves without the client (client/
    offline.py), or None while it is not known yet (the items or the labels not listed yet)."""
    conn = ctx.conn
    if conn is None or not conn.items_listed:
        return None
    built = foreign_labels(ctx) if conn.foreign else ({}, 0)
    if built is None:
        return None
    labels = aplabels.labels_request(built[0]) if built[0] else None
    lock, disc_info, traps = seed_parts(ctx, p, conn)
    return offline.seed_text(
        conn.plan.table, conn.plan.start, conn.intel_chip, lock, disc_info, labels, traps
    )


async def offline_tick(ctx: ZexionContext, p: Poll) -> None:
    """Every few seconds, send the helper what it needs without the client (client/offline.py)
    when it has changed: the addresses for this build, and this seed's file. The helper writes
    them (``offline_put``), from inside the game, so they land where the game reads them. The
    seed's file is also the helper's way to know this client's seed (its look applies in that
    seed's save), so with the config built and no seed text yet, the next poll looks again."""
    helper, told = ctx.helper, ctx.told
    if helper is None or time.monotonic() < told.offline_at:
        return
    seed_name = ctx.server_seed_name or ctx.seed_name  # the server's (RoomInfo)
    if not seed_name or not ctx.slot:
        return
    config, seed = await offline_config(ctx), offline_seed(ctx, p)
    # With the config built and no seed text yet (the server has not listed the items), the next
    # poll looks again: the helper's look for this seed waits for its file.
    if seed is not None or config is None:
        told.offline_at = time.monotonic() + OFFLINE_WRITE_SECONDS
    name = offline.seed_file_name(seed_name, ctx.team, ctx.slot)
    for kind, text, file in (("config", config, ""), ("seed", seed, name)):
        if text is None or told.offline_sent.get(kind) == text:
            continue
        request = offline.put_request(kind, text, file)
        if len(request.encode()) > offline.MAX_REQUEST:
            reply = f"error larger than the {offline.MAX_REQUEST} bytes the pipe takes"
        else:
            # A file over offline.MAX_FILE is sent all the same: the helper refuses to keep it
            # ("error too large"), but takes a seed's text for its own use first (its own
            # traps and the disk count come from it with a client too).
            try:
                reply = await asyncio.to_thread(helper.request, request)
            except (native.ReplyLost, native.ModMismatch):
                raise  # side_tick drops the helper before this poll's step gives through it
            except native.HelperError as exc:
                reply = f"error {exc}"
        # A seed the helper took for its own use but cannot keep (no folder for it, or too
        # large) is not put again every few seconds: the same text would be refused the same.
        taken = kind == "seed" and reply in ("error too large", "error no LOCALAPPDATA")
        if reply in ("stored", "unchanged") or taken:
            told.offline_sent[kind] = text
        if reply in ("stored", "unchanged"):
            ctx.said.clear("offline")
        elif ctx.said("offline", "failed"):  # said once until a file is kept again
            logger.warning(OFFLINE_FAILED)
            log.warning(f"The helper did not keep the offline {kind} file: {reply}")


async def labels_tick(ctx: ZexionContext, helper, told: state.HelperState) -> None:
    """Once the server has said what each location holding another player's item holds, send
    the helper (``told``: what it was told) a label per map cell (client/aplabels.py), while this
    seed's save is loaded. While another save (or none) is loaded, and after a disconnect, take
    them back."""
    conn, seed = ctx.conn, ctx.seed_state
    if conn is None or not seed.dressed:
        if not told.labels_held or time.monotonic() < told.labels_retry_at:
            return
        ours = conn is not None and told.labels_for is seed
        reply = await asyncio.to_thread(helper.request, "ap_labels")  # none: Scrap Energy again
        if reply.startswith("labeled"):
            told.labels_for, told.labels_held = None, False
            if ours:
                detail("Not this seed's save: other players' items are Scrap Energy again.")
        else:
            told.labels_retry_at = time.monotonic() + REFUSED_RETRY_SECONDS  # asked again later
        return
    if told.labels_refused or not conn.foreign or time.monotonic() < told.labels_retry_at:
        return
    built = foreign_labels(ctx)
    if built is None:
        return  # the server has not answered yet
    labels, own = built
    again = told.labels_for is seed
    if again and labels == told.labels_sent:
        return  # sent again only when one changes (a pickup room's item, now checked)
    reply = await asyncio.to_thread(helper.request, aplabels.labels_request(labels))
    if reply.startswith("labeled"):
        told.labels_held = True  # held whatever happened meanwhile, so taken back if not wanted
    if conn is not ctx.conn:
        return  # a disconnect or reconnect meanwhile: the next tick sends what is current
    if reply.startswith("labeled"):
        told.labels_for, told.labels_sent = seed, labels
        if again:
            detail("An item the server has as checked now shows as Scrap Metal in its room.")
            return
        detail(
            f"Other players' items show as Archipelago items, named at pickup "
            f"({len(labels) - own})"
            + (f"; this world's own OS Install Disks as themselves ({own})." if own else ".")
        )
    elif reply.startswith("refused"):
        told.labels_retry_at = time.monotonic() + REFUSED_RETRY_SECONDS  # no frame came yet
    else:
        logger.warning(
            "Other players' items can't be shown as Archipelago items in the game; checks "
            "still work."
        )
        log.warning(f"The helper did not take the item labels: {reply}")
        told.labels_refused = True  # not asked again until a helper is attached again


def stored_shields(ctx: ZexionContext, key: str) -> int | None:
    """The server's count of Energy Shields given, read afresh (state.shield_count): None, and
    said once, when the key holds something other than a count."""
    count = state.shield_count(ctx.stored_data.get(key))
    if count is None:
        if ctx.said("shields", "bad count"):
            logger.warning("The server's Energy Shield count is not a number: shields wait.")
        return None
    ctx.said.clear("shields")
    return count


async def shields_tick(ctx: ZexionContext, received: list[int]) -> None:
    """Spawn received Energy Shields not given yet, one at a time, through the helper (with the
    game's Linux build, the Linux helper), and count each in the server's data storage once the
    game shows it up in play (client/shields.py)."""
    conn, game_conn, seed = ctx.conn, ctx.game_conn, ctx.seed_state
    if conn is None or conn.shield_key not in ctx.stored_data or game_conn is None:
        return  # no game, or the count not read from the server yet
    key, sh = conn.shield_key, seed.shields
    stored = stored_shields(ctx, key)
    if stored is None:
        return
    if sh.resend_due(stored, time.monotonic()):
        await send_shield_count(ctx, sh, key)
    if sh.pending is not None:
        await confirm_shield(ctx, game_conn, seed, key)
        return
    link = helper_link(ctx)
    if link is None or not sh.may_spawn(time.monotonic()):
        return
    if seed.session.holding:
        return  # the ending began in this load: on the next load, as other items (session.py)
    stored = stored_shields(ctx, key)  # read again: the server may have answered meanwhile
    if stored is None:
        return
    given = sh.given_count(stored)
    if reconcile.shields_owed(received, given) <= 0:
        return
    # Looked for from here: a reply lost with the pipe leaves it pending, not spawned again.
    # Another seed or slot meanwhile has a Shields of its own (state.SeedState): this spawn is
    # not counted there.
    sh.asking(time.monotonic())
    try:
        reply = await asyncio.to_thread(link.helper.request, "shield")
    except native.ReplyLost:
        raise  # it may have spawned (the Linux helper's NoReply too): looked for; helper dropped
    except Exception:  # a cancellation, whose thread may still deliver it, stays pending
        sh.not_sent(time.monotonic())  # never reached the helper, or an error reply
        raise
    if reply == "spawned":
        sh.spawned(time.monotonic())
    elif sh.refused(reply, time.monotonic()):
        detail(f"A received Energy Shield is waiting: {reply}")


async def confirm_shield(
    ctx: ZexionContext, game_conn: game.Game, seed: state.SeedState, key: str
) -> None:
    """One look for ``seed``'s spawned shield (``key``: its slot's count on the server): count
    it, wait, spawn it again, or stop spawning. The state is settled again here: the step's may
    be stale after the helper requests, and a death since would count a lost shield."""
    sh = seed.shields
    pending = sh.pending

    def look() -> tuple[str, bool, str]:
        state_now = game_conn.settled_state()
        return (state_now, *shields.look(game_conn, state_now))

    try:
        state_now, up, failed = await asyncio.to_thread(look)
    except game.GameError:  # the state could not be read: look again; the loop sees a close
        state_now, up, failed = game.CHANGING, False, ""
    if ctx.seed_state is not seed:
        return  # another seed or slot meanwhile: its server's count is not this one's

    if failed:
        said = f"check failed: {failed}"
        if said != sh.said:
            logger.warning("Can't tell whether a received Energy Shield is up; trying again.")
            log.warning(f"Reading the player's Energy Shield failed ({failed}).")
        sh.said = said
    stored = stored_shields(ctx, key)
    if stored is None:
        return  # looked at again once the count is a number
    outcome = sh.looked(pending, state_now, up, stored, time.monotonic())
    if outcome == shields.STOP:
        logger.warning(
            f"The game was asked {shields.MISSES} times in a row for a received Energy Shield "
            "and none was seen, so no more are asked for until you leave this save (for the "
            "title or another save) and load it again, or restart Zexion (each one more could "
            f"be a shield given twice). Please report it at {state.REPORT}."
        )
        log.warning(f"Energy Shields stopped after {shields.MISSES} requests not seen up.")
    elif outcome == shields.AGAIN:
        detail("A received Energy Shield was not seen in the game; spawning it again.")
    elif outcome == shields.UP:
        detail("A received Energy Shield is up.")
        await send_shield_count(ctx, sh, key)


async def send_shield_count(ctx: ZexionContext, sh: shields.Shields, key: str) -> None:
    """Send the shields counted as given (``sh``'s, to ``key``) to the server as a maximum, so
    sending it twice does no harm; shields_tick sends it again until the server's number
    reaches it."""
    if sh.given is None:
        return
    sh.count_sent_at = time.monotonic()
    await store(ctx, key, "max", sh.given, 0, "Sending the Energy Shield count", reply=True)


async def deathlink_tick(ctx: ZexionContext, step: session.Step) -> None:
    """Send a death of the player's own to the other players, and deal the ones received from
    them, queued, through the helper (with the game's Linux build, the Linux helper), one each
    time the player is in play (client/deathlink.py)."""
    seed = ctx.seed_state
    deaths = seed.deaths
    now = time.monotonic()
    state_now = game.NO_SAVE if step.left_seed else step.state
    count = discs.deaths(step.save_stamp)  # a death dealt unseen shows in it (Linux's lost reply)
    if deaths.observe(state_now, now, count):
        try:
            await ctx.send_death(f"{ctx.player_names.get(ctx.slot, 'A player')} died in Zexion.")
        except Exception as exc:  # a closing connection: this death is not sent
            logger.warning("DeathLink: your death couldn't be sent (connection lost?).")
            log.warning(f"DeathLink: sending the death failed ({exc}).")
    conn = ctx.conn
    if deaths.owed and conn is not None and seed.session.holding:
        # What a death in the ending does is not known: dropped while an ending of this load
        # runs (Session.holding; docs/re/memory.md, "DeathLink").
        deaths.owed = 0
        detail("DeathLink: the ending began, so the received deaths queued are dropped.")
    link = helper_link(ctx)
    if not deaths.owed or link is None:
        return
    if state_now != game.IN_PLAY or now < seed.death_retry_at or deaths.watching:
        return  # (watching: the death of a lost reply is not settled: one never twice)
    deaths.dealing(now, count)  # a death seen after a lost reply is this one
    try:
        if link.linux:
            reply = await asyncio.to_thread(link.helper.request, "die")
        else:
            reply = await asyncio.to_thread(link.helper.request, "die", native.APPLY_SECONDS)
    except linux_helper.NoReply:
        # It may have been dealt: a death seen soon is this one, soon from the next read of the
        # state (a reply that timed out took the socket's whole timeout, longer than
        # DEALT_SECONDS, and the next poll configures the helper again before it reads).
        deaths.reply_lost(time.monotonic())
        raise  # side_tick drops the Linux helper
    except Exception:
        if link.linux:  # it never reached the Linux helper: still queued (a cancellation, which
            deaths.refused()  # may still deliver it, stays dealing)
        raise
    if reply == "died":
        deaths.dealt(time.monotonic())
        ctx.said.clear("death")
        more = f" ({deaths.owed} more queued)" if deaths.owed else ""
        detail(f"DeathLink: the received death was dealt{more}.")
        return
    deaths.refused()
    if ctx.said("death", reply) and reply != "refused not settled":
        detail(f"DeathLink: the received death is waiting: {reply}")
    seed.death_retry_at = time.monotonic() + DEATH_RETRY_SECONDS


NO_LINUX_SPRITES = (
    "This seed names a Player Sprite, which the game's Linux build can't set: the option does "
    "nothing there."
)


def sprite_folders(g) -> tuple[Path | None, Path | None]:
    """The running game's folder and its saves' folder, where sprites are looked for
    (client/sprites.py)."""
    handle = None if g is None else getattr(g.pm, "process_handle", None)
    folder = None if handle is None else native.game_folder(handle)
    return folder, sprites.save_folder()


def look_for_sprite(g, name: str) -> Future:
    """sprites.find for the running game, on a daemon thread of its own: a drive that doesn't
    answer then holds up neither asyncio's threads, which the helper's requests use, nor the
    client's exit."""
    look: Future = Future()
    look.set_running_or_notify_cancel()  # giving up waiting must not cancel it: it still runs

    def work() -> None:
        try:
            look.set_result(sprites.find(name, *sprite_folders(g)))
        except BaseException as exc:  # raised again where the look is awaited
            look.set_exception(exc)

    threading.Thread(target=work, name="sprite-look", daemon=True).start()
    return look


async def seed_sprite(ctx: ZexionContext, g) -> bytes | None:
    """The bytes to send for the seed's Player Sprite, None for a seed made before the option.
    At the option's default, the standard look's (sprites.DEFAULT_LOOK). A named sprite is
    looked for among the installed ones at each arm: its bytes, or where none has the name, its
    coloring.txt can't be used, or the lists can't be read in time, the standard look's, which is
    then to be told once a connection (Connection.sprite_line). One look at a time: while one has
    had no answer (ZexionContext.sprite_look), no other is started."""
    conn = ctx.conn
    name = conn.plan.player_sprite
    if name is None:
        return None
    if not name:
        return sprites.DEFAULT_LOOK
    remedy = "make sure the sprite is installed"
    if ctx.sprite_look is not None and not ctx.sprite_look.done():
        why = "The installed sprites couldn't be read (an earlier look has had no answer)"
    else:
        ctx.sprite_look = look_for_sprite(g, name)
        # With a limit: a drive that doesn't answer would else hold up the poll, its checks and
        # items with it.
        try:
            stored = await asyncio.wait_for(
                asyncio.wrap_future(ctx.sprite_look), SPRITE_LOOK_SECONDS
            )
        except TimeoutError:
            why = f"The installed sprites couldn't be read (no answer in {SPRITE_LOOK_SECONDS:g} s)"
        except sprites.SpritesUnreadable as exc:
            why = f"The installed sprites couldn't be read ({exc})"
        except sprites.BadColoring as exc:
            why = f"The sprite's coloring.txt can't be used ({exc})"
            remedy = "fix that file"
        else:
            if stored is not None:
                conn.sprite_line = ""
                return stored
            why = "No installed sprite has the name CHANGE SPRITE would show for it"
    if not conn.sprite_said:
        conn.sprite_said = True
        conn.sprite_line = (
            f"{why}, so a new game starts with the default look instead of the Player Sprite "
            f'"{name}". To use it, {remedy}, then connect again before starting the new '
            "game."
        )
    return sprites.DEFAULT_LOOK


NO_ARCHIPELAGO = (
    "This seed can't be started with ARCHIPELAGO, so start it from RANDOMIZER (see below)."
)


def start_table_build(g) -> str:
    """The exe SHA-256 the menu's start table was measured on, for this game (newgame.start_table):
    its own, or for a Linux build the Windows exe whose map data, which the table comes from, it
    shares (patterns.LinuxBuild.data_sha256; docs/re/builds.md, "B1 on Linux")."""
    return "" if g is None else g.build.data_sha256


async def newgame_tick(ctx: ZexionContext, helper, offer_choice: bool = True) -> None:
    """Arm the helper with the AP seed for the next randomizer new game, and report what became
    of it. Runs in the game loop, the helper's only user. The lines on how to start the seed are
    made at the first arm of a connection and said by how_to_play. Without ``offer_choice`` the
    seed is started from RANDOMIZER only."""
    run = ctx.run
    if run.disarm_pending:
        run.disarm_pending = False
        await asyncio.to_thread(helper.request, "disarm")
    conn = ctx.conn
    if conn is None:
        return
    g = ctx.game_conn
    if conn.plan.player_sprite and game.on_linux(g) and not conn.sprite_said:
        conn.sprite_said = True
        logger.warning(NO_LINUX_SPRITES)
    if conn.newgame in (state.NewGame.DONE, state.NewGame.UNAVAILABLE):
        return
    if g is not None and not patterns.same_data(conn.data_build, g.build):
        return  # another version's map: never a new game (state.seed_build_line, said by poll)
    if conn.newgame is None:
        if time.monotonic() < conn.newgame_retry_at:
            return  # refused a moment ago
        plan = conn.plan
        build = start_table_build(ctx.game_conn)
        choice = offer_choice and not ctx.keep_randomizer and not conn.choice_refused
        sprite = None
        if not game.on_linux(g):
            sprite = await seed_sprite(ctx, g)
        text = None
        for offer in (True, False) if choice else (False,):  # ARCHIPELAGO, else RANDOMIZER
            try:
                text = newgame.plan_text(plan, build, offer, sprite)
                break
            except newgame.NewGameError as exc:
                log.info(f"No new game plan (ARCHIPELAGO: {offer}): {exc}")
        if text is None:  # RANDOMIZER can't either (starting amounts, say)
            conn.newgame = state.NewGame.UNAVAILABLE
            logger.warning(
                "This seed can't be started as a new game: please report it at "
                f"{state.REPORT}, with the seed's settings."
            )
            return
        reply = await asyncio.to_thread(helper.request, text)
        if reply != "armed":  # refused (no frame yet, say): asked again in a moment
            conn.newgame_retry_at = time.monotonic() + REFUSED_RETRY_SECONDS
            if ctx.said("arm", reply):
                detail(f"The helper did not take the new game's plan yet ({reply}); asking again.")
            return
        ctx.said.clear("arm")
        conn.newgame = state.NewGame.ARMED
        conn.newgame_polled_at = time.monotonic()
        if conn.newgame_said == offer:
            return  # armed again after a new game: said once per connection
        conn.newgame_said = offer
        if offer:
            # With RANDOMIZER's route too, should ARCHIPELAGO not show (the seed's text alone
            # on its own line, to copy).
            conn.newgame_lines = newgame.choice_message(plan)
        else:
            route = (
                "To play, load this seed's save, or start a new game: "
                f"{newgame.randomizer_message(plan)}."
            )
            conn.newgame_lines = (NO_ARCHIPELAGO, route) if choice else (route,)
        return
    if time.monotonic() - conn.newgame_polled_at < NEWGAME_POLL_SECONDS:
        return
    conn.newgame_polled_at = time.monotonic()
    status = await asyncio.to_thread(helper.request, "newgame_status")
    if status.startswith("applied"):
        conn.newgame = state.NewGame.DONE
        detail(f"The new game holds the AP seed ({status}).")
    elif status.startswith("refused"):
        conn.newgame = None  # arm again for the next try
        why = status[len("refused ") :]
        log.warning(f"No new game with the AP seed: {why}.")
        if why.startswith("the new game is not this seed"):  # RANDOMIZER's START GAME
            logger.warning(
                "That new game isn't this seed (another seed in the menu), so it plays as an "
                "ordinary randomizer game. To play this seed, "
                f"{newgame.randomizer_message(conn.plan)}."
            )
        elif "game's own table" in why:  # RANDOMIZER's table lacks the seed's second room
            conn.newgame = state.NewGame.UNAVAILABLE
            logger.warning(
                "This seed's second teleport target isn't a room this game can offer, so it "
                f"can't be started as a new game: please report it at {state.REPORT}."
            )
        elif "start table" in why:
            conn.choice_refused = True  # the game's own table differs: RANDOMIZER from now on
            logger.warning(
                "ARCHIPELAGO couldn't start this seed, so start it from RANDOMIZER (see below)."
            )
        else:
            logger.warning(
                "That new game couldn't be made this seed; start another in an empty slot."
            )
    elif status == "idle":
        conn.newgame = None  # the helper lost the plan (reloaded): arm again


async def newgame_link_tick(ctx: ZexionContext, link: Link) -> None:
    """newgame_tick through the helper there is. With the game's Linux build, one that armed
    has answered: its last failure is said again if it fails again (linux_mod_lost)."""
    await newgame_tick(ctx, link.helper)
    if link.linux:
        ctx.said.clear("linux mod")


async def configure_linux(ctx: ZexionContext) -> None:
    """With the game's Linux build: the Linux helper configured once an attach, and again once its
    connection was made again (linux_helper.LinuxMod, which the step then gives the items
    through: zexion_client's poll; and the ticks everything else). A helper that can't be reached
    or refuses is told once and tried again on a later poll (linux_mod_lost)."""
    g = ctx.game_conn
    if not game.on_linux(g):
        return
    run = ctx.run
    if run.reattach is state.Reattach.LET_GO and (ctx.conn is None or not ctx.slot):
        # Let go while no connection steps (zexion_client.leave_helper_tick): the helper dresses
        # the save itself until one does.
        return
    try:
        mod = ctx.linux_mod
        if mod is not None and mod.pm is g.pm and not mod.current():
            # Connected again since (a request with no reply closes the connection): the helper
            # dropped this client's plan and labels with the old one. Configured afresh.
            linux_mod_lost(ctx, linux_helper.LinuxHelperError("connected to the helper again"))
            mod = None
        if mod is None or mod.pm is not g.pm:
            ctx.linux_mod = mod = await asyncio.to_thread(linux_helper.LinuxMod, g.pm)
            run.linux_back_by = 0.0
            here = (mod.pm, mod.connection)
            if ctx.linux_configured_on is not None and ctx.linux_configured_on != here:
                # The helper had no client between the two connections (it takes one closing for
                # its client gone): a disk picked up meanwhile was its own to count (its own
                # notice), so the next look takes the disks the save holds for counted, as
                # attach_helper does on Windows. Not after a failure that kept the connection
                # (a refused config, say): the helper kept its client then.
                ctx.load.disks_counted = None
            ctx.linux_configured_on = here
    except linux_helper.LinuxHelperError as exc:
        linux_mod_lost(ctx, exc)


def linux_seed(ctx: ZexionContext, p: Poll) -> str | None:
    """This seed's file for the Linux helper, or None with no connection: what it reads of one,
    the seed's identity (its table and start), this world's own traps and, with the OS Install
    Disks goal once the items are listed, the disks (the count every save shares and this
    world's own disks' cells, which the helper counts at their pickup with no client:
    Game::watch_own_disks), with no labels: the fallback until offline_seed's whole file, which
    carries them for the look without the client, is known. Known from the connection's slot
    data, without waiting for the server's scouts as offline_seed does; the disks join it once
    the items are listed."""
    conn = ctx.conn
    if conn is None:
        return None
    lock, disc_info, traps = seed_parts(ctx, p, conn)
    return offline.seed_text(
        conn.plan.table, conn.plan.start, conn.intel_chip, lock, disc_info, None, traps
    )


def read_stored_seed(folder: Path, name: str) -> str | None:
    """The seed file ``seeds/NAME.txt`` in the helper's data folder ``folder``, read only (the
    helper alone writes it); None with no such file, or one too large, not text, or not readable."""
    path = folder / "seeds" / f"{name}.txt"
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        # As the helper reads it: never through a link, and only a plain file (a pipe would block).
        fd = os.open(path, flags)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return None
            raw = os.read(fd, offline.MAX_FILE + 1)
        finally:
            os.close(fd)
        return None if len(raw) > offline.MAX_FILE else raw.decode("utf-8")
    except (OSError, ValueError):
        return None


def linux_stored_seed(mod: linux_helper.LinuxMod, name: str) -> str | None:
    """The seed file the Linux helper keeps under ``name``, read as this client can see it, in the
    data folder of the token the helper took (``LinuxProcess.token_path``, set once connected);
    None where it can't be read. The helper has no request that tells what its file holds."""
    path = mod.pm.token_path
    return None if path is None else read_stored_seed(path.parent, name)


async def linux_seed_tick(ctx: ZexionContext, mod: linux_helper.LinuxMod, p: Poll) -> None:
    """With the game's Linux build: this seed's file (linux_seed) handed to the Linux helper for
    this world's own traps, which it sets off at their pickup (native/README.md, "Traps"), and
    own disks, whose count it shows at their pickup with no client, and once known the whole
    seed file (offline_seed: its labels, Intel Chips and ASSIST, for the look without the
    client), from the connection's first poll and again when it changes, looked at every
    OFFLINE_WRITE_SECONDS. Until the whole file is known, the slot data's text carries the labels
    and disk counts the helper's file for the seed already holds (``linux_stored_seed``, read once
    a client run: offline.keep_richer), as a poorer text never replaces a richer file. The helper
    keeps it as the Windows one does, in its own folder
    (``stored``, ``unchanged``: native/README.md, "The Linux helper"), for its later runs with
    no client; one it took but could not keep (no folder for it, too large, a failed write) is
    its own until the game closes, and not put again."""
    if time.monotonic() < mod.told.offline_at:
        return
    mod.told.offline_at = time.monotonic() + OFFLINE_WRITE_SECONDS
    seed_name = ctx.server_seed_name or ctx.seed_name
    if not seed_name or not ctx.slot:
        return
    name = offline.seed_file_name(seed_name, ctx.team, ctx.slot)
    # The whole seed file once known (its labels, for the look with no client: offline_seed, as
    # on Windows), else what the slot data alone gives, for this world's own traps meanwhile; but
    # never that once the whole one went in this client run (a reconnect lists the items afresh:
    # the poorer text would replace the file the look dresses saves from).
    full = offline_seed(ctx, p)
    if full is None and name in ctx.linux_full_seeds:
        return
    seed = full if full is not None else linux_seed(ctx, p)
    if seed is None:
        return
    if full is None:
        # A new client run puts the slot data's text before the scouts answer: not over a whole
        # file a run before left (its labels, for the look without the client).
        if name not in ctx.linux_stored_seeds:
            ctx.linux_stored_seeds[name] = await asyncio.to_thread(linux_stored_seed, mod, name)
        seed = offline.keep_richer(seed, ctx.linux_stored_seeds[name])
    if mod.told.offline_sent.get("seed") == seed:
        return
    request = offline.put_request("seed", seed, name)
    if len(request.encode()) > offline.MAX_REQUEST:  # it would end the connection
        if ctx.said("linux seed", "too large"):
            logger.warning(
                "This seed's own traps and disks are too many to hand to Zexion's mod on Linux."
            )
        return
    reply = await asyncio.to_thread(mod.request, request)
    kept = reply in ("stored", "unchanged")
    # Taken for this run but not kept: no folder, too large, or its write failed.
    unkept = reply in ("error no folder", "error too large") or reply.startswith("error cannot ")
    if kept or unkept:
        mod.told.offline_sent["seed"] = seed
        if full is not None:
            ctx.linux_full_seeds.add(name)
    if kept:
        ctx.said.clear("linux seed")
    elif unkept:
        if ctx.said("linux seed", "not kept"):
            logger.warning(LINUX_OFFLINE_FAILED)
            log.warning(f"The Linux helper did not keep the seed's file: {reply}")
    else:
        if full is None and (reply.startswith("error bad ") or reply == "error not a seed file"):
            # The file's lines, not this run's, are what it cannot parse (a file cut short on
            # disk, say): its labels are lost, the slot data's text alone goes next (the seed's
            # own traps need one). Any other refusal keeps the text for the next try.
            ctx.linux_stored_seeds[name] = None
        if ctx.said("linux seed", reply):
            logger.warning(
                "Zexion's mod on Linux didn't take this seed's own traps and disks; they may do "
                "nothing."
            )
            log.warning(f"The Linux helper did not take the seed: {reply}")


LINUX_KEEPALIVE_SECONDS = 10.0  # the Linux helper drops a client silent for 30 s


async def linux_keepalive_tick(ctx: ZexionContext) -> None:
    """With the game's Linux build: a ``ping`` to the Linux helper, so a client that means to stay
    attached is never silent for the 30 s after which the helper takes it for gone (dropping its
    plan, labels, Intel Chips, ASSIST lock and disk count, and dressing the save with the look
    without a client). The game loop's own requests and reads keep it busy as a rule, but one
    poll can wait on the server longer (a stored-data reply, say), and this runs on its own
    (zexion_client.keepalive_loop). Only for a connection the helper was configured on: one lost
    is found by the poll's ticks (``current``, configure_linux), not here. A ping that fails
    is linux_mod_lost, as any tick's: the next request would else make the connection again,
    which never sent ``config``, and the poll's ticks would use it as configured."""
    mod = ctx.linux_mod
    if mod is None or not mod.current():
        return
    try:
        await asyncio.to_thread(mod.request, "ping")
    except linux_helper.LinuxHelperError as exc:
        if ctx.linux_mod is mod:  # not one the poll replaced while the ping waited
            linux_mod_lost(ctx, exc)


async def return_home_tick(ctx: ZexionContext, mod: linux_helper.LinuxMod) -> None:
    """With the game's Linux build, before the finds' follow-ups: a RETURN HOME prompt queued in
    this load, followed through the Linux helper's connections. One that closes cancels what was
    asked on it (the disks' goal off: native/README.md, "The Linux helper"), so a prompt queued on
    another connection than this one is asked about (discs.MISSION_STATUS): dropped before it
    showed (``not asked``), or shown or answered YES before its ending started (``put back: …``,
    which the helper says apart from a NO), it is offered again. Followed while on its way; after
    a YES (``yes: ending when idle ...``) until the ending has started, since a connection that
    closes before then drops the queued ending too; and while it is up (``shown``), once on each
    connection, since one that closes then puts YES back to NO's callback, which the status says
    (``put back``: offered again, as for a YES it dropped before the ending started, which this
    may not have read yet). One read as shown that then reads ``not asked`` was closed by NO
    before the connection did; lapsed or ended (``ending started``): no longer followed, so a
    prompt answered NO is not offered again."""
    home = ctx.load.return_home
    here = (mod.pm, mod.connection)
    if not home.queued or home.shown_on == here:
        return
    reply = await asyncio.to_thread(mod.request, discs.MISSION_STATUS)
    if reply.startswith(discs.PUT_BACK) or (reply == "not asked" and home.shown_on is None):
        home.again()
    elif reply == "shown":
        home.shown_on = here
    elif reply.startswith("refused"):
        pass  # no news (no frame yet, say): asked again next poll, not given up on
    elif not reply.startswith(("asked", "opening", "yes")):
        home.queued = False


def linux_mod_lost(ctx: ZexionContext, exc: Exception) -> None:
    """The Linux helper failed (in a tick, or giving the step's items) or was connected to again:
    dropped, and configured again on a later poll, its plan armed again then (a connection that
    closed lost it: the helper drops a client's plan). One that was configured holds the step back
    for HELPER_RETRY_SECONDS (zexion_client's poll), as an attach does until the first one is
    configured; after that, items are written directly, without popups, until it is back. Said
    once for each distinct failure."""
    if ctx.linux_mod is not None:
        ctx.run.linux_back_by = time.monotonic() + HELPER_RETRY_SECONDS
    ctx.linux_mod = None
    conn = ctx.conn
    if conn is not None and conn.newgame is state.NewGame.ARMED:
        conn.newgame = None  # armed again once the helper answers
    if ctx.said("linux mod", str(exc)):
        logger.warning("Zexion's mod on Linux isn't answering right now; trying again.")
        log.warning(f"The Linux helper failed: {exc}")


def how_to_play(ctx: ZexionContext, step: session.Step) -> None:
    """The arm's lines on how to start the seed, and its word on a Player Sprite it couldn't
    set up (newgame_tick), said once a connection by the first poll after them that finds no
    save of this seed loaded (the title, the file select, another save): not while this seed's
    save is played, nor on the poll after a connect that has not read the game yet. A player who
    connects in this seed's save gets them on leaving it. Held while no helper holds the plan
    (lost, or the game restarted): they'd send the player to an ARCHIPELAGO that isn't there,
    and a re-arm doesn't make them again."""
    conn = ctx.conn
    if conn is None or not (conn.newgame_lines or conn.sprite_line) or not step.left_seed:
        return
    if (ctx.helper is None and ctx.linux_mod is None) or conn.newgame is not state.NewGame.ARMED:
        return
    for line in conn.newgame_lines:
        logger.info(line)
    conn.newgame_lines = ()
    if conn.sprite_line:
        logger.warning(conn.sprite_line)
        conn.sprite_line = ""


async def other_save_tick(
    ctx: ZexionContext, step: session.Step, helper, told: state.HelperState
) -> None:
    """Once a load: a randomizer save of another seed in play. If it is an AP save (a seed the
    helper has a file for), the helper and the window tell the player items wait, and the save
    gets its look (other_save; client/offline.py); a plain randomizer game is left alone. What
    the helper was told is in ``told``."""
    if not step.other_seed:
        # Asked again for the next such save: the helper says it once a load, and again after
        # a reconnect (Game::other_save).
        told.other_save_sent = told.other_save_seen = False
        return
    if told.other_save_sent or step.state != game.IN_PLAY:
        return
    if not told.other_save_seen:
        # Asked from the next poll's look: a load caught half way is not taken for another seed.
        told.other_save_seen = True
        return
    reply = await asyncio.to_thread(helper.request, "other_save")
    if reply.startswith("refused"):
        return
    told.other_save_sent = True
    if reply == "unknown":
        return  # a plain randomizer game (no seed the mod has a file for): left alone
    if ctx.said("other save", "loaded"):  # once a load
        logger.info(state.OTHER_SAVE)


async def feats_tick(ctx: ZexionContext, step: session.Step) -> None:
    """While this seed's save is loaded: whether the helper keeps Feats and Steam achievements
    out of it (its hello's ``feats``; native/README.md, "Feats and achievements in AP saves").
    Asked every few seconds until it is on for this load; the player is warned when it is on
    with why not all of it, or still off with the save in play (state.FeatsCheck)."""
    helper, check = ctx.helper, ctx.load.feats
    if not step.seed_matches or not check.due(time.monotonic()):
        return
    feats = (await asyncio.to_thread(helper.hello)).get("feats", "")
    said = check.seen(feats, step.state == game.IN_PLAY, time.monotonic(), ctx.said)
    if said is not None:
        line, detail = said
        logger.warning(line)
        log.warning(f"The mod's Feats and achievements guard: {detail}")


async def language_tick(ctx: ZexionContext, link: Link) -> None:
    """Every few seconds while a helper is attached: which language the game shows (either
    helper's hello's ``lang``). In a translation other than English(HD) the player is told once
    per game run that the mod's text is made for the default English and English(HD)
    (state.language_line)."""
    now = time.monotonic()
    if now < link.told.language_at:
        return
    link.told.language_at = now + state.LANGUAGE_ASK_SECONDS
    lang = (await asyncio.to_thread(link.helper.hello)).get("lang", "")
    line = state.language_line(lang)
    if line is not None and ctx.said("language", "told"):  # once a game run (game_closed)
        logger.warning(line)
        log.info(f"The game's language: {lang}")


async def client_back_tick(ctx: ZexionContext, helper, told: state.HelperState) -> None:
    """Once per attach, once the poll before found this seed's save in play: if the helper
    dressed it with no client (client/offline.py), it pops up ARCHIPELAGO CLIENT CONNECTED
    (client_back). Asked before the poll's step, so the notice is queued ahead of the popups the
    step hands over: those of what was received while the client was away. ``told``: what the
    helper was told."""
    load = ctx.load
    if told.client_back_sent or not load.seed_loaded or not load.in_play:
        return
    reply = await asyncio.to_thread(helper.request, "client_back")
    if not reply.startswith("refused"):
        told.client_back_sent = True
        if reply == "shown":
            detail("This save was played without the client: told the client is back.")


async def followups_tick(
    ctx: ZexionContext, p: Poll, step: session.Step, helper, told: state.HelperState
) -> None:
    """The follow-up popup for this world's finds in the loaded save. An Intel Chip's hint,
    found with or without a client: the server's popped_key keeps which were shown, so each
    shows once. An OS Install Disk's count, for each one picked up while this load is watched
    (LoadState.disks_counted): it follows the save, so one a death or a reload put back counts,
    and shows its count, again when picked up again. This world's own traps are the helper's:
    it sets each off at its pickup (native/README.md, "Traps"). ``told``: what the helper was
    told."""
    conn, seed = ctx.conn, ctx.seed_state
    if conn is None or not conn.items_listed or not step.seed_matches:
        return
    if not told.client_back_sent:
        return  # after the helper has been asked to say the client is back (client_back_tick)
    hunt, plan, current, load = conn.hunt, conn.plan, seed.session, ctx.load
    # A disk's count waits for the popup count's read: it counts the received disks handed over.
    disks: list[int] = []
    if hunt is not None and current.announced_read:
        disks = sorted(discs.uncounted(load.disks_counted, load.save_collected, hunt.locations))
    maps: list[int] = []
    used = hints_used(ctx) or {}
    done = popped(ctx)
    if done is not None:  # the server's record read
        await store_popped(ctx, conn, due_only=True)  # one lost with a closing connection, again
        waiting = sorted(load.save_collected - done)
        maps = [i for i in waiting if plan.location_items[i] == ids.AREA_MAP and conn.hint_targets]
        maps = [i for i in maps if f"l{i}" in used]  # its hint assigned (hints_tick)
    if not disks and not maps:
        return
    popups: list[tuple[int, str, bool]] = []
    if disks:
        # The ones shown now are the latest found: they count up from the disks the player has,
        # the received ones counted up to those whose popup has gone to the helper (a received
        # disk still to be handed over counts these in its own notice: discs.received_notes).
        have = discs.owned(hunt, p.codes[: current.announced], load.save_collected)
        first = have - len(disks) + 1
        told_count = hunt.required if seed.discs_told else None
        popups += [
            (ids.DATA_DISC, discs.note(first + k, told_count), True) for k in range(len(disks))
        ]
    popups += [(ids.AREA_MAP, hint_note(ctx, used[f"l{i}"]), True) for i in maps]
    # A reply lost (native.ReplyLost, raised to side_tick): sent again, at worst shown twice.
    reply = await asyncio.to_thread(helper.apply, native.batch_text([], popups))
    if reply != "applied":
        return  # not shown: tried again
    if load.disks_counted is not None:
        load.disks_counted |= set(disks)
    if maps:
        # This client's record holds them until the server has them.
        ctx.seed_state.popped_mine |= set(maps)
        await store_popped(ctx, conn)


async def replay_tick(ctx: ZexionContext, helper) -> None:
    """A save past its ending (flag 250) offered RETURN HOME WITH THE DISKS? in this load: once
    the helper says its YES has started the ending (discs.ENDING_STARTED), what is received
    waits for the next load as in a first ending (Session.hold_ending), which flag 250, set
    already, does not show. Before the poll's step, so its step gives nothing then. Nothing is
    sent: the goal went once already (this save's ending, with enough disks, is the goal)."""
    conn = ctx.conn
    if conn is None or not ctx.load.replay:
        return
    current = ctx.seed_state.session
    if current.holding:
        return
    reply = await asyncio.to_thread(helper.request, discs.MISSION_STATUS)
    if reply != discs.ENDING_STARTED:
        return
    current.hold_ending()
    detail("The ending began again: what is received from now on waits for the next load.")


async def mission_tick(
    ctx: ZexionContext, p: Poll, step: session.Step, helper, told: state.HelperState
) -> None:
    """With the OS Install Disks goal, once the player has enough disks: the reminder to save at
    the Landing Pod (discs.POD_NOTE), once per load of this seed's save, after the disks'
    own popups; then, after each save at the Landing Pod's save point (discs.HOME, whichever
    room the seed starts in), RETURN HOME WITH THE DISKS? (native/src/mission.h), whose YES
    starts the game's ending. A save that has reached the ending (flag 250) is offered it too,
    and its YES plays the ending again (replay_tick). Not while an ending runs in this load
    (Session.holding): its cutscenes read as play, and the save it makes as it begins reads as
    a save at the pod. Every look at the save counts, in play or not (discs.ReturnHome).
    ``told``: what the helper was told."""
    conn = ctx.conn
    home = ctx.load.return_home
    if (
        conn is None
        or conn.hunt is None
        or not step.seed_matches
        or ctx.seed_state.session.holding
        or not conn.items_listed
        or not step.save_stamp
    ):
        return
    hunt = conn.hunt
    enough = discs.owned(hunt, p.codes, ctx.load.save_collected) >= hunt.required
    in_play = step.state == game.IN_PLAY
    home.see(step.save_stamp, in_play, step.at_home, enough, step.in_home_cell, step.game_saved)
    if not in_play or not enough or not told.client_back_sent:
        return
    # After the found disks' count popups (followups_tick), so the reminder comes last.
    load = ctx.load
    if load.disks_counted is None or discs.uncounted(
        load.disks_counted, load.save_collected, hunt.locations
    ):
        return
    if not home.reminded:
        current = ctx.seed_state.session
        if not discs.popups_handed(current.announced, current.announced_read, len(p.codes)):
            return  # the received disks' popups first
        note = [(ids.DATA_DISC, discs.POD_NOTE, True)]
        reply = await asyncio.to_thread(helper.apply, native.batch_text([], note))
        if reply != "applied":
            return
        home.reminded = True
        detail(
            "Enough OS Install Disks: save at the Landing Pod (Kresezoa 16,13) to be offered "
            "RETURN HOME WITH THE DISKS?."
        )
    if not home.offer:
        return
    reply = await asyncio.to_thread(helper.request, discs.MISSION_REQUEST)
    if reply != "queued":
        return
    home.offer, home.queued, home.shown_on = False, True, None
    ctx.load.replay = ctx.load.replay or step.ended
    detail(
        "Saved at the Landing Pod with enough OS Install Disks: RETURN HOME WITH THE DISKS? is "
        "offered. YES starts the game's ending, which sends the goal; NO plays on, and it is "
        "offered again after the next save there."
    )
