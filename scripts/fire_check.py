"""Exercise the disc's fire script with a virtual crossing and a disposable card."""

import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

import state_check
from benchmark import measure
from game_probe import build
from overlay import replace_once
from smoke import DISC, ROOT, RUNNER
from verify import verify


# Move the sound relative to the listener without moving any level objects.
# Use the actual cylinder and activate the original script, including its
# enter/leave message handlers. Repeat a quick return and a longer departure.
ROUTE = r"""
#include "game/propdat.h"
#include "game/bsmessage.h"
#include "game/proxtrig.h"
BSObject* testFire;
static bool insideFire;
static float fireDistance;
CVector3 FireSource() {
    CVector3 p;
    g_scene.GetPlayer(0)->GetPosition(p);
    return CVector3(p.x + fireDistance, p.y, p.z + 0.5f);
}
static void TestBoundary() {
    auto* p = g_scene.GetPlayer(0);
    if (!p || testTick < 110) return;
    if (testTick == 110) {
        for (int i = 0; i < g_pNumTriggers; ++i) {
            auto* o = g_pTriggerObjects[i].m_object;
            if (!o || !o->m_class || strcmp(o->m_class->m_name, "PlaySoundLoop_1_3_Fire")) continue;
            testFire = o;
            BSSendMessage(103, o, o->m_trigger, p->m_pScriptObject, nullptr);
            break;
        }
    }
    if (!testFire) return;
    auto* trigger = testFire->m_trigger;
    auto* center = trigger->m_data->m_position;
    const int n = (testTick - 110) % 240;
    const float radius = g_Shell.Get_currentStage() == 3 ? 4.f : 5.f;
    float gap = -2.f;
    if (n < 30) gap = 4.f;
    else if (n >= 100 && n < 121) gap = 1.5f;
    else if (n >= 155) gap = (n - 154) * 0.05f;
    fireDistance = radius + gap;
    CVector3 virtualPlayer(center[0] - fireDistance, center[1], center[2] - 0.5f);
    const bool inside = IsPointInTrigger(virtualPlayer, trigger);
    if (inside != insideFire) {
        fprintf(stderr, "[boundary] %d %d\n", testTick, inside);
        BSSendMessage(inside ? 66 : 67, testFire, trigger, p->m_pScriptObject, nullptr);
    }
    insideFire = inside;
}
"""

TRACE = r"""
            if (testFire && rec->m_object == testFire)
                fprintf(stderr, "[fade] %d %d %d %d %d %d\n", testTick, rec->m_handle,
                        rec->m_data[9], rec->m_data[4], rec->m_data[5], rec->elevation);
"""
BANK = r"""
        extern int testTick;
        if (voice->bank == 4 && voice->patch == 39 && d->vol != d->in[2])
            fprintf(stderr, "[fire] %d %d %d %d\n", testTick, d->in[2], d->in[3],
                    d->originIndex ? mixer::worldAudio.entries[d->originIndex - 1].point.elevation : 0);
"""


def instrument(name, source, realtime=False):
    if name == "bsbifunc":
        # Control module alone. Keep Enhanced and headphone routing identical.
        return replace_once(source, "const bool fire = bank == 446", "const bool fire = false && bank == 446")
    if name in ("sound", "soundschedule"):
        preamble = '#include <stdio.h>\n#include "game/vector.h"\nstruct BSObject;\n'
        source = preamble + "extern BSObject* testFire;\nextern int testTick;\nCVector3 FireSource();\n" + source
        if name == "sound":
            anchor = "    float rangeScale = (float)parms.m_rangeScale * 0.00390625f;"
            return replace_once(source, anchor, anchor + "\n    if (testFire && script == testFire) pos = FireSource();")
        anchor = "            rec->m_data[rec->m_azimuthIndex] = GetAzimuth(rec->m_position, Listener(rec->m_position));"
        source = replace_once(source, anchor,
                              "            if (testFire && rec->m_object == testFire) rec->m_position = FireSource();\n" + anchor)
        anchor = "            rec->m_data[rec->m_volumeIndex] = (int)(256.0f * (rec->m_volumeScale * Length(dx, dy, dz)));"
        return source if realtime else replace_once(source, anchor, anchor + TRACE)
    if name == "ea/snd/saemsbnk.c":
        anchor = "        voice = &sndgs.voices[v];"
        return '#include <stdio.h>\n' + replace_once(source, anchor, anchor + BANK)
    source = state_check.instrument(name, source)
    if name == "Moh2":
        if not realtime:
            source = replace_once(source, "static void TestPlayer() {", r"""
static void TestPlayer() {
    extern u32 seed[6];
    fprintf(stderr, "[rng] %d %x %x %x %x %x %x\n", testTick,
            seed[0], seed[1], seed[2], seed[3], seed[4], seed[5]);""")
        source = replace_once(source, "static void TestPlayer()", ROUTE + "static void TestPlayer()")
        if realtime:
            source = replace_once(source, "    ++testTick;\n    dt = 1.0f;", "    ++testTick;")
        call = "    TestBoundary();" if realtime else "    TestPlayer();\n    TestBoundary();"
        return replace_once(source, "    TestPlayer();", call)
    return source


def check(log, control, spatial):
    rows = [tuple(map(int, r.split())) for r in re.findall(r"^\[fade\] (.+)$", log, re.M)]
    samples = {row[0]: row[1:] for row in rows}
    if len(rows) != len(samples):
        raise ValueError("Multiple fire voices at one update")
    if control:
        if samples[210][1] != 30000 or 211 in samples or 266 in samples:
            raise ValueError("Expected the original stop at both exits")
        return
    if len({samples[i][0] for i in range(141, 326)}) != 1 or 326 in samples:
        raise ValueError("Interrupted loop, duplicate start or missed release")
    attack = [samples[i][1] for i in range(141, 153)]
    departure = [samples[i][1] for i in range(265, 326)]
    if not (0 < attack[0] < attack[-1] == 30000 and attack == sorted(set(attack))):
        raise ValueError("Missing fire attack")
    if not (samples[222][1] == samples[231][1] == 15000 < samples[232][1]):
        raise ValueError("Expected half gain and continuous re-entry")
    if departure != sorted(departure, reverse=True) or departure[30] != 15000 or departure[-1]:
        raise ValueError("Missing distance fade")
    bank = [tuple(map(int, r.split())) for r in re.findall(r"^\[fire\] (.+)$", log, re.M)]
    gains = [gain for tick, gain, _, _ in bank if 266 <= tick <= 325]
    if len(gains) < 20 or gains[0] <= 10000 or gains[-1] >= 300 or gains != sorted(gains, reverse=True):
        raise ValueError("Fade did not reach the bank voice")
    if not any(angle for _, _, angle, _ in bank) or any(h for _, _, _, h in bank) != spatial:
        raise ValueError("Unexpected fire direction or elevation")


def replay(directory, stage, spatial, control):
    units = ["input", "Moh2", "sound", "soundschedule", "ea/snd/saemsbnk.c"]
    if control:
        units.append("bsbifunc")
    module = build(directory, units, instrument)
    trace = state_check.run(module, stage, 0, spatial=spatial, duration=17)
    suffix = "-spatial" if spatial else ""
    log = (directory / f"{stage}-0-1{suffix}.log").read_text(errors="replace")
    check(log, control, spatial)
    rng = re.findall(r"^\[rng\] (.+)$", log, re.M)
    crossings = re.findall(r"^\[boundary\] (.+)$", log, re.M)
    if min(len(trace), len(rng)) < 600 or len(crossings) < 8:
        raise ValueError("Incomplete gameplay replay")
    return trace[:600], rng[:600], crossings[:8]


def timing(directory, stage, control):
    units = ["input", "Moh2", "sound", "soundschedule"]
    if control:
        units.append("bsbifunc")
    module = build(directory, units, lambda name, s: instrument(name, s, realtime=True))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FRONTLINE_", "FE_"))}
    with tempfile.TemporaryDirectory(dir=directory) as card:
        env.update(
            FRONTLINE_CARD_A=card, FRONTLINE_GAME_IMAGE=str(module), FRONTLINE_MODE="classic",
            FRONTLINE_MSAA="1", FRONTLINE_PERF="1", FE_SMOKE="1", FE_BENCHMARK="1", FE_MISSION="1",
            FRONTLINE_RESOLUTION="1440", FRONTLINE_WIDESCREEN="16:10", FRONTLINE_HFR_RATE="60",
            FRONTLINE_OFFSCREEN_SIZE="2560x1600", FRONTLINE_RENDERER="modern", FE_SPATIAL="1",
            FRONTLINE_AUDIO_LOG="1", PROBE_MAP=stage, PROBE_LOADS="0",
        )
        proc = subprocess.run([RUNNER, DISC, "46", "-", ""], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, check=True, timeout=90)
        log = proc.stdout.decode(errors="replace")
        routed = re.findall(r"\[spatial\] (\d+) directional voices", log)
        if (os.listdir(card) or log.count("[boundary]") < 32 or "[spatial] Render failed" in log
                or not any(map(int, routed)) or "scale=3 aa=1 frame=2160x1344" not in log):
            raise ValueError("Unexpected card activity, incomplete route or failed headphone rendering")
        print(stage, "original" if control else "fade", measure(log, 12, 45, 60), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timing", action="store_true", help="Measure both paths at 3× with the normal game clock")
    parser.add_argument("--stage", choices=("1_3", "1_4"), default="1_4")
    args = parser.parse_args()
    verify(DISC)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        directory = state_check.OUT = Path(tmp)
        if args.timing:
            for control in (True, False):
                timing(directory, args.stage, control)
            return
        before = replay(directory, args.stage, True, True)
        for spatial in (True, False):
            if replay(directory, args.stage, spatial, False) != before:
                raise ValueError("Changed gameplay, random state or trigger messages")
        print(args.stage, "600 matching updates and RNG states, both headphone and stereo fades verified")


if __name__ == "__main__":
    main()
