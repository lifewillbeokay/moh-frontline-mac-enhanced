"""Prepare a private working copy. No edits to a checkout or to the disc."""

import filecmp
import shutil
from pathlib import Path

from audio import integrate_audio
from bodies import integrate_bodies
from bots import integrate_bots
from captions import integrate_captions
from companions import integrate_companions
from enhancements import integrate_enhancements
from fire import integrate_fire
from interaction import integrate_interaction
from mission import integrate_mission
from particles import integrate_particles
from performance import integrate_performance
from persistent import integrate_persistent
from prop_collision import integrate_prop_collision
from rumble import integrate_rumble
from sources import BASE, MAC, ROOT, SETTINGS, Sources
from spatial import integrate_spatial
from states import integrate_states
from widescreen import integrate

WORK = ROOT / ".build/src"


def generate() -> Sources:
    files = Sources()

    # The hidden profiler shares Left with menu navigation in both profiles.
    files.edit(
        "FrontlineDecompiled/src/game/debug_prof.cpp",
        """        // Up to the parent (reads before the array at the top, as the original).
        int parent = g_ProfileBins.m_bins[g_ProfileBinTOP].m_parent;
        if (parent != -1) {
            g_ProfileBinTOP = parent;
        } else {
            g_ProfileBinTOP = -1;
        }""",
        """        // At the root (-1), further Left presses must stay at the root.
        if (g_ProfileBinTOP >= 0 && g_ProfileBinTOP < PROFBIN_NUM) {
            g_ProfileBinTOP = g_ProfileBins.m_bins[g_ProfileBinTOP].m_parent;
        } else {
            g_ProfileBinTOP = -1;
        }""",
    )

    # Separate the two framebuffer options from the runtime's gameplay preset.
    # The headless runner uses the same getters as the Swift app.
    files.after(SETTINGS, "    g_overridden = true;", '\n    if (!std::getenv("FE_SMOKE")) return;')
    files.edit(SETTINGS, "return g_mode == NATIVE_MODE_REWRITTEN;", "return false;")
    files.edit(SETTINGS, "return Rewritten() && g_msaa >= 4 ?", "ApplyOverrides(); return g_msaa >= 4 ?")
    files.edit(SETTINGS, "if (!Rewritten() || g_lines <= 480)", "ApplyOverrides();\n    if (g_lines <= 480)")

    # The SDK 15 property replaced fastMathEnabled. Keep the older fallback.
    files.edit("platform/src/mesh/mesh_draw.mm", "options.mathMode = MTLMathModeSafe;",
                """if (@available(macOS 15.0, *)) {
                options.mathMode = MTLMathModeSafe;
            } else {
                options.fastMathEnabled = NO;
            }""")

    files.install("platform/src/", "Look.hpp")
    files[SETTINGS] += """
#include "Look.hpp"
static LookTuning tuning;
extern "C" void EnhancedSetLook(float aim, float scope) { tuning.set(aim, scope); }
extern "C" float EnhancedLookScale(bool zoom, bool scoped, bool mounted) {
    return tuning.scale(zoom, scoped, mounted);
}
"""
    player = "FrontlineDecompiled/src/game/player.cpp"
    files.before(player, "static void AddMouseLook(",
                  'extern "C" float EnhancedLookScale(bool, bool, bool);\n')
    files.before(player, "    float mouseYaw =",
                  '    scale *= EnhancedLookScale(player->m_zoomed, player->m_scopeView, player->m_onMG);\n')
    files.before("apps/shared/Bridge/FrontlineBridge.h", "void FrontlineSetRenderLines(int lines);",
                  'void EnhancedSetLook(float aim, float scope);\n')
    files[SETTINGS] += r"""
extern "C" void EnhancedPosition(float x, float y, bool attached, bool path) {
    if (std::getenv("FE_SMOKE"))
        std::fprintf(stderr, "[check] forward xy=%.4f,%.4f attached=%d path=%d\n", x, y, attached, path);
}
extern "C" void EnhancedShot(void) {
    if (std::getenv("FE_SMOKE"))
        std::fprintf(stderr, "[check] player shot\n");
}
extern "C" void EnhancedFireState(int slot, bool hidden, bool mounted) {
    if (std::getenv("FE_SMOKE"))
        std::fprintf(stderr, "[check] weapon slot=%d hidden=%d mounted=%d\n", slot, hidden, mounted);
}
"""
    files.edit(player, "int CPlayerObject::BeginUpdate(float dt) {",
                """extern "C" void EnhancedPosition(float, float, bool, bool);
extern "C" void EnhancedFireState(int, bool, bool);
int CPlayerObject::BeginUpdate(float dt) {
    if (m_controllerPort == 0 && (NativeFrameInput(0).held & NATIVE_ACTION_FIRE))
        EnhancedFireState(m_curWeapon, m_hideWeapon, m_onMG);
    if (m_controllerPort == 0 && (NativeFrameInput(0).held & NATIVE_ACTION_FORWARD))
        EnhancedPosition(m_tm.m[3][0], m_tm.m[3][1], m_attached, m_onPath);""")
    # Count only player shots after successful bullet allocation. Input alone
    # cannot prove a shot during a scripted weapon lockout.
    weapon = "FrontlineDecompiled/src/game/weapon.cpp"
    files.before(weapon, "void CWeapon::FireBullet() {", 'extern "C" void EnhancedShot(void);\n')
    files.after(weapon, "    m_fired = true;", '\n    if (player != NULL) EnhancedShot();')

    # Count actual nonblank VI framebuffer latches, independent of ProMotion
    # callbacks and the number of draw calls issued by the GX command stream.
    vi = "platform/src/vi.cpp"
    files.after(vi, "u32 g_retraceCount;", '\nstd::atomic<uint64_t> visibleFrames{0};')
    files.edit(vi, "g_shown.latch.store(g_retraceCount, std::memory_order_relaxed);",
                """g_shown.latch.store(g_retraceCount, std::memory_order_relaxed);
            if (!g_shown.black.load(std::memory_order_relaxed))
                visibleFrames.fetch_add(1, std::memory_order_relaxed);""")
    files[vi] += """
extern "C" uint64_t EnhancedFrameCount(void) {
    return visibleFrames.load(std::memory_order_relaxed);
}
"""
    declaration = "uint64_t EnhancedFrameCount(void);"
    files.edit("apps/shared/Bridge/FrontlineBridge.h", "void FrontlineSetGameMode(int mode);",
                declaration + "\nvoid FrontlineSetGameMode(int mode);")

    # Synthetic directions 1/2/4 collide with forward/back/left action bits.
    # Reserve a contiguous range above the action masks for the test driver.
    files.edit("platform/src/pad.cpp", "kScriptLookLeft = 1,", "kScriptLookLeft = 0x70000001u,")

    # Log only the level identity, actual Metal sample count and scripted inputs.
    files.edit("platform/src/dvd.cpp", "    fileInfo->length = g_entries[entrynum].size;",
                r"""    fileInfo->length = g_entries[entrynum].size;
    if (std::getenv("FE_SMOKE") && std::strcmp(g_entries[entrynum].path, "data/6/6_1/level.viv") == 0)
        std::fprintf(stderr, "[check] opened 6_1\n");""")
    files.edit("platform/src/gx/gx_metal.mm", "    g_filtering = NativeGameMode()",
                r"""    if (std::getenv("FE_SMOKE"))
        std::fprintf(stderr, "[check] Metal samples=%u\n", g_samples);
    g_filtering = NativeGameMode()""")
    files.edit("platform/src/pad.cpp", "        input->held |= script.held;",
                r"""        if (playing && script.held && std::getenv("FE_SMOKE")) {
            if (script.held & NATIVE_ACTION_FORWARD) std::fprintf(stderr, "[check] forward\n");
            if (script.held & NATIVE_ACTION_FIRE) std::fprintf(stderr, "[check] fire\n");
        }
        input->held |= script.held;""")

    headless = "apps/headless/main.cpp"
    files.edit(headless, "int main(int argc, char** argv) {",
                'extern "C" ' + declaration + "\n\nint main(int argc, char** argv) {")
    files.edit(headless, "if (dump != nullptr && f.xfb != 0) {",
                r"""std::fprintf(stderr, "[check] classic=%d scale=%.0f aa=%d frame=%ux%u visible=%llu playing=%d\n",
                     NativeGameMode() == NATIVE_MODE_CLASSIC, frontline::RenderScale(),
                     frontline::MsaaSamples(), w, h, (unsigned long long)EnhancedFrameCount(), frontline::IsPlaying());
        if (dump != nullptr && f.xfb != 0) {""")

    app = MAC + "FrontlineApp.swift"
    # Keep the upstream disc chooser, card locations and game startup.
    # Both ordinary opens and level relaunches use the same single entry.
    source = files[app]
    files[app] = (
        source[: source.index("@main")]
        + source[source.index("@MainActor\nfinal class AppDelegate") :]
    )
    files.edit(app, "if Game.isRelaunch && !Game.start() {", """if Game.start() {
            GameMenu.shared.ready = true
        } else {""")
    files.edit(app, "Settings.apply(.standard, aspect: Settings.screenAspect)", "Profile.apply()")
    files.edit(app, '"Frontline Rewritten/Memory Card A"', 'Profile.title + "/Memory Card A"')
    files.edit(app, "        guard FrontlineStart(disc, MemoryCard.folder()) else {",
                """        let card = MemoryCard.folder()
        let env = ProcessInfo.processInfo.environment
        do {
            try Profile.prepareCard(env["FRONTLINE_CARD_A"] ?? card)
            try Profile.prepareCard(env["FRONTLINE_CARD_B"])
        } catch {
            let alert = NSAlert(error: error)
            alert.messageText = "Frontline couldn’t open the memory card folder."
            alert.runModal()
            return false
        }
        guard FrontlineStart(disc, card) else {""")
    files.edit(app, "let candidates = [", """let candidates: [String?] = [
            Profile.installedDisc,""")
    renderer = MAC + "Renderer.swift"
    files.edit(renderer, """            view.updateCapture(playing: FrontlineIsPlaying())
            input.sendKeyboardMouse(focused: view.focused)
        }
        controllers.update()
        // Rewritten's field of view follows the Settings window as it changes.
        Settings.applyLive(.standard)""", """            let menu = GameMenu.shared
            let blocked = menu.visible || !view.focused
            let playing = FrontlineIsPlaying()
            menu.pauseIfNeeded(playing)
            view.updateCapture(playing: playing && !blocked)
            input.sendKeyboardMouse(focused: !blocked)
            if controllers.holdInput != blocked { controllers.holdInput = blocked }
        }
        controllers.update()""")
    # The key that dismisses the menu must be released before gameplay.
    keys = MAC + "Input.swift"
    files.edit(keys, "    func sendKeyboardMouse(focused: Bool) {", """    private var awaitRelease = false
    func sendKeyboardMouse(focused: Bool) {
        if !focused { awaitRelease = true }""")
    files.edit(keys, "        var look = SIMD2<Float>.zero", """        if focused && awaitRelease {
            awaitRelease = actions != 0
            actions = 0
        }
        var look = SIMD2<Float>.zero""")

    # Keep both native binding editors. Settings is an overlay in the game window.
    prefs = MAC + "Settings.swift"
    source = files[prefs]
    files[prefs] = source[: source.index("struct SettingsView: View")]
    files.edit("apps/macos/CMakeLists.txt", "    Sources/SetupView.swift",
                "    Sources/GameMenu.swift\n    Sources/Profile.swift")
    files.install(MAC, "GameMenu.swift", "Profile.swift")
    integrate(files)
    integrate_performance(files)
    integrate_bodies(files)
    integrate_companions(files)
    integrate_enhancements(files)
    integrate_interaction(files)
    integrate_mission(files)
    integrate_prop_collision(files)
    integrate_states(files)
    integrate_audio(files)
    integrate_spatial(files)
    integrate_fire(files)
    integrate_rumble(files)
    integrate_particles(files)
    integrate_captions(files)
    integrate_bots(files)
    integrate_persistent(files)
    # Classic uses the same executable, with its original preferences and card.
    for path, references in (
        (app, 3), (keys, 1), (MAC + "Bindings.swift", 1),
        ("apps/shared/SettingsKeys.swift", 2), ("apps/shared/PadBindings.swift", 2),
    ):
        source = files[path]
        if source.count("UserDefaults.standard") != references:
            raise ValueError(f"Review preference access in {path}")
        files[path] = source.replace("UserDefaults.standard", "UserDefaults.frontline")
    bindings = MAC + "Bindings.swift"
    if files[bindings].count("UserDefaults = .standard") != 3:
        raise ValueError("Review the keyboard binding preferences")
    files[bindings] = files[bindings].replace("UserDefaults = .standard", "UserDefaults = .frontline")
    return files


def restore_source(src: Path, dest: Path) -> None:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    elif dest.stat().st_mtime_ns != src.stat().st_mtime_ns and not filecmp.cmp(
        src, dest, shallow=False
    ):
        # After removing a probe, the pinned source can be older than its
        # instrumented object. Use the current mtime so Ninja recompiles it.
        shutil.copy(src, dest)


def main() -> None:
    files = generate()
    # Keep the dependency clean and preserve timestamps on unchanged build inputs.
    for src in BASE.rglob("*"):
        path = src.relative_to(BASE)
        if ".git" in path.parts or path.as_posix() in files or not src.is_file():
            continue
        restore_source(src, WORK / path)
    for name, text in files.items():
        dest = WORK / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or dest.read_text() != text:
            dest.write_text(text)


if __name__ == "__main__":
    main()
