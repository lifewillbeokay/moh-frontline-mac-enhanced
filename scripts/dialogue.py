"""Keep positional software bank voices separate until the headphone render."""

from sources import APPLE, Sources


def integrate_dialogue(files: Sources) -> None:
    snd = "FrontlineDecompiled/src/ea/snd/"
    driver = snd + "snddrv.c"
    mix = snd + "smixer.c"
    files.install("FrontlineDecompiled/include/ea/snd/", "CameraAudio.hpp", "BankPosition.hpp")
    files.install("FrontlineDecompiled/include/ea/snd/", "Muffle.hpp")
    files.install("platform/src/", "Muffle.hpp")
    block = (APPLE / "SoftwareBlock.hpp").read_text()
    files["FrontlineDecompiled/include/ea/snd/SoftwareBlock.hpp"] = block
    files["platform/src/SoftwareBlock.hpp"] = block

    files.edit(driver, '#include "ea/snd/smix.h"', """#include "ea/snd/smix.h"
#include "ea/snd/SoftwareBlock.hpp"
#include "ea/snd/CameraAudio.hpp"
extern "C" bool EnhancedSpatialActive();
extern "C" void EnhancedSoftwareMix(const mixer::SoftwareBlock*, s32**);

// These follow the emulated sound worker and its saved mixOut block.
// Never retain a game buffer address in the host.
mixer::SoftwareBlock softwareBlock;
struct BankSource { int handle; s16 elevation; u16 angle; };
static BankSource sources[mixer::SoftwareBlock::slots];

static void PrepareSoftwareMix() {
    const auto& caps = sndgs.opts.caps;
    softwareBlock.begin(EnhancedSpatialActive() ? caps.speakers : 0);
    if (!softwareBlock.outputs || softwareBlock.outputs != sndmix.numOutputs) {
        softwareBlock.begin(0);
        return;
    }
    for (int i = 0; i < sndmix.numOutputs; ++i) {
        if (sndmix.outPre[i]) {
            softwareBlock.begin(0);
            return;
        }
    }
    for (int slot = 0; slot < sndmix.numVoices && slot < mixer::SoftwareBlock::slots; ++slot) {
        const auto& src = sources[slot];
        if (!src.elevation || sndmix.voices[slot].state != 2) continue;
        const auto& v = sndgs.voices[caps.numHwVoices + slot];
        if (v.handle < 0 || src.handle != v.handle || v.bank < 0 ||
            !(v.renderMode & 4) || v.channels != 1) continue;
        auto& target = softwareBlock.voices[slot];
        target.placed = true;
        target.angle = src.angle;
        target.height = src.elevation == mixer::levelSource ? 0 : src.elevation;
    }
}""")
    files.edit(driver, "    MIXinitfn(&opts);", """    MIXinitfn(&opts);
    mixer::worldAudio = {};
    memset(sources, 0, sizeof(sources));
    softwareBlock.begin(0);""")
    files.before(driver, "            MIXaudioslicefn(snddrv.mixOut, 160);",
                  '            PrepareSoftwareMix();\n')
    files.after(driver, "            SNDI_memcpy(bufs[2], snddrv.mixOut[1], 0x280);\n        }", """
        if (softwareBlock.any && softwareBlock.outputs == sndgs.opts.caps.speakers)
            EnhancedSoftwareMix(&softwareBlock, bufs);""")
    files.edit(driver, 'extern "C" void EnhancedDirection(AXVPB*, u16, bool);',
                '#include "ea/snd/BankPosition.hpp"')

    files.edit(mix, "SNDMIX sndmix;", """#include "ea/snd/SoftwareBlock.hpp"
extern mixer::SoftwareBlock softwareBlock;
SNDMIX sndmix;""")
    # Filter just the resampled dry signal. Keep the original wet buffer,
    # ramps, stop callback and decoder state for both software mix paths.
    files.after(mix, 'extern "C" void MIX_play(int voice) {',
                '\n    if (unsigned(voice) < mixer::SoftwareBlock::slots) softwareBlock.filters[voice] = {};')
    files.before(mix, "    for (i = 0; i < sndmix.numOutputs; i++) {\n        if (mv->dryCur[i] != mv->dry[i])",
                 "    auto* dry = softwareBlock.dry(int(mv - sndmix.voices), sndmix.buf[1], 16);\n")
    files.after(mix, "            mv->last = sndmix.buf[1][got - 1];",
                "\n            auto* dry = softwareBlock.dry(v, sndmix.buf[1], got);")
    for call in ("MIXI_interpolatemix(mv->dryCur[i], mv->dry[i]", "sndmix.mix(16", "sndmix.mix(got"):
        files.edit(mix, f"{call}, sndmix.buf[1], sndmix.out[i]", f"{call}, dry, sndmix.out[i]")
    files.before(mix, "        int start;\n        int left;",
                  '        softwareBlock.before(v, sndmix.out);\n')
    files.before(mix, "    }\n    if (sndmix.postmix != NULL) {",
                  '        softwareBlock.after(v, sndmix.out);\n')
    files.after(mix, "        sndmix.postmix(frames);\n    }", '\n    softwareBlock.finish(sndmix.out);')
