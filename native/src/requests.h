// The pipe's requests that carry data, parsed (dllmain.cpp runs them; native/README.md lists
// them). Every parser returns "" or what is wrong, and checks every value it keeps.
#pragma once

#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "text.h"  // Label

namespace zap {

struct SeedKey;  // offline.h

struct Cas {
    uint8_t item;  // inventory byte 0..49
    uint8_t expected;
    uint8_t value;
};

struct Popup {
    // The item's record (0..50), or a trap's code (trap.h: a `popup` only, no record).
    uint8_t item;
    // A popup's suffix or a notice's text, filtered to the font (parse_batch), in the case it was
    // sent or written in (in capitals where it is drawn: text.h, in_capitals).
    std::string text;
    bool bare = false;   // a notice: the text alone, no icon or name (an Area Map's hint)
    // A client's (from `apply`), with the pickup sound and held for its save; else one of the
    // helper's own notices (game_offline.cpp), silent.
    bool counted = false;
    // An Area Map's popup from an `apply` with `intel` (the client's seed has Intel Chips): named
    // Intel Chip when shown, whether `intel on` holds then or not.
    bool intel = false;
    // The save a client's popup is for (the randomizer save loaded at `apply`): it waits while
    // another save is loaded. None: shown in any save.
    std::shared_ptr<const SeedKey> origin;
    // The `apply` that queued it (Game::apply numbers them from 1); 0: one of the helper's own.
    uint32_t batch = 0;
    // One of the helper's own that plays its item's pickup sound, as a client's does: an own
    // disk's count with no client (Game::watch_own_disks).
    bool sounds = false;
};

struct Batch {
    std::vector<Cas> cas;
    bool refresh = false;
    bool intel = false;  // its Area Maps are Intel Chips
    std::vector<Popup> popups;
};

// Bytes at an offset into the loaded randomizer section (kSectionSize bytes at rando_blob).
struct SectionBytes {
    uint16_t offset;
    std::vector<uint8_t> bytes;
};

// One room of the randomizer menu's start table: its map cell and flag (1 where the room holds
// object 25).
struct StartRoom {
    int16_t x;
    int16_t y;
    uint8_t flag;
};

// What an AP new game needs. `identify`: what a new RANDOMIZER game's section must hold to be
// this seed (its seed text). `menu` (offsets into the randomizer menu's state) sets the menu up
// as the seed's settings for the game's placement, which the helper runs itself: for ARCHIPELAGO
// (offered only with `choice`), and again over a matching RANDOMIZER game's own. After it the
// section must hold `expect` (the location list, amounts and checked settings), then gets
// `write` (the AP item table, start, starting items, seed text and hash).
struct NewGamePlan {
    std::vector<SectionBytes> identify;
    std::vector<SectionBytes> expect;
    std::vector<SectionBytes> write;
    std::vector<SectionBytes> menu;
    bool choice = false;
    // The menu's start table as it builds it on opening, which Double Teleport's placement
    // reads; filled in before the placement if the menu has not built it.
    std::vector<StartRoom> start_table;
    // The sprite the new game starts with, as the game stores its name (loadout in
    // game_layout.h); empty to leave the sprite to the game.
    std::vector<uint8_t> player_sprite;
};

constexpr size_t kStartTableMax = 64;  // the rooms the menu's builder allows

constexpr size_t kSectionSize = 0x908;
constexpr size_t kMenuSize = 0x114;  // the randomizer menu's state, as the game saves it

// "ap_newgame" followed by lines "identify OFFSET HEX", "expect OFFSET HEX", "write OFFSET
// HEX" (in the section) and "menu OFFSET HEX" (in the menu's state); OFFSET decimal or 0x hex,
// HEX an even number of hex digits; every range must lie inside its block. Also "start_table
// HEX": 5 bytes per room (x and y, 16-bit, and the flag), at most 64 rooms, cells on the 54 x
// 54 map, flags 0 or 1; "choice" alone; and "sprite HEX": the name the game stores for the
// new game's sprite, 1 to 32 bytes of text, or 0x0A and a 64-bit Workshop item id. A plan needs
// write, menu and identify lines.
std::string parse_newgame(const std::string& request, NewGamePlan& out);

// "ap_labels" followed by lines "label X Y HEX": the name, as hex bytes, for the stand-in
// item at map cell (x, y), both 0 to 53. Names keep only what the game's font draws (letters in
// either case, kept as sent; digits, space and . , ' ! ? - : ( ) / &), and of each of its two
// lines only the first line it wraps to: the item's at 23 characters (after the logo glyph),
// whom it is for at 24. Each label is laid out (Label::lay_out).
std::string parse_labels(const std::string& request, std::map<int, Label>& out);

// Hex digits (either case), two to a byte, appended to `out`: false for none, an odd count or
// anything else.
bool parse_hex(const std::string& text, std::vector<uint8_t>& out);
// A comma list of numbers ("4,12"), each 1 to `max_digits` digits and from `lo` to `hi`,
// appended to `out` in order: false for anything else.
bool parse_number_list(const std::string& text, size_t max_digits, int lo, int hi,
                       std::vector<int>& out);

// "config name=rva name=rva ...", RVAs in hex (0x...) or decimal.
std::string parse_config(const std::string& request, std::map<std::string, uint64_t>& out);

// "apply" followed by lines "cas ITEM EXPECTED VALUE", "refresh", "intel", "popup ITEM SUFFIX"
// and "notice ITEM TEXT". A popup's suffix keeps only letters (in the case sent), digits, space and
// . , ' ! ? -, at most 40 characters; a notice's text keeps the same and :, at most 200, and is
// shown alone, with no icon or name (notice_text).
std::string parse_batch(const std::string& request, Batch& out);

// A `discs` request: "discs" (off: count 0, required 0, line "") or "discs COUNT REQUIRED HEX
// [TOLD]", the scanner's line in hex (scan.h), TOLD 1 (the default) or 0.
std::string parse_discs(const std::string& request, int& count, int& required, std::string& line,
                        bool& told);

// A `mission_prompt` request: "mission_prompt COLUMN ROW", home's save point in tiles (the
// Landing Pod's, as a save's continue point holds it: column first), on the 54 x 54 map (column
// below 54 x 14, row below 54 x 20).
std::string parse_mission(const std::string& request, int& column, int& row);

}  // namespace zap
