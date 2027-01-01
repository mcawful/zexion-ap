// Host tests for the helper's parts that need no game: the requests' parsers, the popup text's
// layout, and the mailbox between the pipe thread and the frame call.

#include <windows.h>

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <string>
#include <thread>

#include "check.h"
#include "game_requests.h"
#include "mailbox.h"
#include "requests.h"
#include "text.h"

namespace {

void test_parsers() {
    std::map<std::string, uint64_t> rvas;
    check(zap::parse_config("config a=0x10 b=32", rvas).empty() && rvas["a"] == 16 &&
              rvas["b"] == 32,
          "config takes hex and decimal");
    check(!zap::parse_config("config a=zz", rvas).empty(), "config refuses a bad number");
    check(!zap::parse_config("hello", rvas).empty(), "config refuses another request");

    zap::Batch batch;
    check(zap::parse_batch("apply\ncas 36 0 1\nrefresh\npopup 36 from Alice ü!", batch).empty(),
          "parses a batch");
    check(batch.cas.size() == 1 && batch.cas[0].item == 36 && batch.cas[0].value == 1, "cas");
    check(batch.refresh && !batch.intel, "refresh");
    zap::Batch chips;
    check(zap::parse_batch("apply\nintel\npopup 49 from Bob", chips).empty() && chips.intel,
          "intel: its Area Maps are Intel Chips");
    check(batch.popups.size() == 1 && batch.popups[0].text == "from Alice !",
          "the suffix filtered to the font, in the case it was sent in");
    zap::Batch bad;
    check(!zap::parse_batch("apply\ncas 50 0 1", bad).empty(), "item 50 is not writable");
    check(!zap::parse_batch("apply\ncas 3 0 256", bad).empty(), "values are bytes");
    check(!zap::parse_batch("apply\nwrite 3 0 1", bad).empty(), "unknown lines are refused");
    check(!zap::parse_batch("apply\npopup 51 X", bad).empty(), "popup items are 0..50");
    zap::Batch longer;
    zap::parse_batch("apply\npopup 1 " + std::string(100, 'a'), longer);
    check(longer.popups[0].text.size() == 40, "the suffix is capped");
    zap::Batch notice;
    check(zap::parse_batch("apply\nnotice 49 Hint: Phaser at Machinus 29,30", notice).empty() &&
              notice.popups.size() == 1 && notice.popups[0].bare &&
              notice.popups[0].text == "Hint: Phaser at Machinus 29,30",
          "a notice keeps its colon and has no head");
    zap::Batch plain;
    zap::parse_batch("apply\npopup 49 Hint: X", plain);
    check(!plain.popups[0].bare && plain.popups[0].text == "Hint X",
          "a popup's suffix still drops the colon");
    zap::Batch empty_notice;
    check(!zap::parse_batch("apply\nnotice 49 ~~", empty_notice).empty(), "an empty notice is refused");
}

void test_newgame_parser() {
    zap::NewGamePlan plan;
    check(zap::parse_newgame("ap_newgame\nidentify 0x658 41\nexpect 0x6C0 0300\nwrite 620 2E2E\n"
                             "write 0x310 010203040506\nmenu 0x88 03",
                             plan)
                  .empty(),
          "parses a new-game plan");
    check(plan.expect.size() == 1 && plan.expect[0].offset == 0x6C0 && plan.expect[0].bytes.size() == 2,
          "expect");
    check(plan.write.size() == 2 && plan.write[0].offset == 620 && plan.write[1].bytes[5] == 6,
          "writes, decimal and hex offsets");
    zap::NewGamePlan bad;
    check(!zap::parse_newgame("ap_newgame\nwrite 0x906 112233", bad).empty(),
          "a write past the section is refused");
    check(!zap::parse_newgame("ap_newgame\nwrite 0x10 123", bad).empty(), "odd hex is refused");
    check(!zap::parse_newgame("ap_newgame\nwrite -1 AABB", bad).empty(),
          "a negative offset is refused (strtoull reads -1 as the largest)");
    check(!zap::parse_newgame("ap_newgame\nwrite +5 AABB", bad).empty(), "a sign is refused");
    check(!zap::parse_newgame("ap_newgame\nmenu 18446744073709551615 AABB", bad).empty(),
          "an offset whose end wraps around is refused");
    check(!zap::parse_newgame("ap_newgame\nidentify 0x658 41\nexpect 0x10 00\nmenu 0x88 03", bad)
               .empty(),
          "nothing to write");
    check(!zap::parse_newgame("ap_newgame\npoke 0x10 00", bad).empty(), "unknown lines");
    const std::string whole = "ap_newgame\nidentify 0x658 41\nwrite 0x10 00\nmenu 0x88 03\n";
    // A sprite's name as the game stores it: text, or 0x0A and a Workshop item's id.
    for (const std::string& name : {std::string("41"), std::string(64, '6'), std::string("e29ca8"),
                                    std::string("0a15cd5b0700000000")}) {
        zap::NewGamePlan named;
        check(zap::parse_newgame(whole + "sprite " + name, named).empty() &&
                  named.player_sprite.size() == name.size() / 2,
              ("sprite " + name).c_str());
    }
    for (const char* line :
         {"sprite", "sprite ", "sprite 4", "sprite 00", "sprite 4100", "sprite 1f",
          "sprite 0a", "sprite 0a15cd5b07000000", "sprite 0a15cd5b070000000000", "sprite 41 41",
          "sprite 41\nsprite 42"}) {
        zap::NewGamePlan named;
        check(!zap::parse_newgame(whole + line, named).empty(), line);
    }
    zap::NewGamePlan long_name;
    check(!zap::parse_newgame(whole + "sprite " + std::string(66, '6'), long_name).empty(),
          "a name with no room for its NUL");
    zap::NewGamePlan full;
    check(zap::parse_newgame("ap_newgame\nidentify 0x658 4142\nwrite 0x10 00\nmenu 0x88 03\nchoice",
                             full)
                  .empty() &&
              full.identify.size() == 1 && full.identify[0].offset == 0x658 && full.choice &&
              full.menu.size() == 1,
          "identify lines and choice");
    zap::NewGamePlan no_identify;
    check(!zap::parse_newgame("ap_newgame\nwrite 0x10 00\nmenu 0x88 03", no_identify).empty(),
          "a plan without identify lines is refused");
    zap::NewGamePlan no_menu;
    check(!zap::parse_newgame("ap_newgame\nwrite 0x10 00\nidentify 0x658 41", no_menu).empty(),
          "a plan without menu lines is refused");
    zap::NewGamePlan extra;
    check(!zap::parse_newgame("ap_newgame\nidentify 0x658 41\nwrite 0x10 00\nmenu 0x88 03\n"
                              "choice now",
                              extra)
               .empty(),
          "choice takes nothing after it");
    zap::NewGamePlan past;
    check(!zap::parse_newgame("ap_newgame\nwrite 0x10 00\nmenu 0x88 03\nidentify 0x907 0000",
                              past)
               .empty(),
          "an identify past the section is refused");
}

void test_popup_text_breaks_before_the_sender() {
    int width = 0;
    check(zap::popup_text("\xC5MISSILE BOX", "FROM ALICE", 24, &width) ==
                  "\xC5MISSILE BOX FROM ALICE" &&
              width == 12,
          "the sender starts the second line, centered in the widest line, which sets the width");
    check(zap::popup_text("\xC5MISSILE BOX", "", 24) == "\xC5MISSILE BOX", "no sender: one line");
    std::string head(24, 'A');
    check(zap::popup_text(head, "FROM BOB", 24, &width) == head + std::string(8, ' ') + "FROM BOB" &&
              width == 24,
          "a head that fills its line needs no padding");
    std::string wrapped = zap::popup_text("X", "FROM A VERY LONG PLAYER NAME HERE", 24, &width);
    check(wrapped == std::string(11, ' ') + "X" + std::string(11, ' ') +
                         "FROM A VERY LONG PLAYER" + std::string(7, ' ') + "NAME HERE" &&
              width == 23,
          "a long sender wraps at a word, not inside one");
}

void test_mailbox() {
    zap::Mailbox box;
    std::string result;
    std::atomic<bool> ran{false};
    check(!box.call([&] { ran = true; return std::string("x"); }, 20, result),
          "no frame: the call times out");
    box.serve();
    check(!ran, "withdrawn work never runs later");

    std::atomic<bool> stop{false};
    std::atomic<int> runs{0};
    std::thread frames([&] {
        while (!stop) {
            box.serve();
        }
    });
    int answered = 0;
    for (int i = 0; i < 20000; ++i) {
        if (box.call([&] { ++runs; return std::string("ok"); }, i % 3, result)) {
            if (result == "ok") ++answered;
        }
    }
    stop = true;
    frames.join();
    box.serve();
    check(runs == answered, "every answered call ran exactly once, and no other did");

    std::thread one([&] { Sleep(10); box.serve(); });
    check(box.call([] { throw 1; return std::string(); }, 1000, result) && result == "error exception",
          "an exception in the work becomes an error, not a crash");
    one.join();
}

void test_the_game_requests() {
    // What a client that sent it has put back when it goes: one rule for both helpers.
    for (const char* setter :
         {"config", "config a=0x10", "offline_put seed AP_1-0-1\ntable 00", "ap_newgame",
          "ap_newgame\nidentify 0x658 41", "ap_labels", "ap_labels\nlabel 1 2 41", "discs",
          "discs 3 15 41", "mission_prompt 191 329", "other_save", "client_back", "assists lock",
          "assists free", "intel on", "intel off"}) {
        check(zap::sets_client_state(setter), "sets state:", setter);
    }
    // A probe (`helper.py status`, a ping), a read, or an act-once leaves everything as it was.
    for (const char* probe :
         {"hello", "ping", "unload", "lang", "callers", "read 0x1000 4", "write 0x1000 00",
          "apply", "apply\ncas 36 0 1", "disarm", "shield", "die", "mission_status",
          "mission_black", "discs_status", "trap_status", "drop_status", "newgame_status",
          "feats_status", "title_status", "assists", "intel", "configx", "discs_x", "nothing"}) {
        check(!zap::sets_client_state(probe), "sets nothing:", probe);
    }
    // The hosts' own: no handler in the table.
    check(!zap::prepare_game_request("config a=1") &&
              !zap::prepare_game_request("offline_put seed X\ntable 00") &&
              !zap::prepare_game_request("hello") && !zap::prepare_game_request("lang"),
          "config, offline_put and the hosts' own replies are not the table's");
    // Needs the helper configured, or Game answers it itself.
    for (const char* reads_status :
         {"trap_status", "drop_status", "newgame_status", "feats_status", "title_status",
          "discs_status", "shield", "die", "disarm", "apply\ncas 36 0 1"}) {
        auto prepared = zap::prepare_game_request(reads_status);
        check(prepared && !prepared->needs_config && prepared->run, "needs no config:",
              reads_status);
    }
    for (const char* needs : {"intel on", "assists lock", "other_save", "client_back",
                              "mission_status", "mission_black", "ap_labels\nlabel 1 2 41",
                              "discs", "ap_newgame\nidentify 0x658 41\nwrite 0x10 00\nmenu 0x88 03"}) {
        auto prepared = zap::prepare_game_request(needs);
        check(prepared && prepared->needs_config && prepared->run, "needs the config:", needs);
    }
    // A request is parsed before any frame: a bad one carries its error.
    auto bad = zap::prepare_game_request("apply\ncas 50 0 1");
    check(bad && !bad->error.empty(), "a bad batch is refused at once");
    auto discs = zap::prepare_game_request("discs 3 15");
    check(discs && !discs->error.empty(), "a bad discs request is refused at once");
    check(!zap::prepare_game_request("trap_statusx") && !zap::prepare_game_request("shield now"),
          "a name matches whole, or by its first word when it carries data");
}

}  // namespace

int main() {
    test_parsers();
    test_the_game_requests();
    test_newgame_parser();
    test_popup_text_breaks_before_the_sender();
    test_mailbox();
    return report("requests tests");
}
