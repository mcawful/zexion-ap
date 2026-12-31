// Grants and popups end to end through the real pipe and hook: the hook-test helper (argv[1])
// hooks this program's GetTickCount, which two busy threads call as the game's frames, and is
// configured with the stand-in game (stand_in.h). LOCALAPPDATA points at a folder of the test's
// own under %TEMP%, so the real one is neither read nor written.

#include <windows.h>

#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <thread>

#include "check.h"
#include "iat.h"
#include "pipe.h"
#include "pipe_client.h"
#include "stand_in.h"

namespace {

std::atomic<bool> g_stop{false};

// Something else hooked over the helper: it calls what the slot held before it, the helper's
// trampoline.
std::atomic<void*> g_next{nullptr};
DWORD WINAPI chained_tick() { return reinterpret_cast<DWORD(WINAPI*)()>(g_next.load())(); }

void busy() { zap_test::busy(g_stop); }

std::string config_request() {
    std::string request = "config";
    for (const auto& [key, rva] : stand_in::stand_in_config()) {
        request += " " + key + "=" + std::to_string(rva);
    }
    return request;
}

uint8_t g_table[154];
const uint8_t g_start[6] = {6, 0, 191, 0, 0x49, 1};

}  // namespace

int wmain(int argc, wchar_t** argv) {
    if (argc < 2) {
        std::printf("usage: zap_apply_test PATH\\zexion_ap_hooktest.dll\n");
        return EXIT_FAILURE;
    }
    // A folder of this run's own (another worktree's run may be going on).
    const std::filesystem::path base =
        std::filesystem::temp_directory_path() /
        (L"zap_put_test_" + std::to_wstring(GetCurrentProcessId()));
    std::filesystem::remove_all(base);
    std::filesystem::create_directories(base);
    // Read by the helper's offline_folder, in this process. Not loaded unless it reads back as
    // set: the put would go into the real folder.
    wchar_t now[MAX_PATH] = {};
    if (SetEnvironmentVariableW(L"LOCALAPPDATA", base.wstring().c_str()) == 0 ||
        GetEnvironmentVariableW(L"LOCALAPPDATA", now, MAX_PATH) == 0 || base.wstring() != now) {
        std::printf("FAIL: LOCALAPPDATA not set to the test's folder\n");
        std::filesystem::remove_all(base);
        return EXIT_FAILURE;
    }
    // The helper in the test build uses no save folder but the one named in ZAP_TEST_SAVE_DIR
    // (never ZEXION_SAVE_DIR, which the repo's tools define as the real one), and only if it is
    // inside the temporary folder: never the real one.
    const std::filesystem::path save = base / L"save";
    std::filesystem::create_directories(save);
    if (SetEnvironmentVariableW(L"ZAP_TEST_SAVE_DIR", save.wstring().c_str()) == 0) {
        std::printf("FAIL: ZAP_TEST_SAVE_DIR not set to the test's folder\n");
        std::filesystem::remove_all(base);
        return EXIT_FAILURE;
    }
    stand_in::reset_game();
    // Seed B's AP save loaded, in play.
    for (int i = 0; i < 154; ++i) g_table[i] = static_cast<uint8_t>(i % 40);
    std::memset(stand_in::g_section, 0, sizeof(stand_in::g_section));
    std::memcpy(stand_in::g_section + 0x26C, g_table, sizeof(g_table));
    std::memcpy(stand_in::g_section + 0x310, g_start, sizeof(g_start));
    stand_in::g_rando_marker = 1;
    std::thread a(busy), b(busy);
    if (LoadLibraryW(argv[1]) == nullptr) {
        std::printf("FAIL: LoadLibrary\n");
        return EXIT_FAILURE;
    }
    HANDLE pipe = zap_test::connect(zap::pipe_name(GetCurrentProcessId()));
    check(pipe != INVALID_HANDLE_VALUE, "connects");
    std::string hello = zap_test::ask(pipe, "hello");
    check(hello.find("hooked=1 configured=0") != std::string::npos, "hello before config", hello);
    // The frame function hands the original's result back to the caller (SDL3's
    // SDL_GL_SwapWindow returns a bool): between two calls past the hook, its own time.
    auto real = reinterpret_cast<DWORD(WINAPI*)()>(
        GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "GetTickCount"));
    const DWORD real_before = real(), hooked = GetTickCount(), real_after = real();
    check(hooked - real_before <= real_after - real_before,
          "the hooked call returns the original's result");
    // The hook-test build hooks a host that is no known game build: its own scan says so, and
    // nothing configured the helper from it (native/README.md, "Finding its own addresses").
    check(hello.find(" scan=not_a_build_the_helper_knows addresses=-") != std::string::npos,
          "hello: no scan in a stand-in game", hello);
    std::string reply = zap_test::ask(pipe, "apply\ncas 36 0 1");
    check(reply == "refused not configured", "apply before config", reply);
    // A status asks no config: the same reply on both helpers (game_requests.cpp).
    reply = zap_test::ask(pipe, "trap_status");
    check(reply == "queued 0; last none", "trap_status before config", reply);
    reply = zap_test::ask(pipe, "intel on");
    check(reply == "refused not configured", "a request that sets state needs the config", reply);
    reply = zap_test::ask(pipe, config_request());
    check(reply == "ok", "config", reply);
    hello = zap_test::ask(pipe, "hello");
    check(hello.find("configured=1") != std::string::npos, "hello after config", hello);
    check(hello.find(" addresses=client") != std::string::npos, "hello: the client's addresses",
          hello);

    reply = zap_test::ask(pipe, "apply\ncas 36 0 1\npopup 36 FROM ALICE");
    check(reply == "applied", "apply in the frame calls", reply);
    check(stand_in::g_inventory[36] == 1 && stand_in::field<int16_t>(0xCC0) == 13,
          "the batch landed in the stand-in game");
    for (int i = 0; i < 200 && stand_in::g_messages == 0; ++i) Sleep(5);
    check(stand_in::g_messages == 1 &&
              stand_in::g_text == "\xC5MISSILE BOX FROM ALICE" && stand_in::g_message_args[0] == 12,
          "the popup was shown from a frame call, the sender on its own line", stand_in::g_text);

    reply = zap_test::ask(pipe, "apply\ncas 36 0 1");
    check(reply == "refused item 36 holds 1", "a stale expectation is refused", reply);

    // No frames: the request must be withdrawn and never applied later.
    g_stop = true;
    a.join();
    b.join();
    reply = zap_test::ask(pipe, "apply\ncas 17 0 1");
    check(reply == "refused no frame", "no frame within the wait", reply);
    g_stop = false;
    std::thread c(busy);
    Sleep(200);
    check(stand_in::g_inventory[17] == 0, "a withdrawn batch is never applied");

    // A refused unload: the new-game plan the client armed is armed again.
    reply = zap_test::ask(pipe, "ap_newgame\nidentify 0x658 41\nwrite 0x310 11\nmenu 0x88 03");
    check(reply == "armed", "a plan armed", reply);
    // A menu open in a save: refused before anything is put back.
    stand_in::g_menu = 2;
    reply = zap_test::ask(pipe, "unload");
    check(reply == "error a menu is open; not unloading", "refused with a menu open", reply);
    reply = zap_test::ask(pipe, "newgame_status");
    check(reply == "armed", "nothing put back under the menu", reply);
    stand_in::g_menu = 0;
    void** slot = zap::find_import_slot(GetModuleHandleW(nullptr), "kernel32.dll", "GetTickCount");
    void* other = reinterpret_cast<void*>(&chained_tick);
    g_next = slot != nullptr ? *slot : nullptr;
    check(slot != nullptr && zap::swap_slot(slot, g_next.load(), other),
          "something else hooked over the helper");
    reply = zap_test::ask(pipe, "unload");
    check(reply == "error the frame hook was replaced by something else; not unloading",
          "the unload refused", reply);
    reply = zap_test::ask(pipe, "newgame_status");
    check(reply == "armed", "the plan armed again", reply);
    check(slot != nullptr && zap::swap_slot(slot, other, g_next.load()), "the other hook gone");
    Sleep(50);  // no call left in chained_tick

    // A client that set something goes: at the next frame, before the next client's first request,
    // Game::client_gone puts its plan back and it is inactive until a client configures again.
    // (The Linux helper runs the same Game::client_gone: tests/test_native_linux.py.)
    CloseHandle(pipe);
    pipe = zap_test::connect(zap::pipe_name(GetCurrentProcessId()));
    check(pipe != INVALID_HANDLE_VALUE, "connects again");
    reply = zap_test::ask(pipe, "newgame_status");
    check(reply == "idle", "a client that went takes its plan with it", reply);
    hello = zap_test::ask(pipe, "hello");
    check(hello.find(" active=0") != std::string::npos, "hello: no client", hello);
    reply = zap_test::ask(pipe, config_request());
    check(reply == "ok", "config again", reply);
    hello = zap_test::ask(pipe, "hello");
    check(hello.find(" active=1") != std::string::npos, "hello: a client again", hello);

    // The client of another seed puts seed B's file (a seed it started earlier in its run).
    reply = zap_test::ask(pipe, "other_save");
    check(reply == "unknown", "no file for seed B: unknown", reply);
    const std::string file = "zexion-ap offline 1\ntable " + hex(g_table, sizeof(g_table)) +
                             "\nstart " + hex(g_start, sizeof(g_start)) +
                             "\nintel 1\nassists lock\ndiscs -\nunfound -\ntraps 5:102\n";
    reply = zap_test::ask(pipe, "offline_put seed 12345-0-1\n" + file);
    check(reply == "stored", "seed B put", reply);
    check(std::filesystem::is_regular_file(base / L"ZexionAP" / L"seeds" / L"12345-0-1.txt"),
          "written into the test's folder");
    // No slot of the game holds the seed yet: no copy in the test's save folder. Then the stand-in
    // game's slot 1 does: the frame calls publish the slots' seeds and the copy thread writes the
    // copy, under its own name, a moment later (no put, no client, no save file of the game).
    check(!std::filesystem::exists(save / L"ZexionAP-seed-12345-0-1.sav"),
          "no slot of the seed: no copy in the test's save folder");
    stand_in::slot_block(1)[0x935E] = 0;
    put<uint16_t>(stand_in::slot_block(1), 0x9400, 1);
    std::memcpy(stand_in::rando_copy(1), stand_in::g_section, 0x908);
    for (int i = 0; i < 300 && !std::filesystem::exists(save / L"ZexionAP-seed-12345-0-1.sav"); ++i) {
        Sleep(10);
    }
    check(std::filesystem::is_regular_file(save / L"ZexionAP-seed-12345-0-1.sav"),
          "a slot of the seed now: the copy thread wrote its copy into the test's save folder");
    reply = zap_test::ask(pipe, "offline_put seed 12345-0-1\n" + file);
    check(reply == "unchanged", "the same put again: unchanged", reply);
    for (int i = 0; i < 200 && reply != "told"; ++i) {  // asked again until a frame has taken it
        reply = zap_test::ask(pipe, "other_save");
        if (reply != "told") Sleep(5);
    }
    check(reply == "told", "known to the look from the next frame: told", reply);
    hello = zap_test::ask(pipe, "hello");
    check(hello.find(" offline=1") != std::string::npos, "hello: one seed", hello);

    // A connection that sets nothing (`hello`, a status: what `tools/helper.py status` sends) and
    // goes is no client going (zap::sets_client_state, and dllmain's pipe thread): the frame does
    // not run Game::client_gone for it (the hook-test helper counts those: `client_gone_count`),
    // and the look stays as it was. The connection that put the seed goes first, and does count.
    auto gones = [&] { return std::stoi(zap_test::ask(pipe, "client_gone_count")); };
    CloseHandle(pipe);
    pipe = zap_test::connect(zap::pipe_name(GetCurrentProcessId()));
    check(pipe != INVALID_HANDLE_VALUE, "connects as a probe");
    hello = zap_test::ask(pipe, "hello");  // a frame has run client_gone for the one that went
    check(hello.find(" active=0") != std::string::npos, "no client after the last went", hello);
    for (int i = 0; i < 200 && hello.find(" offline=1:12345-0-1") == std::string::npos; ++i) {
        Sleep(5);
        hello = zap_test::ask(pipe, "hello");
    }
    check(hello.find(" offline=1:12345-0-1") != std::string::npos,
          "the save dressed offline with no client", hello);
    Sleep(100);
    const int before = gones();
    const int messages = stand_in::g_messages;
    reply = zap_test::ask(pipe, "trap_status");
    CloseHandle(pipe);  // a probe goes
    pipe = zap_test::connect(zap::pipe_name(GetCurrentProcessId()));
    check(pipe != INVALID_HANDLE_VALUE, "connects again after the probe");
    hello = zap_test::ask(pipe, "hello");
    Sleep(100);
    check(gones() == before, "a probe went: no client_gone", std::to_string(gones()));
    check(hello.find(" offline=1:12345-0-1") != std::string::npos,
          "the look still dressed", hello);
    check(stand_in::g_messages == messages, "and no notice shown again");
    reply = zap_test::ask(pipe, config_request());
    check(reply == "ok", "a client's config", reply);
    CloseHandle(pipe);  // a connection that set something goes
    pipe = zap_test::connect(zap::pipe_name(GetCurrentProcessId()));
    check(pipe != INVALID_HANDLE_VALUE, "connects after the client");
    hello = zap_test::ask(pipe, "hello");
    check(gones() == before + 1, "a connection that set something went: one client_gone",
          std::to_string(gones()));
    reply = zap_test::ask(pipe, config_request());
    check(reply == "ok", "config for what follows", reply);

    // This world's own trap, as seed B's file lists it (map cell 5), picked up in the frames the
    // game makes: the helper sets it off itself, with no request. It holds an unload while it
    // waits (halted here) and while it runs, so undo_for_unload never drops it nor puts its
    // AILMENTS patch back under it.
    Sleep(50);  // frames in play that have looked at the cell, not collected
    stand_in::g_halt_flag = 1;
    stand_in::g_map_grid[5] = 0x1B;  // the pickup
    reply = "";
    for (int i = 0; i < 400 && reply != "queued 1; last none"; ++i) {
        reply = zap_test::ask(pipe, "trap_status");
        if (reply != "queued 1; last none") Sleep(5);
    }
    check(reply == "queued 1; last none", "its pickup queued the trap", reply);
    reply = zap_test::ask(pipe, "unload");
    check(reply == "error a trap is waiting to go off; not unloading", "refused while it waits",
          reply);
    stand_in::g_halt_flag = 0;
    for (int i = 0; i < 400 && stand_in::field<int16_t>(0xDC2) != 660; ++i) Sleep(5);
    check(stand_in::field<int16_t>(0xDC2) == 660, "it goes off once play goes on");
    reply = zap_test::ask(pipe, "unload");
    check(reply == "error a trap is running; not unloading", "refused while it runs", reply);
    stand_in::field<int16_t>(0xDC2) = 0;  // run out: the next frame puts the patch back
    for (int i = 0; i < 200 && reply != "queued 0; last set 102"; ++i) {
        reply = zap_test::ask(pipe, "trap_status");
    }
    check(reply == "queued 0; last set 102", "the trap ran once", reply);
    stand_in::g_map_grid[5] = 0;

    // The trap's AILMENTS patch goes back on a frame after it ran out, and a code patch's put-back
    // may be a frame behind the busy threads: a refusal is asked again (a few times, with a short
    // sleep), and a real blocker still fails the check, named by its reply.
    reply = "";
    for (int i = 0; i < 100 && reply != "bye"; ++i) {
        reply = zap_test::ask(pipe, "unload");
        if (reply != "bye") Sleep(10);
    }
    check(reply == "bye", "unload", reply);
    CloseHandle(pipe);
    check(zap_test::unloaded(L"zexion_ap_hooktest.dll"), "unloaded");
    g_stop = true;
    c.join();
    std::error_code ignored;
    std::filesystem::remove_all(base, ignored);
    return report("apply_in_frames test");
}
