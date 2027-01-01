import sys
import tempfile
import unittest
from pathlib import Path

from native import check_cpp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from benchmark import check_slots
from slot_check import validate as validate_menu
from state_check import validate


class StateTests(unittest.TestCase):
    def test_replay_requires_full_restored_window(self) -> None:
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

    def test_filled_slot_benchmark(self) -> None:
        log = "[step] 36700000 2200 1\n" + "".join(
            f"[states] save {i} result=1 bytes=55 ms=10\n" for i in range(6)
        )
        self.assertEqual(check_slots(log), 330)
        for broken in (log.replace("36700000", "47000000"), log.replace("save 4", "save 0"),
                       log + "[states] load 2 result=1"):
            with self.assertRaises(ValueError):
                check_slots(broken)

    def test_menu_evidence(self) -> None:
        lines = ["[test] retry"]
        for i in "0123452":
            lines.append(f"[states] save {i} result=1")
        for a, b in ((540, 315), (590, 470), (640, 335), (690, 345),
                     (740, 355), (770, 140), (910, 140)):
            lines += ["[states] verify differences=0",
                      f"[slot] visit={a} now={b} pause={int(b != 140)} subtitles=1 stamp=1"]
        lines += [f"[clear] {i} -1" for i in range(6)]
        lines += ["[slot] visit=405 now=405 pause=1 subtitles=0 stamp=1,2,3,4,5,6"]
        log = "\n".join(lines)
        validate_menu(log)
        for broken in (log.replace("now=470", "now=325"),
                       log.replace("subtitles=1", "subtitles=0", 1),
                       log.replace("clear] 5 -1", "clear] 5 0"),
                       log.replace("stamp=1,2", "stamp=1,-1")):
            with self.assertRaises(ValueError):
                validate_menu(broken)

    def test_game_boundary(self) -> None:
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
int request, calls, busy, expectedSlot, slotStamp = -1;
std::string message;
void StateNotice(const char* hint, bool) { message = hint; }
extern "C" bool EnhancedMissionEnabled() { return enhanced; }
extern "C" void FEStateLevel(bool on) { active = on; request = 0; }
extern "C" int FEStateRequest() { int q = request; request = 0; return q; }
extern "C" int FEStateStamp(int) { return slotStamp; }
extern "C" int FEStateTransfer(int slot, bool load) {
    assert(active && slot == expectedSlot);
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
extern "C" bool FEStatePersistent() { return false; }
extern "C" int FEStateCompleted() { return 0; }
extern "C" const char* FEStateMessage(int) { return ""; }
extern "C" void FEStateReindex() {}
extern "C" void FEStateAudioBoundary(bool) {}
extern "C" void FEStateResumeTiming() {}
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
    busy = 0;
    SelectState(-1, false);
    SelectState(6, true);
    states::point();
    assert(calls == 33);
    for (expectedSlot = 1; expectedSlot <= 5; ++expectedSlot) {
        SelectState(expectedSlot, false);
        states::point();
        SelectState(expectedSlot, true);
        states::point();
    }
    assert(calls == 43);
    g_uiGameState = GAMESTATE_LEVEL_DONE;
    request = 1;
    states::point();
    assert(calls == 43);
    g_uiGameState = 0;
    expectedSlot = 2;
    busy = 1;
    states::cold(2);
    assert(calls == 44 && states::pending == -3);
    states::point();
    assert(calls == 45 && message == "State loaded" && !states::pending);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "game").mkdir()
            (root / "game/bsbifunc.h").touch()
            check_cpp(harness, "-I", root)


if __name__ == "__main__":
    unittest.main()
