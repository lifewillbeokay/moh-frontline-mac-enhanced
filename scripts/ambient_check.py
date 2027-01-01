"""Replay local ambient loop crossings with the original scripts and sound banks."""

import re
import tempfile
from pathlib import Path

import fire_check
import state_check
from game_probe import DISC, ROOT, build, run_probe
from sources import replace_once
from verify import verify

# US revision 0 trigger indices are test fixtures only. Cross both horizontal
# axes and both vertical faces of the rotated On Track box.
CASES = {"4_1": (662, 662, 662, 662), "5_1": (363, 364, 435, 494), "5_2": (122, 199, 208), "5_3": (221,)}
ROUTE = r"""
#include <cstdio>
#include <cstdlib>
extern int testTick;
BSObject* testFire;
static CVector3 offset;
CVector3 FireSource() {
    CVector3 p;
    g_scene.GetPlayer(0)->GetPosition(p);
    return CVector3(p.x - offset.x, p.y - offset.y, p.z - offset.z);
}
void AmbientCrossing() {
    if (testTick < 100) return;
    auto* p = g_scene.GetPlayer(0);
    const int pass = (testTick - 100) / 130, n = (testTick - 100) % 130;
    auto* list = getenv("PROBE_TRIGGERS");
    for (int i = 0; i < pass && list; ++i) {
        list = strchr(list, ',');
        if (list) ++list;
    }
    if (!list) {
        fprintf(stderr, "[complete]\n");
        return;
    }
    auto* t = &g_pTriggerObjects[atoi(list)];
    testFire = t->m_object;
    const auto* d = Data(t);
    CVector3 axis(1,0,0);
    float limit = Fixed(d->m_size0);
    if (d->m_shape == TRIGGER_BOX) {
        CMatrix m;
        ((const CQuaternion*)d->m_orientation)->GetMatrix(m);
        const int i = pass < 2 ? pass : 2;
        const float sign = pass == 3 ? -1.f : 1.f;
        axis = CVector3(m.m[i][0]*sign, m.m[i][1]*sign, m.m[i][2]*sign);
        limit = .5f * Fixed(pass == 0 ? d->m_size0 : pass == 3 ? d->m_size1 : -d->m_size2);
    }
    float r = limit + .1f;
    if (n >= 10 && n < 90)
        r = 1.f + (limit - 1.05f) * std::clamp((n-25)/50.f, 0.f, 1.f);
    if (n >= 95 && n < 120) r = n < 103 ? limit - .05f : 1.f;
    offset = CVector3(axis.x*r, axis.y*r, axis.z*r);
    CVector3 v(d->m_position[0]+offset.x, d->m_position[1]+offset.y, d->m_position[2]+offset.z);
    static bool inside;
    const bool now = IsPointInTrigger(v,t);
    if (now != inside || !n) {
        fprintf(stderr,"[cross] %d %d %d\n",testTick,atoi(list),now);
        SendMessages(now ? d->m_playerEnter : d->m_playerLeave, t, p->m_pScriptObject->m_gameObject);
    }
    inside = now;
}
"""

BANK = r"""
        extern int testTick;
        if (testTick >= 100 && d->originIndex && voice->bank == 4) {
            const auto& point = mixer::worldAudio.entries[d->originIndex-1].point;
            fprintf(stderr,"[gain] %d %d %.3f %.3f %.3f\n",testTick,d->in[2],point.x,point.y,point.z);
        }
"""


def instrument(name: str, source: str) -> str:
    if name == "proxtrig":
        return '#include <algorithm>\n' + source + ROUTE
    if name == "bsbifunc":
        return '#include <cstdlib>\n' + replace_once(
            source, "if (sound == 57 && !self",
            'if ((bank == 446 || !getenv("PROBE_CONTROL")) && sound == 57 && !self')
    if name == "ea/snd/saemsbnk.c":
        anchor = "        voice = &sndgs.voices[v];"
        return '#include <stdio.h>\n' + replace_once(source, anchor, anchor + BANK)
    if name in ("sound", "soundschedule"):
        source = fire_check.instrument(name, source, realtime=True)
        if name == "sound":
            return source
        anchor = "        BSObjectTriggerEvent(rec->m_object, rec->m_event, NULL, NULL, false);"
        source = replace_once(source, anchor, """
        if (testFire && rec->m_object == testFire)
            fprintf(stderr,"[callback] %d %d\\n",testTick,rec->m_event);
""" + anchor)
        anchor = "            float dz = listener.z - rec->m_position.z;"
        return replace_once(source, anchor, anchor + r"""
            if (testFire && rec->m_object == testFire)
                fprintf(stderr,"[voice] %d %d %.3f %.3f %.3f\n",testTick,rec->m_handle,
                        rec->m_position.x,rec->m_position.y,rec->m_position.z);""")
    source = state_check.instrument(name, source)
    if name == "Moh2":
        return replace_once(source, "    TestPlayer();", r"""
    TestPlayer();
    extern u32 seed[6];
    fprintf(stderr,"[rng] %d %x %x %x %x %x %x\n",testTick,seed[0],seed[1],seed[2],seed[3],seed[4],seed[5]);
    extern void AmbientCrossing();
    AmbientCrossing();""")
    return source


def replay(module: Path, stage: str, spatial: bool, control: bool) -> tuple[list[str], list[int]]:
    indices = CASES[stage]
    log = run_probe(module, module.parent / f"{stage}-{spatial}-{control}.log", 20, timeout=45,
                    until=lambda s: "[complete]" in s, options=dict(
                        FE_MISSION=1, FE_STATE_CHECK=1, PROBE_MAP=stage, PROBE_LOADS=0, FE_BODIES=1,
                        PROBE_TRIGGERS=",".join(map(str, indices)), PROBE_CONTROL=1 if control else None,
                        FE_SPATIAL=int(spatial), FRONTLINE_AUDIO_LOG=1))
    return validate(log, stage, control)


def validate(log: str, stage: str, control: bool) -> tuple[list[str], list[int]]:
    indices = CASES[stage]
    log, done, _ = log.partition("[complete]")
    if not done or f"[test] level 0 {stage.replace('_', ' ')} difficulty" not in log:
        raise ValueError(f"Incomplete {stage} replay")
    trace = re.findall(r"^\[(?:state|rng|cross|voice|callback)\] .+$", log, re.M)
    ticks = 100 + 130 * len(indices)
    if log.count("[rng] ") != ticks or log.count("[state] tick ") != ticks:
        raise ValueError(f"Incomplete {stage} gameplay trace")
    voices = {int(t): point for t, point in re.findall(r"^\[voice\] (\d+) \d+ (.+)$", log, re.M)}
    gains = {int(t): int(g) for t, g, point in re.findall(r"^\[gain\] (\d+) (\d+) (.+)$", log, re.M)
             if voices.get(int(t)) == point}
    peaks = []
    for i, index in enumerate(indices):
        start = 100 + 130*i
        expected = {start+n for n in range(130) if 11 <= n <= 90 or 96 <= n <= 120}
        if {t for t in voices if start <= t < start+130} != expected:
            raise ValueError(f"{stage} {index} changed voice lifetime")
        near = gains[start+20]
        peaks.append(near)
        if not control:
            check_gain(gains, start, near)
        if stage in ("4_1", "5_3"):
            for tick in (start+91, start+121):
                if trace.count(f"[callback] {tick} 117") != 1:
                    raise ValueError(f"Missing callback on update {tick}")
    return trace, peaks


def check_gain(gains: dict[int, int], start: int, near: int) -> None:
    departure = [gains[start+n] for n in range(25, 90)]
    if departure != sorted(departure, reverse=True) or not near > departure[25] > departure[-1]:
        raise ValueError(f"Expected a continuous fade from update {start+25}")
    if max(departure[-1], gains[start+99]) >= 100 or gains[start+110] != near:
        raise ValueError(f"Unexpected gain at the edge or after returning on update {start+110}")


def main() -> None:
    verify(DISC)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        module = build(Path(tmp), ("input", "Moh2", "proxtrig", "bsbifunc", "sound", "soundschedule",
                                   "ea/snd/saemsbnk.c"), instrument)
        for stage in CASES:
            before = replay(module, stage, True, True)
            for spatial in (True, False):
                if replay(module, stage, spatial, False) != before:
                    raise ValueError(f"{stage} gameplay, event timing or close-range gain changed")
            print(stage, "matched gameplay, callbacks and close gain in both modes", flush=True)


if __name__ == "__main__":
    main()
