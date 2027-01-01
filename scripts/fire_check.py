"""Exercise the disc's fire script with a virtual crossing and a disposable card."""

import argparse
import re
import tempfile
from pathlib import Path

import state_check
from benchmark import measure
from game_probe import DISC, ROOT, build, run_probe
from sources import replace_once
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
    const bool compound = g_Shell.Get_currentMission() == 3;
    if (testTick == 110) {
        const char* name = compound ? "PlaySoundLoop" : "PlaySoundLoop_1_3_Fire";
        for (int i = 0; i < g_pNumTriggers; ++i) {
            auto* o = g_pTriggerObjects[i].m_object;
            if (!o || !o->m_class || strcmp(o->m_class->m_name, name)) continue;
            testFire = o;
            if (!compound) BSSendMessage(103, o, o->m_trigger, p->m_pScriptObject, nullptr);
            break;
        }
    }
    if (!testFire) return;
    auto* trigger = testFire->m_trigger;
    auto* center = trigger->m_data->m_position;
    const int n = (testTick - 110) % 240;
    const float radius = compound ? 10.f : g_Shell.Get_currentStage() == 3 ? 4.f : 5.f;
    float gap = -2.f;
    if (n < 30) gap = 4.f;
    else if (n >= 100 && n < 121) gap = 1.5f;
    else if (n >= 155) gap = (n - 154) * 0.05f;
    else if (compound) gap = n < 50 || n >= 121 ? -7.f : (n - 100) * .1f;
    fireDistance = radius + gap;
    CVector3 virtualPlayer(center[0] - fireDistance, center[1], center[2] - 0.5f);
    const bool inside = IsPointInTrigger(virtualPlayer, trigger);
    if (inside != insideFire) {
        fprintf(stderr, "[boundary] %d %d\n", testTick, inside);
        extern void CrossFire(TriggerObject_struct*, BSObject*, bool);
        CrossFire(trigger, p->m_pScriptObject, inside);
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
        if (voice->bank == 4 && (voice->patch == 39 || voice->patch == 69))
            fprintf(stderr, "[fire] %d %d %d %d\n", testTick, d->in[2], d->in[3],
                    d->originIndex ? mixer::worldAudio.entries[d->originIndex - 1].point.elevation : 0);
"""


def instrument(name: str, source: str, realtime: bool = False) -> str:
    if name == "proxtrig":
        return source + """
void CrossFire(TriggerObject_struct* trigger, BSObject* player, bool inside) {
    const auto* data = Data(trigger);
    SendMessages(inside ? data->m_playerEnter : data->m_playerLeave, trigger, player->m_gameObject);
}
"""
    if name == "bsbifunc":
        # Control module alone. Keep Enhanced and headphone routing identical.
        return replace_once(source, "if (sound == 57 && !self", "if (bank != 446 && sound == 57 && !self")
    if name in ("sound", "soundschedule"):
        preamble = '#include <stdio.h>\n#include "game/vector.h"\nstruct BSObject;\n'
        source = preamble + "extern BSObject* testFire;\nextern int testTick;\nCVector3 FireSource();\n" + source
        if name == "sound":
            anchor = "    float rangeScale = (float)parms.m_rangeScale * 0.00390625f;"
            return replace_once(source, anchor, anchor + "\n    if (testFire && script == testFire) pos = FireSource();")
        anchor = "            rec->m_data[rec->m_azimuthIndex] = GetAzimuth(rec->m_position, Listener(rec->m_position));"
        source = replace_once(source, anchor,
                              "            if (testFire && rec->m_object == testFire) rec->m_position = FireSource();\n" + anchor)
        anchor = "                rec->m_data[rec->m_volumeIndex] = (int)(256.f * loop.mixerDistance(distance, rec->m_volumeScale));"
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


def check(log: str, control: bool, compound: bool) -> None:
    rows = [tuple(map(int, r.split())) for r in re.findall(r"^\[fade\] (.+)$", log, re.M)]
    samples = {row[0]: row[1:] for row in rows}
    if len(rows) != len(samples):
        raise ValueError("Multiple fire voices at one update")
    peak = 20000 if compound else 30000
    if control:
        if samples[210][1] != peak or 211 in samples or 266 in samples:
            raise ValueError("Expected the original stop at both exits")
        return
    if len({samples[i][0] for i in range(141, 326)}) != 1 or 326 in samples:
        raise ValueError("Interrupted loop, duplicate start or missed release")
    attack = [samples[i][1] for i in range(141, 153)]
    departure = [samples[i][1] for i in range(265, 326)]
    if not (0 < attack[0] < attack[-1] == peak and attack == sorted(set(attack))):
        raise ValueError("Missing fire attack")
    if not (samples[222][1] == samples[231][1] == peak // 2 < samples[232][1]):
        raise ValueError("Expected half gain and continuous re-entry")
    if departure != sorted(departure, reverse=True) or departure[30] != peak // 2 or departure[-1]:
        raise ValueError("Missing distance fade")
    check_bank(log, compound)


def check_bank(log: str, compound: bool) -> None:
    bank = [tuple(map(int, r.split())) for r in re.findall(r"^\[fire\] (.+)$", log, re.M)]
    gains = [gain for tick, gain, _, _ in bank if 266 <= tick <= 325]
    if compound:
        # The legacy distance curve silences this fire before the trigger.
        # Check the actual voice near the edge, independent of the envelope.
        edge = [gain for tick, gain, _, _ in bank if 200 <= tick < 210]
        if not edge or min(edge) <= 0:
            raise ValueError("Fire went silent inside its cylinder")
    minimum = 1000 if compound else 10000
    if len(gains) < 20 or gains[0] <= minimum or gains[-1] >= 300 or gains != sorted(gains, reverse=True):
        raise ValueError("Fade did not reach the bank voice")
    # Both stereo and headphones now need the world position to resolve doors.
    if not any(angle for _, _, angle, _ in bank) or not any(h for _, _, _, h in bank):
        raise ValueError("Unexpected fire direction or elevation")


def replay(directory: Path, stage: str, spatial: bool, control: bool) -> tuple[list[str], list[str], list[str]]:
    units = ["input", "Moh2", "proxtrig", "sound", "soundschedule", "ea/snd/saemsbnk.c"]
    if control:
        units.append("bsbifunc")
    module = build(directory, units, instrument)
    trace = state_check.run(module, stage, 0, spatial=spatial, duration=17)
    suffix = "-spatial" if spatial else ""
    log = (directory / f"{stage}-0-1{suffix}.log").read_text(errors="replace")
    check(log, control, stage == "3_1")
    rng = re.findall(r"^\[rng\] (.+)$", log, re.M)
    crossings = re.findall(r"^\[boundary\] (.+)$", log, re.M)
    if min(len(trace), len(rng)) < 600 or len(crossings) < 8:
        raise ValueError("Incomplete gameplay replay")
    return trace[:600], rng[:600], crossings[:8]


def timing(directory: Path, stage: str, control: bool) -> None:
    units = ["input", "Moh2", "proxtrig", "sound", "soundschedule"]
    if control:
        units.append("bsbifunc")
    module = build(directory, units, lambda name, s: instrument(name, s, realtime=True))
    log = run_probe(module, directory / "timing.log", 46, timeout=90,
                    options=dict(FRONTLINE_PERF=1,
                                 FE_BENCHMARK=1, FE_MISSION=1, FRONTLINE_RESOLUTION=1440,
                                 FRONTLINE_WIDESCREEN="16:10", FRONTLINE_HFR_RATE=60,
                                 FRONTLINE_OFFSCREEN_SIZE="2560x1600", FE_SPATIAL=1, FRONTLINE_AUDIO_LOG=1,
                                 PROBE_MAP=stage, PROBE_LOADS=0))
    routed = re.findall(r"\[spatial\] (\d+) directional voices", log)
    if (log.count("[boundary]") < 32 or "[spatial] Render failed" in log
            or not any(map(int, routed)) or "scale=3 aa=1 frame=2160x1344" not in log):
        raise ValueError("Incomplete route or failed headphone rendering")
    print(stage, "original" if control else "fade", measure(log, 12, 45, 60), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timing", action="store_true", help="Measure both paths at 3× with the normal game clock")
    parser.add_argument("--stage", choices=("1_3", "1_4", "3_1"), default="1_4")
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
