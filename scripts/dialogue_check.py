"""Exercise a real mono software voice using the private dockyard probe."""
import re
import tempfile
from collections import defaultdict
from pathlib import Path

import state_check
from game_probe import DISC, ROOT, build
from sources import replace_once
from verify import verify

DRIVER = "ea/snd/snddrv.c"
FIXTURE = r"""
#include "ea/snd/sndi.h"
#include "ea/snd/SoftwareBlock.hpp"
#include "ea/snd/CameraAudio.hpp"
extern void BankPosition(int, u16);

static void TestDialogue() {
    if (testTick < 390 || testTick > 690 || testTick % 30) return;
    static int handle = -1;
    if (handle >= 0) SNDstop(handle);
    const int index = (testTick - 390) / 30;
    // Mono software patch heard during the opening of the dockyard.
    SNDPLAYOPTS opts;
    SNDplaysetdef(&opts);
    opts.azimuth = (index % 8) * 8192;
    handle = SNDBANK_play(6, 50, &opts);
    if (handle < 0) return;
    int voice = SNDVOICEI_get(handle);
    if (voice < 0) return;
    const auto& v = sndgs.voices[voice];
    if (!(v.renderMode & 4) || v.channels != 1) return;
    // Include the local control between two uses of the same slot pool.
    int height = index == 8 ? 0 : index == 9 ? 3200 : index == 10 ? -3200 : mixer::levelSource;
    mixer::Origin origin{};
    if (height) {
        const float azimuth = opts.azimuth * (6.283185307f / 65536);
        const auto* camera = g_scene.GetPlayer(0)->m_camera.m_localToWorld.m;
        float tilt = height == mixer::levelSource ? 0 : height / 5729.57795f;
        auto coordinate = [&](int i) {
            return camera[3][i] + 16 * (sinf(azimuth)*camera[0][i] + cosf(azimuth)*camera[1][i] +
                                         tanf(tilt)*camera[2][i]);
        };
        origin = {coordinate(0), coordinate(1), coordinate(2), (s16)height};
    }
    auto id = mixer::worldAudio.store(0, handle, origin);
    BankPosition(voice, id);
    mixer::worldAudio.release(id, handle);
    fprintf(stderr, "[dialogue] %d %d\n", index, handle);
}
"""
TRACE = r"""
        for (int j = 0; j < mixer::SoftwareBlock::slots; ++j) {
            const auto& v = softwareBlock.voices[j];
            if (!v.placed) continue;
            for (float x : v.mono) {
                if (fabsf(x) < 0.0001f) continue;
                fprintf(stderr, "[routed] %d %d %d\n", sources[j].handle, v.angle, v.height);
                break;
            }
        }
"""


def instrument(name: str, source: str) -> str:
    if name == DRIVER:
        anchor = "            EnhancedSoftwareMix(&softwareBlock, bufs);"
        return "#include <stdio.h>\n" + replace_once(source, anchor, anchor + TRACE)
    source = state_check.instrument(name, source)
    if name == "Moh2":
        anchor = "static void TestPlayer()"
        source = replace_once(source, anchor, FIXTURE + anchor)
        source = replace_once(source, "    TestPlayer();", "    TestPlayer();\n    TestDialogue();")
    return source


def check(module: Path, spatial: bool) -> list[str]:
    trace = state_check.run(module, "1_4", 0, spatial=spatial, duration=17)
    suffix = "-spatial" if spatial else ""
    text = (state_check.OUT / f"1_4-0-1{suffix}.log").read_text(errors="replace")
    cues = re.findall(r"\[dialogue\] (\d+) (\d+)", text)
    assert [int(i) for i, _ in cues] == list(range(11))
    routed = defaultdict(set)
    for handle, angle, height in re.findall(r"\[routed\] (\d+) (\d+) (-?\d+)", text):
        routed[handle].add((int(angle), int(height)))
    if not spatial:
        assert not routed
    for i, (_, handle) in enumerate(cues):
        height = {9: 3200, 10: -3200}.get(i, 0)
        expected = {((i % 8) * 8192, height)} if spatial and i != 8 else set()
        assert routed[handle] == expected, (i, routed[handle], expected)
    return trace


if __name__ == "__main__":
    verify(DISC)
    with tempfile.TemporaryDirectory(dir=ROOT) as private:
        state_check.OUT = Path(private)
        module = build(state_check.OUT, ("Moh2", "input", DRIVER), instrument)
        original, enhanced = check(module, False), check(module, True)
        assert len(original) >= 750 and original[:750] == enhanced[:750]
        print("Eight bearings, two heights and local bypass verified. 750 matching updates.")
