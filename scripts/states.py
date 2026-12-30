"""Adapt Rewritten's in-level rewind to the pinned v2 runtime.

Reference: chocoguy/FrontlineRewritten@07f2da25 (notably os/rewind.cpp).
Keep the boot image and the card path separate from the in-memory slots.
"""

from interaction import BRIDGE, GAME


def integrate_states(edit, files, root):
    platform = "platform/src/"
    os = platform + "os/"

    def install(where, name):
        files[where + name] = (root / "apple" / name).read_text()

    def extend(path, text):
        if path not in files:
            files[path] = (root / ".build/upstream" / path).read_text()
        files[path] += "\n" + text

    for name in ("StateHost.hpp", "StateParts.hpp"):
        install(os, name)
    install(platform + "mesh/", "StateBodies.hpp")
    install(GAME, "StatePoint.hpp")

    # dyld must not fold the game module's STL allocators into the host's.
    edit(
        "game/CMakeLists.txt",
        '    "LINKER:-unexported_symbol,__ZdaPv"',
        '''    "LINKER:-unexported_symbol,__ZdaPv"
    "LINKER:-unexported_symbol,__ZNSt3__1*"
    "LINKER:-unexported_symbol,__ZNKSt3__1*"''',
    )
    extend(os + "os_internal.h", '#include "StateParts.hpp"\n')
    edit(os + "reboot.cpp", "    StopGameThreads();", "    StopGameThreads();\n    StateResetSlots();")
    extend(os + "reboot.cpp", '#include "StateHost.hpp"\n')
    extend(
        os + "memory.cpp",
        """namespace frontline::os {
uint8_t* StateStackLimit() { return g_stackLimit; }
StatePart StateHeaps() {
    return {sizeof(Saved), [](void* dest) {
        auto& s = *static_cast<Saved*>(dest);
        s.arenaLo = g_arenaLo;
        s.arenaHi = g_arenaHi;
        std::memcpy(s.heaps, g_heaps, sizeof(g_heaps));
        s.numHeaps = g_numHeaps;
        s.currHeap = __OSCurrHeap;
    }, [](const void* src) {
        auto& s = *static_cast<const Saved*>(src);
        g_arenaLo = s.arenaLo;
        g_arenaHi = s.arenaHi;
        std::memcpy(g_heaps, s.heaps, sizeof(g_heaps));
        g_numHeaps = s.numHeaps;
        __OSCurrHeap = s.currHeap;
    }};
}
} // namespace frontline::os
""",
    )
    extend(
        os + "thread.cpp",
        """namespace frontline::os {
// Interrupts off. Helpers must be sleeping in the same queues at both ends.
// Native condition variables belong to the live threads and are never rewound.
bool StateWaiters(Waiters& out) {
    Lock();
    bool ok = g_running == &g_mainThread && !g_running->queueMutex.head && !g_freesPending.load();
    for (OSThread* t = g_active.head; ok && t; t = t->linkActive.next) {
        if (t == g_running) continue;
        auto* q = static_cast<OSThreadQueue*>(t->queue);
        auto* addr = reinterpret_cast<uint8_t*>(q);
        ok = out.count < Waiters::limit && t->state == OS_THREAD_STATE_WAITING && q &&
             (addr < StateStackLimit() || addr >= ArenaHi()) && !t->mutex && !t->queueMutex.head;
        if (ok) {
            out.threads[out.count] = t;
            out.queues[out.count++] = q;
        }
    }
    Unlock();
    return ok;
}
} // namespace frontline::os
""",
    )
    extend(
        platform + "dvd.cpp",
        """bool frontline::os::StateDiscIdle() {
    pthread_mutex_lock(&g_lock);
    bool idle = !g_inFlight && !g_reading;
    pthread_mutex_unlock(&g_lock);
    return idle;
}
""",
    )
    clock = os + "time.cpp"
    edit(clock, "#include <cerrno>", "#include <atomic>\n#include <cerrno>")
    edit(clock, "OSTime Now() {", "static std::atomic<OSTime> rewound{0};\nOSTime StateWallTime() {")
    edit(
        clock,
        "void StartAlarms() {",
        """OSTime Now() { return StateWallTime() - rewound.load(std::memory_order_relaxed); }
void StateWakeClock() { WakeClock(); }
StatePart StateClock() {
    struct Clock { OSAlarm* head; OSTime time; };
    return {sizeof(Clock), [](void* dst) {
        *static_cast<Clock*>(dst) = {g_alarmHead, Now()};
    }, [](const void* src) {
        const auto& c = *static_cast<const Clock*>(src);
        g_alarmHead = c.head;
        rewound.store(StateWallTime() - c.time, std::memory_order_relaxed);
    }};
}

void StartAlarms() {""",
    )
    edit(clock, "    g_alarmHead = nullptr;", "    g_alarmHead = nullptr;\n    rewound.store(0);")
    pad = platform + "pad.cpp"
    extend(
        pad,
        """void frontline::os::StateClearInput() {
    pthread_mutex_lock(&g_lock);
    for (auto& input : g_keyboardMouse) {
        input.pressed = 0;
        input.lookRight = input.lookUp = 0;
        input.wheel = 0;
    }
    for (auto& motor : g_motor) motor.set(PAD_MOTOR_STOP);
    pthread_mutex_unlock(&g_lock);
}
""",
    )
    # Keep test script time monotonic across a load.
    files[pad] = files[pad].replace("frontline::os::Now()", "frontline::os::StateWallTime()")
    extend(
        platform + "audio.cpp",
        """namespace frontline::os {
StatePart StateSound() {
    struct Mixer {
        decltype(g_voices) voices;
        decltype(g_voiceUsed) used;
        AXAuxCallback aux;
        void* context;
        AXUserCallback user;
        bool running;
        u32 top;
        u8 aram[kAramSize];
    };
    return {g_aram ? sizeof(Mixer) : 0, [](void* dest) {
        auto& m = *static_cast<Mixer*>(dest);
        std::memcpy(m.voices, g_voices, sizeof(g_voices));
        std::memcpy(m.used, g_voiceUsed, sizeof(g_voiceUsed));
        m.aux = g_auxA;
        m.context = g_auxAContext;
        m.user = g_userCallback;
        m.running = g_axRunning;
        m.top = g_aramUsed;
        std::memcpy(m.aram, g_aram, kAramSize);
    }, [](const void* src) {
        auto& m = *static_cast<const Mixer*>(src);
        std::memcpy(g_voices, m.voices, sizeof(g_voices));
        std::memcpy(g_voiceUsed, m.used, sizeof(g_voiceUsed));
        g_auxA = m.aux;
        g_auxAContext = m.context;
        g_userCallback = m.user;
        g_axRunning = m.running;
        g_aramUsed = m.top;
        std::memcpy(g_aram, m.aram, kAramSize);
        g_limiter.Reset();
    }};
}
} // namespace frontline::os
""",
    )
    output = platform + "audio_out.cpp"
    edit(output, "bool g_enabled = true;", "std::atomic<bool> flushRing{false};\nbool g_enabled = true;")
    edit(
        output,
        "    if (!g_playing && queued >= kPrime) {",
        """    if (flushRing.exchange(false)) {
        g_read.store(read + queued, std::memory_order_release);
        g_playing = false;
        queued = 0;
    }
    if (!g_playing && queued >= kPrime) {""",
    )
    extend(output, "namespace frontline::os { void StateFlushOutput() { flushRing.store(true); } }\n")
    edit(
        platform + "mesh/mesh_draw.mm",
        '#include "BodyEvents.hpp"',
        '#include "BodyEvents.hpp"\n#include "StateBodies.hpp"',
    )
    edit(
        GAME + "Moh2.cpp",
        "static void GameLoop() {",
        '#include "StatePoint.hpp"\n\nstatic void GameLoop() {',
    )
    edit(
        GAME + "Moh2.cpp",
        "            PROFILE_UPDATE();",
        "            PROFILE_UPDATE();\n            states::point();",
    )
    edit(
        BRIDGE,
        "void EnhancedMission(bool enabled);",
        "void EnhancedMission(bool enabled);\nvoid EnhancedQuick(bool load);",
    )
    edit(
        GAME + "Moh2.cpp",
        "        g_uiGameState |= GAMESTATE_IN_LEVEL;",
        "        states::begin();\n        g_uiGameState |= GAMESTATE_IN_LEVEL;",
    )
    edit(
        GAME + "Moh2.cpp",
        "        g_uiGameState &= ~GAMESTATE_IN_LEVEL;",
        "        FEStateLevel(false);\n        g_uiGameState &= ~GAMESTATE_IN_LEVEL;",
    )
    bindings = "apps/macos/Sources/Bindings.swift"
    edit(
        bindings,
        "case .key(let code): keyBits[code, default: 0] |= action.bits",
        """case .key(let code):
                    if bindable(code) { keyBits[code, default: 0] |= action.bits }""",
    )
    edit(
        bindings,
        "code != .leftGUI && code != .rightGUI && code != .deleteOrBackspace",
        """code != .leftGUI && code != .rightGUI && code != .deleteOrBackspace &&
            (Profile.classic || (code != .F5 && code != .F8))""",
    )
