"""Enhanced-only input and view hooks for the pinned Mac runtime."""

GAME = "FrontlineDecompiled/src/game/"
BRIDGE = "apps/shared/Bridge/FrontlineBridge.h"
SETTINGS = "platform/src/settings.cpp"
MAC = "apps/macos/Sources/"


def integrate_interaction(edit, files, root):
    declaration = "void EnhancedControls(bool preview, bool hold);"
    edit(
        BRIDGE,
        "void EnhancedConfigure(bool cover, int anisotropy);",
        declaration + "\nvoid EnhancedConfigure(bool cover, int anisotropy);",
    )
    files[SETTINGS] += """
#include <atomic>
static std::atomic<bool> mousePreview{false}, holdCrouch{false};
extern "C" void EnhancedControls(bool preview, bool hold) {
    mousePreview.store(preview);
    holdCrouch.store(hold);
}
extern "C" bool EnhancedPreview() { return mousePreview.load(); }
extern "C" bool EnhancedHold() { return holdCrouch.load(); }
"""
    edit(
        "apps/headless/main.cpp",
        "int main(int argc, char** argv) {",
        'extern "C" '
        + declaration
        + """
int main(int argc, char** argv) {
    if (std::getenv("FE_SMOKE"))
        EnhancedControls(std::getenv("FE_PREVIEW") != nullptr, std::getenv("FE_HOLD") != nullptr);""",
    )
    files[GAME + "Controls.hpp"] = (root / "apple/Controls.hpp").read_text()
    integrate_crouch(edit)
    integrate_preview(edit, files, root)
    integrate_pointer(edit, files, root)


def integrate_crouch(edit):
    edit(
        "FrontlineDecompiled/include/game/player.h",
        "u8 unk_0x399[0x3];",
        "bool m_holdOwned; u8 unk_0x39A[2];",
    )
    player = GAME + "player.cpp"
    for next_state in ("m_crouchMoving", "m_jumping"):
        anchor = f"    m_crouched = 0;\n    {next_state} = 0;"
        edit(player, anchor, "    m_holdOwned = false;\n" + anchor)
    edit(
        player,
        '#include "game/player.h"',
        """#include "Controls.hpp"
#include "game/player.h"
extern "C" bool EnhancedHold();""",
    )
    edit(
        player,
        "    if (m_crouched && !m_canCrouch) {",
        """    const bool holdCrouch = !g_bInMultiplayerMode && EnhancedHold();
    if (m_crouched && !m_canCrouch) {""",
    )
    edit(
        player,
        """    } else if (g_inputMgr.GetValue(m_controllerPort, INPUT_CROUCH) != 0 && m_attachedKeepWeapon && grounded) {""",
        """    } else if (controls::changeCrouch(m_holdOwned, holdCrouch,
                holdCrouch && NativeEventHeld(m_controllerPort, INPUT_CROUCH),
                g_inputMgr.GetValue(m_controllerPort, INPUT_CROUCH) != 0,
                m_crouched, m_attachedKeepWeapon && grounded)) {""",
    )


def integrate_preview(edit, files, root):
    gx = "platform/src/gx/gx_metal.mm"
    mesh = "platform/src/mesh/"
    files["platform/src/gx/Controls.hpp"] = files[GAME + "Controls.hpp"]
    files["platform/src/gx/MousePreview.hpp"] = (
        root / "apple/MousePreview.hpp"
    ).read_text()
    edit(
        GAME + "mainloop.cpp",
        '#include "game/mainloop.h"',
        """#include "game/mainloop.h"
extern "C" void EnhancedEye(bool eligible, float scale, float pitch);
extern "C" float EnhancedLookScale(bool, bool, bool);""",
    )
    edit(
        GAME + "mainloop.cpp",
        "            NativePlayerView(flags, lookScale, player->m_pitch);",
        """            NativePlayerView(flags, lookScale, player->m_pitch);
            EnhancedEye(!g_bInMultiplayerMode && flags == NATIVE_VIEW_LOOK && !player->m_dead &&
                        !player->m_mounting && !player->m_scopeView &&
                        !player->m_climbing && player->m_fovRate == 0 && dt > 0,
                        lookScale * EnhancedLookScale(player->m_zoomed, false, false), player->m_pitch);""",
    )
    edit(
        gx,
        '#include "gx_shader.h"',
        """#include "gx_shader.h"
#include "Controls.hpp"
extern "C" bool EnhancedPreview();""",
    )
    edit(
        gx,
        "FrameView g_frameView;",
        '#include "MousePreview.hpp"\nFrameView g_frameView;',
    )
    edit(
        gx,
        'extern "C" void NativeDrawClass(int cls) {',
        """extern "C" void EnhancedEye(bool eligible, float scale, float pitch) {
    auto& preview = frontline::gx::preview;
    preview.armed = false;
    if (eligible && EnhancedPreview()) preview.arm(scale, pitch);
}

bool EnhancedProjection(float rows[3][4], const float* projection) {
    return frontline::gx::preview.copy(rows, projection);
}

extern "C" void NativeDrawClass(int cls) {
    if (cls != frontline::gx::g_drawClass && frontline::gx::preview.motion.moves[frontline::gx::kDrawWorld])
        ++frontline::gx::g_vertexGeneration;""",
    )
    edit(
        gx,
        "    using namespace frontline::gx;\n    if (!g_hfr) {\n        return;\n    }\n    std::memcpy(g_frameView.view,",
        """    using namespace frontline::gx;
    preview.sample(worldToEye);
    if (!g_hfr) {
        return;
    }
    std::memcpy(g_frameView.view,""",
    )
    # The standard GX shader already has a path back from clip space to eye space.
    edit(
        gx,
        "    vertexUniforms.numTexGens = (stride - kVertexBase) / 3;",
        """    vertexUniforms.numTexGens = (stride - kVertexBase) / 3;
    if (preview.copy(vertexUniforms.move, s.projection)) {
        vertexUniforms.mode = 1;
        std::memcpy(vertexUniforms.from, s.projection, sizeof(s.projection));
        vertexUniforms.zoom[0] = vertexUniforms.zoom[1] = 1;
    }""",
    )
    # The mesh path still has eye space coordinates. Rotate at projection
    # only, leaving shading, skinning, shadows and cached body poses alone.
    header, shader = mesh + "mesh_shader.h", mesh + "mesh_shader.cpp"
    edit(header, "    float proj[8];", "    float turn[3][4];\n    float proj[8];")
    edit(header, "    uint32_t pad;", "    uint32_t hasTurn;")
    edit(shader, "nrmStart, pad;", "nrmStart, hasTurn;")
    edit(header, "384\n// bytes.", "432\n// bytes.")
    edit(header, "sizeof(MeshUniforms) == 384", "sizeof(MeshUniforms) == 432")
    edit(shader, "    float proj[8];", "    float4 turn[3];\n    float proj[8];")
    edit(
        shader,
        """    const float3 eye = t.eye;
    if (u.proj[0] == 0.0)""",
        """    float3 eye = t.eye;
    if (u.hasTurn != 0)
        eye = float3(dot(u.turn[0].xyz, eye), dot(u.turn[1].xyz, eye), dot(u.turn[2].xyz, eye));
    if (u.proj[0] == 0.0)""",
    )
    draw = mesh + "mesh_draw.mm"
    edit(
        draw,
        '#include "Bodies.hpp"',
        """#include "Bodies.hpp"
bool EnhancedProjection(float rows[3][4], const float* projection);""",
    )
    for path, projection in (
        (draw, "s.projection"),
        (mesh + "BodyRenderer.hpp", "camera.projection"),
    ):
        anchor = f"std::memcpy(u.proj, {projection}, sizeof({projection}));"
        indent = "    " if path == draw else "        "
        edit(
            path,
            anchor,
            anchor + "\n" + indent + "u.hasTurn = EnhancedProjection(u.turn, u.proj);",
        )


def integrate_pointer(edit, files, root):
    for folder, name in (
        (GAME, "MenuPointer.hpp"),
        (GAME, "MenuTargets.hpp"),
        ("platform/src/", "MenuTargets.hpp"),
        ("platform/src/", "PointerInbox.hpp"),
    ):
        files[folder + name] = (root / "apple" / name).read_text()
    signature = (
        "void EnhancedPointer(int kind, float x, float y, float width, float height)"
    )
    anchor = "void EnhancedControls(bool preview, bool hold);"
    edit(BRIDGE, anchor, anchor + "\n" + signature + ";")
    files[SETTINGS] += (
        """
#include "PointerInbox.hpp"
static pointer::Inbox menuInbox;
extern "C" """
        + signature
        + """ {
    menuInbox.put(kind, {x,y}, width, height);
}
extern "C" int EnhancedTakePointer(int page, float margin, float* x, float* y) {
    return menuInbox.take(page, margin, x, y);
}
"""
    )
    edit(
        GAME + "IStudio.cpp",
        "void IStudio::iSirenEventProcessFnc() {",
        """#include "MenuPointer.hpp"
void IStudio::iSirenEventProcessFnc() {
    pointer::process(m_ui);""",
    )
    view = MAC + "GameView.swift"
    anchor = "    private(set) var captured = false"
    edit(view, anchor, anchor + "\n    private var menuScroll: CGFloat = 0")
    for button in (0, 1):
        edit(
            view,
            f"input?.mouseButton({button}, down: true)",
            f"menuMouse(event, button: {button})",
        )
    edit(
        view,
        "func mouseMoved(with event: NSEvent) { input?.pointerMoved(event) }",
        "func mouseMoved(with event: NSEvent) { menuMotion(event) }",
    )
    edit(view, "input?.scrolled(event)", "menuWheel(event)")
    files[view] += "\n" + (root / "apple/GamePointer.swift").read_text()
    anchor = "            view.updateCapture(playing: playing && !blocked)"
    edit(
        MAC + "Renderer.swift",
        anchor,
        """            if blocked || playing != view.captured { view.clearMenuPointer() }
"""
        + anchor,
    )
