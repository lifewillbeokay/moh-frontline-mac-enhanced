// Included in pumhandler.cpp. No changes to the popup pool, game heap,
// voices or scripts. All mutable state is captured by the normal quick save.
#include "CaptionVoice.hpp"
#include "game/sound.h"
extern "C" int SNDover(int handle);

namespace captions {
struct Page {
    float start;
    int count;
    const char* rows[4];
};
struct Line {
    int stage, patch, rate, samples;
    int first, count, optional;
};
#include "CaptionData.hpp"

Voice current{};
struct Playback {
    const Line* line;
    int handle, page;
    float elapsed;
};
static Playback playing{};

void clear() { playing = {}; }

void start(int stage) {
    for (const Line& line : lines) {
        if (!line.count || line.stage != stage || line.patch != current.patch ||
            line.rate != current.rate || line.samples != current.samples) continue;
        // A short incidental shout shouldn't cut off an order.
        if (playing.line && !playing.line->optional && line.optional) return;
        playing = {&line, current.handle, 0, 0};
        return;
    }
}

static bool visible() {
    return playing.line && (g_Shell.field_0x218 & SHELL_SUBTITLES);
}

static void update(float dt) {
    const Line* line = playing.line;
    if (!line || g_Pause.bIsGamePaused()) return;
    if (!visible()) {
        clear();
        return;
    }
    float end = float(line->samples) / line->rate;
    float& time = playing.elapsed;
    // A stolen voice must not leave future phrases on the screen. Short
    // completed barks get a little extra time to be read.
    if (time < end - 0.2f) {
        CSoundSysLock lock;
        if (SNDover(playing.handle)) {
            clear();
            return;
        }
    }
    time += dt * 0.016683351f;
    if (time > end + 0.25f && time > 1.5f) {
        clear();
        return;
    }
    while (playing.page + 1 < line->count &&
           time >= pages[line->first + playing.page + 1].start) ++playing.page;
}

static void draw(CFont* font) {
    const Page& page = pages[playing.line->first + playing.page];
    font->SetColor(CColor(255, 255, 255, 255));
    for (int i = 0; i < page.count; ++i) {
        float y = (402 - (page.count - i - 1) * 24) * g_screen.m_heightScale;
        font->DrawTextCentered(y, page.rows[i]);
    }
}
}
