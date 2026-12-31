"""Keep positional software bank voices separate until the headphone render."""


def integrate_dialogue(edit, files, root):
    snd = "FrontlineDecompiled/src/ea/snd/"
    driver = snd + "snddrv.c"
    mix = snd + "smixer.c"
    block = (root / "apple/SoftwareBlock.hpp").read_text()
    files["FrontlineDecompiled/include/ea/snd/SoftwareBlock.hpp"] = block
    files["platform/src/SoftwareBlock.hpp"] = block

    edit(driver, '#include "ea/snd/smix.h"', """#include "ea/snd/smix.h"
#include "ea/snd/SoftwareBlock.hpp"
extern "C" bool EnhancedSpatialActive();
extern "C" void EnhancedSoftwareMix(const mixer::SoftwareBlock*, s32**);

// These follow the emulated sound worker and its saved mixOut block.
// Never retain a game buffer address in the host.
mixer::SoftwareBlock softwareBlock;
struct BankSource { int handle; s16 elevation; };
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
        target.angle = v.azimuth;
        target.height = src.elevation == mixer::levelSource ? 0 : src.elevation;
    }
}""")
    edit(driver, "    MIXinitfn(&opts);", """    MIXinitfn(&opts);
    memset(sources, 0, sizeof(sources));
    softwareBlock.begin(0);""")
    edit(driver, "            MIXaudioslicefn(snddrv.mixOut, 160);", """            PrepareSoftwareMix();
            MIXaudioslicefn(snddrv.mixOut, 160);""")
    anchor = "            SNDI_memcpy(bufs[2], snddrv.mixOut[1], 0x280);\n        }"
    edit(driver, anchor, anchor + """
        if (softwareBlock.any && softwareBlock.outputs == sndgs.opts.caps.speakers)
            EnhancedSoftwareMix(&softwareBlock, bufs);""")
    anchor = "    if (sndgs.opts.caps.speakers == 1 || v->bank < 0) elevation = 0;"
    edit(driver, anchor, anchor + """
    if ((v->renderMode & 4) && v->channels == 1) {
        unsigned slot = v->chanVoice[0] - numhw();
        if (slot < mixer::SoftwareBlock::slots) sources[slot] = {v->handle, elevation};
    }
    if (elevation == mixer::levelSource) elevation = 0;""")

    edit(mix, "SNDMIX sndmix;", """#include "ea/snd/SoftwareBlock.hpp"
extern mixer::SoftwareBlock softwareBlock;
SNDMIX sndmix;""")
    edit(mix, "        int start;\n        int left;", """        softwareBlock.before(v, sndmix.out);
        int start;
        int left;""")
    edit(mix, "    }\n    if (sndmix.postmix != NULL) {", """        softwareBlock.after(v, sndmix.out);
    }
    if (sndmix.postmix != NULL) {""")
    edit(mix, "        sndmix.postmix(frames);\n    }", """        sndmix.postmix(frames);
    }
    softwareBlock.finish(sndmix.out);""")
