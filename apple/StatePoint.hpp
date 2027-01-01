// One rendezvous, on the main game stack between completed mission frames.
// The host owns requests and snapshots, so a load cannot replay its own request.

extern "C" bool EnhancedMissionEnabled();
extern "C" void FEStateReindex();
extern "C" void FEStateResumeTiming();
extern "C" void FEStateAudioBoundary(bool);
extern "C" bool FEStatePersistent();
extern "C" int FEStateLevelID(int);
extern "C" void FEStateSetStage(int);
extern "C" void FEStateReady();
extern "C" int FEStateTake();
extern "C" int FEStateCompleted();
extern "C" const char* FEStateMessage(int);
extern "C" void FEStateLevel(bool);
extern "C" int FEStateRequest();
extern "C" int FEStateStamp(int);
extern "C" int FEStateTransfer(int, bool);

extern void StateNotice(const char*, bool loaded);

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

static int apply(int slot, bool load) {
    Preferences prefs;
    const bool disk = FEStatePersistent();
    if (disk && load) FEStateAudioBoundary(true);
    int result = FEStateTransfer(slot, load);
    if (load && result == 1) {
        if (disk) FEStateReindex();
        prefs.apply();
        if (disk) FEStateResumeTiming();
    }
    if (disk && load) FEStateAudioBoundary(false);
    return result;
}

static void cold(int i) {
    pending = retries = 0;
    int result = apply(i, true);
    if (!result) pending = -i - 1;
    else StateNotice(result == 1 ? "State loaded" : FEStateMessage(result), result == 1);
}

static void point() {
    if (!enabled()) return;
    const int finished = FEStateCompleted();
    if (finished) StateNotice(finished == 1 ? "State saved" : FEStateMessage(finished), false);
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
        StateNotice(slot ? "Empty slot" : "No quick save", false);
        return;
    }
    if (!load && (!player || player->m_dead || player->m_deathTime > 0)) {
        StateNotice("Cannot save now", false);
        return;
    }
    const int result = apply(slot, load);
    if (!result && ++retries < 30) {
        pending = command; // busy disc or helper, try the next completed frame
        return;
    }
    pending = retries = 0;
    if (FEStatePersistent()) {
        StateNotice(result == 1 ? (load ? "State loaded" : "Saving...") : FEStateMessage(result),
                    result == 1 && load);
        return;
    }
    const char* message = slot ? (load ? "State loaded" : "State saved")
                               : (load ? "Quick loaded" : "Quick saved");
    StateNotice(result == 1 ? message : "State unavailable", result == 1 && load);
}
} // namespace states

// Pause controls execute on the game thread. Host shortcuts use the atomic
// mailbox instead, with both routes consumed by point() after rendering.
void SelectState(int slot, bool load) {
    if (!states::enabled() || slot < 0 || slot > 5) return;
    states::pending = load ? -slot - 1 : slot + 1;
    states::retries = 0;
}
