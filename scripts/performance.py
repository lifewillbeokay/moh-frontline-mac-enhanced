"""Enable the Apple runtime's mesh path independently of its gameplay preset."""


def integrate_performance(edit, files, root):
    settings = "platform/src/settings.cpp"
    edit(
        settings,
        "return Rewritten() && g_modernRenderer ? 1 : 0;",
        "ApplyOverrides(); return g_modernRenderer ? 1 : 0;",
    )
    edit(
        settings,
        "return NativeModernRender() != 0 && g_correctedLighting ? 1 : 0;",
        "return 0;",
    )

    # The runtime has separate switches for corrected and per-pixel
    # lighting. Both must stay off for parity with the GameCube path.
    edit(
        "platform/src/mesh/mesh_draw.mm",
        'const char* lighting = std::getenv("FRONTLINE_NATIVE_LIGHTING");',
        'const char* lighting = "vertex";',
    )
    edit(
        settings,
        "bool g_modernRenderer, g_correctedLighting, g_blobShadows;",
        "std::atomic<bool> g_modernRenderer{false};\nbool g_correctedLighting, g_blobShadows;",
    )
    files[settings] += """
extern "C" bool EnhancedPacing() { return g_modernRenderer.load(std::memory_order_relaxed); }
"""
    files["platform/src/gx/Pacing.hpp"] = (root / "apple/Pacing.hpp").read_text()
    display = "platform/src/gx/display.mm"
    edit(
        display,
        "#include <mach/mach_time.h>",
        """#include <mach/mach_time.h>
#import <QuartzCore/CABase.h>
#include "Pacing.hpp"
extern "C" bool EnhancedPacing();""",
    )
    # The Swift presenter already runs at userInteractive. Match its QoS
    # in both offscreen runs. Prioritize the host drawing thread in Enhanced
    # without changing a single emulated thread priority or clock.
    edit(
        display,
        '            pthread_setname_np("frontline display");',
        """            pthread_setname_np("frontline display");
            pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);""",
    )
    threads = "platform/src/os/thread.cpp"
    edit(
        threads,
        "#include <pthread.h>",
        '#include <pthread.h>\nextern "C" bool EnhancedPacing();',
    )
    edit(
        threads,
        '    pthread_setname_np(t == &g_mainThread ? "game main" : name);',
        """    pthread_setname_np(t == &g_mainThread ? "game main" : name);
    if (t == &g_mainThread && EnhancedPacing())
        pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);""",
    )
    edit(
        display,
        "    Encode(commands, target, frame, drawn);\n    if (drawable != nil) {",
        """    if (EnhancedPacing() && frontline::IsPlaying() && drawn == nil) {
        static DisplayPhase phase;  // used only by the serial display worker
        const double cutoff = phase.cutoff(time, CACurrentMediaTime());
        if (DisplayPhase::queued(frame, cutoff)) {
            // A flushed GPU texture on the same ordered command queue.
            // Never speculate about a CPU movie buffer or a missing texture.
            drawn = frontline::gx::XfbTexture(frame.nextXfb);
            if (drawn != nil) {
                frame.xfb = frame.nextXfb;
                frame.latchRetrace = frame.retrace + 1;
                frame.latchTime = frame.nextLatchTime;
            }
        }
    }
    Encode(commands, target, frame, drawn);
    if (drawable != nil) {""",
    )
    install_probes(edit, files)


def install_probes(edit, files):
    settings = "platform/src/settings.cpp"
    # A standalone GCI lacks the separate preferences file used to choose
    # an auto-load slot. Only the test runner can supply that slot. Use the
    # game's card reader, CRC check and native byte-order conversion.
    shell = "FrontlineDecompiled/src/game/ShellMenu.cpp"
    edit(
        shell,
        "bool CShellMenu::MemoryCardAutoLoad(int port) {",
        """extern "C" int EnhancedFixtureSlot();
extern "C" void EnhancedLoadResult(int);
bool CShellMenu::MemoryCardAutoLoad(int port) {""",
    )
    anchor = "    if (!(UsePort(m_pMemoryCard, port) ? m_pMemoryCard->ArePrefsPresent() : false)) {"
    edit(
        shell,
        anchor,
        """    const int fixture = EnhancedFixtureSlot();
    if (port == 0 && fixture >= 0) {
        const int status = MemoryCardLoadGame(port, fixture);
        EnhancedLoadResult(status);
        return status == 1;
    }
"""
        + anchor,
    )

    # Only the headless executable can start a trace. Set up the clock before
    # starting either worker. A single write per event keeps lines intact.
    files[settings] += r"""
#include <chrono>
using BenchClock = std::chrono::steady_clock;
static BenchClock::time_point benchStart;
static bool measuring;
static bool secondStage;

static long long BenchMicros() {
    return std::chrono::duration_cast<std::chrono::microseconds>(
        BenchClock::now() - benchStart).count();
}
extern "C" void EnhancedStartTrace(bool next) {
    secondStage = next;
    measuring = true;
    benchStart = BenchClock::now();
    std::fprintf(stderr, "[bench] meshes=%d lighting=%d replay=%d\n",
        NativeModernRender(), NativeCorrectedLighting(), frontline::HighFrameRate());
}
extern "C" int EnhancedFixtureSlot() {
    const char* slot = measuring ? std::getenv("FE_FIXTURE_SLOT") : nullptr;
    if (!slot || std::strlen(slot) != 3 || std::strspn(slot, "0123456789") != 3) return -1;
    return std::atoi(slot);
}
extern "C" void EnhancedLoadResult(int status) {
    if (measuring) std::fprintf(stderr, "[bench] profile load=%d\n", status);
}
extern "C" bool EnhancedTestStageTwo() { return secondStage; }
extern "C" void EnhancedSceneStep(int retrace, float dt) {
    if (measuring)
        std::fprintf(stderr, "[step] %lld %d %.6g\n", BenchMicros(), retrace, dt);
}
extern "C" void EnhancedPresent(unsigned latch, bool blank) {
    if (measuring)
        std::fprintf(stderr, "[show] %lld %u %d\n", BenchMicros(), latch, blank);
}
"""
    headless = "apps/headless/main.cpp"
    edit(
        headless,
        "int main(int argc, char** argv) {",
        'extern "C" void EnhancedStartTrace(bool);\nint main(int argc, char** argv) {',
    )
    edit(
        headless,
        "    frontline::StartGame(gameMain);\n    if (const char* rate",
        """    if (std::getenv("FE_BENCHMARK") && std::getenv("FE_SMOKE"))
        EnhancedStartTrace(std::getenv("FE_SECOND_STAGE") != nullptr);
    frontline::StartGame(gameMain);
    if (const char* rate""",
    )
    game = "FrontlineDecompiled/src/game/Moh2.cpp"
    edit(
        game,
        "static void GameLoop() {",
        """extern "C" void EnhancedSceneStep(int, float);
extern "C" bool EnhancedTestStageTwo();
static void GameLoop() {""",
    )
    edit(
        game,
        "            g_scene.Update(dt);",
        "            EnhancedSceneStep(vsyncs, dt);\n            g_scene.Update(dt);",
    )
    edit(
        game,
        "    g_uiGameState &= ~GAMESTATE_IN_SHELL;\n\n    LoadTheGame();",
        """    g_uiGameState &= ~GAMESTATE_IN_SHELL;
    if (EnhancedTestStageTwo() && !g_bInMultiplayerMode) {
        g_Shell.Set_currentMission(6);
        g_Shell.Set_currentStage(2);
    }

    LoadTheGame();""",
    )
    display = "platform/src/gx/display.mm"
    edit(
        display,
        "void Show(id<MTLTexture> target,",
        'extern "C" void EnhancedPresent(unsigned, bool);\nvoid Show(id<MTLTexture> target,',
    )
    edit(
        display,
        "    PerfPresent(frame, time);",
        "    EnhancedPresent(frame.latchRetrace, frame.black || !frame.xfb);\n    PerfPresent(frame, time);",
    )
    edit(
        "platform/src/dvd.cpp",
        r'        std::fprintf(stderr, "[check] opened 6_1\n");',
        r"""        std::fprintf(stderr, "[check] opened 6_1\n");
    if (std::getenv("FE_SMOKE") && std::strcmp(g_entries[entrynum].path, "data/6/6_2/level.viv") == 0)
        std::fprintf(stderr, "[check] opened 6_2\n");""",
    )
