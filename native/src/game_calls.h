// Game: everything the helper does in the game, on the game's thread. configure keeps the
// addresses the client resolved by byte pattern (client/patterns.py, sent as RVAs); watch_all
// runs each part's watch from the frame call. The parts live in their own headers. Calls as
// traced in docs/re/memory.md, "Game functions the helper calls".
#pragma once

#include "platform.h"

#include <algorithm>
#include <cstdint>
#include <deque>
#include <map>
#include <optional>
#include <set>
#include <string>
#include <vector>

#include "addresses.h"
#include "cell_watch.h"
#include "game_mem.h"
#include "menu.h"
#include "apitem.h"
#include "looks.h"
#include "equip.h"
#include "feats.h"
#include "mission.h"
#include "pause.h"
#include "files.h"
#include "intel.h"
#include "offline.h"
#include "requests.h"
#include "scan.h"
#include "mapmarks.h"
#include "newgame.h"
#include "title.h"
#include "text.h"
#include "translation.h"
#include "trap.h"

namespace zap {

// Game::unload_refusal's reasons.
inline constexpr char kMenuOpenRefusal[] = "a menu is open";
inline constexpr char kEndingRefusal[] =
    "the ending RETURN HOME WITH THE DISKS? started is on its way";
// A trap's AILMENTS patch is held (trap.h): putting it back would end the trap at IMMUNE.
inline constexpr char kTrapRefusal[] = "a trap is running";
// A trap queued for the save loaded (or any save) waits to go off: an unload would drop it, and
// the client counts it handed over. One for another save is lost with the helper.
inline constexpr char kTrapWaitingRefusal[] = "a trap is waiting to go off";
// Steam is held blocked after an AP ending the patch did not jump over (feats_held): unloaded,
// the Feats of Natu screen would set that run's achievements, and the next helper could not
// take the hold up again.
inline constexpr char kFeatsHeldRefusal[] =
    "achievements are held: load a save, or restart Zexion";
// The menu's random-sprite choice is held off until the queued new game has run (newgame.h),
// under a second: unloaded, no watch would put it back, or back too soon.
inline constexpr char kNewGameRefusal[] = "a new game is starting";

class Game {
public:
#ifdef _WIN32
    // Game thread. Checks each required kConfigKeys entry is present (an optional one may be
    // missing, its member left null) and each given one in the right kind of section, with the
    // room it needs (game_calls.cpp, check_key), then keeps the addresses. "" or an error.
    // `active`: false for the helper's own scan or the offline cache (no client there yet).
    std::string configure(HMODULE image, const std::map<std::string, uint64_t>& rvas,
                          bool active = true);
#else
    // Game thread: the Linux helper's addresses, which it resolved from the game's symbols and
    // checked against a client's (native/linux/src/helper.cpp); those it does not use are null,
    // and so are the parts that would read them (it runs only the ported parts). The hooks are
    // set_hooks'. Always "".
    // `active`: a client's config (false: the Linux helper's own, from the game's symbols, with
    // no client: only what runs with none uses it, as the Windows helper's own scan's or its cache's).
    std::string configure(GameAddresses found, bool active = true);
#endif
    bool configured() const { return configured_; }
    // Game thread: a save loaded with a menu open (pause, map, equipment screen, quit menu).
    bool menu_open() const;
    // Whether a client is there: set by `config`, cleared when it goes away (client_gone).
    bool active() const { return active_; }
    // Game thread: the hooks the client's parts hold in open menus put back (put_back_game's):
    // RETURN HOME's prompt and ending (its YES no longer the helper's), the map cursor's names,
    // the ARCHIPELAGO choice.
    void put_back_client_menus(WidgetCallback callback);
    // A client gone, or a client's config: its notices not shown yet withdrawn, other_save reset
    // (client_gone's and use's).
    void drop_client_notices();
    // Before configure: the helper's wrappers the game is pointed at (Hooks).
    void set_hooks(const Hooks& hooks) { at_.hooks = hooks; }
    // After configure (which loads the OpenGL functions): the OpenGL functions to paint with (tests).
    void set_gl(const GlFunctions& gl) { gl_ = gl; }

    // Tests only: `hook` runs before each guarded step (watch_rest's watches, client_gone's parts)
    // and may throw, to see that the steps after it still run.
    void set_step_hook(void (*hook)()) { step_hook_ = hook; }

    // Game thread: puts back everything the helper changed in the game's memory (unload, a
    // client going away); a change held by a closed menu is gone with it. What the client asked
    // for is kept, so the watches apply it again (a refused unload); the offline look is left,
    // and dressed again by its watch. `callback`: ARCHIPELAGO's, to recognize it.
    void put_back_game(WidgetCallback callback);
    // Game thread, after put_back_game: what the client asked for dropped (the new game, the
    // save's look, RETURN HOME's prompt, the file select's counts).
    void forget_client();
    // Game thread: the client went away, on both platforms (the frame calls it once, before any
    // request, for a client that set something: requests.h, sets_client_state). put_back_game,
    // forget_client, its notices and its seed withdrawn, and inactive until a client configures
    // again. Each part runs on its own: one that throws keeps none of the others from running.
    // Its queued popups stay: their items are already given (the client counts popups handed
    // over, not shown).
    void client_gone(WidgetCallback callback);

    // Game thread. Only in play; every compare-and-set or none, then what the pickup routine
    // does after (maxima, HUD, Magnus Armor's color) and the popups queued. "applied" or
    // "refused <why>".
    std::string apply(const Batch& batch);

    // Game thread, every frame: shows the next queued popup, with its sound, once the game's
    // last popup has ended. A popup the game could not take stays queued. A received trap's
    // popup is pump_traps's to show, as its trap goes off: the queue waits for it in its turn.
    void pump_popups();

    size_t queued_popups() const { return popups_.size(); }

    // Game thread. Arms the AP new game: the next randomizer new game queued gets `plan`, once.
    // False, nothing armed, unless configured.
    bool arm_newgame(NewGamePlan plan);
    // Game thread: the plan dropped as "refused <why>" (the Linux helper's, when its watch threw).
    void refuse_newgame(const std::string& why);
    void disarm_newgame();
    // Game thread, as the helper unloads: CHANGE SPRITE's random choice put back, should a new
    // game's sprite still hold it off (newgame.h; otherwise the watch does).
    // "armed", "idle", or the last outcome: "applied slot N" or "refused ...".
    std::string newgame_status() const;

    // Game thread, every frame: applies an armed plan to a queued randomizer new game with more
    // than one frame left. One started from RANDOMIZER must hold `identify` (the seed text), and
    // is placed again as the seed; if not, it is left as the player made it and the plan dropped.
    void watch_newgame();

    // Game thread, each frame call while configured (dllmain.cpp, until an unload begins):
    // watch_feats, then watch_rest. `callback`: ARCHIPELAGO's (watch_menu).
    void watch_all(WidgetCallback callback);
    // Game thread, each frame call while configured, after watch_feats (which the Linux helper
    // runs before its own gate, the player pointer's): every other part's watch, in one fixed
    // order on both platforms. The offline look comes right after the menu, so the watches that
    // read what it sets (the file select's counts, INTEL CHIP, the title's lines, the disks)
    // read it the same frame. Each watch on its own: one that throws keeps none of the others
    // from running. Not watch_newgame, which each host runs and answers its own throw.
    void watch_rest(WidgetCallback callback);

    // Game thread, every frame: ARCHIPELAGO in place of RANDOMIZER (menu.h) while a plan with
    // `choice` is armed, its callback `callback`; otherwise RANDOMIZER back.
    void watch_menu(WidgetCallback callback);
    // Whether the game may still hold one of the helper's functions (the parts' callbacks,
    // handlers and wrappers below), which unload must take back first. The ASSIST lock holds none.
    bool menu_installed() const {
        return choice_.installed() || choice_.holds_hook() || equip_.installed() ||
               equip_screen_.holds_hook() || mission_.holds_hook() || files_.holds_hook() ||
               map_names_.holds_hook() || pause_row_.holds_hook();
    }
    // The game's own game-mode panel handler, for the wrapper to call; null before configure.
    void* panel_handler() const { return at_.panel_handler_fn; }
    // Game thread, from the wrapper after the game's handler: fits ARCHIPELAGO's hover border.
    void fit_archipelago_border() {
        if (configured_ && choice_.installed()) choice_.fit_border(at_);
    }

    // The ASSIST lock (menu.h, AssistLock), armed by `assists`: the watch locks it every frame
    // while armed and unlocks it otherwise; restore_assists unlocks it now (before an unload).
    void set_assists_locked(bool locked) { assists_locked_ = locked; }
    bool assists_locked() const { return assists_locked_; }
    void watch_assists();
    void restore_assists();

    // Game thread, from ARCHIPELAGO's callback: place_seed, then the new game queued (reported by
    // watch_newgame next frame). Anything off: "refused <why>", the plan dropped, nothing queued.
    void start_archipelago(WidgetCallback callback);

    // The OS Install Disks goal (scan.h; `discs`): set_discs sets the count and the scanner's
    // line ("" turns it off); the watch rewords the scanner's message while a line is set;
    // restore_discs puts back the goal's changes now (before an unload).
    void set_discs(int count, int required, std::string scan_line, bool told = true);
    void watch_discs();
    void restore_discs();
    bool scan_written() const { return scan_.written(); }
    int disc_count() const { return disc_count_; }
    bool discs_told() const { return discs_told_; }
    bool keys_branch_patched() const { return pause_row_.patched(); }
    int discs_required() const { return discs_required_; }
    const std::string& scan_line() const { return scan_line_; }
    // EQUIPMENT's wrapper (equip.h) calls the game's, then equipment_built.
    void* equipment_fn() const { return at_.equipment_fn; }
    void equipment_built();
    // The Energy Tank panel's wrapper (equip.h) calls the game's, then equipment_event.
    void* equip_panel_fn() const { return at_.equip_panel_fn; }
    void equipment_event(void* widget, intptr_t event);
    // OPTION MENU's way back to the pause menu (pause.h): the wrapper calls the game's, then
    // options_returned turns the disk row before the frame is drawn.
    void* options_back_fn() const { return at_.options_back_fn; }
    void options_returned(void* menu);
    // RETURN HOME WITH THE DISKS? (mission.h; `mission_prompt`), with home's save point in tiles
    // (the Landing Pod's); dropped unopened once in play outside home's cell. False, nothing
    // asked, unless configured and home on the map.
    bool request_mission(int column, int row);
    // Game thread: an AP save's ending on its way, which an unload would leave unguarded or
    // drop: YES pressed and the ending not started yet (or the screen still black after it), or
    // the ending routine (or the helper's wrapper for it) queued with the ending patched.
    bool ending_pending() const;
    // Game thread, in the unload's frame call before anything is put back: why it refuses, or
    // null. An open menu keeps what it was built from (the pause row's disc, a record's name).
    const char* unload_refusal() const {
        if (menu_open()) return kMenuOpenRefusal;
        if (ending_pending()) return kEndingRefusal;
        if (ailments_patched()) return kTrapRefusal;
        if (trap_waiting()) return kTrapWaitingRefusal;
        if (feats_held()) return kFeatsHeldRefusal;
        if (newgames_.holding_random()) return kNewGameRefusal;
        return nullptr;
    }
    // Game thread: with no save loaded, Steam held blocked after an AP ending the patch did
    // not jump over, or to be from the next watch (an unload stops the watches first).
    bool feats_held() const;
    // The file select (files.h): the counts by slot are each save's own, from its seed's file
    // and the map of the block each entry shows (watch_offline, DiskCount); the entries' wrapper calls the game's (file_entry_original),
    // then file_event.
    void* file_entry_original(void* widget) const { return files_.original(widget); }
    const FileEntries& files() const { return files_; }
    void file_event(void* widget, intptr_t event);
    void put_back_files();  // the entries and glyphs; the counts kept
    // Slots holding a randomizer save in use whose own section copy is a known seed's.
    std::set<int> ap_file_slots() const;
    // Game thread: the seeds (table and start) of the randomizer saves among the 30 slots, as the
    // game's memory holds them, the file select's match: what a slot's save uses, with no save
    // file opened. None before the helper is configured. The caller publishes it (SavedSeeds).
    std::vector<SeedKey> saved_seeds() const;

    // Game thread: the Area Map as INTEL CHIP while on (`intel`, intel.h).
    void set_intel(bool on) { intel_.set(on); }

    // Game thread: Feats and achievements kept out of AP saves (feats.h; watch_feats).
    // ap_save_loaded: a randomizer save of a seed the helper knows is loaded. restore_feats puts
    // both changes back; release_steam, from the pipe thread once no frame call can watch, puts
    // back Steam's slot alone (on Linux: the export's blocking off).
    bool ap_save_loaded() const;
    void watch_feats();
    void add_known_seeds(const std::vector<SeedKey>& seeds);
    // Game thread: the seed file the client has put is its own seed, the one its look is for;
    // ignored with no client (active), dropped when it goes away (client_gone).
    void note_client_seed(const SeedKey& seed);
    void forget_client_seed() { client_seed_.reset(); }  // the client went away (client_gone)
    size_t known_seeds() const { return known_seeds_.size(); }  // tests
    void restore_feats();
    void release_steam() { feats_.release_steam(); }
    std::string feats_state() const { return feats_.state(); }
    const FeatsGuard& feats() const { return feats_; }  // tests
    // An AP save's ending was jumped over (watch_feats): the Feats of Natu screen that may follow
    // says no Feats were earned (feats_screen_note). Until a save loads, or that screen has gone.
    bool feats_ended() const { return feats_ended_; }

    // Game thread: AP saves without the client (offline.h). set_offline replaces the seeds' files
    // (no client); merge_offline adds to them (with a client), leaving the dressed save as it is.
    // offline_state, for `hello`: "-", or the count (then ":" and the dressed seed's file).
    void set_offline(std::vector<OfflineSeed> seeds);
    void merge_offline(std::vector<OfflineSeed> seeds);
    void watch_offline();
    void leave_offline();
    std::string offline_state() const;
    // Game thread (`other_save`): the loaded randomizer save is not the client's seed's. A known
    // seed's save gets the other-seed notice once a load (again after a reconnect) and its
    // offline look: "told" or "already told". A save of no known seed: "unknown", left alone.
    std::string other_save();
    // Game thread (`client_back`, once the client has seen its seed's save in play): if that save
    // was played offline, ARCHIPELAGO CLIENT CONNECTED. pops up, once. Whether it did.
    bool client_back();
    bool intel_on() const { return intel_.on(); }
    // Game thread: the title screen's mod lines (title.h), hidden before an unload. title_state,
    // for `hello` (and the Linux helper's `title_status`): "1" up, "0" not, else why they could
    // not be made. set_title_version comes first, before the hook and the pipe (dllmain.cpp's
    // helper_thread, the Linux helper's start), so no `hello` can ask while there is "no version".
    void set_title_version(const std::string& version) { title_.set_version(version); }
    // Game thread: the map cursor's names for the stand-ins' squares (mapmarks.h); map_after runs
    // from the map handler's wrapper, after the game's handler.
    void map_after();
    // Game thread, each frame call (watch_rest's): the map's cursor
    // names wrapped in while the map is open in the labels' seed's save, and the squares of item
    // 48 raised with the on-screen write patched (mapmarks.h; native/README.md, "The map").
    void watch_map_names();
    void watch_map_marks();
    // Game thread, each frame call (watch_rest's): in a translation, the
    // helper's names in its tables, its icons in its sheets, the popups' borrowed entries emptied
    // once their message has gone (translation.h; native/README.md, "Translations").
    void watch_translation();
    // Game thread, each frame call (watch_rest's): the disks' count on
    // the pause screen and the equipment screen, and the disk glyph (equip.h, pause.h).
    void watch_equipment();
    // Game thread, each frame call (watch_rest's): RETURN HOME WITH THE
    // DISKS? opened when asked for and idle, its black and ending watched (mission.h).
    void watch_mission();
    // Game thread, each frame call (watch_rest's): the Area Map named
    // INTEL CHIP while on (intel.h).
    void watch_intel();
    // Game thread, each frame call (watch_rest's): the title screen's
    // lines, with no save loaded (title.h).
    void watch_title();
    // Game thread, each frame call (watch_rest's): the AP logo and each
    // disk seed's save its count on the file select, COPY FILE and DELETE FILE (files.h).
    void watch_files();
    // Game thread, each frame call (watch_rest's): in play in an AP
    // save, owned items the game lists (pickups::listed), but the new game's starting ones,
    // appended to the major-item list as a pickup would: grants set the byte alone
    // (docs/re/memory.md, "The pickup record holds the major-item list").
    void watch_pickups();
    // Game thread, each frame call (watch_rest's): the text window's
    // top cut patched, so tall popups' lines are cut right (text.h, TextCut).
    void watch_text_cut() {
        if (configured_) text_cut_.watch(at_.text_cut_code);
    }
    // Game thread: what the helper changed for a translation put back (its names in the tables,
    // entry 70's offset once the popup areas are free, its icons): put_back_game's part, and the
    // Linux helper's when a client goes.
    void restore_translation();
    // No icons painted into the icon sheets (the Linux helper's, when the game's sprite
    // definitions are not counted as traced, so 101 and 104 may not be the sheets).
    void hold_icon_sheets(bool held = true) { icon_sheets_held_ = held; }
    void* map_original(void* child) const;
    void hide_title();
    std::string title_state() const;
    // The Area Map's record the game's again, and Intel Chips off (the Linux helper's when a
    // client goes; drop_save_look's on Windows).
    void restore_intel();
    void mission_open();
    void* mission_yes() { return mission_.yes(); }
    void mission_after_no();  // YES, once the game's NO has closed the prompt (mission.h)
    // The ending's wrapper (mission.h, end): the game's ending runs, configured or not
    // (configure's addresses, kept until the next one).
    void mission_end() { mission_.end(at_); }
    std::string mission_status() const { return mission_.status(); }
    std::string mission_black() const { return mission_.black(); }
    std::string equipment_status() const { return equip_status_; }

    // Game thread. Other players' items (apitem.h): armed by set_labels; restored before unload.
    void set_labels(std::map<int, Label> labels);
    // The labels by map cell, each laid out, an @N one resolved once records load.
    const std::map<int, Label>& labels() const { return ap_items_.labels(); }
    void watch_ap_items();
    // The live stand-in objects in both pools, with their cells and positions (name_cells), from
    // this frame's copy of the item pool (null: not read) and the item sprites' frame list.
    std::vector<StandInSeen> stand_ins_seen(const BYTE* pool, BYTE* base) const;
    const ItemLooks& looks() const { return looks_; }  // tests
    void restore_ap_items();
    // Game thread, every frame: notes how long the player has been in play in one cell.
    void note_play(uint64_t now_ms);
    // Game thread (`shield`): spawns a received Energy Shield as its pickup does, once in play
    // in one cell for a second: "spawned", or "refused <why>".
    std::string spawn_shield(uint64_t now_ms);
    // Game thread, every frame: spawns the drop of each received Scrap Metal, Scrap Energy or
    // Scrap Chunk whose popup has shown, as its pickup does, one at a time, once in play in one
    // cell for a second in the save its popup was for (pump_popups queues them), and not in an
    // ending that began in the load (kept for the next).
    void pump_drops(uint64_t now_ms);
    // `drop_status` (for live checks): "queued N; last <outcome>", the outcome "none", "spawned
    // <item>" or "refused <why> <item>".
    std::string drop_status() const;
    size_t queued_drops() const { return drops_.size(); }
    // Game thread, every frame, and not while an unload runs (dllmain.cpp: with the watches,
    // after watch_all): sets off each trap queued (this world's own by watch_own_traps, a
    // received one's popup by an `apply`), as the game's touch does (trap.h),
    // one a frame, once in play for a moment in the save it was for, not halted, not from RETURN
    // HOME's fade through its ending, and not in an ending that began in the load (kept for the
    // next), one of each kind at a time (the next waits for the last to run out): this world's
    // own (watch_own_traps) at once; a received one's popup as its turn in the queue comes, shown
    // here, the trap going off as it is drawn. Keeps AILMENTS's tests patched while a trap's timer
    // runs.
    void pump_traps(uint64_t now_ms);
    // Game thread, every frame (watch_all), with a client or none: this world's own traps, as
    // the loaded save's seed file lists them (offline.h, `traps`), each queued for pump_traps
    // when its map cell turns collected after kCellWatchPlayLooks looks in play in a row: its
    // pickup, every time, so again after a reload that put the item back. The look that sees it
    // may be of a menu or a death (a pause taken on the pickup's frame). A load is never taken
    // for a pickup: it comes from a menu, a death or no save, and the first looks in play after
    // any of those, or after another seed's save, only take the cells as they are; a TELEPORT
    // TO's, at the end of a countdown that reads as play, loads the play state as it was at
    // that end or before (docs/re/memory.md, "Received Energy Shields", "Limits"), which turns
    // no cell collected.
    void watch_own_traps();
    // Game thread, each frame call (watch_rest's): each timer's
    // AILMENTS tests patched while a trap's runs (trap.h).
    void watch_trap_patches();
    // Queues one of this world's own traps for the save loaded, as watch_own_traps does:
    // `cell` its map cell (-1: none known), by which pump_traps drops one whose pickup a load
    // undid before it went off, or that waits in another slot's save of the seed than the one
    // it was picked up in. One still queued for that cell in this save is not queued twice (a
    // pickup undone and made again before play settled).
    void own_trap_found(uint8_t item, int cell = -1);
    // Game thread, every frame (watch_all): with no client, in a known disk seed's save, an own
    // OS Install Disk's pickup queues its count notice, as the client's follow-up does with one
    // (client/discs.py, `note`): "OS Install Disk 3 of 15", the save's count from the seed's
    // file and the map (offline_disk_count), "of 15" once the scanner has said how many. A
    // pickup is a cell turning collected, as for watch_own_traps (no load is taken for one);
    // a load that puts a disk back withdraws the count notices not shown yet, as does the save
    // being left: their count is no longer the save's. A client attaching leaves one queued.
    void watch_own_disks();
    // `trap_status` (for live checks): "queued N; last <outcome>", the outcome "none", "set
    // <item>", or "nothing <item>" (its timer already longer: as the game's op does nothing).
    bool ailments_patched() const { return hit_patch_.patched() || wave_patch_.patched(); }
    // Game thread, unloading (dllmain.cpp, after put_back_game): the AILMENTS patches put back,
    // which put_back_game leaves to the trap running (a client going away keeps them).
    void put_back_traps();
    std::string trap_status() const;
    // The traps not set off yet: this world's own (traps_) and the received ones' popups queued.
    size_t queued_traps() const {
        return traps_.size() + static_cast<size_t>(std::count_if(
                                   popups_.begin(), popups_.end(), &Game::received_trap));
    }
    // A queued trap for the save loaded, or for any save (one received with none loaded): it
    // goes off once in play (pump_traps), so an unload waits for it (unload_refusal).
    bool trap_waiting() const {
        return std::any_of(traps_.begin(), traps_.end(),
                           [this](const QueuedTrap& t) { return origin_loaded(t.origin); }) ||
               std::any_of(popups_.begin(), popups_.end(), [this](const Popup& p) {
                   return received_trap(p) && showable(p);
               });
    }
    // Game thread (`die`): energy 0 and the game's death routine, once settled in one cell for a
    // second, not halted, no message up, no RETURN HOME prompt or ending on its way: "died" or
    // "refused <why>".
    std::string kill(uint64_t now_ms);

    // An item record restyled (the stand-ins, the Area Map), an object dressed or hidden (one
    // kept hidden through a menu, the records released), or the pickup popup's line width
    // changed: unload must wait for a frame to put them back. With a menu open over a save an
    // unload is refused outright (unload_refusal), so the hidden object counts only for an
    // unload no frame comes for.
    bool ap_items_restyled() const {
        return ap_items_.restyled() || (popup_width_ > 0 && popup_width_ != kGamePopupWidth) ||
               looks_.dressed() || looks_.hidden_markers() > 0 || intel_.restyled();
    }
    int popup_width() const { return popup_width_; }  // tests
    // The first thing an unload must wait a frame to put back, as its refusal names it; or null.
    const char* unload_blocker() const {
        if (menu_installed()) return "a menu still holds the helper's callback";
        if (ap_items_restyled()) return "an item record is still restyled";
        if (scan_written()) return "the scanner's message is still the helper's";
        if (keys_branch_patched()) return "the pause screen's branch is still the helper's";
        if (feats_.ending_patched()) return "the ending's patch is still the helper's";
        if (seen_marker_.patched()) return "the map's on-screen marker is still the helper's";
        if (text_cut_.patched()) return "the text window's cut is still the helper's";
        if (hit_patch_.patched() || wave_patch_.patched()) {
            return "the AILMENTS tests are still the helper's";
        }
        // Also for an unload no frame came for (unload_refusal is asked in a frame): published
        // each frame, and false after the unload frame's put-back, as nothing queues one then.
        if (trap_waiting()) return kTrapWaitingRefusal;
        if (feats_held()) return kFeatsHeldRefusal;  // for an unload no frame came for
        if (newgames_.holding_random()) return kNewGameRefusal;  // and this
        if (popup_areas_.in_use()) return "a popup still shows the helper's translated text";
        // Entry 70 still pointing into the run: put back by the unload's frame, so only an unload
        // no frame came for is refused (the next helper would take it for the game's).
        if (popup_areas_.split()) return "a translated popup's entry is still the helper's";
        if (tr_entries_.held() > 0) return "a translated name is still the helper's";
        return nullptr;
    }

    // The translation (translation.h): `hello`'s `lang` (the Linux helper's `lang`); what the
    // helper holds (tests).
    std::string language() const { return configured_ ? language_name(at_) : "?"; }
    // Game thread, in an unload's frame once all is put back: popups still to show take no
    // borrowed entry, so none is left the helper's; the next watch_all (the unload refused)
    // takes them back.
    void hold_translated_popups() { translated_popups_ = false; }
    const EntryWriter& tr_entries() const { return tr_entries_; }
    const PopupAreas& popup_areas() const { return popup_areas_; }

    // A label in the translation's font (translation.h, hd_case): its glyph as hd_icon (left out
    // without `icon`), its first line, and with `first_line` false, whom it is for on the next.
    // Another Zexion player's item it gives no name for: the translation's name for it.
    std::wstring hd_label_text(const Label& label, bool first_line, bool icon) const;

private:
    // The game's last message and its sequence, as the game keeps them: whether both read.
    bool last_message(BYTE*& last, int32_t& sequence) const;
    // The helper's names and scanner line in the translation's tables; popup areas freed.
    // A popup in the translation's font: the icon and translated name (a stand-in's own, not its
    // label), then the client's suffix on the next line; a notice's text alone (hd_case).
    std::wstring hd_popup_text(const Popup& popup, const BYTE* rec, const Loaded& now) const;
    // A font glyph painted while wanted, cleared once not (if it was painted).
    void show_glyph(FontGlyph& glyph, bool wanted);
    // A client's or the offline look put back and dropped: stand-ins, INTEL CHIP, the ASSIST
    // lock, the disks. put_back_save_look: the game's memory only, the look kept.
    void drop_save_look();
    void put_back_save_look();
    void put_back_ap_items();  // restore_ap_items' put back, the labels kept
    // A randomizer save loaded (its marker set): the loaded section is its own.
    bool rando_save_loaded() const;
    // A new game queued: the game's new-game routine set as the next transition.
    bool newgame_queued() const { return at<void*>(at_.transition_fn, 0) == at_.newgame_fn; }
    // A transition counting down to its routine (the timer above 0): a TELEPORT TO's 60 frames
    // before its load, a death's respawn, the ending's. Idle in play the timer is 0, room changes
    // leave it alone (docs/re/memory.md, "Telling play from menus, the title screen and death").
    bool transition_queued() const { return at<int32_t>(at_.transition_timer, 0) > 0; }
    // In play in one cell for kSettledMs with no transition queued (note_play): a shield, a drop,
    // a death.
    bool settled(uint64_t now_ms) const;
    bool in_play() const;
    // In play outside home's cell; false with no home given, or the player's cell off the map.
    bool away_from_home() const;
    BYTE* player() const;
    BYTE* record(uint8_t item) const;
    bool popup_busy() const;
    // Frames left of the game's last message while it still shows, else 0.
    int32_t popup_frames_left() const;
    // Whether a queued popup may show in the save loaded now (Popup::origin).
    bool showable(const Popup& popup) const;
    // A received trap's popup (a client's `popup 102` or `103`): its trap goes off as it shows.
    static bool received_trap(const Popup& popup);
    // A received trap's popup whose trap cannot go off for a while: one of its kind a trap
    // started still runs, or the game's ending holds it. The popups behind it go first meanwhile;
    // it shows when its trap starts.
    bool trap_parked(const Popup& popup) const;
    // The next popup to show now, or popups_.end(): in play, the gap since the helper's last
    // passed, no message of the game's up, no RETURN HOME on its way; the first queued for this
    // save (or for any) that is not a parked trap's.
    std::deque<Popup>::iterator next_popup();
    // Shows `next` (from next_popup) with its sound and takes it off the queue: whether the game
    // drew it. Not drawn (no message slot free, a translation's entry not free yet), it stays;
    // one whose record is not loaded is dropped, but a trap's, which waits with its trap.
    bool show_popup(std::deque<Popup>::iterator next);
    // A save loaded with flag 250 set and 211 clear, the client's goal: the ending begun, in
    // this load or before (a save past its ending reads so throughout).
    bool ending_flag() const;
    // Whether `origin` (a popup's or a drop's) is the save loaded now, or none.
    bool origin_loaded(const std::shared_ptr<const SeedKey>& origin) const;
    void refresh_hud();

    bool configured_ = false;
    bool active_ = false;
    // `work` run on its own: one that throws keeps none of the others from running, and nothing
    // reaches the game (the frame's watches and what a client's going puts back).
    template <class Work>
    void step(Work&& work) {
        try {
            if (step_hook_ != nullptr) step_hook_();
            work();
        } catch (...) {
        }
    }
    void (*step_hook_)() = nullptr;
    // configure's tail, both builds': the addresses kept, a client's config (`active`) taking over
    // from the offline look.
    std::string use(const GameAddresses& found, bool active);
    GameAddresses at_;  // configure's; the hooks from set_hooks
    BYTE* base_ = nullptr;  // the game's image
    // Offline (offline.h).
    void leave_offline_seed();
    // Withdraws a queued notice of the helper's (each is for its load; the other-seed one and
    // CLIENT CONNECTED. for their client too). Whether one was.
    bool drop_notice(const char* text);
    // The not-connected warning withdrawn; if it had not shown, given again with the next dress.
    void drop_offline_warning();
    bool offline_warned_ = false;  // this load's warning queued
    // The seed dressed offline this load (-1: none), kept through short connections (client_back).
    int offline_played_ = -1;
    bool other_save_ = false;     // a client said the loaded save is not its seed's
    bool other_warned_ = false;   // this load's other-seed notice queued
    bool section_is(const SeedKey& seed, const BYTE* section) const;
    // Slot n's copy of its randomizer section, if it holds a randomizer save (else null, and for
    // the slot a new game is being started in); and whether a section is a known seed's (the
    // labels' or known_seeds_).
    const BYTE* slot_section(int n) const;
    bool known_section(const BYTE* section) const;
    // The index of the known seed whose save is loaded, or -1.
    int loaded_seed() const;
    // The pause row's text for a known disk seed's loaded save, from its file ("" if none).
    std::string known_disk_row() const;
    std::vector<OfflineSeed> offline_seeds_;
    int offline_index_ = -1;  // the seed whose save is loaded
    int offline_count_ = -1, offline_told_ = -1;
    int offline_frames_ = 0;
    bool offline_settled_ = false;  // the loaded save in play since it loaded
    // The file select's counts, each save's own (files.h, DiskCount), with a client or none.
    std::map<int, DiskCount> offline_file_counts_;
    std::deque<Popup> popups_;
    uint32_t batches_ = 0;  // the last `apply`'s number (Popup::batch)
    // Received scraps whose popup has shown, their drop not spawned yet (pump_drops), each with
    // its popup's save; lost, as queued popups are, with the helper.
    struct Drop {
        uint8_t item;
        std::shared_ptr<const SeedKey> origin;
    };
    std::deque<Drop> drops_;
    // This world's own traps to set off (pump_traps), each with the save it was for; a received
    // one waits as its popup in popups_. An unload waits for those of the save loaded
    // (trap_waiting); those for another save are lost with the helper, as queued popups are.
    struct QueuedTrap {
        uint8_t item;
        std::shared_ptr<const SeedKey> origin;
        int cell = -1;  // an own trap's map cell (own_trap_found)
        int slot = -1;  // and the save slot it was picked up in (0-based)
    };
    std::deque<QueuedTrap> traps_;
    // watch_own_traps: the seed's own traps as last looked at (cell_watch.h), in the save loaded
    // now.
    CellWatch<OfflineSeed::OwnTrap> own_traps_watch_;
    // watch_own_disks: the same for the seed's own disks' cells.
    CellWatch<int> own_disks_watch_;
    std::string trap_status_ = "none";
    // Sets off trap `item` now: "set" or "nothing" (trap_status).
    std::string run_trap(uint8_t item);
    std::string disorient(BYTE* player);  // op 5's writes: run_trap's outcome
    trap::HitPatch hit_patch_;
    trap::WavePatch wave_patch_;
    bool trap_hit_ = false, trap_wave_ = false;  // a trap started the timer, and it runs
    uint64_t in_play_since_ms_ = 0;               // in play since (any cell), for a trap
    void play_sound(const trap::Sound& sound);
    // Whether drops and traps wait for the ending (load_before_ending_), read every frame.
    bool held_for_ending();
    // held_for_ending's answer as its last call left load_before_ending_ (trap_parked).
    bool ending_held() const { return ending_flag() && load_before_ending_; }
    // Whether a trap of `item`'s kind that a trap started still runs (one of each at a time).
    bool trap_running(uint8_t item) const {
        return item == trap::kDisruption ? trap_hit_ : trap_wave_;
    }
    // This load has been in play outside its ending (ending_flag false), or has read flag 211
    // set (the ship, or the escape skip's YES: an ending on its way), since the last frame with
    // no save loaded. While ending_flag then reads true, drops wait (pump_drops).
    bool load_before_ending_ = false;
    std::string drop_status_ = "none";
    // Frame calls since the helper's last popup (more of them than game frames on a fast monitor).
    int frames_since_popup_ = 1 << 20;
    // The helper's last popup as the game's last message holds it (own_popup_up).
    BYTE* own_message_ = nullptr;
    bool own_disk_ = false;  // that popup a received disk's (its glyph kept while it shows)
    int32_t own_sequence_ = 0;
    bool own_popup_up() const;

    NewGames newgames_;          // the plan and the RANDOMIZER route (newgame.h)
    NewGameAddresses newgame_at_;  // at_'s addresses it uses, set by configure

    ArchipelagoChoice choice_;
    AssistLock assists_;
    bool assists_locked_ = false;
    FontGlyph lock_glyph_{kLockGlyph, kLockRows};
    FontGlyph disk_glyph_{kDiskGlyph, kDiskRows};  // the disk's popup icon (equip.h)
    FontGlyph pause_disc_{kDiscX, kDiscY, kDiscRows};  // the pause row's disc (pause.h)
    FontGlyph disk_header_[2] = {{kDiskHeaderGlyphs[0], kDiskHeaderRows[0]},
                                 {kDiskHeaderGlyphs[1], kDiskHeaderRows[1]}};  // files.h
    FontGlyph ap_logo_{kApLogoX, kApLogoY, kApLogoRows};  // the file select's AP logo (files.h)
    int file_slot_frames_ = 0;  // frames until the next look for the AP saves' slots
    ScanText scan_;
    EquipmentHook equip_;
    EquipmentScreen equip_screen_;
    PauseDiskRow pause_row_;
    FileEntries files_;
    IntelChip intel_;
    TitleLines title_;
    std::string title_error_;
    int map_frames_ = 0;  // frames until the next map look
    int map_seed_passes_ = 0;  // map looks in a row that read the labels' seed loaded (to 2)
    // The labels' seed (the loaded item table and start when set): the map changes only in it.
    std::optional<SeedKey> labels_seed_;
    std::optional<SeedKey> client_seed_;  // the client's own seed (its item table and start)
    // That seed's save loaded, in play or in a menu (such as the map).
    bool labels_seed_loaded() const;
    // A save the seed's look applies in: the dressed offline seed's, or with a client, its own
    // seed's (note_client_seed; until it has put it, the labels' seed's). The Intel Chip, the
    // ASSIST lock and the disk count (the scanner's line, the equipment screen, the pause row)
    // show only then.
    bool seed_look_loaded() const;
    bool discs_shown() const;
    MapCursorNames map_names_;
    SeenMarker seen_marker_;  // the on-screen square's write, in the labels' seed's save
    TextCut text_cut_;        // the text window's top cut, while configured
    bool discs_told_ = true;
    MissionPrompt mission_;
    int mission_save_ = -1;  // *save_loaded when last watched (0 or 0xFF; -1: not yet)
    // Home's cell for RETURN HOME, the player state's row and column (request_mission); -1 none.
    int home_row_ = -1, home_column_ = -1;
    std::string equip_status_ = "not shown yet";
    std::string scan_line_;
    int disc_count_ = 0, discs_required_ = 0;
    int scan_frames_ = 0;  // frames until the next scanner check
    ApItems ap_items_;
    IconSheets icon_sheets_;  // the helper's icons in the translations' fonts
    // Runs a received item's pickup event (the Energy Shield's, a scrap's): "" or why not.
    std::string run_item_event(uint8_t item);
    // Why `item`'s pickup event cannot be run ("": it can): its record, the event and the one
    // it runs next as traced on B1, their handlers in the game's code. Sets `ev` and `handler`.
    std::string item_event_ready(uint8_t item, BYTE*& ev, BYTE*& handler);
    int play_cell_ = -1;
    uint64_t play_since_ms_ = 0;
    int popup_width_ = -1;  // what the game holds, once read; -1 before
    ItemLooks looks_;  // other Zexion players' items shown as themselves
    // translation.h: the entries the helper writes, the popup areas, each stand-in's translated
    // name as last named ("" for none).
    EntryWriter tr_entries_;
    PopupAreas popup_areas_;
    bool translated_popups_ = true;  // hold_translated_popups
    bool icon_sheets_held_ = false;  // hold_icon_sheets
    std::wstring stand_in_hd_[kStandInCount];
    bool stand_in_near_[kStandInCount] = {};  // a stand-in of each record within reach now
    // Each stand-in's name held while its pickup message shows: the serial, the name ("" not yet).
    struct NameHold {
        int32_t serial = 0;
        std::wstring name;
    };
    NameHold name_holds_[kStandInCount];
    void hold_stand_in_names(std::map<EntryKey, std::wstring>& want);
    // The item pool copied into pool_copy_, once a frame; null if it could not be read.
    const BYTE* read_item_pool();
    std::vector<BYTE> pool_copy_;
    void resolve_item_labels();
    // Item k's name in the loaded translation ("" if none): with `own`, the game's own under a
    // name the helper wrote over it (tr_entries_).
    std::wstring translated_name(int item, bool own, const std::optional<Loaded>& now) const;
    void set_popup_width(int width);
    GlFunctions gl_;
    TextureCheck texture_check_;  // for everything painted into the sprite texture
    FeatsGuard feats_;
    std::set<int> feats_slots_;  // the AP saves' slots, for the stub's load test
    int feats_slot_frames_ = 0;  // frames until the next look for them
    bool feats_ended_ = false;
    // Steam held blocked from an AP save's unpatched ending until a save loads (watch_feats).
    bool feats_ending_hold_ = false;
    bool note_seen_ = false;  // the Feats of Natu screen was up since the ending
    int note_frames_ = 0;  // frames until the next look for it
    // Every seed the helper has known since it loaded (table and start only), the oldest first.
    std::vector<SeedKey> known_seeds_;
};

}  // namespace zap
