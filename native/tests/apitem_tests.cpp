// Host tests for apitem.h: the stand-in records restyled and named by cell, the logos and font
// glyphs painted through a fake OpenGL (one readback shared), all put back; and the label parser.

#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "check.h"
#include "apitem.h"
#include "equip.h"  // kDiskGlyph
#include "files.h"
#include "game_calls.h"
#include "menu.h"  // kLockGlyph
#include "pause.h"  // the pause row's disc
#include "stand_in.h"  // the item records and the sprite data
#include "fake_gl.h"

using namespace gl_fake;

namespace {

// One label whose stand-in name, as laid out, is `name`.
std::map<int, zap::Label> named(int cell, std::string name) {
    zap::Label label;
    label.name = std::move(name);
    return {{cell, label}};
}

// --- the stand-in game's item table, records 47 and 48 as the game loads them

BYTE* const g_scrap = stand_in::g_records + 47 * 100;
BYTE* const g_chunk = stand_in::g_records + 48 * 100;

void reset_records() {
    std::memset(stand_in::g_records, 0, sizeof(stand_in::g_records));
    own_stand_ins(stand_in::g_records);
}

BYTE* holder() { return reinterpret_cast<BYTE*>(&stand_in::g_records_ptr); }
BYTE* sprites() { return reinterpret_cast<BYTE*>(&stand_in::g_sprite_holder); }

// Both stand-ins named for one cell.
void watch(zap::ApItems& items, BYTE* records_holder, int cell) {
    const int cells[2] = {cell, cell};
    items.watch(records_holder, cells);
}

// Whether a painted 16 x 16 logo (RGBA) has the side-on outline: an uncolored pixel is black
// exactly where it touches a colored one side-on or is shut in by black on all four sides (the
// arrow logo's pixel left of the tip), else transparent: nothing from a diagonal alone.
bool outlined(const std::vector<uint8_t>& rgba) {
    if (rgba.size() != 16 * 16 * 4) return false;
    auto at = [&](int x, int y) { return &rgba[(y * 16 + x) * 4]; };
    auto clear = [&](int x, int y) { return at(x, y)[3] == 0; };
    auto black = [&](int x, int y) {
        const uint8_t* p = at(x, y);
        return p[3] == 0xFF && p[0] == 0 && p[1] == 0 && p[2] == 0;
    };
    auto in = [](int x, int y) { return x >= 0 && x < 16 && y >= 0 && y < 16; };
    auto colored = [&](int x, int y) { return in(x, y) && !clear(x, y) && !black(x, y); };
    auto walled = [&](int x, int y) { return in(x, y) && black(x, y); };
    for (int y = 0; y < 16; ++y) {
        for (int x = 0; x < 16; ++x) {
            if (colored(x, y)) continue;
            const bool beside = colored(x - 1, y) || colored(x + 1, y) || colored(x, y - 1) ||
                                colored(x, y + 1);
            const bool shut_in = walled(x - 1, y) && walled(x + 1, y) && walled(x, y - 1) &&
                                 walled(x, y + 1);
            if (beside || shut_in ? !black(x, y) : !clear(x, y)) return false;
        }
    }
    return true;
}

// --- tests -----------------------------------------------------------------------------------

void test_restyle_and_names() {
    reset_records();
    zap::ApItems items;
    zap::TextureCheck items_check;
    BYTE before[100], before_chunk[100];
    std::memcpy(before, g_scrap, 100);
    std::memcpy(before_chunk, g_chunk, 100);
    watch(items, holder(), 5);
    check(!items.restyled() && std::memcmp(before, g_scrap, 100) == 0,
          "nothing happens before the labels arrive");

    items.set_labels(named(2 * 54 + 5, "MASTER SWORD FOR ALICE"));
    watch(items, holder(), 2 * 54 + 5);
    check(items.restyled(), "restyled");
    check(get<int16_t>(g_scrap, 0x02) == 63 && get<int16_t>(g_scrap, 0x06) == 1 &&
              g_scrap[0x08] == 0,
          "the logo frame, one frame, no icon of its own (the name starts with the glyph)");
    check(get<int16_t>(g_scrap, 0x40) == -1, "no refill drop at pickup");
    check(g_scrap[0x09] == 8, "Scrap Energy's own palette, whose colors the logo uses");
    check(get<int16_t>(g_scrap, 0x60) == 244 && get<int16_t>(g_scrap, 0x3C) == 46,
          "the rest left alone");
    check(stand_in::record_name(47) == "MASTER SWORD FOR ALICE", "named for the player's cell");
    check(get<int16_t>(g_chunk, 0x02) == 95 && get<int16_t>(g_chunk, 0x06) == 1 &&
              g_chunk[0x08] == 0 && get<int16_t>(g_chunk, 0x40) == -1 &&
              stand_in::record_name(48) == "MASTER SWORD FOR ALICE",
          "Scrap Chunk too: the arrow logo's frame, the same glyph, no refill, the same name");
    watch(items, holder(), 7);
    check(stand_in::record_name(47) == "\xEE" "AP ITEM",
          "elsewhere, the glyph and the general name");
    std::string long_name(60, 'A');
    items.set_labels(named(7, long_name));
    watch(items, holder(), 7);
    check(stand_in::record_name(47) == std::string(49, 'A') && g_scrap[0x0A + 49] == 0,
          "a name is cut to 49 bytes and stays terminated");

    items.restore(holder(), sprites(), zap::GlFunctions{}, items_check);
    check(std::memcmp(before, g_scrap, 100) == 0, "restore puts the whole record back");
    check(std::memcmp(before_chunk, g_chunk, 100) == 0, "and Scrap Chunk's");
    check(!items.restyled() && items.active(), "and keeps the labels");
}

// A stand-in named after a cell labeled this player's own Scrap Metal names Scrap Metal's
// pickup event (its drops), only while the caller says that event is the one traced; named
// after any other cell it names none again, and it is still the helper's to put back.
void test_own_scrap_metal_names_scrap_metals_event() {
    reset_records();
    zap::ApItems items;
    const int scrap_cell = 2 * 54 + 5, other_cell = 2 * 54 + 6;
    zap::Label scrap;
    scrap.item = 46;
    scrap.first = "Scrap Metal";
    scrap.lay_out();
    check(scrap.scrap() && scrap.name == "SCRAP METAL", "its name alone: no icon, as the game's");
    zap::Label theirs = scrap;  // another Zexion player's Scrap Metal
    theirs.who = "for Bob";
    theirs.lay_out();
    check(!theirs.scrap() && theirs.name.find('\xEE') != std::string::npos,
          "another player's keeps the logo");
    zap::Label named_one = scrap;
    named_one.item_name = "x";
    zap::Label trap = scrap;
    trap.pickup = "Disorient Trap";
    zap::Label disk = scrap;
    disk.item = 44;
    check(!named_one.scrap() && !trap.scrap() && !disk.scrap(), "only @46 alone, for no one");
    std::map<int, zap::Label> labels = named(other_cell, "MASTER SWORD FOR ALICE");
    labels[scrap_cell] = scrap;
    items.set_labels(labels);
    auto name_of = [](const BYTE* r) { return std::string(reinterpret_cast<const char*>(r) + 0x0A); };

    const int at_scrap[2] = {scrap_cell, other_cell};
    items.watch(holder(), at_scrap, true);
    check(get<int16_t>(g_scrap, 0x40) == 3548, "Scrap Metal's event while named after it");
    check(get<int16_t>(g_chunk, 0x40) == -1, "the other stand-in names none");
    check(name_of(g_scrap) == "SCRAP METAL", "and its name");
    const int away[2] = {other_cell, other_cell};
    items.watch(holder(), away, true);
    check(get<int16_t>(g_scrap, 0x40) == -1, "none again, named after another cell");
    check(name_of(g_scrap) == "MASTER SWORD FOR ALICE", "still the helper's to name");
    items.watch(holder(), at_scrap, false);
    check(get<int16_t>(g_scrap, 0x40) == -1, "not while the event is not the one traced");
    items.watch(holder(), at_scrap, true);
    zap::ApItems other;  // a helper loaded again finds the record so: still its own to restyle
    other.set_labels(labels);
    other.watch(holder(), away, true);
    check(get<int16_t>(g_scrap, 0x40) == -1, "adopted with Scrap Metal's event in it");
    items.watch(holder(), at_scrap, true);
    items.release(holder());
    check(get<int16_t>(g_scrap, 0x40) == 3549 && get<int16_t>(g_chunk, 0x40) == 3550,
          "put back: the game's own events");
}

void test_one_record_not_as_expected_leaves_the_other_restyled() {
    reset_records();
    put<int16_t>(g_chunk, 0x40, 3551);  // not as traced
    BYTE before_chunk[100];
    std::memcpy(before_chunk, g_chunk, 100);
    zap::ApItems items;
    zap::TextureCheck items_check;
    items.set_labels(named(1, "X"));
    watch(items, holder(), 1);
    check(items.restyled() && get<int16_t>(g_scrap, 0x02) == 63, "Scrap Energy is restyled");
    check(std::memcmp(before_chunk, g_chunk, 100) == 0, "Scrap Chunk, not as traced, is not");
    items.restore(holder(), sprites(), zap::GlFunctions{}, items_check);
    check(std::memcmp(before_chunk, g_chunk, 100) == 0, "and restore leaves it alone too");
}

void test_records_not_as_expected_are_left_alone() {
    reset_records();
    put<int16_t>(g_scrap, 0x40, 3550);  // another build's event, say
    put<int16_t>(g_chunk, 0x40, 3551);
    BYTE before[100];
    std::memcpy(before, g_scrap, 100);
    zap::ApItems items;
    items.set_labels(named(1, "X"));
    watch(items, holder(), 1);
    check(!items.restyled() && std::memcmp(before, g_scrap, 100) == 0,
          "a record not as traced is not written");

    BYTE* none = nullptr;
    zap::ApItems no_table;
    no_table.set_labels(named(1, "X"));
    watch(no_table, reinterpret_cast<BYTE*>(&none), 1);
    check(!no_table.restyled(), "no records loaded: nothing");
}

void test_a_record_left_restyled_is_adopted_and_put_back() {
    reset_records();
    BYTE before[100];
    std::memcpy(before, g_scrap, 100);
    zap::ApItems earlier;
    earlier.set_labels(named(1, "OLD NAME"));
    watch(earlier, holder(), 1);  // and then unloaded with no frame to restore it
    zap::ApItems later;
    zap::TextureCheck later_check;
    later.set_labels(named(1, "NEW NAME"));
    watch(later, holder(), 1);
    check(later.restyled() && stand_in::record_name(47) == "NEW NAME",
          "a later helper takes it over and renames it");
    later.restore(holder(), sprites(), zap::GlFunctions{}, later_check);
    check(std::memcmp(before, g_scrap, 100) == 0, "and puts the game's own values back");
}

void test_a_reload_is_restyled_again() {
    reset_records();
    zap::ApItems items;
    items.set_labels(named(1, "X"));
    watch(items, holder(), 1);
    reset_records();  // the game reloaded its records
    watch(items, holder(), 1);
    check(get<int16_t>(g_scrap, 0x02) == 63 && stand_in::record_name(47) == "X",
          "restyled again after a reload");
}

void test_painting() {
    reset_records();
    reset_gl();
    zap::GlFunctions gl = fake_gl();
    zap::ApItems items;
    zap::TextureCheck items_check;
    items.paint(sprites(), gl, items_check, 0);
    check(g_uploads.empty(), "nothing painted before the labels arrive");
    items.set_labels(named(1, "X"));
    items.paint(sprites(), gl, items_check, 0);
    check(g_uploads.size() == 3, "two frames and the glyph");
    if (g_uploads.size() != 3) return;
    check(items.painted_texture() == 7, "into the sprite texture");
    check(g_uploads[0].x == 240 && g_uploads[0].y == 752 && g_uploads[0].w == 16,
          "frame 63 of the item sprites");
    check(g_uploads[1].x == 240 && g_uploads[1].y == 816 && g_uploads[1].w == 16,
          "frame 95, the arrow logo");
    check(g_uploads[0].pixels != g_uploads[1].pixels, "the two logos differ");
    check(g_uploads[2].x == 112 && g_uploads[2].y == 1088 && g_uploads[2].w == 8,
          "glyph 0xEE of the font");
    bool any_opaque = false;
    for (size_t i = 3; i < g_uploads[0].pixels.size(); i += 4) any_opaque |= g_uploads[0].pixels[i] != 0;
    check(any_opaque, "the logo has pixels");
    // The AP logo's letters in its own colors (palette 26 shows the texture's colors).
    const std::map<char, std::vector<uint8_t>> colors = {
        {'k', {0, 0, 0}},       {'g', {22, 113, 41}}, {'b', {53, 181, 255}}, {'r', {246, 26, 46}},
        {'p', {249, 47, 237}},  {'o', {212, 82, 19}}, {'y', {251, 213, 127}}};
    bool in_colors = true;
    for (int y = 0; y < 16; ++y) {
        for (int x = 0; x < 16; ++x) {
            const uint8_t* px = &g_uploads[0].pixels[(y * 16 + x) * 4];
            auto color = colors.find(zap::kApLogoRows[y][x]);
            in_colors &= color == colors.end()
                             ? px[3] == 0
                             : std::equal(px, px + 3, color->second.begin()) && px[3] == 0xFF;
        }
    }
    check(in_colors, "in its colors, the rest clear");
    check(outlined(g_uploads[0].pixels) && outlined(g_uploads[1].pixels),
          "both logos outlined black side-on round their circles, the middle open");
    check(g_bound == 3 && g_row_length == 5, "the game's binding and unpack state put back");

    check(g_readbacks == 1, "the texture read back before the first paint");
    g_uploads.clear();
    items.paint(sprites(), gl, items_check, 0);
    check(g_uploads.empty(), "not every frame");
    items.paint(sprites(), gl, items_check, 299);
    check(g_uploads.empty(), "the arrow keeps its color for 300 ms");
    items.paint(sprites(), gl, items_check, 300);
    check(g_uploads.size() == 1 && g_uploads[0].x == 240 && g_uploads[0].y == 816,
          "then only the arrow's frame is repainted");
    std::vector<uint8_t> second = g_uploads.empty() ? std::vector<uint8_t>() : g_uploads[0].pixels;
    auto has_white = [](const std::vector<uint8_t>& p) {
        for (size_t i = 0; i + 3 < p.size(); i += 4) {
            if (p[i] == 255 && p[i + 1] == 255 && p[i + 2] == 255 && p[i + 3] == 0xFF) return true;
        }
        return false;
    };
    check(has_white(second), "the arrow white in its second color");
    g_uploads.clear();
    items.paint(sprites(), gl, items_check, 450);
    check(g_uploads.empty(), "not again until the color changes");
    items.paint(sprites(), gl, items_check, 600);
    check(g_uploads.size() == 1 && g_uploads[0].pixels != second, "and back: the arrow flashes");
    check(g_bound == 3 && g_row_length == 5, "the game's state put back after an arrow repaint");
    g_uploads.clear();

    // Never painted: known art not where the PNG has it, something where the arrow logo goes,
    // another size, an unpack buffer bound (pixels would be read from it).
    struct Case {
        const char* what;
        void (*spoil)();
    };
    const Case cases[] = {
        {"unexpected art: nothing painted", [] { g_known_art = false; }},
        {"frame 95 not empty: nothing painted", [] { g_frame95_used = true; }},
        {"a texture of another size is left alone", [] { g_width = 1024; }},
        {"an unpack buffer bound: nothing uploaded", [] { g_unpack_buffer = 9; }},
    };
    for (const Case& c : cases) {
        reset_gl();
        c.spoil();
        zap::ApItems spoiled;
        zap::TextureCheck spoiled_check;
        spoiled.set_labels(named(1, "X"));
        spoiled.paint(sprites(), gl, spoiled_check, 0);
        check(g_uploads.empty() && spoiled.painted_texture() == 0, c.what);
    }

    // A menu open: the logos come off, as menus draw item frames too.
    reset_gl();
    zap::ApItems menu;
    zap::TextureCheck menu_check;
    menu.set_labels(named(1, "X"));
    menu.paint(sprites(), gl, menu_check, 0);
    g_uploads.clear();
    menu.paint(sprites(), gl, menu_check, 10, false);
    check(g_uploads.size() == 3 && all_blank(g_uploads) && menu.painted_texture() == 0,
          "a menu clears both frames and the glyph");
    g_uploads.clear();
    menu.paint(sprites(), gl, menu_check, 20, false);
    check(g_uploads.empty(), "and leaves them clear while it stays open");
    menu.paint(sprites(), gl, menu_check, 30);
    check(g_uploads.size() == 3 && menu.painted_texture() == 7, "the world paints them again");

    reset_gl();
    zap::ApItems painted;
    zap::TextureCheck painted_check;
    painted.set_labels(named(1, "X"));
    painted.paint(sprites(), gl, painted_check, 0);
    g_uploads.clear();
    painted.restore(holder(), sprites(), gl, painted_check);
    check(g_uploads.size() == 3 && all_blank(g_uploads),
          "restore clears both frames and the glyph");
}

void test_label_parser() {
    std::map<int, zap::Label> out;
    check(zap::parse_labels("ap_labels\nlabel 5 2 4d617374657220537764", out).empty(), "parses");
    check(out.size() == 1 && out[2 * 54 + 5].first == "Master Swd" &&
              out[2 * 54 + 5].name == "\xEE" "MASTER SWD" && out[2 * 54 + 5].width == 11,
          "by cell, kept as sent, laid out in capitals after the glyph; one line as it is");
    out.clear();
    zap::parse_labels("ap_labels\nlabel 5 2 " + std::string("4d61702057696474682626") + "0a" +
                          "466f722046696e646572",
                      out);
    check(out[2 * 54 + 5].name == "\xEE" "MAP WIDTH&&" " FOR FINDER" && out[2 * 54 + 5].width == 12,
          "two lines, the shorter centered in the longer, whose width is the popup's");
    out.clear();
    zap::parse_labels("ap_labels\nlabel 1 1 c3a97e", out);
    check(out[55].name == "\xEE" "AP ITEM", "nothing the font draws: the general name");
    zap::parse_labels("ap_labels\nlabel 2 1 41004221", out);
    check(out[56].name == "\xEE" "AB!", "a NUL byte is dropped, not kept");
    std::map<int, zap::Label> bad;
    check(!zap::parse_labels("ap_labels\nlabel 54 0 41", bad).empty(), "a cell off the map");
    check(!zap::parse_labels("ap_labels\nlabel 1 1 4", bad).empty(), "odd hex");
    check(!zap::parse_labels("ap_labels\nname 1 1 41", bad).empty(), "unknown lines");
}

}  // namespace

void test_font_glyph() {
    reset_gl();
    zap::GlFunctions gl = fake_gl();
    zap::FontGlyph lock(zap::kLockGlyph, zap::kLockRows);
    zap::TextureCheck lock_check;
    lock.paint(sprites(), gl, lock_check);
    const int x = (zap::kLockGlyph % 16) * 8, y = 976 + (zap::kLockGlyph / 16) * 8;
    check(lock.painted() && g_uploads.size() == 1 && g_uploads[0].x == x && g_uploads[0].y == y &&
              g_uploads[0].w == 8 && g_uploads[0].h == 8,
          "the padlock goes into its font slot");
    auto alpha = [&](const Upload& u, int px, int py) { return u.pixels[(py * 8 + px) * 4 + 3]; };
    check(alpha(g_uploads[0], 2, 0) == 0xFF && alpha(g_uploads[0], 0, 0) == 0 &&
              alpha(g_uploads[0], 3, 4) == 0 && alpha(g_uploads[0], 0, 6) == 0xFF,
          "drawn from its rows");
    check(g_bound == 3 && g_row_length == 5, "the game's binding and pixel store are put back");
    lock.paint(sprites(), gl, lock_check);
    check(g_uploads.size() == 1, "not painted again every frame");
    lock.clear(sprites(), gl, lock_check);
    check(!lock.painted() && g_uploads.size() == 2 && all_blank({g_uploads.back()}), "cleared");

    reset_gl();
    g_known_art = false;
    zap::FontGlyph other(zap::kLockGlyph, zap::kLockRows);
    zap::TextureCheck other_check;
    other.paint(sprites(), gl, other_check);
    check(!other.painted() && g_uploads.empty(), "a texture not as expected is left alone");
    int reads = g_readbacks;
    for (int i = 0; i < 10; ++i) other.paint(sprites(), gl, other_check);
    check(g_readbacks == reads, "and not read back again every frame");
}

// Where B4 writes a custom sprite's image over the sprite texture (x, y, w, h), as its
// compositor at 0x261910 does (docs/re/memory.md, "The sprite texture's free places").
void test_places_clear_of_custom_sprites() {
    constexpr int kWritten[][4] = {
        {0, 0, 256, 512},     {0, 544, 256, 96},    {32, 448, 32, 32},    {96, 512, 32, 32},
        {128, 512, 128, 32},  {128, 1408, 32, 144}, {256, 912, 128, 112}, {1408, 672, 32, 32},
        {1472, 1472, 96, 32}, {1632, 1280, 32, 32}, {1600, 1280, 32, 32}, {1408, 1312, 32, 32},
        {1440, 1248, 160, 32}, {768, 576, 64, 32},  {1024, 384, 48, 48},  {288, 800, 32, 16}};
    auto clear = [&](int x, int y, int w, int h) {
        for (const auto& r : kWritten) {
            if (x < r[0] + r[2] && r[0] < x + w && y < r[1] + r[3] && r[1] < y + h) return false;
        }
        return true;
    };
    check(clear(zap::kDiscX, zap::kDiscY, zap::kDiscSize, zap::kDiscSize), "the pause disc");
    for (int frame : zap::kStandInFrames) {
        check(clear(128 + (frame % 8) * 16, 640 + (frame / 8) * 16, 16, 16), "a logo's item frame");
    }
    for (uint8_t glyph : {zap::kApItemGlyph, zap::kLockGlyph, zap::kDiskGlyph,
                          zap::kDiskHeaderGlyphs[0], zap::kDiskHeaderGlyphs[1]}) {
        check(clear(zap::font_x(glyph), zap::font_y(glyph), 8, 8), "a font glyph");
    }
    check(clear(zap::kApLogoX, zap::kApLogoY, 16, 16), "the file select's AP logo");
    // What TextureCheck knows the texture by.
    check(clear(128 + (134 % 8) * 16 + 6, 640 + (134 / 8) * 16, 1, 1) &&
              clear(zap::font_x(0xC0) + 2, zap::font_y(0xC0) + 1, 1, 1),
          "the known art");
}

// An image of the helper's own at a place of its own: the pause row's 24 x 24 disc.
void test_an_image_of_its_own() {
    reset_gl();
    zap::GlFunctions gl = fake_gl();
    zap::FontGlyph disc(zap::kDiscX, zap::kDiscY, zap::kDiscRows);
    zap::TextureCheck check_disc;
    disc.paint(sprites(), gl, check_disc);
    check(disc.painted() && g_uploads.size() == 1 && g_uploads[0].x == 996 &&
              g_uploads[0].y == 1924 && g_uploads[0].w == 24 && g_uploads[0].h == 24,
          "the disc goes to (996, 1924), 24 x 24");
    auto pixel = [&](int px, int py) {
        const uint8_t* p = &g_uploads[0].pixels[(py * 24 + px) * 4];
        return p[0] == 0xFF && p[1] == 0xFF && p[2] == 0xFF && p[3] == 0xFF ? '#'
               : p[3] == 0                                                ? '.'
                                                                          : '?';
    };
    bool same = true;
    for (int py = 0; py < 24; ++py) {
        for (int px = 0; px < 24; ++px) same = same && pixel(px, py) == zap::kDiscRows[py][px];
    }
    check(same, "white where its rows have '#', transparent elsewhere");
    disc.clear(sprites(), gl, check_disc);
    check(!disc.painted() && g_uploads.size() == 2 && g_uploads[1].w == 24 &&
              all_blank({g_uploads.back()}),
          "cleared");

    reset_gl();
    g_disc_place_used = true;
    zap::FontGlyph blocked(zap::kDiscX, zap::kDiscY, zap::kDiscRows);
    zap::TextureCheck taken;
    blocked.paint(sprites(), gl, taken);
    check(!blocked.painted() && g_uploads.empty(), "a place not blank is left alone");
}

// An image in colors over four font glyphs: the file select's AP logo (files.h).
void test_an_image_in_colors() {
    reset_gl();
    zap::GlFunctions gl = fake_gl();
    zap::FontGlyph logo(zap::kApLogoX, zap::kApLogoY, zap::kApLogoRows);
    zap::TextureCheck check_logo;
    logo.paint(sprites(), gl, check_logo);
    check(logo.painted() && g_uploads.size() == 1 && g_uploads[0].x == 96 &&
              g_uploads[0].y == 1040 && g_uploads[0].w == 16 && g_uploads[0].h == 16,
          "the logo goes to glyphs 0x8C, 0x8D, 0x9C and 0x9D: (96, 1040), 16 x 16");
    bool same = true;
    for (int py = 0; py < 16; ++py) {
        for (int px = 0; px < 16; ++px) {
            const uint8_t* p = &g_uploads[0].pixels[(py * 16 + px) * 4];
            uint8_t rgb[3] = {};
            const bool opaque = zap::glyph_rgb(zap::kApLogoRows[py][px], rgb);
            same = same && (opaque ? p[3] == 0xFF && std::memcmp(p, rgb, 3) == 0 : p[3] == 0);
        }
    }
    check(same, "each pixel in its color, opaque; transparent where '.'");
    uint8_t red[3];
    zap::glyph_rgb('r', red);
    check(red[0] == 246 && red[1] == 26 && red[2] == 46,
          "the logo's red as the world's items show it");
    // Through a new game's fade to white: repainted at once, whiter, then its colors again.
    logo.paint(sprites(), gl, check_logo);
    check(g_uploads.size() == 1, "not painted again every frame");
    auto pixel_at = [&](int px, int py) { return &g_uploads.back().pixels[(py * 16 + px) * 4]; };
    int red_x = static_cast<int>(std::strchr(zap::kApLogoRows[1], 'r') - zap::kApLogoRows[1]);
    logo.set_white(128);
    logo.paint(sprites(), gl, check_logo);
    check(g_uploads.size() == 2 && pixel_at(red_x, 1)[0] == 246 + (255 - 246) * 128 / 255 &&
              pixel_at(red_x, 1)[1] == 26 + (255 - 26) * 128 / 255 && pixel_at(red_x, 1)[3] == 0xFF,
          "half way to white, repainted at once");
    check(pixel_at(0, 0)[3] == 0, "transparent stays transparent");
    logo.set_white(255);
    logo.paint(sprites(), gl, check_logo);
    check(g_uploads.size() == 3 && pixel_at(red_x, 1)[0] == 255 && pixel_at(red_x, 1)[1] == 255 &&
              pixel_at(red_x, 1)[2] == 255,
          "all white");
    logo.set_white(0);
    logo.paint(sprites(), gl, check_logo);
    check(g_uploads.size() == 4 && pixel_at(red_x, 1)[0] == 246 && pixel_at(red_x, 1)[1] == 26,
          "its colors again");
    g_unpack_buffer = 9;  // a repaint fails
    logo.set_white(64);
    logo.paint(sprites(), gl, check_logo);
    check(g_uploads.size() == 4 && logo.painted(), "a failed repaint: the image kept as painted");
    g_unpack_buffer = 0;
    logo.clear(sprites(), gl, check_logo);
    check(!logo.painted() && g_uploads.size() == 5 && all_blank({g_uploads.back()}), "cleared");
}

// Everything painted into the sprite texture shares one read of it (16 MB), until the game
// makes the texture again.
// B4 makes the sprite texture anew, often under the name it had: noticed by every painter, read
// again and painted at once, but for what the new one's art is in the way of.
void test_a_new_texture_under_the_same_name() {
    if (!zap::kTextureRebuilt) return;
    reset_records();
    reset_gl();
    zap::GlFunctions gl = fake_gl();
    zap::TextureCheck shared;
    zap::ApItems items;
    items.set_labels(named(1, "X"));
    zap::FontGlyph disc(zap::kDiscX, zap::kDiscY, zap::kDiscRows);
    auto frame = [&] {
        g_uploads.clear();
        items.paint(sprites(), gl, shared, 0);
        disc.paint(sprites(), gl, shared);
    };
    frame();
    check(g_uploads.size() == 4 && g_readbacks == 1, "the logos, the glyph and the disc");
    frame();
    check(g_uploads.empty() && g_readbacks == 1, "the same texture: nothing read or painted");

    remake(7);
    check(!items.logo_shown(sprites(), gl, shared), "the logos are not in the new one");
    frame();
    check(g_uploads.size() == 4 && g_readbacks == 2 && items.logo_shown(sprites(), gl, shared) &&
              disc.painted(),
          "a new one under the name: read once, all painted at once");
    check(g_bound == 3, "the game's binding put back");

    remake(7);
    g_disc_place_used = true;
    frame();
    check(g_uploads.size() == 3 && !disc.painted() && items.logo_shown(sprites(), gl, shared),
          "art where the disc goes: the disc alone is left out");

    remake(7);
    g_disc_place_used = false;
    g_frame95_used = true;
    frame();
    check(g_uploads.size() == 1 && disc.painted() && !items.logo_shown(sprites(), gl, shared) &&
              items.painted_texture() == 0,
          "art where a logo goes: no logo is painted or counted as shown");

    g_frame95_used = false;
    remake(7);
    frame();
    remake(7);
    g_uploads.clear();
    items.restore(holder(), sprites(), gl, shared);
    disc.clear(sprites(), gl, shared);
    check(g_uploads.empty() && !disc.painted(), "nothing is cleared out of a new texture");
}

// A driver that takes no mark: the texture is told by its name alone, so one made anew under
// that name goes unnoticed, and nothing is read or painted again on every look.
void WINAPI ignored_tex_parameter(unsigned, unsigned, int) {}

void test_a_driver_that_ignores_the_texture_mark() {
    if (!zap::kTextureRebuilt) return;
    reset_records();
    reset_gl();
    zap::GlFunctions gl = fake_gl();
    gl.TexParameteri = ignored_tex_parameter;
    zap::TextureCheck check_texture;
    zap::FontGlyph disc(zap::kDiscX, zap::kDiscY, zap::kDiscRows);
    disc.paint(sprites(), gl, check_texture);
    const uint64_t first = check_texture.generation(7, gl);
    disc.paint(sprites(), gl, check_texture);
    check(disc.painted() && g_uploads.size() == 1 && g_readbacks == 1 &&
              check_texture.generation(7, gl) == first,
          "no mark taken: painted and read once all the same");
    remake(7);
    check(check_texture.generation(7, gl) == first, "made anew under its name: unnoticed");
    stand_in::g_texture_object[0] = 8;
    disc.paint(sprites(), gl, check_texture);
    check(g_readbacks == 2 && disc.painted(), "another name is still told");
}

// The helper loaded again finds the texture already marked (GL_TEXTURE_MAX_LEVEL 999): the
// new TextureCheck takes the mark as its own and still tells a texture made anew.
void test_a_texture_already_marked() {
    if (!zap::kTextureRebuilt) return;
    reset_records();
    reset_gl();
    zap::GlFunctions gl = fake_gl();
    zap::TextureCheck before;
    before.generation(7, gl);
    check(gl_fake::g_max_level[7] == 999, "the first look marks it");
    zap::TextureCheck after;
    const uint64_t seen = after.generation(7, gl);
    check(seen != 0 && after.generation(7, gl) == seen, "marked already: the same texture");
    remake(7);
    check(after.generation(7, gl) != seen, "and one made anew under its name is still told");
}

void test_one_readback_for_every_painter() {
    reset_records();
    reset_gl();
    zap::GlFunctions gl = fake_gl();
    zap::TextureCheck shared;
    zap::ApItems items;
    items.set_labels(named(1, "X"));
    zap::FontGlyph lock(zap::kLockGlyph, zap::kLockRows);
    zap::FontGlyph disk(zap::kDiskGlyph, zap::kDiskRows);
    items.paint(sprites(), gl, shared, 0);
    lock.paint(sprites(), gl, shared);
    disk.paint(sprites(), gl, shared);
    check(g_readbacks == 1 && items.painted_texture() == 7 && lock.painted() && disk.painted(),
          "the logos and two glyphs painted after one readback");
    stand_in::g_texture_object[0] = 8;  // the game made the texture again
    lock.paint(sprites(), gl, shared);
    disk.paint(sprites(), gl, shared);
    check(g_readbacks == 2 && lock.painted() && disk.painted(), "a new texture is read once more");

    // Another build's art in frame 95: the logos are not painted, the glyphs still are.
    reset_gl();
    g_frame95_used = true;
    zap::TextureCheck taken;
    zap::ApItems blocked;
    blocked.set_labels(named(1, "X"));
    zap::FontGlyph padlock(zap::kLockGlyph, zap::kLockRows);
    blocked.paint(sprites(), gl, taken, 0);
    padlock.paint(sprites(), gl, taken);
    check(blocked.painted_texture() == 0 && padlock.painted() && g_readbacks == 1,
          "a slot not blank stops only what paints there");
}

// The helper's icons in frames 0x96 to 0x98 of the translations' icon sheets (definitions 101 and
// 104), only where the cells are blank and the game's art is where the PNG has it.
void test_the_icon_sheets() {
    gl_fake::reset_gl();
    BYTE hd[0x1D8] = {}, pixel[0x1D8] = {};
    put<int32_t>(hd, 0x1BC, 256);
    put<int32_t>(hd, 0x1D0, static_cast<int32_t>(gl_fake::kHdSheet));
    put<int32_t>(pixel, 0x1BC, 256);
    put<int32_t>(pixel, 0x1D0, static_cast<int32_t>(gl_fake::kPixelSheet));
    stand_in::g_template_list[101] = hd;
    stand_in::g_template_list[104] = pixel;
    BYTE* holder = reinterpret_cast<BYTE*>(&stand_in::g_sprite_templates);
    const zap::GlFunctions gl = gl_fake::fake_gl();
    zap::IconSheets sheets;
    sheets.paint(holder, gl);
    const auto& up = gl_fake::g_uploads;
    check(up.size() == 6 && sheets.painted(), "three icons into each sheet");
    check(up.size() == 6 && up[0].x == 6 * 64 && up[0].y == 9 * 64 && up[0].w == 64 &&
              up[0].h == 64 && up[2].x == 8 * 64 && up[3].x == 6 * 10 && up[3].y == 9 * 9 &&
              up[3].w == 10 && up[3].h == 9,
          "frames 0x96 to 0x98: 64 x 64 cells in the HD sheet, 10 x 9 in the pixel one");
    check(gl_fake::g_bound == 3 && gl_fake::g_row_length == 5, "the game's binding put back");
    check(!gl_fake::all_blank(up), "painted, not blank");
    // The HD disk, centered at (32, 28): its hub hole and its two shine cuts clear (up
    // right and down left of the hub), the disc around them white and opaque.
    const std::vector<uint8_t> disk = zap::IconSheets::art(0, 64, 64);
    auto alpha = [&](const std::vector<uint8_t>& a, int w, int x, int y) {
        return a[(static_cast<size_t>(y) * w + x) * 4 + 3];
    };
    check(alpha(disk, 64, 32, 28) == 0 && alpha(disk, 64, 43, 16) == 0 &&
              alpha(disk, 64, 21, 39) == 0,
          "the HD disk: its hub hole and its shine cuts clear");
    check(alpha(disk, 64, 32, 12) == 255 && alpha(disk, 64, 32, 44) == 255 &&
              alpha(disk, 64, 18, 28) == 255 && alpha(disk, 64, 46, 28) == 255 &&
              disk[(12 * 64 + 32) * 4] == 255,
          "the HD disk: a solid white disc");
    // Each HD icon's opaque box in its cell: left, top, right, bottom.
    auto box = [&](int k) {
        const std::vector<uint8_t> art = zap::IconSheets::art(k, 64, 64);
        int b[4] = {64, 64, -1, -1};
        for (int y = 0; y < 64; ++y) {
            for (int x = 0; x < 64; ++x) {
                if (alpha(art, 64, x, y) < 128) continue;
                b[0] = (std::min)(b[0], x), b[2] = (std::max)(b[2], x);
                b[1] = (std::min)(b[1], y), b[3] = (std::max)(b[3], y);
            }
        }
        return std::to_string(b[0]) + "," + std::to_string(b[1]) + " to " +
               std::to_string(b[2]) + "," + std::to_string(b[3]);
    };
    // The HD padlock from the text's cap height (y 6) to its baseline (y 46), a gap in; the disk
    // and the logo in the game's own icons' box, x 10 to 54, y 6 to 50.
    check(box(1) == "16,6 to 49,45", "the HD padlock on the text's line", box(1));
    check(box(0) == "10,6 to 53,49", "the HD disk the game's icons' size", box(0));
    check(box(2) == "12,6 to 51,49", "the HD logo the game's icons' size", box(2));
    const std::vector<uint8_t> lock = zap::IconSheets::art(1, 10, 9);
    check(alpha(lock, 10, 1 + 3, 0) == 255 && alpha(lock, 10, 0, 0) == 0,
          "the pixel padlock: the 8 x 8 glyph a column in");
    gl_fake::g_uploads.clear();
    sheets.paint(holder, gl);
    check(gl_fake::g_uploads.empty(), "not every frame");
    // Each sheet's icons made once (the HD ones take milliseconds): a repaint makes none.
    const int made = zap::IconSheets::arts_made();
    for (int frame = 0; frame < 301; ++frame) sheets.paint(holder, gl);
    check(gl_fake::g_uploads.size() == 6 && zap::IconSheets::arts_made() == made,
          "painted again after a while, its icons not made again");
    gl_fake::g_uploads.clear();
    sheets.clear(holder, gl);
    check(gl_fake::g_uploads.size() == 6 && gl_fake::all_blank(gl_fake::g_uploads) &&
              !sheets.painted(),
          "cleared");

    for (int k = 0; k < 2; ++k) {
        gl_fake::reset_gl();
        if (k == 0) gl_fake::g_icon_cell_used = true;
        if (k == 1) gl_fake::g_known_art = false;
        zap::IconSheets other;
        other.paint(holder, gl);
        check(gl_fake::g_uploads.empty() && !other.painted(),
              k == 0 ? "a cell the game uses: not painted" : "not the game's art: not painted");
        // Read again now and then, three times a texture at most (each read is the whole sheet).
        for (int frame = 0; frame < 5 * 301; ++frame) other.paint(holder, gl);
        check(gl_fake::g_readbacks == 2 * 3, "three reads of each sheet, then no more");
    }
    // No sheet (a template not of 256 frames): nothing.
    gl_fake::reset_gl();
    put<int32_t>(hd, 0x1BC, 12);
    stand_in::g_template_list[104] = nullptr;
    zap::IconSheets none;
    none.paint(holder, gl);
    check(gl_fake::g_uploads.empty(), "no sheet as traced: nothing painted");
    stand_in::g_template_list[101] = nullptr;
    gl_fake::reset_gl();
}

int main() {
    test_the_icon_sheets();
    test_font_glyph();
    test_places_clear_of_custom_sprites();
    test_an_image_of_its_own();
    test_an_image_in_colors();
    test_one_readback_for_every_painter();
    test_a_new_texture_under_the_same_name();
    test_a_driver_that_ignores_the_texture_mark();
    test_a_texture_already_marked();
    test_restyle_and_names();
    test_own_scrap_metal_names_scrap_metals_event();
    test_one_record_not_as_expected_leaves_the_other_restyled();
    test_records_not_as_expected_are_left_alone();
    test_a_record_left_restyled_is_adopted_and_put_back();
    test_a_reload_is_restyled_again();
    test_painting();
    test_label_parser();
    return report("apitem tests");
}
