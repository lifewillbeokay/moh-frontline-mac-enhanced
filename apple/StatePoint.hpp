// One rendezvous, on the main game stack between completed mission frames.
// The host owns requests and snapshots, so a load cannot replay its own request.
#include "game/bsbifunc.h"

extern "C" bool EnhancedMissionEnabled();
extern "C" void FEStateLevel(bool);
extern "C" int FEStateRequest();
extern "C" int FEStateStamp(int);
extern "C" int FEStateTransfer(int, bool);

namespace states {
static int pending, retries;

static bool enabled() { return EnhancedMissionEnabled() && !g_bInMultiplayerMode; }
static void begin() {
    pending = retries = 0;
    FEStateLevel(enabled());
}

// These player choices can change on pause and must survive a load. Keep a
// local copy on the live game stack, outside the bytes about to be replaced.
struct Preferences {
    u8 effects = g_Shell.field_0x28;
    s8 music = g_Shell.m_musicVolume;
    u8 subtitles = u8(g_Shell.field_0x218 & SHELL_SUBTITLES);
    u8 crosshair = g_Shell.m_crosshair;
    void apply() const {
        g_Shell.field_0x218 = (g_Shell.field_0x218 & ~SHELL_SUBTITLES) | subtitles;
        g_Shell.m_crosshair = crosshair;
        if (g_Shell.field_0x28 != effects || g_Shell.m_musicVolume != music) {
            g_Shell.SetSoundFXValue(effects);
            g_Shell.SetMusicValue(music);
            g_Shell.ResetAudio();
        }
    }
};

static void point() {
    if (!enabled()) return;
    const int asked = FEStateRequest();
    if (asked) {
        pending = asked;
        retries = 0;
    }
    if (!pending || (g_uiGameState & GAMESTATE_LEVEL_DONE)) return;
    const int command = pending;
    pending = 0;
    const bool load = command < 0;
    const int slot = (load ? -command : command) - 1;
    CPlayerObject* player = g_scene.GetPlayer(0);
    if (load && FEStateStamp(slot) < 0) {
        DisplayHintText("No quick save");
        return;
    }
    if (!load && (!player || player->m_dead || player->m_deathTime > 0)) {
        DisplayHintText("Cannot save now");
        return;
    }
    Preferences prefs;
    const int result = FEStateTransfer(slot, load);
    if (!result && ++retries < 30) {
        pending = command; // busy disc or helper, try the next completed frame
        return;
    }
    pending = retries = 0;
    if (result == 1 && load) prefs.apply();
    DisplayHintText(result == 1 ? (load ? "Quick loaded" : "Quick saved") : "State unavailable");
}
} // namespace states
