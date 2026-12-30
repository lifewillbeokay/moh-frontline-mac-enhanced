"""Stage a bottleneck around a live ally in a private Seaside replay.

Requires a prepared disc and a local build. Each pair uses Enhanced controls,
separate temporary cards and the same input. Only the recovery call differs.
"""

import os
import subprocess
import tempfile

from benchmark import measure
from body_benchmark import instrument
from game_probe import build
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify

OUT = ROOT / "companion-tests"

DOOR = r"""
#include "game/box.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>

extern int testTick;

// With the patrol cleared, put the player in a one-metre opening, looking
// towards the northern roamer. Do not modify his script, contacts or AI.
static void StageDoor(CScene& scene) {
    static CVolBox boxes[3];
    static CStaticObject jambs[3];
    static const int count = std::getenv("FE_CLOSED") ? 3 : 2;
    static CSoldierObject* actor;
    auto* p = scene.GetPlayer(0);
    if (testTick == 3740 && actor) {
        for (int i=0; i<count; ++i) scene.Remove(jambs[i]);
        actor = nullptr;
    }
    if (!p || testTick < 3500 || testTick >= 3740) return;
    for (auto* node=scene.m_pFirstAnim; node; node=node->m_pNextAnim) {
        auto* s = node->AsSoldierObject();
        if (!s || !s->m_pScriptObject || !s->m_aiDoodad.m_pFilter) continue;
        auto* ai = s->m_aiDoodad.m_pFilter->m_pAIObject;
        if (!ai || ai->m_status.m_vars[AISTATUS_TEAM] != 1 || s->m_tm.m[3][1] < -85) continue;
        const auto* pos = s->m_tm.m[3];
        if (testTick == 3500) {
            actor = s;
            auto tm = p->m_tm;
            tm.SetPos(CVector3(pos[0]+1.85f,pos[1],pos[2]+.4f));
            p->SetTMLocalToWorld(tm);
            for (int i=0; i<count; ++i) {
                auto& b = boxes[i];
                b.m_axisX = CVector3(1,0,0);
                b.m_axisY = CVector3(0,1,0);
                b.m_axisZ = CVector3(0,0,1);
                b.m_center = CVector3(pos[0]+1.4f,pos[1]+(i ? 1.5f : -1.5f),pos[2]+1);
                b.m_halfSize[0] = .55f;
                b.m_halfSize[1] = b.m_halfSize[2] = 1.f;
                if (i == 2) {
                    // The sphere reaches through this solid panel, but
                    // the player and ally cannot actually see each other.
                    b.m_center = CVector3(pos[0]+.55f,pos[1],pos[2]+1);
                    b.m_halfSize[0] = .10f;
                }
                auto& j = jambs[i];
                j.m_pWorldVolume = j.m_pWorldBound = &b;
                j.m_collisionId = 10;
                j.m_drawEnabled = 0;
                scene.Add(j);
            }
        }
        if (actor != s) continue;
        bool contact = false;
        for (int i=0; i<p->m_contacts.m_size; ++i)
            if (p->m_contacts.m_data[i].m_pOther == s) contact = true;
        fprintf(stderr,"[door] %d %d %.5f %.5f %.5f %.5f %d\n",testTick,
                s->m_pScriptObject->m_uniqueID,p->m_tm.m[3][0],p->m_tm.m[3][1],pos[0],pos[1],contact);
        break;
    }
}
"""

TIME = r"""
    static const bool control = std::getenv("FE_CONTROL") != nullptr;
    auto start = std::chrono::steady_clock::now();
    if (!control) companion::update(*this, dt);
    auto elapsed = std::chrono::steady_clock::now() - start;
    if (testTick >= 3500 && testTick < 3740)
        fprintf(stderr,"[yield] %d %d %lld\n",testTick,companion::recovery.remaining > 0,
                (long long)std::chrono::duration_cast<std::chrono::nanoseconds>(elapsed).count());
"""


def probe(name, source):
    source = instrument(name, source, True)
    if name == "Moh2":
        return replace_once(
            "#include <cstdlib>\n" + source,
            "    ++testTick;\n    dt = 1.0f;",
            """    ++testTick;
    static const bool live = std::getenv("FE_LIVE") != nullptr;
    if (!live || testTick < 3300) dt = 1.0f;""",
        )
    if name == "scene":
        anchor = "void CScene::Update(float dt) {"
        source = replace_once(source, anchor, DOOR + anchor + "\n    StageDoor(*this);")
        return replace_once(source, "    companion::update(*this, dt);", TIME)
    if name == "input":
        return replace_once(
            source,
            "if (t >= 3000 && t < 3015) s_native[dev].held = NATIVE_ACTION_FIRE;",
            "if (t >= 3530 && t < 3740) s_native[dev].held = NATIVE_ACTION_FORWARD;",
        )
    return source


def run(module, name):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FE_", "FRONTLINE_"))}
    log = OUT / (name + ".log")
    with tempfile.TemporaryDirectory(dir=OUT) as card, log.open("w") as stream:
        env.update(
            FRONTLINE_GAME_IMAGE=str(module),
            FRONTLINE_CARD_A=card,
            FRONTLINE_MODE="classic",
            FRONTLINE_RENDERER="modern",
            FRONTLINE_HFR_RATE="60",
            FRONTLINE_MSAA="1",
            FRONTLINE_RESOLUTION="1440",
            FRONTLINE_WIDESCREEN="16:10",
            FRONTLINE_OFFSCREEN_SIZE="2560x1600",
            FRONTLINE_PERF="1",
            FE_SMOKE="1",
            FE_BENCHMARK="1",
            FE_SECOND_STAGE="1",
            FE_COVER="1",
            FE_MISSION="1",
        )
        if name in ("control", "live-control"):
            env["FE_CONTROL"] = "1"
        if name == "closed":
            env["FE_CLOSED"] = "1"
        if name in ("live", "live-control"):
            env["FE_LIVE"] = "1"
        inputs = ",".join(f"{n}:A" for n in range(7, 34, 3))
        subprocess.run(
            [RUNNER, DISC, "102", "-", inputs], env=env, stdout=stream,
            stderr=subprocess.STDOUT, check=True, timeout=180,
        )
    return log.read_text(errors="replace")


def parse(trace):
    door, steps, state, events, times = {}, {}, {}, [], {}
    seconds = None
    for line in trace.splitlines():
        if line.startswith("[step] "):
            seconds = int(line.split()[1]) / 1e6
        elif line.startswith("[door] "):
            _, t, actor, px, py, ax, ay, hit = line.split()
            door[int(t)] = (int(actor), float(px), float(py), float(ax), float(ay), int(hit))
        elif line.startswith("[yield] "):
            _, t, active, ns = line.split()
            steps[int(t)] = (int(active), int(ns))
        elif line.startswith("[state] tick "):
            fields = line.split()
            tick = int(fields[2])
            if seconds is None or len(fields) != 13 or tick in state:
                raise ValueError("Incomplete or duplicate player sample")
            state[tick] = fields[3:]
            times[tick] = seconds
        elif line.startswith("[state] "):
            if int(line.split()[2]) < 3500:
                events.append(line)
    window = set(range(3500, 3740))
    if set(door) != window or set(steps) != window or not window.issubset(state):
        raise ValueError("Incomplete doorway test")
    if len({sample[0] for sample in door.values()}) != 1 or not any(row[-1] for row in door.values()):
        raise ValueError("No continuous actor identity or no contact")
    return door, steps, state, events, times


def validate(control, fixed):
    before, off, original, events, _ = parse(control)
    after, on, updated, replay, _ = parse(fixed)
    active = [t for t in on if on[t][0]]
    if any(item[0] for item in off.values()) or not active:
        raise ValueError("Unexpected recovery activation")
    first = min(active)
    if first < 3574 or not all(after[t][-1] for t in range(first-74, first+1)):
        raise ValueError("Moved without 75 consecutive contacts")
    if not before[3739][-1] or min(row[1] for row in before.values()) < before[3500][3] + 1:
        raise ValueError("Control was able to pass")
    if after[3739][1] >= after[3500][3] - .5 or after[3739][-1]:
        raise ValueError("Player still blocked")
    if abs(after[3739][4] - after[3500][4]) < .4:
        raise ValueError("Companion did not yield")
    if not events or events != replay:
        raise ValueError("Different spawn, damage or removal history")
    for t in range(1, 3740):
        if t not in original or t not in updated:
            raise ValueError(f"Missing state at {t}")
        # Player position may diverge once the companion moves.
        start = 0 if t < first else 3
        if original[t][start:] != updated[t][start:]:
            raise ValueError(f"Different gameplay state at {t}")
        if 3500 <= t < first and before[t] != after[t]:
            raise ValueError(f"Different door approach at {t}")
    passed = next(t for t in after if after[t][1] < after[t][3])
    return {
        "first_step": first,
        "passed": passed,
        "matching_samples": first - 1,
        "matching_events": len(events),
        "player_offsets": [round(d[3739][1] - d[3500][3], 3) for d in (before, after)],
    }


def closed(trace):
    door, samples, _, _, _ = parse(trace)
    if sum(d[-1] for d in door.values()) < 150 or any(v[0] for v in samples.values()):
        raise ValueError("Unexpected behavior at closed door")
    if max(abs(d[4]-door[3500][4]) for d in door.values()) > .12:
        raise ValueError("Ally moved through a closed door")
    print("No recovery through a closed door")


def timing(trace, control=False):
    door, samples, _, _, times = parse(trace)
    active = any(v[0] for v in samples.values())
    if control:
        if active or not door[3739][-1] or door[3739][1] < door[3500][3] + 1:
            raise ValueError("Timing control did not stay blocked")
    elif not active or door[3739][1] >= door[3500][3] - .5:
        raise ValueError("Real-time run did not exercise recovery and passage")
    if "classic=1 scale=3 aa=1 frame=2160x1344" not in trace:
        raise ValueError("Missing 3x widescreen samples")
    result = measure(trace, times[3350], times[3900], 60)
    door_window = measure(trace, times[3500], times[3739], 60)
    print("Control" if control else "Recovery", result)
    print("Doorway only", door_window)
    if not control:
        print("Worst recovery call in ms", max(v[1] for v in samples.values()) / 1e6)
        for label, window in (("full replay window", result), ("doorway", door_window)):
            if window["distinct_fps"] < 59.4 or window["over_50ms"]:
                raise ValueError(f"Missed the 60 Hz target in the {label}")


if __name__ == "__main__":
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build(OUT, ["Moh2", "input", "Soldier_object", "objcreate", "scene"], probe)
    print(validate(run(module, "control"), run(module, "fixed")))
    closed(run(module, "closed"))
    timing(run(module, "live-control"), control=True)
    timing(run(module, "live"))
