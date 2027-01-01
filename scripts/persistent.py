"""Wire the persistent snapshot format into the pinned game and Apple host."""

from sources import BRIDGE, GAME, MAC, Sources

PLATFORM = "platform/src/"

# Use the same Clang as the pointer pass. Keep Apple Clang for Objective-C++.
COMPILER = """
set(_llvm "$ENV{FRONTLINE_LLVM}")
if(NOT _llvm)
    set(_llvm "/opt/homebrew/opt/llvm")
endif()
set(CMAKE_C_COMPILER "${_llvm}/bin/clang")
set(CMAKE_CXX_COMPILER "${_llvm}/bin/clang++")
execute_process(COMMAND xcrun --show-sdk-path OUTPUT_VARIABLE _sdk OUTPUT_STRIP_TRAILING_WHITESPACE
                COMMAND_ERROR_IS_FATAL ANY)
add_compile_options("-isysroot" "${_sdk}")
set(_pass "${CMAKE_BINARY_DIR}/../state-compiler.dylib")
"""


def compiler(files: Sources) -> None:
    game = "game/CMakeLists.txt"
    host = "platform/CMakeLists.txt"
    files[game] = COMPILER + files[game] + """
target_compile_options(frontline_game PRIVATE "-fpass-plugin=${_pass}")
set_property(SOURCE ${FRONTLINE_GAME_SOURCES} APPEND PROPERTY OBJECT_DEPENDS "${_pass}")
"""
    files[host] = COMPILER + files[host] + """
set(_tracked src/os/memory.cpp src/os/time.cpp src/os/thread.cpp src/audio.cpp src/dvd.cpp src/vi.cpp)
set_property(SOURCE ${_tracked} APPEND PROPERTY COMPILE_OPTIONS "-fpass-plugin=${_pass}")
set_property(SOURCE ${_tracked} APPEND PROPERTY OBJECT_DEPENDS "${_pass}")
"""
    path = "FrontlineDecompiled/src/MSL_C.PPCEABI.bare.H/qsort.c"
    files[path] = "extern void FEStateSwap(void*,void*,unsigned long);\n" + files[path]
    for args in ("lp, rp, member_size", "ip, jp, member_size"):
        files.before(path, f"swap({args});", f"FEStateSwap({args}); ")
    scene = GAME + "scene.cpp"
    files[scene] = 'extern "C" void FEStateMember(void*);\n' + files[scene]
    files.after(scene, "scene->m_modCommands.push_back(cmd);", """
        FEStateMember(&scene->m_modCommands.back().m_fn);
        FEStateMember(&scene->m_modCommands.back().m_node);""")
    files[GAME + "toilet.cpp"] += '\n#include "StateIndex.hpp"\n'
    files.install(GAME, "StateIndex.hpp")


def game_hooks(files: Sources) -> None:
    main = GAME + "Moh2.cpp"
    files.after(main, "    InitCORE(0);", "\n    FEStateReady();")
    files.before(main, "    while (!restoring) {", "    int diskSlot = 0;\n")
    files.after(main, "    while (!restoring) {", """
        diskSlot = FEStateTake();
        if (diskSlot) {
            const int stage = FEStateLevelID(diskSlot - 1);
            if (stage) {
                g_FinalSinglePlayerController = 0;
                g_bInMultiplayerMode = false;
                g_Shell.m_mpEnabled = false;
                g_Shell.m_difficulty = 1;
                g_Shell.Set_currentMission(stage / 10);
                g_Shell.Set_currentStage(stage % 10);
                g_Shell.TurnShellOff();
                break;
            }
            diskSlot = 0;
        }""")
    files.before(main, "    LoadTheGame();",
                 "    FEStateSetStage(10 * g_Shell.Get_currentMission() + g_Shell.Get_currentStage());\n")
    files.after(main, "        g_uiGameState |= GAMESTATE_IN_LEVEL;", """
        if (diskSlot) {
            states::cold(diskSlot - 1);
            diskSlot = 0;
        }""")
    screen = GAME + "Screen.cpp"
    files.after(screen, "static int g_WaitFrameNum;", "\nstatic bool justRestored;")
    files.before(screen, "    u32 retraces = g_FrameNum - g_WaitFrameNum;", """
    // Count rebuilding the first Metal frame as part of loading the save.
    if (justRestored) {
        justRestored = false;
        g_FrameNum = g_WaitFrameNum + 1;
    }
""")
    files[screen] += """
extern "C" void FEStateResumeTiming() {
    VIWaitForRetrace();
    g_FrameNum = g_WaitFrameNum;
    justRestored = true;
}
"""


def integrate_persistent(files: Sources) -> None:
    compiler(files)
    game_hooks(files)
    snapshot_host(files)
    state_mesh(files)
    app_menu(files)


def snapshot_host(files: Sources) -> None:
    os = PLATFORM + "os/"
    files.install(os, "StateArchive.hpp", "StateFiles.hpp")
    files.install(PLATFORM, "StatePointers.hpp")
    address = PLATFORM + "address.cpp"
    files[address] = '#include "StatePointers.hpp"\n' + files[address]
    files.before(address, "    return static_cast<uint8_t*>(base) + kArenaGuard;",
                 "    state_pointers::FEStateInit(g_nativeArenaBase, g_nativeArenaSize, g_nativeImageBase, g_nativeImageSize);\n")
    files[address] += """
extern "C" uintptr_t FEStateHostBase() { return g_hostImageBase; }
extern "C" uintptr_t FEStateHostSize() { return g_hostImageSize; }
"""
    files[os + "reboot.cpp"] = """#include <algorithm>
#include <CommonCrypto/CommonHMAC.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <dirent.h>
#include <memory>
#include <fcntl.h>
#include <limits.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>
""" + files[os + "reboot.cpp"]
    for name in ("os/memory.cpp", "os/time.cpp", "audio.cpp"):
        files[PLATFORM + name] = 'extern "C" void FEStateExtra(void*);\n' + files[PLATFORM + name]
    files.after(os + "memory.cpp", "        s.currHeap = __OSCurrHeap;", """
        FEStateExtra(&s.arenaLo);
        FEStateExtra(&s.arenaHi);
        for (auto& h : s.heaps) {
            FEStateExtra(&h.used);
            FEStateExtra(&h.free);
        }""")
    files.after(os + "time.cpp", "*static_cast<Clock*>(dst) = {g_alarmHead, Now()};",
                "\n        FEStateExtra(&static_cast<Clock*>(dst)->head);")
    audio = PLATFORM + "audio.cpp"
    files[audio] = '#include <cstddef>\nextern "C" void FEStateFreezeBank(void*, void*, size_t);\n' + files[audio]
    files.edit(audio, "std::memcpy(m.aram, g_aram, kAramSize);", "FEStateFreezeBank(m.aram, g_aram, kAramSize);")
    files.after(audio, "        m.running = g_axRunning;", """
        FEStateExtra(&m.aux);
        FEStateExtra(&m.context);
        FEStateExtra(&m.user);
        for (auto& v : m.voices) {
            FEStateExtra(&v.next);
            FEStateExtra(&v.prev);
            FEStateExtra(&v.next1);
            FEStateExtra(&v.callback);
            FEStateExtra(&v.updateWrite);
            FEStateExtra(&v.itdBuffer);
        }""")
    files.edit(audio, "void AxFrame(void* retry) {", """
// Discard callbacks accumulated during a load before resuming playback.
static bool loadingState;
extern "C" void FEStateAudioBoundary(bool entering) {
    if (!entering) frontline::os::SafePoint();
    loadingState = entering;
}
void AxFrame(void* retry) {
    if (loadingState) return;""")


def state_mesh(files: Sources) -> None:
    mesh = PLATFORM + "mesh/"
    gx = PLATFORM + "gx/"
    files.install(mesh, "StatePoses.hpp", "StatePixels.hpp")
    files.install(gx, "StateMaterial.hpp")
    draw = mesh + "mesh_draw.mm"
    for path in (draw, gx + "gx_metal.mm"):
        files[path] = "#include <unistd.h>\n" + files[path]
    files.before(gx + "gx_metal.mm", "uint32_t EfbBlendKey()", '#include "StateMaterial.hpp"\n')
    files.after(draw, '#include "StateBodies.hpp"', '\n#include "StatePoses.hpp"')
    files.edit(draw, "verify || gx::EfbSyncShaders(), &overBudget",
               "verify || gx::EfbSyncShaders() || frozen::needsPrevious(), &overBudget")


def app_menu(files: Sources) -> None:
    files.install(MAC, "CampaignStates.swift")
    files.after("apps/macos/CMakeLists.txt", "    Sources/GameMenu.swift", "\n    Sources/CampaignStates.swift")
    files.before(BRIDGE, "void EnhancedQuick(bool load);", """
bool FEStateConfigure(const char*, int);
bool FEStatePersistent(void);
int FEStateMode(int);
int FEStateLevelID(int);
int FEStateStatus(int);
long long FEStateDate(int);
int FEStateAsk(int);
const char* FEStateMessage(int);
void FEStateDrain(void);
void FEStateRestartFailed(void);
""")
    app = MAC + "FrontlineApp.swift"
    files.before(app, "        guard FrontlineStart(disc, card) else {", "        CampaignStates.prepare()\n")
    files.before(app, "        _exit(0)", "        FEStateDrain()\n")
