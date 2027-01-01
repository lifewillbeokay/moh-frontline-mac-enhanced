"""Enhanced-only input and view hooks for the pinned Mac runtime."""

from sources import APPLE, BRIDGE, GAME, MAC, SETTINGS, Sources


def integrate_interaction(files: Sources) -> None:
    declaration = "void EnhancedControls(bool preview, bool hold);"
    files.edit(BRIDGE, "void EnhancedConfigure(bool cover, int anisotropy);",
                declaration + "\nvoid EnhancedConfigure(bool cover, int anisotropy);")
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
    files.edit("apps/headless/main.cpp", "int main(int argc, char** argv) {", ('extern "C" '
        + declaration
        + """
int main(int argc, char** argv) {
    if (std::getenv("FE_SMOKE"))
        EnhancedControls(std::getenv("FE_PREVIEW") != nullptr, std::getenv("FE_HOLD") != nullptr);"""))
    files.install(GAME, "Controls.hpp")
    integrate_crouch(files)
    integrate_preview(files)
    integrate_pointer(files)


def integrate_crouch(files: Sources) -> None:
    files.edit("FrontlineDecompiled/include/game/player.h", "u8 unk_0x399[0x3];",
                "bool m_holdOwned; u8 unk_0x39A[2];")
    player = GAME + "player.cpp"
    for next_state in ("m_crouchMoving", "m_jumping"):
        anchor = f"    m_crouched = 0;\n    {next_state} = 0;"
        files.edit(player, anchor, "    m_holdOwned = false;\n" + anchor)
    files.edit(player, '#include "game/player.h"', """#include "Controls.hpp"
#include "game/player.h"
extern "C" bool EnhancedHold();""")
    files.before(player, "    if (m_crouched && !m_canCrouch) {",
                  '    const bool holdCrouch = !g_bInMultiplayerMode && EnhancedHold();\n')
    files.edit(
        player,
        """    } else if (g_inputMgr.GetValue(m_controllerPort, INPUT_CROUCH) != 0 && m_attachedKeepWeapon && grounded) {""",
        """    } else if (controls::changeCrouch(m_holdOwned, holdCrouch,
                holdCrouch && NativeEventHeld(m_controllerPort, INPUT_CROUCH),
                g_inputMgr.GetValue(m_controllerPort, INPUT_CROUCH) != 0,
                m_crouched, m_attachedKeepWeapon && grounded)) {""",
    )


def integrate_preview(files: Sources) -> None:
    gx = "platform/src/gx/gx_metal.mm"
    mesh = "platform/src/mesh/"
    files.install("platform/src/gx/", "Controls.hpp", "MousePreview.hpp")
    files.edit(GAME + "mainloop.cpp", '#include "game/mainloop.h"', """#include "game/mainloop.h"
extern "C" void EnhancedEye(bool eligible, float scale, float pitch);
extern "C" float EnhancedLookScale(bool, bool, bool);""")
    files.edit(GAME + "mainloop.cpp", "            NativePlayerView(flags, lookScale, player->m_pitch);",
                """            NativePlayerView(flags, lookScale, player->m_pitch);
            EnhancedEye(!g_bInMultiplayerMode && flags == NATIVE_VIEW_LOOK && !player->m_dead &&
                        !player->m_mounting && !player->m_scopeView &&
                        !player->m_climbing && player->m_fovRate == 0 && dt > 0,
                        lookScale * EnhancedLookScale(player->m_zoomed, false, false), player->m_pitch);""")
    files.edit(gx, '#include "gx_shader.h"', """#include "gx_shader.h"
#include "Controls.hpp"
extern "C" bool EnhancedPreview();""")
    files.before(gx, "FrameView g_frameView;", '#include "MousePreview.hpp"\n')
    files.edit(gx, 'extern "C" void NativeDrawClass(int cls) {',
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
        ++frontline::gx::g_vertexGeneration;""")
    files.edit(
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
    files.edit(gx, "    vertexUniforms.numTexGens = (stride - kVertexBase) / 3;",
                """    vertexUniforms.numTexGens = (stride - kVertexBase) / 3;
    if (preview.copy(vertexUniforms.move, s.projection)) {
        vertexUniforms.mode = 1;
        std::memcpy(vertexUniforms.from, s.projection, sizeof(s.projection));
        vertexUniforms.zoom[0] = vertexUniforms.zoom[1] = 1;
    }""")
    # The mesh path still has eye space coordinates. Rotate at projection
    # only, leaving shading, skinning, shadows and cached body poses alone.
    header, shader = mesh + "mesh_shader.h", mesh + "mesh_shader.cpp"
    files.before(header, "    float proj[8];", '    float turn[3][4];\n')
    files.edit(header, "    uint32_t pad;", "    uint32_t hasTurn;")
    files.edit(shader, "nrmStart, pad;", "nrmStart, hasTurn;")
    files.edit(header, "384\n// bytes.", "432\n// bytes.")
    files.edit(header, "sizeof(MeshUniforms) == 384", "sizeof(MeshUniforms) == 432")
    files.before(shader, "    float proj[8];", '    float4 turn[3];\n')
    files.edit(shader, """    const float3 eye = t.eye;
    if (u.proj[0] == 0.0)""", """    float3 eye = t.eye;
    if (u.hasTurn != 0)
        eye = float3(dot(u.turn[0].xyz, eye), dot(u.turn[1].xyz, eye), dot(u.turn[2].xyz, eye));
    if (u.proj[0] == 0.0)""")
    draw = mesh + "mesh_draw.mm"
    files.after(draw, '#include "Bodies.hpp"',
                 '\nbool EnhancedProjection(float rows[3][4], const float* projection);')
    for path, projection in (
        (draw, "s.projection"),
        (mesh + "BodyRenderer.hpp", "camera.projection"),
    ):
        anchor = f"std::memcpy(u.proj, {projection}, sizeof({projection}));"
        indent = "    " if path == draw else "        "
        files.edit(
            path,
            anchor,
            anchor + "\n" + indent + "u.hasTurn = EnhancedProjection(u.turn, u.proj);",
        )


def integrate_pointer(files: Sources) -> None:
    files.install(GAME, "MenuPointer.hpp", "MenuTargets.hpp")
    files.install("platform/src/", "MenuTargets.hpp", "PointerInbox.hpp")
    signature = (
        "void EnhancedPointer(int kind, float x, float y, float width, float height)"
    )
    anchor = "void EnhancedControls(bool preview, bool hold);"
    files.edit(BRIDGE, anchor, anchor + "\n" + signature + ";")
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
    files.edit(GAME + "IStudio.cpp", "void IStudio::iSirenEventProcessFnc() {", """#include "MenuPointer.hpp"
void IStudio::iSirenEventProcessFnc() {
    pointer::process(m_ui);""")
    view = MAC + "GameView.swift"
    files.after(view, "    private(set) var captured = false", "\n    private var menuScroll: CGFloat = 0")
    for button in (0, 1):
        files.edit(
            view,
            f"input?.mouseButton({button}, down: true)",
            f"menuMouse(event, button: {button})",
        )
    files.edit(view, "func mouseMoved(with event: NSEvent) { input?.pointerMoved(event) }",
                "func mouseMoved(with event: NSEvent) { menuMotion(event) }")
    files.edit(view, "input?.scrolled(event)", "menuWheel(event)")
    files[view] += "\n" + (APPLE / "GamePointer.swift").read_text()
    files.before(MAC + "Renderer.swift", "            view.updateCapture(playing: playing && !blocked)",
                  """            if blocked || playing != view.captured { view.clearMenuPointer() }
""")
