"""Use the pinned mixer's output limiter and hand each tick to EA's worker."""


def integrate_audio(edit, files, root):
    audio = "platform/src/audio.cpp"
    output = "platform/src/audio_out.cpp"
    driver = "FrontlineDecompiled/src/ea/snd/snddrv.c"
    files["platform/src/AudioTiming.hpp"] = (root / "apple/AudioTiming.hpp").read_text()
    edit(audio, '#include "Mixer.hpp"', '#include "Mixer.hpp"\n#include "AudioTiming.hpp"')
    edit(
        audio,
        "return !off && NativeGameMode() == NATIVE_MODE_REWRITTEN;",
        "return !off && (EnhancedMissionEnabled() || NativeGameMode() == NATIVE_MODE_REWRITTEN);",
    )
    edit(audio, "bool g_axRunning;", "bool g_axRunning;\nmixer::MixQueue g_mixQueue;")
    edit(audio, "void AxFrame(void*) {", "void AxFrame(void* retry) {")
    edit(
        audio,
        "    if (running) {\n        late++;",
        """    if (g_auxA && EnhancedMissionEnabled()) {
        if (g_mixQueue.begin(!retry)) RunFrame();
        else if (!retry) ++g_log.late;
        return;
    }
    if (retry) return;  // the driver was detached
    if (running) {
        late++;""",
    )
    # Only this driver registers Aux A. Keep the original interrupt context
    # for every RunFrame, even when more than one tick is already due.
    edit(
        audio,
        "void AXInit(void) {",
        """void EnhancedAudioSleep(OSThreadQueue* queue) {
    if (!EnhancedMissionEnabled()) {
        OSSleepThread(queue);
        return;
    }
    // OSSleepThread normally delivers interrupts before sleeping. Don't
    // lose a wake between publishing the fresh mix and entering the queue.
    const BOOL level = OSDisableInterrupts();
    if (g_mixQueue.finish())
        frontline::os::RaiseInterrupt(AxFrame, &g_mixQueue);
    OSSleepThread(queue);
    OSRestoreInterrupts(level);
}

void AXInit(void) {
    g_mixQueue = {};
    if (EnhancedMissionEnabled()) g_limiter.Reset();""",
    )
    edit(audio, "    g_auxA = callback;", "    g_mixQueue = {};\n    g_auxA = callback;")
    # Drop deferred work at reboot and when restoring a save state. A retry
    # already in the OS queue will find no pending tick to consume.
    edit(audio, "    g_aramUsed = kAramBase;\n    g_limiter.Reset();",
         "    g_aramUsed = kAramBase;\n    g_mixQueue = {};\n    g_limiter.Reset();")
    edit(audio, "        g_limiter.Reset();", "        g_mixQueue = {};\n        g_limiter.Reset();")
    edit(driver, "SNDDRV snddrv;", 'extern "C" void EnhancedAudioSleep(OSThreadQueue*);\nSNDDRV snddrv;')
    edit(driver, "OSSleepThread(&snddrv.queue);", "EnhancedAudioSleep(&snddrv.queue);")

    edit(output, '#include "audio_out.h"',
         '#include "audio_out.h"\n#include "AudioTiming.hpp"\nextern "C" bool EnhancedMissionEnabled();')
    edit(output, "float g_ring[kCapacity][2];", "mixer::OutputRamp g_ramp;\nfloat g_ring[kCapacity][2];")
    edit(output, "    if (flushRing.exchange(false)) {",
         """    const bool enhanced = EnhancedMissionEnabled();
    if (flushRing.exchange(false)) {
        g_ramp = {};""")
    edit(output, "    if (!g_playing && queued >= kPrime) {",
         """    const auto prime = enhanced ? g_ramp.prime(kPrime, frames, kMaxQueued) : kPrime;
    if (!g_playing && queued >= prime) {""")
    edit(output, "        n = queued < frames ? queued : frames;",
         "        n = enhanced ? g_ramp.begin(queued, frames, prime) : (queued < frames ? queued : frames);")
    edit(output, """            out[i * 2] = f[0];
            out[i * 2 + 1] = f[1];""",
         """            const float gain = enhanced ? g_ramp.gain(n - i - 1) : 1.0f;
            out[i * 2] = f[0] * gain;
            out[i * 2 + 1] = f[1] * gain;""")
