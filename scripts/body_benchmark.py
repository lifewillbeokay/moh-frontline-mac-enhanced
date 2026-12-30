"""Build a private test module and exercise the production body renderer.

No injected hits or timing overrides in either app or the normal game image.
Use --fixed only to compare gameplay at equal update numbers. Performance
measurements must use the normal clock.
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import tempfile
from pathlib import Path

from benchmark import measure, percentile
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER, campaign_inputs, validate_filter
from verify import verify

OUT = ROOT / "body-tests"
MAC = ROOT / "mac"
STATE = re.compile(r"^\[state\] (.+)$", re.MULTILINE)
COUNTS = re.compile(
    r"\[body\] frames=(\d+) reserved=(\d+) retained=(\d+) draws=(\d+) count=(\d+) peak=(\d+)"
)

# Use the actual bullet event. Let the game's script decide whether this is
# fatal, when to drop loot and weapons, and whether to remove the actor.
PROBE = r"""
#include <stdio.h>
extern int testTick;
struct TestTarget {
    CSoldierObject* actor;
    int lastDraw;
    bool fired;
};
static TestTarget targets[32];
static int lastHit;
static bool haveFocus;
float testFocus[3];

static TestTarget* target(CSoldierObject* s) {
    for (auto& t : targets) if (t.actor == s) return &t;
    return NULL;
}
void TestRelease(CSoldierObject* s) {
    if (auto* t = target(s)) *t = {};
}
static void TestVisible(CSoldierObject* s) {
    auto* f = s->m_aiDoodad.m_pFilter;
    if (!s->m_pScriptObject || !f || !f->m_pAIObject || f->m_pAIObject->m_status.m_vars[5] != 2)
        return;
    auto* t = target(s);
    if (!t) for (auto& free : targets) if (!free.actor) { t = &free; break; }
    if (t) { t->actor = s; t->lastDraw = testTick; }
}
static void TestHit(CSoldierObject* s) {
    auto* t = target(s);
    if (!t || t->fired || t->lastDraw+1 != testTick || s->m_fading ||
        testTick-lastHit < 250 || !g_scene.GetPlayer(0) || !s->m_pScriptObject) return;
    t->fired = true;
    lastHit = testTick;
    auto* e = (BS_STRUCT_HitByBulletInfo_struct*)BSEventGetEventMemoryBlock(sizeof(BS_STRUCT_HitByBulletInfo_struct));
    e->m_firedBy = g_scene.GetPlayer(0)->GetScriptObject();
    e->m_damage = 1000; e->m_side = 0; e->m_bulletType = 1; e->m_location = 9; e->m_burstHit = 1;
    bool ok = BSObjectTriggerEvent(s->m_pScriptObject,0x2B,e,NULL,false);
    fprintf(stderr,"[state] hit %d %d\n",testTick,ok);
}
void TestActor(const char* event, CSoldierObject* s) {
    auto* f = s->m_aiDoodad.m_pFilter;
    auto* ai = f ? f->m_pAIObject : NULL;
    if (!ai) return;
    auto* v = ai->m_status.m_vars;
    if (!haveFocus && v[5] == 2 && v[13] == 15 && v[0] == 0 && event[0] == 'f') {
        for (int i=0; i<3; ++i) testFocus[i] = s->m_tm.m[3][i];
        haveFocus = true;
    }
    fprintf(stderr,"[state] %s %d %d %d %d %d %.6f %.6f\n",
            event,testTick,v[5],v[13],v[0],(int)s->GetCollisionId(),s->m_fadeTime,s->m_fadeDuration);
}
"""

PLAYER = r"""
#include "game/objcreate.h"
#include "game/bsobject.h"
#include "game/BSGO_Basic.h"
#include "game/weapon.h"
int testTick;
static void TestPlayer() {
    auto* p = g_scene.GetPlayer(0);
    if (!p || !p->m_pScriptObject || !p->m_pScriptObject->m_gameObject) return;
    auto* hp = (int*)p->m_pScriptObject->m_gameObject->GetScriptData();
    int clip = 0, reserve = 0;
    for (auto* slot : p->m_weapons) if (slot && slot->m_pWeapon) {
        clip += slot->m_pWeapon->m_clipAmmo;
        reserve += slot->m_pWeapon->m_reserveAmmo;
    }
    unsigned flags = 0;
    for (int i=0; i<32 && i<theObjectiveList.m_count; ++i)
        if (GetObjectiveStatus(i+1)) flags |= 1u<<i;
    fprintf(stderr,"[state] tick %d %a %a %a %d %d %d %d %d %d %x\n",
            testTick,p->m_tm.m[3][0],p->m_tm.m[3][1],p->m_tm.m[3][2],
            hp ? *hp : -1,p->m_curWeapon,clip,reserve,g_numActiveSoldiers,g_iNumberOfEnemiesSpawned,flags);
}
"""

FIXED_INPUT = r"""
        extern int testTick;
        if (dev == 0 && testTick > 0) {
            int t = testTick;
            s_native[dev] = {};
            if ((t >= 750 && t < 930) || (t >= 1170 && t < 1350) ||
                (t >= 1650 && t < 1830) || (t >= 1974 && t < 2214))
                s_native[dev].held = NATIVE_ACTION_FORWARD;
            if (t >= 1860 && t < 1954) s_native[dev].lookRight = -1.57f/94;
            if (t >= 3000 && t < 3015) s_native[dev].held = NATIVE_ACTION_FIRE;
        }
"""


# Inspect the first death from two street angles, avoiding the wall behind it.
# Install this camera in the private module only, after the parity window.
CLOSEUP = r"""
        extern float testFocus[3];
        CCamera* camera = g_scene.m_camera;
        if (testTick > 3500 && testTick <= 4100 && camera) {
            const float dx = testTick > 3800 ? 0.f : 1.f;
            const float dy = dx-1.f;
            camera->SetBasis(CVector3(-dy,dx,0), CVector3(-0.6f*dx,-0.6f*dy,-0.8f),
                             CVector3(-0.8f*dx,-0.8f*dy,0.6f));
            camera->SetPosition(CVector3(testFocus[0]+1.8f*dx,testFocus[1]+1.8f*dy,testFocus[2]+2.4f));
            camera->UpdateWorldToCamera();
            camera->m_worldToClip.Multiply(camera->m_worldToCamera,camera->m_projection);
        }
"""


def instrument(name, source, fixed, closeup=False):
    def edit(anchor, replacement):
        nonlocal source
        source = replace_once(source, anchor, replacement)

    def after(anchor, extra):
        edit(anchor, anchor + "\n" + extra)

    if name == "Moh2":
        edit("g_Shell.Set_currentMission(6);", "g_Shell.Set_currentMission(1);")
        edit("g_Shell.Set_currentStage(2);", "g_Shell.Set_currentStage(1);")
        anchor = "static void GameLoop() {\n    float dt = GetFrameDelta();"
        edit(
            anchor,
            PLAYER
            + "\n"
            + anchor
            + "\n    ++testTick;"
            + ("\n    dt = 1.0f;" if fixed else ""),
        )
        if closeup:
            anchor = "    } else {\n        g_scene.Draw(g_viewport, g_screen, theRenderList, g_fog);"
            edit(anchor, "    } else {" + CLOSEUP + anchor.split("{", 1)[1])
        if fixed:
            edit("MathFunSRandom(OSGetTick());", "MathFunSRandom(12345);")
        after("            g_scene.Update(dt);", "            TestPlayer();")
    elif name == "input":
        after(
            "        NativeTakeInput(dev, dev == 0 && Playing(), &s_native[dev]);",
            FIXED_INPUT,
        )
    elif name == "renderlist":
        # Time finalizing captures, selection and Metal command encoding on
        # the calling thread. No GPU wait. Logging is outside the interval.
        source = "#include <chrono>\n#include <stdio.h>\n" + source
        edit(
            "FEBodyFinish();",
            r"""{
            using Clock = std::chrono::steady_clock;
            auto start = Clock::now();
            FEBodyFinish();
            auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start);
            fprintf(stderr, "[body-ns] %lld\n", (long long)ns.count());
        }""",
        )
    elif name == "Soldier_object":
        anchor = "void CSoldierObject::FadeOut(float duration) {"
        edit(anchor, PROBE + "\n" + anchor)
        after("    m_fadeDuration = duration;", '    TestActor("fade",this);')
        after(
            "    m_anim.BindTexture(m_pBodyTexture, m_bodyTexturePart);",
            "    TestVisible(this);",
        )
        after("            m_fadeDropped = 1;", '            TestActor("weapon",this);')
        after("int CSoldierObject::BeginUpdate(float dt) {", "    TestHit(this);")
    elif name == "objcreate":
        source = (
            "class CSoldierObject;\nvoid TestActor(const char*,CSoldierObject*);\n"
            "void TestRelease(CSoldierObject*);\n" + source
        )
        after("    ArmSoldier(soldier);", '    TestActor("spawn",soldier);')
        after(
            "void BSGO_Soldier::Destroy() {",
            '    TestActor("destroy",m_soldier);\n    TestRelease(m_soldier);',
        )
    return source


def build_probe(fixed, closeup=False):
    commands = subprocess.check_output(
        ["ninja", "-C", MAC, "-t", "commands", "game/FrontlineGame.so"], text=True
    ).splitlines()
    link = shlex.split(commands[-1].split(" && ")[1])
    suffix = "closeup" if closeup else ("fixed" if fixed else "live")
    module = OUT / (suffix + ".so")
    link[link.index("-o") + 1] = str(module)
    names = ["Soldier_object", "objcreate", "Moh2", "input" if fixed else "renderlist"]
    for name in names:
        cmd = shlex.split(
            next(c for c in commands if c.endswith("/src/game/" + name + ".cpp"))
        )
        original = Path(cmd[-1])
        probe = OUT / (name + "-" + suffix + ".cpp")
        probe.write_text(instrument(name, original.read_text(), fixed, closeup))
        obj = str(probe) + ".o"
        link[link.index(cmd[cmd.index("-o") + 1])] = obj
        subprocess.run(
            cmd[: cmd.index("-MD")] + ["-I", original.parent, "-o", obj, "-c", probe],
            cwd=MAC,
            check=True,
        )
    subprocess.run(link, cwd=MAC, check=True)
    subprocess.run(["codesign", "-s", "-", "--force", module], check=True)
    return module


def run(module, fixed, mode, seconds, scale, dump, stationary=False, anisotropy=1):
    log = OUT / f"{module.stem}-{mode}-{scale}.log"
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))
    }
    inputs = campaign_inputs()
    if stationary or mode == "sweep":
        # Keep the viewpoint still after the approach. A different stream
        # request or visibility set would swamp the cost of the extra draws.
        inputs = inputs.split(",85:", 1)[0]
    if fixed:
        inputs = ",".join(f"{n}:A" for n in range(7, 34, 3))
    else:
        inputs += ",46:@FORWARD+3,53:@FORWARD+3,61:@FORWARD+3,64.5:@LOOKLEFT+1.57,66.4:@FORWARD+4"
    with tempfile.TemporaryDirectory(dir=OUT) as card, log.open("w") as stream:
        env.update(
            FRONTLINE_GAME_IMAGE=str(module),
            FRONTLINE_CARD_A=card,
            FRONTLINE_MODE="classic",
            FRONTLINE_RENDERER="modern",
            FRONTLINE_HFR_RATE="60",
            FRONTLINE_MSAA="1",
            FRONTLINE_RESOLUTION=str(480 * scale),
            FRONTLINE_WIDESCREEN="16:10",
            FRONTLINE_OFFSCREEN_SIZE="2560x1600",
            FRONTLINE_PERF="1",
            FE_SMOKE="1",
            FE_BENCHMARK="1",
            FE_SECOND_STAGE="1",
            FE_COVER="1",
            FE_ANISOTROPY=str(anisotropy),
            FE_BODIES=str(int(mode != "off")),
        )
        if mode == "sweep":
            env["FE_TEST_CROWD"] = "-2"
        if mode.isdigit():
            env["FE_TEST_CROWD"] = mode
        if dump:
            log.with_suffix("").mkdir(exist_ok=True)
        subprocess.run(
            [RUNNER, DISC, str(seconds), log.with_suffix("") if dump else "-", inputs],
            stdout=stream,
            stderr=subprocess.STDOUT,
            env=env,
            timeout=seconds + 80,
            check=True,
        )
    return log.read_text(errors="replace")


def check_run(trace, mode, scale):
    expected = int(mode != "off")
    if f"[body] active={expected} " not in trace:
        raise ValueError("Missing feature gate")
    if f"classic=1 scale={scale} aa=1 frame={720 * scale}x{448 * scale}" not in trace:
        raise ValueError("Wrong game rules or image size")
    if "[state] hit " not in trace or not re.search(
        r"\[state\] destroy \d+ 2 15 0 ", trace
    ):
        raise ValueError("No completed enemy death")
    counts = [tuple(map(int, row)) for row in COUNTS.findall(trace)]
    if mode == "off":
        if counts or "[body] reserved " in trace or "[body] kept=" in trace:
            raise ValueError("Inactive mode kept bodies")
        return
    if not counts or counts[-1][2] < 1 or not re.search(r"mask=[37] parts=", trace):
        raise ValueError("No complete pose after unlink")
    if counts[-1][-1] > 16 or (mode != "0" and counts[-1][3] < 60):
        raise ValueError("Missing or excessive body draws")
    if mode.isdigit() and counts[-1][-1] != int(mode):
        raise ValueError("Crowd size mismatch")


def compare_gameplay(off, on, ticks=3500):
    def sequence(log):
        rows = [row for row in STATE.findall(log) if int(row.split()[1]) <= ticks]
        steps = [int(row.split()[1]) for row in rows if row.startswith("tick ")]
        if steps != list(range(1, ticks + 1)):
            raise ValueError("Incomplete fixed-step replay")
        return rows

    a, b = sequence(off), sequence(on)
    if a != b:
        for x, y in zip(a, b):
            if x != y:
                raise ValueError(f"Gameplay mismatch at {x!r} vs {y!r}")
        raise ValueError("Gameplay event counts differ")
    return {"identical_updates": ticks, "identical_events": len(a) - ticks}


def check_closeup(off, on, off_dir, on_dir, scale):
    """Compare a stationary view after the first actor's factory release."""

    def snapshot(trace, folder):
        tick = 0
        for line in trace.splitlines():
            if line.startswith("[state] tick "):
                tick = int(line.split()[2])
            if 3600 <= tick <= 3750 and (m := re.match(r"\[headless\] (\d+) s:", line)):
                frame = folder / f"frame{int(m[1]):03d}.ppm"
                data = frame.read_bytes()
                fmt, dimensions, depth, pixels = data.split(b"\n", 3)
                if (fmt, dimensions, depth) != (
                    b"P6",
                    f"{720 * scale} {448 * scale}".encode(),
                    b"255",
                ):
                    raise ValueError("Unexpected test image format")
                if len(pixels) != 720 * 448 * scale * scale * 3:
                    raise ValueError("Incomplete closeup")
                return frame.name, pixels
        raise ValueError("No close-up frame in the expected interval")

    before, a = snapshot(off, off_dir)
    after, b = snapshot(on, on_dir)
    changed = 0
    for n in range(0, len(a), 3):
        if a[n : n + 3] == b[n : n + 3]:
            continue
        y, x = divmod(n // 3, 720 * scale)
        if not (100 * scale <= x < 460 * scale and 130 * scale <= y < 436 * scale):
            raise ValueError(
                f"Unexpected pixel change outside the first body at {x},{y}"
            )
        changed += 1
    if changed < 5000 * scale * scale:
        raise ValueError("Missing body in the closeup")
    return {"before": before, "after": after, "changed_pixels": changed}


def sweep(trace):
    windows = []
    samples = []
    costs = []
    steps = []
    now = 0
    for line in trace.splitlines():
        if line.startswith(("[show] ", "[step] ")):
            now = int(line.split()[1]) / 1e6
            if line.startswith("[step] "):
                steps.append(now)
        elif line.startswith("[body-ns] "):
            costs.append((now, int(line.split()[1]) / 1e6))
        elif m := COUNTS.match(line):
            samples.append((now, int(m[5])))
    for index, size in enumerate((0, 1, 8, 16, 16, 8, 1, 0)):
        # One second of settling at each end, leaving six full seconds.
        start = 89 + 8 * index
        stop = start + 6
        counts = [count for t, count in samples if start <= t < stop]
        if len(counts) < 4 or any(count != size for count in counts):
            raise ValueError(f"Incomplete crowd coverage at {start}s")
        times = [ms for t, ms in costs if start <= t < stop]
        # A submission can cross a boundary between its step and its log.
        updates = sum(start <= t < stop for t in steps)
        if not times or abs(len(times) - updates) > 2:
            raise ValueError(f"Missing submission timings at {start}s")
        windows.append(
            {
                "bodies": size,
                "submit_median_ms": round(percentile(times, 50), 4),
                "submit_p99_ms": round(percentile(times, 99), 4),
                **measure(trace, start, stop, 60),
            }
        )
    return {
        "full_run": measure(trace, 88, 152, 60),
        "sixteen_bodies": measure(trace, 112, 128, 60),
        "windows": windows,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixed", action="store_true")
    p.add_argument(
        "--modes",
        nargs="+",
        choices=["off", "on", "0", "1", "8", "16", "sweep"],
        default=["off", "on"],
    )
    p.add_argument("--seconds", type=int, default=115)
    p.add_argument("--scale", type=int, choices=[1, 3], default=3)
    p.add_argument("--anisotropy", type=int, choices=(1, 2, 4, 8, 16), default=1)
    p.add_argument(
        "--dump", action="store_true", help="Private visual check only, affects timing"
    )
    p.add_argument(
        "--closeup",
        action="store_true",
        help="Move the camera after update 3500 for visual inspection",
    )
    args = p.parse_args()
    if args.closeup and not (args.dump and args.fixed and args.seconds >= 108):
        p.error("Use --closeup with --fixed --dump --seconds 108 or longer")
    if "sweep" in args.modes and (args.fixed or args.dump or args.seconds < 154):
        p.error(
            "The real-time sweep requires --seconds 154 or more, without --fixed or --dump"
        )
    verify(DISC)
    OUT.mkdir(exist_ok=True)
    module = build_probe(args.fixed, args.closeup)
    runs = {}
    for mode in args.modes:
        trace = run(
            module,
            args.fixed,
            mode,
            args.seconds,
            args.scale,
            args.dump,
            stationary="sweep" in args.modes,
            anisotropy=args.anisotropy,
        )
        check_run(trace, mode, args.scale)
        validate_filter(trace, args.anisotropy)
        runs[mode] = trace
        counts = COUNTS.findall(trace)
        print(mode, counts[-1:] or "inactive", len(STATE.findall(trace)), flush=True)
        if mode == "sweep":
            print(json.dumps(sweep(trace)), flush=True)
        elif "sweep" in args.modes:
            print(json.dumps(measure(trace, 88, 152, 60)), flush=True)
        elif not args.fixed and not args.dump:
            print(json.dumps(measure(trace, 83, args.seconds - 2, 60)), flush=True)

    if args.fixed and "on" in runs and "off" in runs:
        print(json.dumps(compare_gameplay(runs["off"], runs["on"])))
        if args.closeup:
            print(
                json.dumps(
                    check_closeup(
                        runs["off"],
                        runs["on"],
                        OUT / f"closeup-off-{args.scale}",
                        OUT / f"closeup-on-{args.scale}",
                        args.scale,
                    )
                )
            )


if __name__ == "__main__":
    main()
