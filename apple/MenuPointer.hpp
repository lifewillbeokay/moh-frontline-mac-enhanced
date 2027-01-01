// IStudio controller events and selection variables for the US revision.
// See docs/Input.md for the screen research and attribution.
#pragma once
#include "game/Screen.h"
#include "game/ShellMenu.h"
#include "MenuTargets.hpp"

extern "C" int EnhancedTakePointer(int page, float margin, float* x, float* y);
extern "C" bool EnhancedMissionEnabled();
extern "C" void EnhancedOpenMultiplayerSetup();
extern bool EnhancedAtDesk();

namespace pointer {
inline void button(UISInfo_t* ui, int port, int event, float* value);

struct Page {
    UISInfo_t* ui;
    UISScrData_t* data;
    u32 index;

    bool current() const {
        return !ui->numScreenRefs && index < ui->numScreens && ui->activeScreen == index &&
               ui->screens[index].data == data;
    }
    UISControlInfo_t* control(unsigned n) const {
        if (!current() || n >= data->numControls) return nullptr;
        return data->controls[n].info;
    }
    int word(unsigned n, unsigned offset) const {
        auto* info = control(n);
        if (!info) return -1;
        int value;
        // The native loader has already converted the script words.
        __builtin_memcpy(&value, (const char*)info + offset, sizeof(value));
        return value;
    }
    bool enabled(unsigned n) const {
        auto* info = control(n);
        return info && info->enabled && info->acceptsInput;
    }
    void send(int event) const {
        if (!current()) return;
        float down = 1;
        button(ui, 1, event, &down);
    }
    // Only dispatch Select after the game's own navigation reaches the
    // target. Disabled or locked rows can skip a value or wrap around.
    bool seek(int target, unsigned n, unsigned offset, bool horizontal) const {
        if (target < 0) return false;
        int start = word(n, offset);
        if (start < 0) return false;
        int direction = (horizontal ? 4 : 2) + (target > start);
        int at = start;
        for (int step = 0; at != target && step < 6; ++step) {
            send(direction);
            int next = word(n, offset);
            if (next < 0 || next == start || next == at) return false;
            at = next;
        }
        return at == target;
    }
    bool log(Point p) const {
        if (word(217, 0x7c) == 0) return false; // destructive new-game prompt
        if (p.inside(360, 324, 557, 421)) {
            const int note = int(p.y - 324) / 32;
            return note < 3 && seek(1, 0, 0x74, true) && seek(note, 217, 0x74, false);
        }
        if (p.inside(66, 74, 356, 135))
            return seek(0, 0, 0x74, true) && word(2, 0x7c) == 1;
        if (!p.inside(123, 136, 370, 305) || word(2, 0x7c) != 0) return false;
        int mission = word(2, 0x78);
        if (mission < 0 || mission > 6) return false;
        const int row = 1 + int(p.y - 136) / 42;
        const int list = mission < 6 ? 3 + mission * 29 : 187;
        return row <= 4 && seek(0, 0, 0x74, true) && seek(row, list, 0xa0, false);
    }
};

inline void button(UISInfo_t* ui, int port, int event, float* value) {
    // Master_Main enables the soldiers (control 26) on Multiplayer.
    if (event == 7 && port == 1 && EnhancedMissionEnabled() &&
        ui == g_Shell.m_studio.m_ui && EnhancedAtDesk()) {
        const Page page{ui, ui->screens[ui->activeScreen].data, ui->activeScreen};
        if (page.data->numControls == 29 && page.enabled(26) && page.word(0, 0x74) == 1)
            return EnhancedOpenMultiplayerSetup();
    }
    UISProcessEvent(ui, port, event, 1, value, 0);
}

inline void process(UISInfo_t* ui) {
    const bool paused = ui == g_Pause.m_studio.m_ui && g_Pause.m_paused;
    const bool shell = ui == g_Shell.m_studio.m_ui && g_Shell.m_shellOn;
    if ((!paused && !shell) || ui->activeScreen >= ui->numScreens || ui->numScreenRefs ||
        g_PauseScreenLockedController > 0) {
        EnhancedTakePointer(0, 0, nullptr, nullptr);
        return;
    }
    const auto& s = ui->screens[ui->activeScreen];
    if (s.group || !s.data || (paused && s.id != 1)) {
        EnhancedTakePointer(0, 0, nullptr, nullptr);
        return;
    }
    const Page page{ui, s.data, ui->activeScreen};
    const int id = paused ? 100 : s.id;
    // Decline unknown layouts before looking up any script-specific words.
    const unsigned count = page.data->numControls;
    if ((id == 0 && count != 29) || (id == 1 && count != 23) ||
        (id == 3 && count != 15) || (id == 10 && count != 20) ||
        (id == 38 && count != 242) || (id == 39 && count != 19) ||
        (id == 100 && count != 16)) {
        EnhancedTakePointer(0, 0, nullptr, nullptr);
        return;
    }
    const bool aborting = paused && page.enabled(5);
    int token = 1 + id;
    if (aborting || (id == 39 && page.word(0, 0x7c) == 0) ||
        (id == 38 && page.word(2, 0x7c) == 0)) token += 200;
    Point p;
    const int action = EnhancedTakePointer(token, g_nativeWideMargin, &p.x, &p.y);
    if (!action || !p.inside(0, 0, 640, 448)) return;
    const bool click = action == Choose;
    const bool horizontal = id == 0 || id == 1 || id == 39 || paused;
    if (action == Back) return page.send(6);
    if (action == Previous || action == Next) return page.send((horizontal ? 4 : 2) + (action == Next));

    bool selected = false;
    switch (id) {
    case 0: // Desk and the arrows surrounding the current item's caption.
        if (click && p.inside(155, 47, 347, 106))
            return page.send(p.x < 191 ? 4 : p.x > 313 ? 5 : 7);
        if (click && p.inside(10, 393, 143, 428)) return page.send(7);
        selected = page.seek(desk(p), 0, 0x74, true);
        break;
    case 1:
        if (click && p.inside(80, 21, 252, 137)) return page.send(7);
        selected = page.seek(options(p), 0, 0x74, true);
        break;
    case 3: // Records are in the lid, medals in the tray.
        if (p.inside(222, 43, 471, 219)) selected = page.seek(0, 0, 0x78, false);
        else if (p.inside(176, 222, 449, 359)) selected = page.seek(1, 0, 0x78, false);
        break;
    case 10:
        if (p.inside(83, 40, 539, 367))
            selected = page.seek(1 + int(p.y - 40) / 109, 0, 0x70, false);
        break;
    case 38:
        if (click && p.inside(488, 0, 625, 48)) return page.send(6);
        if (click && p.inside(350, 0, 480, 48) && page.word(217, 0x7c) == 1) return page.send(7);
        selected = page.log(p);
        break;
    case 39:
        if (page.word(0, 0x7c) == 1) {
            if (p.inside(24, 80, 619, 326))
                selected = page.seek(p.x < 320 ? 0 : 1, 0, 0x74, true);
        } else if (p.inside(88, 70, 551, 377)) selected = true;
        break;
    case 100:
        if (aborting) selected = page.seek(pause(p, true), 5, 0x70, true);
        else if (page.enabled(1)) selected = page.seek(pause(p, false), 1, 0x74, true);
        break;
    default:
        return;
    }
    if (click && (id == 1 || id == 3 || id == 10 || id == 39) && p.y >= 394 && p.y < 432) {
        int center = id == 39 && page.word(0, 0x7c) == 0 ? 235 : 335;
        if (id == 1 || id == 3) center = 213;
        if (p.x >= center - 42 && p.x < center + 57) return page.send(7);
        if (p.x >= center + 75 && p.x < center + 215) return page.send(6);
    }
    if (click && selected) page.send(7);
}
} // namespace pointer

// F2 can open setup from any desk entry. Navigate to the soldiers first,
// then send Select straight to the original script exactly once.
void EnhancedOpenLocalMultiplayer() {
    if (!EnhancedMissionEnabled() || !EnhancedAtDesk()) return;
    auto* ui = g_Shell.m_studio.m_ui;
    const pointer::Page page{ui, ui->screens[ui->activeScreen].data, ui->activeScreen};
    if (page.data->numControls != 29 || !page.seek(1, 0, 0x74, true) || !page.enabled(26)) return;
    float down = 1;
    UISProcessEvent(ui, 1, 7, 1, &down, 0);
}
