#include "text.h"

#include <algorithm>
#include <cstring>
#include <sstream>

#include "apitem.h"  // kItemNameMax
#include "game_mem.h"

namespace zap {

std::vector<std::string> wrap_words(const std::string& text, size_t width) {
    std::vector<std::string> lines;
    std::string line;
    std::istringstream words(text);
    std::string word;
    while (words >> word) {
        while (word.size() > width) {  // longer than a line: cut it
            if (!line.empty()) lines.push_back(line);
            line.clear();
            lines.push_back(word.substr(0, width));
            word.erase(0, width);
        }
        if (word.empty()) continue;
        if (!line.empty() && line.size() + 1 + word.size() > width) {
            lines.push_back(line);
            line.clear();
        }
        if (!line.empty()) line += ' ';
        line += word;
    }
    if (!line.empty()) lines.push_back(line);
    return lines;
}

std::string center_lines(const std::vector<std::string>& lines, int per_line) {
    if (lines.size() == 1 || per_line <= 0) return lines.empty() ? std::string() : lines[0];
    const size_t width = static_cast<size_t>(per_line);
    std::string text;
    for (size_t i = 0; i < lines.size(); ++i) {
        const std::string& line = lines[i];
        if (line.size() < width) text.append((width - line.size()) / 2, ' ');
        text += line;
        if (i + 1 < lines.size() && text.size() % width != 0) {
            text.append(width - text.size() % width, ' ');
        }
    }
    return text;
}

std::string popup_text(const std::string& head, const std::string& suffix, int per_line,
                       int* width) {
    std::vector<std::string> lines{head};
    if (per_line > 0) {
        for (std::string& line : wrap_words(suffix, static_cast<size_t>(per_line))) {
            lines.push_back(std::move(line));
        }
    }
    size_t widest = 0;
    for (const std::string& line : lines) widest = (std::max)(widest, line.size());
    int w = (std::min)(static_cast<int>(widest), per_line);
    if (w <= 0) w = per_line;
    if (width != nullptr) *width = w;
    return center_lines(lines, w);
}

std::vector<std::string> wrap_hyphenated(const std::string& text, size_t width) {
    std::vector<std::string> lines;
    std::string line;
    std::istringstream words(text);
    std::string word;
    while (words >> word) {
        // A word that fits a line starts a new one if it does not fit this one; a longer one
        // starts where it is and is split, a hyphen ending each line it fills.
        if (word.size() <= width && !line.empty() && line.size() + 1 + word.size() > width) {
            lines.push_back(line);
            line.clear();
        }
        while (word.size() > width && width > 1) {
            std::string head = line.empty() ? std::string() : line + ' ';
            if (head.size() + 2 > width) {  // no room for a letter and the hyphen: a new line
                lines.push_back(line);
                line.clear();
                continue;
            }
            const size_t room = width - head.size();
            lines.push_back(head + word.substr(0, room - 1) + '-');
            line.clear();
            word.erase(0, room - 1);
        }
        if (!line.empty()) line += ' ';
        line += word;
    }
    if (!line.empty()) lines.push_back(line);
    return lines;
}

std::string notice_text(const std::string& text, int per_line, int* width) {
    if (per_line <= 0) {
        if (width != nullptr) *width = per_line;
        return text;
    }
    std::vector<std::string> lines = wrap_hyphenated(text, static_cast<size_t>(per_line));
    size_t widest = 0;
    for (const std::string& line : lines) widest = (std::max)(widest, line.size());
    // Never wider than asked: the game is only ever given the widths it uses itself.
    const size_t w = widest == 0 ? static_cast<size_t>(per_line)
                                 : (std::min)(widest, static_cast<size_t>(per_line));
    if (width != nullptr) *width = static_cast<int>(w);
    // The game shows only part of a text past two or three lines; one blank line more makes it
    // show up to 7 (docs/re/memory.md, "Game functions the helper calls"). Lines past the
    // 256-byte slot, the NUL and that space included, are left out.
    const bool blank_line = lines.size() >= 3;
    size_t fit = (kMessageMax - (blank_line ? 1 : 0)) / w;
    if (lines.size() > fit) lines.resize(fit);
    // Left-aligned: each line but the last padded with spaces to the box's width, where the
    // game starts the next line (it cuts every `w` characters, with no line-break code).
    std::string out;
    for (size_t i = 0; i < lines.size(); ++i) {
        out += lines[i];
        if (i + 1 < lines.size() || blank_line) out.append(w - lines[i].size(), ' ');
    }
    if (blank_line) out += ' ';
    return out;
}

void fit_notice_box(BYTE* message, const std::string& text, int per_line) {
    // The game sized the box for the blank line too (0x182A90); half-height 4 a line plus 4,
    // centered 4 up, shows every real line (docs/re/memory.md, "Game functions the helper
    // calls"). Only a box still as the game set it is changed.
    if (message == nullptr || per_line <= 0) return;
    const size_t w = static_cast<size_t>(per_line);
    if (text.size() % w != 1 || text.size() / w < 3) return;
    const int lines = static_cast<int>(text.size() / w);
    const auto y = field<double>(message, kMessageY);
    if (field<int32_t>(message, kMessageHalfHeight) != 4 * lines + 7 || !(y == kPopupY - 1)) return;
    put<int32_t>(message, kMessageHalfHeight, 4 * lines + 4);
    put(message, kMessageY, y - 4);
}

namespace {

#ifdef _WIN32
// The game's top cut (B1, 0xA85E3; listing in docs/re/memory.md), esi the glyph's row, ebp the
// window's top edge, r13w the cut glyph's draw (31):
//   mov eax, ebp; mov [rcx+0x1A0], r13w; and eax, 0x80000007; jge +7; dec eax; or eax, -8;
//   inc eax  (eax: the edge mod 8, signed)
constexpr BYTE kTextCutGame[kTextCutSize] = {0x8B, 0xC5, 0x66, 0x44, 0x89, 0xA9, 0xA0, 0x01,
                                             0x00, 0x00, 0x25, 0x07, 0x00, 0x00, 0x80, 0x7D,
                                             0x07, 0xFF, 0xC8, 0x83, 0xC8, 0xF8, 0xFF, 0xC0};
constexpr size_t kTextCutStore = 2, kTextCutStoreSize = 8;  // the mov [rcx+0x1A0], r13w
// Ours: the row's 10 less its 8 taken off too, the edge then past 10 x row so never negative:
//   mov eax, ebp; sub eax, esi; sub eax, esi; mov [rcx+0x1A0], r13w; and eax, 7; nop (7 bytes)
constexpr BYTE kTextCutHead[] = {0x8B, 0xC5, 0x2B, 0xC6, 0x2B, 0xC6};
constexpr BYTE kTextCutTail[] = {0x83, 0xE0, 0x07, 0x0F, 0x1F, 0x80, 0x00, 0x00, 0x00, 0x00};
static_assert(sizeof(kTextCutHead) + kTextCutStoreSize + sizeof(kTextCutTail) == kTextCutSize,
              "as laid out");

}  // namespace

bool text_cut_patch(const BYTE (&game)[kTextCutSize], BYTE (&out)[kTextCutSize]) {
    if (std::memcmp(game, kTextCutGame, sizeof(kTextCutGame)) != 0) return false;
    std::memcpy(out, kTextCutHead, sizeof(kTextCutHead));
    std::memcpy(out + sizeof(kTextCutHead), game + kTextCutStore, kTextCutStoreSize);
    std::memcpy(out + sizeof(kTextCutHead) + kTextCutStoreSize, kTextCutTail,
                sizeof(kTextCutTail));
    return true;
}
#else
// The Linux build's top cut (setGameMessageStringClipping +0x661, as traced on 1.20 and the same
// on 1.22; docs/re/linux.md, `text_cut_code`), the window's top edge at [rbp-0x1c], the row's
// 10 x row at [rbp-0xc] (set once a glyph, +0x128), taken only while the edge is within the row's
// 7 (+0x597):
//   mov eax, [rbp-0x1c]; cdq; shr edx, 29; add eax, edx; and eax, 7; sub eax, edx
//   (eax: the edge mod 8, signed; edx is loaded again before it is read, at 0x56962B)
constexpr BYTE kTextCutGame[kTextCutSize] = {0x8B, 0x45, 0xE4, 0x99, 0xC1, 0xEA, 0x1D,
                                             0x01, 0xD0, 0x83, 0xE0, 0x07, 0x29, 0xD0};
// Ours: the edge less the row's 10 x row, which is the cut there (1 to 7):
//   mov eax, [rbp-0x1c]; sub eax, [rbp-0xc]; and eax, 7; nop (5 bytes)
constexpr BYTE kTextCutOurs[kTextCutSize] = {0x8B, 0x45, 0xE4, 0x2B, 0x45, 0xF4, 0x83,
                                             0xE0, 0x07, 0x0F, 0x1F, 0x44, 0x00, 0x00};

}  // namespace

bool text_cut_patch(const BYTE (&game)[kTextCutSize], BYTE (&out)[kTextCutSize]) {
    if (std::memcmp(game, kTextCutGame, sizeof(kTextCutGame)) != 0) return false;
    std::memcpy(out, kTextCutOurs, sizeof(kTextCutOurs));
    return true;
}
#endif

std::string in_capitals(std::string text) {
    for (char& c : text) c = capital(c);
    return text;
}

std::string Label::first_text() const { return first.empty() ? std::string(kApItemName) : first; }

void Label::lay_out() {
    // This player's own Scrap Metal reads as the game's: its name alone, no icon.
    std::vector<std::string> shown{!pickup.empty() ? in_capitals(pickup)
                                   : scrap()       ? in_capitals(first_text())
                                                   : static_cast<char>(glyph) +
                                                         in_capitals(first_text())};
    if (!who.empty()) shown.push_back(in_capitals(who));
    size_t widest = 0;
    for (const std::string& part : shown) widest = (std::max)(widest, part.size());
    width = (std::min)(static_cast<int>(widest), kGamePopupWidth);
    name = center_lines(shown, width);
    if (name.size() > kItemNameMax) name.resize(kItemNameMax);
    while (!name.empty() && name.back() == ' ') name.pop_back();
}

}  // namespace zap
