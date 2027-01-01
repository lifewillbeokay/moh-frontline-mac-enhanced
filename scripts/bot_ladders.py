"""Route bots up and down each ladder and through multilevel walking routes."""

import concurrent.futures
import os
import subprocess
import tempfile
import time

from game_probe import build, skip_intro
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "bot-check" / "floors"
# Each tuple assigns up to three different routes to the bot ports.
# Separate the nearby Port Authority starts to avoid overlapping players.
CASES = [(2, (1, 2, 3)), (2, (4, 5, 8)), (2, (6, 7, 9)), (2, (10, 11)),
         (3, (1, 2, 3)), (6, (1, 2)), (7, (1, 2)), (8, (1, 2, 3)),
         (4, (1, 2, 3)), (5, (1, 2))]

FIXTURE = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "BotLadder.hpp"
namespace {
struct Endpoint { duel::Point point; float z; };
struct Walk { Endpoint start, finish; };
const Walk paths[] = {
    {{{-185.27f,48.8f},0}, {{-178.77f,45.3f},2.72f}},
    {{{-220.27f,67.3f},0}, {{-220.77f,74.3f},0}},
    {{{-169.27f,31.3f},0}, {{-179.27f,48.8f},0}},
    {{{-46.95f,-24.5f},-5.28f}, {{-56.95f,-45.5f},-1.92f}},
    {{{-21.95f,-55},-5.27f}, {{-17.95f,-36},-1.92f}}
};
int routeNumber(int port) {
    char key[] = "FE_ROUTE0";
    key[8] += port;
    return atoi(getenv(key));
}
const Walk* walkingRoute(int stage, int port) {
    if (stage != 4 && stage != 5) return nullptr;
    return &paths[(stage == 4 ? 0 : 3) + port - 1];
}
}
"""

# Override the initial spawn, then restore the trigger before graph construction.
START = r"""
        auto* p = start->m_data->m_position;
        float old[] = {p[0],p[1],p[2]};
        if (player) {
            int stage = g_Shell.m_mpStage;
            if (auto* path = walkingRoute(stage, player)) {
                p[0] = path->start.point.x;
                p[1] = path->start.point.y;
                p[2] = path->start.z + .63f;
            } else {
                int ordinal = 0;
                for (int i = 0; i < g_pNumTriggers; ++i) {
                    auto* d = g_pTriggerObjects[i].m_data;
                    if (!d || d->m_type != 5 || d->field_0x48 != 0x2070A66D) continue;
                    if (++ordinal != routeNumber(player)) continue;
                    auto offset = duel::Ladder::approach(stage,ordinal).bottom;
                    int16_t shape[4];
                    std::memcpy(shape, d->unk_0x2C, sizeof(shape));
                    p[0] = d->m_position[0] + offset.x;
                    p[1] = d->m_position[1] + offset.y;
                    p[2] = d->m_position[2] + shape[3] / 16.f + 1.5f;
                    break;
                }
            }
        }
"""

# Give a destination instead of a combat target. The normal route search,
# steering, ladder controls, collision and player movement all remain live.
ROUTE = r"""
    static int leg[4];
    static bool attached[4];
    static float wait[4];
    if (leg[port] == 2 || brain.clock < wait[port]) return;
    auto& path = *agent.route;
    auto* walk = walkingRoute(g_Shell.m_mpStage,port);
    int number = routeNumber(port);
    bool goingUp = leg[port] == 0;
    Endpoint dest;
    if (walk) {
        dest = goingUp ? walk->finish : walk->start;
    } else {
        if (number > arena->ladderCount) return;
        const auto& l = arena->ladders[number-1];
        dest = {path.point(l.node[goingUp]), l.floor[goingUp]};
        // Require attachment in mid-shaft. A fall to the right floor fails.
        if (bot->m_climbing && l.near(pos,b[2]) && agent.ride.to == goingUp &&
            b[2] > l.floor[0] + 1.5f && b[2] < l.floor[1] - .8f) attached[port] = true;
    }
    if (agent.ride.phase == Ride::Idle && bot->m_onGround && !bot->m_climbing &&
        (walk || attached[port]) && fabsf(b[2] - .4f - dest.z) < .8f &&
        (pos - dest.point).length() < (walk ? .75f : 2.5f)) {
        fprintf(stderr,"[floor] port=%d leg=%d attached=%d z=%.2f time=%.2f\n",
                port,++leg[port],attached[port],b[2],brain.clock);
        attached[port] = false;
        path.resetGoal();
        wait[port] = brain.clock + (walk ? 0 : 3.2f);
        return;
    }
"""


def instrument(name, source):
    if name == "Moh2":
        source = skip_intro(source)
        source = replace_once(source, "int main() {", """
extern "C" bool EnhancedDuelAvailable();
extern "C" void EnhancedRequestDuel();
extern "C" void EnhancedSetDuelArena(int,int);
extern "C" void EnhancedSetDuelBotCount(int);
int main() {""")
        anchor = "        EnhancedDuelMenu();"
        return replace_once(source, anchor, """
        if (EnhancedDuelAvailable()) {
            EnhancedSetDuelArena(atoi(getenv("FE_ARENA")),4);
            EnhancedSetDuelBotCount(atoi(getenv("FE_COUNT")));
            EnhancedRequestDuel();
        }
""" + anchor)
    if name == "propdat":
        anchor = "        CreateObject(start, 0xFFFF, ADDR_TO_PTR(void, player));"
        return FIXTURE + replace_once(source, anchor, START + anchor + """
        std::memcpy(p, old, sizeof(old));""")
    header = (ROOT / "src/FrontlineDecompiled/src/game/BotScene.hpp").read_text()
    anchor = "    brain.clock += dt;"
    header = replace_once(header, anchor, anchor + ROUTE)
    header = replace_once(header, "offset < g_NumPlayers", "offset < 1")
    header = replace_once(header, "        brain.seek(*streets, pos, starts, numStarts, dt, visible, radarOn, target);",
                          """    {
        brain.target = dest.point;
        path.seenZ = dest.z;
        path.seenUntil = brain.clock + 1;
        if (!path.goal || brain.sampleIn <= 0) {
            path.route(brain.target);
            brain.sampleIn = .75f;
        }
        brain.sampleIn -= dt;
    }""")
    return FIXTURE + replace_once(source, '#include "BotScene.hpp"', header)


def run(module, stage, routes):
    label = f"7_{stage}-" + "-".join(map(str, routes))
    log = OUT / (label + ".log")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FE_", "FRONTLINE_"))}
    with tempfile.TemporaryDirectory(dir=OUT) as card, log.open("w") as stream:
        env.update(FRONTLINE_CARD_A=card, FRONTLINE_GAME_IMAGE=str(module), FE_SMOKE="1", FE_MISSION="1",
                   FRONTLINE_MODE="classic", FRONTLINE_RENDERER="modern", FRONTLINE_RESOLUTION="480",
                   FE_ARENA=str(stage), FE_COUNT=str(len(routes)))
        for port, number in enumerate(routes, 1):
            env[f"FE_ROUTE{port}"] = str(number)
        with subprocess.Popen([RUNNER, DISC, "55" if stage in (4, 5) else "32", "-", ""],
                              env=env, stdout=stream, stderr=subprocess.STDOUT) as proc:
            try:
                deadline = time.monotonic() + 180
                while proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(.5)
                    if log.read_text(errors="replace").count(" leg=2 ") == len(routes):
                        break
            finally:
                if proc.poll() is None:
                    proc.kill()
        if os.listdir(card):
            raise ValueError("Unexpected card write")
    text = log.read_text(errors="replace")
    for port in range(1, len(routes) + 1):
        for leg in (1, 2):
            if f"[floor] port={port} leg={leg} attached={int(stage not in (4, 5))}" not in text:
                raise ValueError(f"Missing port {port} leg {leg} in {log}")
    print(label, "passed", flush=True)


if __name__ == "__main__":
    verify(DISC)
    OUT.mkdir(exist_ok=True, parents=True)
    module = build(OUT, ("scene", "propdat", "Moh2"), instrument)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        results = [pool.submit(run, module, stage, routes) for stage, routes in CASES]
        for result in results:
            result.result()
