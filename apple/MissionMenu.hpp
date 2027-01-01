#pragma once
#include "MenuTargets.hpp"
#include "game/bsbifunc.h"
#include "ea/sys/fontdraw.h"
#include "stdio.h"

extern "C" bool EnhancedMissionEnabled();
extern "C" int EnhancedTakePointer(int, float, float*, float*);
extern "C" void EnhancedOpenSettings();
extern "C" int EnhancedStickGet(int);
extern "C" void EnhancedStickEdit(int, int);
extern bool EnhancedStageSave();
extern void EnhancedConfirmRestore();

extern "C" int FEStateStamp(int);
extern "C" int FEStateLevelID(int);
extern "C" int FEStateStatus(int);
extern "C" bool FEStatePersistent();
extern void SelectState(int slot, bool load);

namespace mission {
enum Page { Main, Settings, Controller, Restart, Load, Quit, Unavailable,
            States, SaveList, LoadList, Overwrite, Recall };
static int selection;
static const char* notice;
static int noticeFrames;
static Page page;
static int row;
static bool stickReady;
static bool drawing;
static CFont* menuFont;

inline bool enabled() { return EnhancedMissionEnabled() && !g_bInMultiplayerMode; }
inline bool objectives() { return page == Main; }
inline int objectiveY() { return theObjectiveList.m_count > 5 ? 84 : 98; }
inline int objectiveStep() {
    const int n = theObjectiveList.m_count;
    if (n <= 6) return 24;
    return 168 / (n < 14 ? n : 14);
}

// Keep the original page IDs for pointer events and save-state traces.
// Each row list defines its own bounds for drawing and input.
enum class Layout { List, Options, Slots, Confirm };
struct Screen {
    const char* title;
    Page parent;
    int cursor;
    const char* const* labels;
    int count;
    Layout layout;

    template<int N>
    constexpr Screen(const char* title, Page parent, int cursor, const char* const (&labels)[N],
                     Layout layout = Layout::List)
        : title(title), parent(parent), cursor(cursor), labels(labels), count(N), layout(layout) {}
};
constexpr const char* mainRows[] = {"RESUME", "RESTART MISSION", "LOAD LAST SAVE", "SAVE STATES", "SETTINGS", "QUIT MISSION"};
constexpr const char* prefs[] = {"Subtitles", "Sound Effects", "Music", "Crosshair", "Controller", "Mac Settings", "Back"};
constexpr const char* pad[] = {"Look Speed", "Aim Speed", "Scope Speed", "Dead Zone", "Invert Vertical", "Rumble Strength", "Reset to Defaults", "Back"};
constexpr const char* actions[] = {"SAVE STATE", "LOAD STATE", "BACK"};
constexpr const char* names[] = {"Quick", "Slot 1", "Slot 2", "Slot 3", "Slot 4", "Slot 5", "Back"};
constexpr const char* yesNo[] = {"NO", "YES"};
constexpr const char* dismiss[] = {"BACK"};
constexpr Screen screens[] = {
    {"", Main, 0, mainRows},
    {"SETTINGS", Main, 4, prefs, Layout::Options},
    {"CONTROLLER", Settings, 4, pad, Layout::Options},
    {"Restart this mission?", Main, 1, yesNo, Layout::Confirm},
    {"Load last save?", Main, 2, yesNo, Layout::Confirm},
    {"Quit this mission?", Main, 5, yesNo, Layout::Confirm},
    {"No usable save on Card A", Main, 2, dismiss},
    {"SAVE STATES", Main, 3, actions},
    {"SAVE STATE", States, 0, names, Layout::Slots},
    {"LOAD STATE", States, 1, names, Layout::Slots},
    {"Overwrite this state?", SaveList, 0, yesNo, Layout::Confirm},
    {"Load this state?", LoadList, 0, yesNo, Layout::Confirm},
};
static_assert(sizeof(screens) / sizeof(Screen) == Recall + 1);
inline const Screen& screen() { return screens[page]; }
inline bool options() { return screen().layout == Layout::Options; }
inline bool slots() { return screen().layout == Layout::Slots; }
inline bool columns() { return options() || slots(); }
inline int spacing() {
    if (page == Main) return theObjectiveList.m_count > 5 ? 22 : 26;
    if (page == Controller) return 31;
    return columns() ? 35 : 34;
}
inline int top() {
    if (page == Main) return 363 - 5 * spacing();
    return columns() ? 140 : 252;
}
inline int token() { return 500 + page; }
inline void enter(Page next, int cursor = 0) {
    noticeFrames = 0;
    page = next;
    stickReady = false;
    row = cursor;
    EnhancedTakePointer(0, 0, nullptr, nullptr);
}
inline void reset() {
    menuFont = nullptr;
    enter(Main);
}

inline void game(int command) {
    UISParam_t result{};
    GameMessage(command, 0, 0, 0, nullptr, &result);
}
inline void back() {
    if (page == Main) return game(2);
    const auto& from = screen();
    enter(from.parent, page == Overwrite || page == Recall ? selection : from.cursor);
}

inline bool adjustable(int i) {
    return (page == Controller && i < 6) || (page == Settings && i < 4);
}

inline void adjust(int direction) {
    if (page == Controller) {
        const int old = EnhancedStickGet(row);
        if (row <= 3) EnhancedStickEdit(row, old + direction * (row == 3 ? 1 : 5));
        if (row == 4) EnhancedStickEdit(row, !old);
        if (row == 5) EnhancedStickEdit(row, old + direction * 25);
    } else if (page == Settings) {
        if (row == 0) g_Shell.field_0x218 ^= SHELL_SUBTITLES;
        if (row == 3) g_Shell.m_crosshair = !g_Shell.m_crosshair;
        if (row == 1 || row == 2) {
            int value = (row == 1 ? g_Shell.field_0x28 : g_Shell.m_musicVolume) + direction;
            if (value < 1 || value > 7) return;
            if (row == 1) g_Shell.SetSoundFXValue(value);
            else g_Shell.SetMusicValue(value);
            g_Shell.ResetAudio();
        }
    }
}

inline void show(const char* text) {
    notice = text;
    noticeFrames = 120;
}

inline void choose() {
    if (page == Main) {
        switch (row) {
        case 0: game(2); break;
        case 1: enter(Restart); break;
        case 2: enter(EnhancedStageSave() ? Load : Unavailable); break;
        case 3: enter(States); break;
        case 4: enter(Settings); break;
        case 5: enter(Quit); break;
        }
    } else if (page == States) {
        if (row == 2) back();
        else enter(row ? LoadList : SaveList);
    } else if (slots()) {
        if (row == screen().count - 1) {
            back();
            return;
        }
        selection = row;
        if (FEStateStamp(row) >= 0) enter(page == SaveList ? Overwrite : Recall);
        else if (page == LoadList) show("Empty slot");
        else SelectState(selection, false);
    } else if (options()) {
        if (row == screen().count - 1) back();
        else if (page == Settings && row == 4) enter(Controller);
        else if (page == Settings && row == 5) EnhancedOpenSettings();
        else if (page == Controller && row == 6) {
            const int defaults[] = {100, 100, 100, 0, 0, 50};
            for (int i = 0; i < 6; ++i) EnhancedStickEdit(i, defaults[i]);
        } else adjust(1);
    } else if (row == 0) {
        back(); // No is always the initial choice.
    } else if (page == Overwrite || page == Recall) {
        bool load = page == Recall;
        back();
        SelectState(selection, load);
    } else if (page == Restart) {
        game(2);
        g_uiGameState |= GAMESTATE_LEVEL_DONE; // take the original retry path
    } else {
        if (page == Load) EnhancedConfirmRestore();
        game(1);
    }
}

inline void update() {
    int port = g_PauseScreenLockedController;
    if (port < 0 || port > 3 || g_unplugged) return;
    auto down = [port](int code) { return g_inputMgr.GetValue(port, 0x79 + code) != 0; };
    pointer::Point p{};
    const int action = EnhancedTakePointer(port == 0 ? token() : 0, g_nativeWideMargin, &p.x, &p.y);
    if (down(0) || down(6) || action == pointer::Back) {
        back();
        return;
    }
    if (action == pointer::Choose || action == pointer::Move) {
        const int left = columns() ? 94 : 175;
        if (!p.inside(left, top() - 4, 640 - left, top() - 4 + spacing() * screen().count)) return;
        row = int(p.y - top() + 4) / spacing();
        if (action == pointer::Choose) {
            if (adjustable(row) && p.x >= 382 && p.x < 430) adjust(-1);
            else choose();
        }
        return;
    }
    int vertical = int(down(3) || action == pointer::Next) - int(down(2) || action == pointer::Previous);
    int horizontal = int(down(5)) - int(down(4));
    // Neutral before a new direction, including on entry. Holding a stick
    // while pausing must never move the cursor onto a destructive action.
    const int x = g_inputMgr.GetValue(port, 0x89);
    const int y = g_inputMgr.GetValue(port, 0x8A);
    if (x > -32 && x < 32 && y > -32 && y < 32) stickReady = true;
    if (stickReady && !vertical && !horizontal) {
        if (y < -64 || y > 64) vertical = y < 0 ? -1 : 1;
        else if (x < -64 || x > 64) horizontal = x < 0 ? -1 : 1;
        if (vertical || horizontal) stickReady = false;
    }
    if (vertical || (horizontal && !options())) {
        row = (row + (vertical ? vertical : horizontal) + screen().count) % screen().count;
    } else if (horizontal) adjust(horizontal);
    else if (down(7)) choose();
}

inline void value(int i, char* buffer) {
    if (slots() && i < 6) {
        const int t = FEStateStamp(i);
        const int code = FEStatePersistent() ? FEStateStatus(i) : 0;
        if (code == -6) sprintf(buffer, "Saving...");
        else if (code == -4) sprintf(buffer, "Old build");
        else if (code == -10) sprintf(buffer, "Video mismatch");
        else if (code < 0 && code != -2) sprintf(buffer, "Unavailable");
        else if (t < 0) sprintf(buffer, "Empty");
        else if (FEStatePersistent())
            sprintf(buffer, "%d-%d   %02d:%02d", FEStateLevelID(i)/10, FEStateLevelID(i)%10, t/10000, t/100%100);
        else sprintf(buffer, "%02d:%02d:%02d", t / 10000, t / 100 % 100, t % 100);
    } else if (page == Controller && i < 6) {
        int n = EnhancedStickGet(i);
        if (i == 4) sprintf(buffer, "%s", n ? "On" : "Off");
        else if (i == 5 && n == 0) sprintf(buffer, "Off");
        else sprintf(buffer, "%d%%", n);
    } else if (page == Settings && i < 4) {
        if (i == 0 || i == 3) {
            bool on = i == 0 ? (g_Shell.field_0x218 & SHELL_SUBTITLES) != 0 : g_Shell.m_crosshair != 0;
            sprintf(buffer, "%s", on ? "On" : "Off");
        } else sprintf(buffer, "%d / 6", (i == 1 ? g_Shell.field_0x28 : g_Shell.m_musicVolume) - 1);
    }
}

inline void draw(CFont* fallback) {
    CFont* font = menuFont ? menuFont : fallback;
    if (!font) return;
    // The UI font doubles vertex brightness again in its second TEV stage.
    const CColor gold(64, 62, 33, 128), white(64, 64, 64, 128), grey(49, 49, 49, 128);
    auto centered = [font](float x, float y, const char* text) {
        float rx, ry, w, h;
        FONT_getrecta(font->m_font, text, &rx, &ry, &w, &h);
        font->DrawText(x - w / 2, y, text);
    };
    font->SetScale(1, 1);
    if (page != Main) {
        font->SetColor(white);
        centered(320, columns() ? 100 : 169, screen().title);
        if (page == States) centered(320, 207, FEStatePersistent() ? "Saved on this Mac" : "Cleared when you leave the stage");
        if (screen().layout == Layout::Confirm && fallback) {
            fallback->SetColor(CColor(127, 127, 127, 128));
            const char* warning = page == Overwrite ? "The previous state will be lost." :
                                  "Unsaved progress will be lost.";
            float x, y, w, h;
            FONT_getrecta(fallback->m_font, warning, &x, &y, &w, &h);
            fallback->DrawText(320 - w / 2, 210, warning);
        }
    }
    for (int i = 0; i < screen().count; ++i) {
        const int y = top() + i * spacing();
        font->SetColor(i == row ? gold : grey);
        if (columns()) {
            if (i == row) font->DrawText(95, y, ">");
            font->DrawText(118, y, screen().labels[i]);
            char text[20] = {};
            value(i, text);
            if (text[0]) {
                centered(462, y, text);
                if (i == row && !slots()) {
                    centered(407, y, "<");
                    centered(518, y, ">");
                }
            }
        } else if (i == row) {
            char selected[48];
            sprintf(selected, ">  %s  <", screen().labels[i]);
            centered(320, y, selected);
        } else centered(320, y, screen().labels[i]);
    }
    if (noticeFrames > 0) {
        --noticeFrames;
        font->SetColor(gold);
        centered(320, 386, notice);
    }
    menuFont = nullptr;
}
} // namespace mission

void StateNotice(const char* text, bool loaded) {
    if (loaded) mission::reset();
    if (g_Pause.m_paused) mission::show(text);
    else DisplayHintText(text);
}

bool EnhancedPauseActive() {
    return mission::enabled() && g_Pause.m_paused;
}

bool EnhancedPauseEvents(UISInfo_t* ui) {
    if (!EnhancedPauseActive() || ui != g_Pause.m_studio.m_ui) return false;
    mission::update();
    return true;
}

// Borrow the current screen's typeface for this draw only. The game's
// title, backdrop, button glyphs and objectives stay in the original pass.
bool EnhancedPauseLabel(CFont* font, const char* text) {
    if (!mission::drawing || !text || (strcmp(text, "CONTINUE") && strcmp(text, "QUIT"))) return false;
    mission::menuFont = font;
    return true;
}
