"""Enable the Apple runtime's mesh path independently of its gameplay preset."""

from sources import SETTINGS, Sources


def integrate_performance(files: Sources) -> None:
    files.edit(SETTINGS, "return Rewritten() && g_modernRenderer ? 1 : 0;",
                "ApplyOverrides(); return g_modernRenderer ? 1 : 0;")
    files.edit(SETTINGS, "return NativeModernRender() != 0 && g_correctedLighting ? 1 : 0;", "return 0;")

    # The runtime has separate switches for corrected and per-pixel
    # lighting. Both must stay off for parity with the GameCube path.
    files.edit("platform/src/mesh/mesh_draw.mm", 'const char* lighting = std::getenv("FRONTLINE_NATIVE_LIGHTING");',
                'const char* lighting = "vertex";')
    files.edit(SETTINGS, "bool g_modernRenderer, g_correctedLighting, g_blobShadows;",
                "std::atomic<bool> g_modernRenderer{false};\nbool g_correctedLighting, g_blobShadows;")
    files[SETTINGS] += """
extern "C" bool EnhancedPacing() { return g_modernRenderer.load(std::memory_order_relaxed); }
"""
    files.install("platform/src/gx/", "Pacing.hpp")
    display = "platform/src/gx/display.mm"
    files.edit(display, "#include <mach/mach_time.h>", """#include <mach/mach_time.h>
#import <QuartzCore/CABase.h>
#include "Pacing.hpp"
#include "../Deadline.hpp"
extern "C" bool EnhancedPacing();""")
    # The real window keeps CAMetalDisplayLink. Only the synthetic display
    # worker needs a second deadline timer to stand in for the display link.
    files.install("platform/src/", "Deadline.hpp")
    vi = "platform/src/vi.cpp"
    files.edit(vi, "#include <mach/mach_time.h>",
                '#include "Deadline.hpp"\nextern "C" bool EnhancedPacing();')
    files.after(vi, '    pthread_setname_np("frontline retrace");',
                 '\n    FrameDeadline tick(EnhancedPacing());')
    files.edit(vi, "mach_wait_until(g_startTicks + ns * tb.denom / tb.numer);",
                "tick.wait(g_startTicks + ns * tb.denom / tb.numer);")
    files.edit(display, "mach_wait_until(due);", "refresh.wait(due);")
    # The Swift presenter already runs at userInteractive. Match its QoS
    # in both offscreen runs. Prioritize the host drawing thread in Enhanced
    # without changing a single emulated thread priority or clock.
    files.edit(display, '            pthread_setname_np("frontline display");',
                """            pthread_setname_np("frontline display");
            pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
            FrameDeadline refresh(EnhancedPacing());""")
    threads = "platform/src/os/thread.cpp"
    files.after(threads, "#include <pthread.h>", '\nextern "C" bool EnhancedPacing();')
    files.edit(threads, '    pthread_setname_np(t == &g_mainThread ? "game main" : name);',
                """    pthread_setname_np(t == &g_mainThread ? "game main" : name);
    if (t == &g_mainThread && EnhancedPacing())
        pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);""")
    files.edit(display, "    Encode(commands, target, frame, drawn);\n    if (drawable != nil) {",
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
    if (drawable != nil) {""")
    install_probes(files)


def install_probes(files: Sources) -> None:
    # A standalone GCI lacks the separate preferences file used to choose
    # an auto-load slot. Only the test runner can supply that slot. Use the
    # game's card reader, CRC check and native byte-order conversion.
    shell = "FrontlineDecompiled/src/game/ShellMenu.cpp"
    files.edit(shell, "bool CShellMenu::MemoryCardAutoLoad(int port) {",
                """extern "C" int EnhancedFixtureSlot();
extern "C" void EnhancedLoadResult(int);
bool CShellMenu::MemoryCardAutoLoad(int port) {""")
    files.before(shell, "    if (!(UsePort(m_pMemoryCard, port) ? m_pMemoryCard->ArePrefsPresent() : false)) {",
                  """    const int fixture = EnhancedFixtureSlot();
    if (port == 0 && fixture >= 0) {
        const int status = MemoryCardLoadGame(port, fixture);
        EnhancedLoadResult(status);
        return status == 1;
    }
""")

    # Start the clock before either worker. Write each event as one line.
    files[SETTINGS] += r"""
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
    files.before(headless, "int main(int argc, char** argv) {", 'extern "C" void EnhancedStartTrace(bool);\n')
    files.edit(headless, "    frontline::StartGame(gameMain);\n    if (const char* rate",
                """    if (std::getenv("FE_BENCHMARK") && std::getenv("FE_SMOKE"))
        EnhancedStartTrace(std::getenv("FE_SECOND_STAGE") != nullptr);
    frontline::StartGame(gameMain);
    if (const char* rate""")
    game = "FrontlineDecompiled/src/game/Moh2.cpp"
    files.edit(game, "static void GameLoop() {", """extern "C" void EnhancedSceneStep(int, float);
extern "C" bool EnhancedTestStageTwo();
static void GameLoop() {""")
    files.before(game, "            g_scene.Update(dt);", '            EnhancedSceneStep(vsyncs, dt);\n')
    files.edit(game, "    g_uiGameState &= ~GAMESTATE_IN_SHELL;\n\n    LoadTheGame();",
                """    g_uiGameState &= ~GAMESTATE_IN_SHELL;
    if (EnhancedTestStageTwo() && !g_bInMultiplayerMode) {
        g_Shell.Set_currentMission(6);
        g_Shell.Set_currentStage(2);
    }

    LoadTheGame();""")
    display = "platform/src/gx/display.mm"
    files.before(display, "void Show(id<MTLTexture> target,",
                  'extern "C" void EnhancedPresent(unsigned, bool);\n')
    files.before(display, "    PerfPresent(frame, time);",
                  '    EnhancedPresent(frame.latchRetrace, frame.black || !frame.xfb);\n')
    files.edit("platform/src/dvd.cpp", r'        std::fprintf(stderr, "[check] opened 6_1\n");',
                r"""        std::fprintf(stderr, "[check] opened 6_1\n");
    if (std::getenv("FE_SMOKE") && std::strcmp(g_entries[entrynum].path, "data/6/6_2/level.viv") == 0)
        std::fprintf(stderr, "[check] opened 6_2\n");""")

    install_window_trace(files)


def install_window_trace(files: Sources) -> None:
    bridge = "apps/shared/Bridge/FrontlineBridge.mm"
    # Opt in before the game and presentation threads start. A terminal-launched
    # window may be entirely occluded until activated. Never capture the mouse.
    display = "platform/src/gx/display.mm"
    files.edit(bridge, "bool FrontlineStart(const char* folder, const char* cardA) {", """#include <cstdlib>
extern "C" void EnhancedStartTrace(bool);
bool FrontlineStart(const char* folder, const char* cardA) {""")
    files.edit(bridge, "    s_gameMain = gameMain;",
                """    if (std::getenv("FE_SMOKE") && std::getenv("FE_WINDOW_TRACE"))
        EnhancedStartTrace(false);
    s_gameMain = gameMain;""")
    files.after("apps/macos/Sources/GameView.swift", "    private(set) var captured = false",
                 '\n    private let tracing = getenv("FE_SMOKE") != nil && getenv("FE_WINDOW_TRACE") != nil')
    files.edit("apps/macos/Sources/GameView.swift", "        let want = playing && focused",
                "        let want = !tracing && playing && focused")
    files[SETTINGS] += """
extern "C" long long EnhancedWindowTime() { return measuring ? BenchMicros() : -1; }
"""
    files.before(display, 'extern "C" void EnhancedPresent(unsigned, bool);',
                  'extern "C" long long EnhancedWindowTime();\n')
    files.edit(display, "    MakePipelines(target.pixelFormat);",
                """    const long long begin = drawable ? EnhancedWindowTime() : -1;
    const double now = begin >= 0 ? CACurrentMediaTime() : 0;
    MakePipelines(target.pixelFormat);""")
    files.edit(display, "        [commands presentDrawable:drawable];", r"""        if (begin >= 0) {
            const unsigned latch = frame.latchRetrace;
            const bool blank = frame.black || !frame.xfb;
            // Use one clock offset for the entire run, even if a callback stalls.
            static const double epoch = now - begin * 1e-6;
            const long long due = llround((time - epoch) * 1e6);
            static unsigned serial;
            const unsigned idNumber = ++serial;
            if (idNumber % 60 == 1)
                std::fprintf(stderr, "[window] %lux%lu scale=%.0f vi=%ux%u playing=%d\n",
                    (unsigned long)target.width, (unsigned long)target.height, frontline::RenderScale(),
                    frame.width, frame.height, frontline::IsPlaying());
            [drawable addPresentedHandler:^(id<MTLDrawable> shown) {
                const double t = shown.presentedTime;
                const long long actual = t > 0 ? llround((t - epoch) * 1e6) : 0;
                std::fprintf(stderr, "[screen] %u %lld %lld %lld %u %d\n",
                    idNumber, begin, due, actual, latch, blank);
            }];
        }
        [commands presentDrawable:drawable];""")
