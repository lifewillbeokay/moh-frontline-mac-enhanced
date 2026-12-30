import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from state_check import validate


class StateTests(unittest.TestCase):
    def test_replay_requires_full_restored_window(self):
        original = [f"[state] tick {i} player {i}" for i in range(1, 301)]
        log = "\n".join([
            "[test] level 0 1 1 difficulty 2",
            "[states] save 0 result=1",
            *original,
            "[states] verify differences=0",
            "[states] load 0 result=1",
            *original[180:255],
            "[probe] continued",
        ])
        self.assertEqual(len(validate(log, "1_1", 1)), 375)
        for broken in (
            log.replace("differences=0", "differences=1"),
            log.replace("level 0 1 1", "level 0 2 1"),
            log.replace("[probe] continued", ""),
            log.replace("player 236", "player 137", 1),
            log.replace("tick 255", "tick 256", 1),
            log.replace("tick 181", "tick 182", 1),
        ):
            with self.assertRaises(ValueError):
                validate(broken, "1_1", 1)
        with self.assertRaises(ValueError):
            validate(log, "1_1", 0)

    def test_game_boundary(self):
        # Run the exact game-side hook against fake host callbacks. No disc.
        harness = r"""
#include <cassert>
#include <string>
using u8 = unsigned char;
using s8 = signed char;
enum { GAMESTATE_LEVEL_DONE = 4, SHELL_SUBTITLES = 128 };
int g_uiGameState;
bool g_bInMultiplayerMode;
struct Shell {
    u8 field_0x28 = 5, m_crosshair = 1;
    s8 m_musicVolume = 4;
    unsigned field_0x218 = 129;
    void SetSoundFXValue(int n) { field_0x28 = n; }
    void SetMusicValue(int n) { m_musicVolume = n; }
    void ResetAudio() {}
} g_Shell;
struct CPlayerObject { bool m_dead; float m_deathTime; } player;
struct Scene { CPlayerObject* GetPlayer(int) { return &player; } } g_scene;
bool enhanced, active;
int request, calls, busy, slotStamp = -1;
std::string message;
void DisplayHintText(const char* hint) { message = hint; }
extern "C" bool EnhancedMissionEnabled() { return enhanced; }
extern "C" void FEStateLevel(bool on) { active = on; request = 0; }
extern "C" int FEStateRequest() { int q = request; request = 0; return q; }
extern "C" int FEStateStamp(int) { return slotStamp; }
extern "C" int FEStateTransfer(int slot, bool load) {
    assert(active && slot == 0);
    ++calls;
    if (busy) { --busy; return 0; }
    if (load) {
        g_Shell.m_crosshair = 0;
        g_Shell.field_0x28 = 1;
        g_Shell.m_musicVolume = 1;
        g_Shell.field_0x218 = 6;
    } else slotStamp = 0;
    return 1;
}
#include "StatePoint.hpp"
int main() {
    states::begin();
    request = 1;
    states::point();
    assert(!active && !calls);
    enhanced = g_bInMultiplayerMode = true;
    states::begin();
    request = 1;
    states::point();
    assert(!active && !calls);
    g_bInMultiplayerMode = false;
    states::begin();
    states::point();
    assert(active && !calls);
    request = -1;
    states::point();
    assert(!calls);
    player.m_dead = true;
    request = 1;
    states::point();
    assert(!calls);
    player.m_dead = false;
    busy = 1;
    request = 1;
    states::point();
    assert(calls == 1 && slotStamp == -1);
    states::point();
    states::point();
    assert(calls == 2 && slotStamp == 0);
    request = -1;
    states::point();
    assert(calls == 3 && g_Shell.m_crosshair == 1 && g_Shell.field_0x218 == 134);
    assert(g_Shell.field_0x28 == 5 && g_Shell.m_musicVolume == 4);
    busy = 40;
    request = -1;
    for (int i=0; i<60; ++i) states::point();
    assert(calls == 33);
    g_uiGameState = GAMESTATE_LEVEL_DONE;
    request = 1;
    states::point();
    assert(calls == 33);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "game").mkdir()
            (root / "game/bsbifunc.h").touch()
            binary = root / "state"
            subprocess.run(
                ["c++", "-std=c++17", "-I", ROOT / "apple", "-I", root,
                 "-x", "c++", "-", "-o", binary],
                text=True, input=harness, check=True,
            )
            subprocess.run([binary], check=True)


if __name__ == "__main__":
    unittest.main()
