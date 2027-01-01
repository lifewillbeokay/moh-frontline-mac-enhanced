"""Run a real bot match and check the campaign handoff with a disposable card."""

import argparse
import os
import re
import subprocess
import tempfile
import time

from game_probe import build, skip_intro
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "bot-check"
# Initial native weapon slots, in the disc's weapon set order.
STARTERS = (30, 8, 24, 20, 6, 7, 14, 16, 30, 33, 29)

SUPPORT = r"""
#include "game/fiber.h"
#include "game/weapon.h"
#include <cmath>
extern "C" bool EnhancedDuelAvailable();
extern "C" void EnhancedRequestDuel();
extern "C" void EnhancedSetDuelBotCount(int);
extern "C" void EnhancedSetDuelArena(int, int);
extern "C" void EnhancedSetDuelCharacter(int, int);
extern "C" void EnhancedSetBotSkill(int, int);
extern "C" int EnhancedBotSkill(int);
extern "C" void EnhancedSetDuelLimits(int, int);
extern "C" void EnhancedSetDuelSplit(bool);
extern "C" bool EnhancedMissionEnabled();
extern bool EnhancedDuelPort();
extern bool EnhancedAtDesk();

static void testDesk() {
    static int wait;
    if (!EnhancedAtDesk() || ++wait != 30) return;
    fprintf(stderr, "[bot-test] desk back=%d available=%d active=%d ports=%d,%d,%d,%d\n",
            g_Shell.field_0x18EC, EnhancedDuelAvailable(), EnhancedDuelPort(),
            g_Shell.m_mpControllerPort[0], g_Shell.m_mpControllerPort[1],
            g_Shell.m_mpControllerPort[2], g_Shell.m_mpControllerPort[3]);
    if (!g_Shell.field_0x18EC && EnhancedMissionEnabled()) {
        const int models[] = {5, 9, 12, 3};
        const int count = atoi(getenv("FE_TEST_BOTS"));
        EnhancedSetDuelBotCount(count);
        EnhancedSetDuelArena(atoi(getenv("FE_TEST_STAGE")), atoi(getenv("FE_TEST_SET")));
        for (int i = 0; i <= count; ++i) {
            EnhancedSetDuelCharacter(i, models[i]);
            if (i) EnhancedSetBotSkill(i, getenv("FE_TEST_STARS")[i - 1] - '1');
        }
        EnhancedSetDuelLimits(10, 5);
        EnhancedRequestDuel();
        return;
    }
    // After the real in-place reboot, or directly from the Classic desk.
    g_FinalSinglePlayerController = 0;
    g_Shell.Set_currentMission(6);
    g_Shell.Set_currentStage(2);
    g_Shell.TurnShellOff();
}

void testPlayer(NativeInput& in, bool playing) {
    static int tick, paused;
    if (!g_bInMultiplayerMode) {
        if (playing && ++tick == 100)
            fprintf(stderr,"[bot-test] campaign %d_%d players=%d active=%d available=%d view=%d\n",
                    g_Shell.Get_currentMission(),g_Shell.Get_currentStage(),g_NumPlayers,
                    EnhancedDuelPort(), EnhancedDuelAvailable(), g_duelSingleView);
        return;
    }
    if (!playing) {
        if (g_Pause.m_paused && ++paused == 50) {
            fprintf(stderr,"[bot-test] resume\n");
            in.pressed = NATIVE_ACTION_PAUSE;
        }
        return;
    }
    if (++tick == 180) in.pressed = NATIVE_ACTION_PAUSE;
    auto* human = g_scene.GetPlayer(0);
    auto* bot = g_scene.GetPlayer(1);
    if (tick == 30 && human && bot) {
        for (int i = 0; i < g_NumPlayers; ++i) {
            auto* p = g_scene.GetPlayer(i);
            auto* w = p->GetCurrentWeapon();
            fprintf(stderr,"[bot-test] start=%d set=%d weapon=%d\n",i,g_Shell.m_mpWeaponSet,
                    w ? w->m_weaponType : -1);
            fprintf(stderr,"[bot-test] port=%d team=%d character=%d body=%d skill=%d\n",
                    p->m_controllerPort, p->m_team, g_Shell.m_players[i].m_character,
                    p->m_pBody != nullptr, i ? EnhancedBotSkill(i) : -1);
        }
        fprintf(stderr,"[bot-test] limits=%d,%d\n", g_Shell.m_mpTimeLimit, g_Shell.field_0x1428);
    }
    if (tick == 50 || tick == 110) EnhancedSetDuelSplit(tick == 50);
    if (tick == 30 || tick == 90 || tick == 150) {
        float ratio = human->m_camera.m_yScale / bot->m_camera.m_yScale;
        fprintf(stderr, "[bot-test] view tick=%d single=%d ratio=%.3f\n",
                tick, g_duelSingleView, ratio);
    }
    if (tick % 30 == 0) {
        auto& a = g_Shell.m_mpStats[0];
        auto& b = g_Shell.m_mpStats[1];
        fprintf(stderr, "[bot-test] tick=%d active=%d xy=%.2f,%.2f shots=%d,%d score=%d,%d dead=%d,%d\n",
                tick, EnhancedDuelPort(), bot->m_tm.m[3][0], bot->m_tm.m[3][1],
                a.m_shotsFired, b.m_shotsFired, a.m_score, b.m_score, human->m_dead, bot->m_dead);
    }
    if (g_NumPlayers > 2) {
        if (tick % 30 == 0) for (int i = 1; i < g_NumPlayers; ++i) {
            auto& s = g_Shell.m_mpStats[i];
            auto* p = g_scene.GetPlayer(i)->m_tm.m[3];
            fprintf(stderr,"[bot-test] bot=%d pos=%.2f,%.2f shots=%d score=%d kills=%d,%d,%d,%d\n",
                    i,p[0],p[1],s.m_shotsFired,s.m_score,s.m_killedPlayer[0],s.m_killedPlayer[1],
                    s.m_killedPlayer[2],s.m_killedPlayer[3]);
        }
        return; // Leave the human idle. All shots must come from bots.
    }
    // Drive only player one. Win a frag with ordinary mouse and trigger
    // input, then stand still so the other player can win the round.
    if (g_Shell.m_mpStats[0].m_score || bot->m_dead || human->m_dead) return;
    CVector3 eye;
    human->m_camera.GetPosition(eye);
    auto* p = bot->m_tm.m[3];
    CVector3 aim(p[0],p[1],p[2]+.82f);
    const float x = aim.x-eye.x, y = aim.y-eye.y;
    auto* r = human->m_tm.m[0];
    auto* f = human->m_tm.m[1];
    in.lookRight = atan2f(x*r[0]+y*r[1],x*f[0]+y*f[1]);
    in.lookUp = atan2f(aim.z-eye.z,hypotf(x,y)) + human->m_pitch;
    CCollision check;
    auto* world = g_scene.m_world->GetWorldBoundingVolume((ISceneNode::EVolumeType)0);
    if (world->TestCollision(CVolFiber(eye,aim), check, false) == CLSN_NONE)
        in.held |= NATIVE_ACTION_FIRE;
}
"""


def instrument(name, source):
    if name == "input":
        anchor = "        NativeTakeInput(dev, dev == 0 && Playing(), &s_native[dev]);"
        return replace_once(source, anchor, anchor + """
        extern void testPlayer(NativeInput&, bool);
        if (dev == 0 && (g_uiGameState & GAMESTATE_IN_LEVEL)) testPlayer(s_native[0], Playing());""")
    source = skip_intro(source)
    source = replace_once(source, "int main() {", SUPPORT + "\nint main() {")
    anchor = "        EnhancedDuelMenu();"
    source = replace_once(source, anchor, "        testDesk();\n" + anchor)
    anchor = "    g_Shell.LoadData();"
    source = replace_once(source, anchor, anchor + r"""
    if (g_Shell.field_0x18EC)
        fprintf(stderr,"[bot-test] restored %08x valid=%d\n",g_Shell.m_crc,g_Shell.CheckDataCRC(NULL,0,0));""")
    anchor = "    LoadTheGame();"
    source = replace_once(source, anchor, anchor + r"""
    if (EnhancedDuelPort())
        fprintf(stderr,"[bot-test] match %d_%d players=%d saved=%08x\n",
                g_Shell.m_mpMission,g_Shell.m_mpStage,g_NumPlayers,g_Shell.m_crc);""")
    anchor = "    Gameloop_Shutdown();"
    return replace_once(source, anchor, r"""
    if (g_bInMultiplayerMode) {
        for (int i = 0; i < g_NumPlayers; ++i) {
            const auto& s = g_Shell.m_mpStats[i];
            fprintf(stderr,"[bot-test] result=%d score=%d shots=%d kills=%d,%d,%d,%d\n",i,s.m_score,
                    s.m_shotsFired,s.m_killedPlayer[0],s.m_killedPlayer[1],s.m_killedPlayer[2],s.m_killedPlayer[3]);
        }
    }
""" + anchor)


def arena_active(trace, stage, weapons):
    """Check an opening with neutral human input and real combat between bots."""
    if f"match 7_{stage} players=4 " not in trace or "active=0 xy=" in trace:
        return False
    for i in range(4):
        if f"start={i} set={weapons} weapon={STARTERS[weapons - 1]}\n" not in trace:
            return False
    shots = set()
    kills = 0
    for i in range(1, 4):
        rows = re.findall(rf"bot={i} pos=(\S+) shots=(\d+) score=-?\d+ kills=([\d,]+)", trace)
        if len({pos for pos, _, _ in rows}) < 5:
            return False
        _, fired, victims = rows[-1]
        if int(fired):
            shots.add(i)
        kills += sum(int(n) for j, n in enumerate(victims.split(",")) if j and j != i)
    return len(shots) >= 2 and kills > 0


def validate(trace, enhanced, count, stage, weapons, stars):
    if "[bot-test] campaign 6_2 players=1 active=0 available=0 view=0" not in trace:
        raise ValueError("Missing single-player control")
    if not enhanced:
        if "[bot-test] desk back=0 available=0 active=0" not in trace or "[bot-test] match" in trace:
            raise ValueError("Unexpected bot option in Classic")
        return
    saved = re.search(rf"match 7_{stage} players={count + 1} saved=(\w+)", trace)
    if not saved or f"restored {saved[1]} valid=1" not in trace:
        raise ValueError("Pre-match shell was not restored")
    views = re.findall(r"\[bot-test\] view tick=(\d+) single=(\d) ratio=([\d.]+)", trace)
    if [(tick, single) for tick, single, _ in views] != [("30", "1"), ("90", "0"), ("150", "1")]:
        raise ValueError("Did not switch from single view to split screen and back")
    for _, single, ratio in views:
        if not (2 <= float(ratio) < 3 if count == 1 and single == "1" else float(ratio) == 1):
            raise ValueError("Incorrect vertical field of view")
    for event in ("desk back=0 available=1 active=0", "limits=10,5", "resume",
                  "desk back=1 available=1 active=0 ports=-1,-1,-1,-1"):
        if "[bot-test] " + event not in trace:
            raise ValueError(f"Missing duel event {event}")
    for i, model in enumerate([5, 9, 12, 3][:count + 1]):
        if f"start={i} set={weapons} weapon={STARTERS[weapons - 1]}\n" not in trace:
            raise ValueError(f"Incorrect starting weapon in slot {i}")
        skill = -1 if i == 0 else stars[i - 1] - 1
        if f"port={i} team={i} character={model} body=1 skill={skill}" not in trace:
            raise ValueError(f"Wrong player setup in slot {i}")
    results = re.findall(r"result=(\d) score=(-?\d+) shots=(\d+) kills=([\d,]+)", trace)
    if [int(r[0]) for r in results] != list(range(count + 1)) or max(int(r[1]) for r in results) != 5:
        raise ValueError("Missing free-for-all finish")
    if count > 1:
        rivals = 0
        for i, (_, score, shots, kills) in enumerate(results[1:], 1):
            victims = list(map(int, kills.split(",")))
            if sum(victims) - 2 * victims[i] != int(score):
                raise ValueError(f"Incorrect kill credit for bot {i}")
            rivals += sum(victims[1:]) - victims[i]
            if not int(shots) or len(set(re.findall(rf"bot={i} pos=(\S+)", trace))) < 10:
                raise ValueError(f"Missing movement or shots from bot {i}")
        if not rivals or int(results[0][2]):
            raise ValueError("Expected bot-on-bot kills with idle human")
        print(f"{rivals} bot-on-bot kills", flush=True)
        return
    if [int(r[1]) for r in results] != [1, 5]:
        raise ValueError("Missing duel finish")
    positions = set(re.findall(r"active=1 xy=(\S+)", trace))
    if len(positions) < 10 or "active=0 xy=" in trace:
        raise ValueError("Bot failed to move or lost its port")
    if not re.search(r"shots=[1-9]\d*,[1-9]\d*", trace):
        raise ValueError("Missing gunfire from one or both players")
    for death in ("dead=0,1", "dead=1,0"):
        if "dead=0,0" not in trace.partition(death)[2]:
            raise ValueError(f"Missing death or respawn after {death}")


def run(module, enhanced, count, stage=1, weapons=4, opening=False, stars=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FE_", "FRONTLINE_"))}
    label = ("duel" if count == 1 else f"ffa-{count}") if enhanced else "classic"
    if enhanced:
        label += f"-7_{stage}-set{weapons}"
        if stars is not None:
            label += "-stars" + "".join(map(str, stars))
        else:
            stars = [2] if count == 1 else list(range(1, count + 1))
    log = OUT / (label + ".log")
    with tempfile.TemporaryDirectory(dir=OUT) as card, log.open("w") as stream:
        env.update(FRONTLINE_CARD_A=card, FRONTLINE_GAME_IMAGE=str(module), FE_SMOKE="1",
                   FRONTLINE_MODE="classic", FRONTLINE_RENDERER="modern" if enhanced else "gx",
                   FRONTLINE_RESOLUTION="480")
        if enhanced:
            env["FE_MISSION"] = "1"
            env["FE_TEST_BOTS"] = str(count)
            env["FE_TEST_STARS"] = "".join(map(str, stars))
            env["FE_TEST_STAGE"] = str(stage)
            env["FE_TEST_SET"] = str(weapons)
        seconds = 100 if opening else 330 if enhanced else 15
        with subprocess.Popen([RUNNER, DISC, str(seconds), "-", ""], env=env,
                              stdout=stream, stderr=subprocess.STDOUT) as proc:
            try:
                deadline = time.monotonic() + 3 * seconds + 20
                while proc.poll() is None:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"{label} timed out")
                    time.sleep(1)
                    trace = log.read_text(errors="replace")
                    if "[bot-test] campaign" in trace or (opening and arena_active(trace, stage, weapons)):
                        break
            finally:
                if proc.poll() is None:
                    proc.kill()
        if os.listdir(card):
            raise ValueError("Unexpected card write")
    trace = log.read_text(errors="replace")
    if opening:
        if not arena_active(trace, stage, weapons):
            raise ValueError(f"Missing spawn, movement or combat in {log}")
    else:
        validate(trace, enhanced, count, stage, weapons, stars)
    print(label, "passed", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bots", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--stage", type=int, choices=range(1, 9), default=1)
    parser.add_argument("--weapons", type=int, choices=range(1, 12), default=4)
    parser.add_argument("--stars", type=int, choices=range(1, 5), nargs="+", help="One star rating per bot")
    parser.add_argument("--arenas", action="store_true", help="Check all map and set openings with three bots")
    args = parser.parse_args()
    if args.stars and len(args.stars) != (3 if args.arenas else args.bots):
        parser.error("Supply one star rating per bot")
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build(OUT, ("input", "Moh2"), instrument)
    run(module, False, args.bots)
    if args.arenas:
        for weapons, stage in enumerate((1, 3, 2, 5, 4, 8, 6, 7, 1, 1, 1), 1):
            run(module, True, 3, stage, weapons, opening=True, stars=args.stars)
    else:
        run(module, True, args.bots, args.stage, args.weapons, stars=args.stars)


if __name__ == "__main__":
    main()
