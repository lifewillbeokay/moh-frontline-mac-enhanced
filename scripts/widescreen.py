"""Connect the solo level's wide projection to the Enhanced display preferences."""


def integrate(edit, files, root):
    files["platform/src/Framing.hpp"] = (root / "apple/Framing.hpp").read_text()
    settings = "platform/src/settings.cpp"
    edit(
        settings,
        "if (!Rewritten() || g_aspect <= 4.0f / 3.0f)",
        "ApplyOverrides();\n    if (!(g_aspect > 4.0f / 3.0f))",
    )
    edit(
        settings, "std::lround(480 * g_aspect / 16)", "std::lround(448 * g_aspect / 16)"
    )
    files[settings] += r"""
#include "Framing.hpp"
static bool centeredHud = false;
extern "C" void EnhancedSetCenteredHud(bool on) { centeredHud = on; }
extern "C" float EnhancedViewScale(int width) { return framing::scale(width); }
extern "C" float EnhancedHudOffset(float margin) {
    const float shift = framing::hudOffset(margin, centeredHud);
    static bool reported = false;
    if (!reported && std::getenv("FE_SMOKE")) {
        std::fprintf(stderr, "[check] HUD margin=%.3f shift=%.3f\n", margin, shift);
        reported = true;
    }
    return shift;
}
extern "C" bool EnhancedUseFog(bool wide, unsigned r, unsigned g, unsigned b) {
    return framing::useFog(wide, r, g, b);
}
"""
    edit(
        "apps/shared/Bridge/FrontlineBridge.h",
        "void FrontlineSetWidescreen(float aspect);",
        "void EnhancedSetCenteredHud(bool on);\nvoid FrontlineSetWidescreen(float aspect);",
    )
    edit(
        "apps/headless/main.cpp",
        'extern "C" uint64_t EnhancedFrameCount(void);',
        'extern "C" void EnhancedSetCenteredHud(bool);\nextern "C" uint64_t EnhancedFrameCount(void);',
    )
    edit(
        "apps/headless/main.cpp",
        "    frontline::SetDiscRoot(argv[1]);",
        """    EnhancedSetCenteredHud(std::getenv("FE_CENTER_HUD") != nullptr);
    frontline::SetDiscRoot(argv[1]);""",
    )

    # The runtime changes width only after loading a solo level. The camera,
    # weapon and sky already follow g_nativeWideScale. Keep the margin in the
    # same logical units as the sprite, font, binocular and scope projections.
    game = "FrontlineDecompiled/src/game/"
    screen = game + "Screen.cpp"
    edit(
        screen,
        '#include "native/hooks.h"',
        """#include "native/hooks.h"
#include "game/CFog.h"
extern "C" float EnhancedViewScale(int);
extern "C" bool EnhancedUseFog(bool, unsigned, unsigned, unsigned);""",
    )
    edit(
        screen,
        """    g_nativeWideScale = width / 640.0f;
    g_nativeWideMargin = (width - 640) / 2.0f;""",
        """    g_nativeWideScale = EnhancedViewScale(width);
    g_nativeWideMargin = 320.0f * (g_nativeWideScale - 1.0f);""",
    )

    # The distant sky can end inside a wide view. As in Kyle's PC port, change
    # the GPU clear only when the game's magenta debug color would be exposed.
    edit(
        screen,
        "    GXSetCopyClear(clearColor, 0xFFFFFF);",
        """    if (EnhancedUseFog(g_nativeWideMargin > 0, clearColor.r, clearColor.g, clearColor.b)) {
        clearColor.r = g_fog.m_color.r;
        clearColor.g = g_fog.m_color.g;
        clearColor.b = g_fog.m_color.b;
    }
    GXSetCopyClear(clearColor, 0xFFFFFF);""",
    )
    # IStudio draws the pause panel and the D-Day intro with a translucent
    # background. Expand only that layer, keeping the text and icons centered.
    edit(
        game + "TibPolygon.cpp",
        "            NativeHintIcon(LibraryInfo[data->library].images[data->imageIndex])",
        r"""            if (g_nativeWideMargin > 0.0f) {
                const char* asset = LibraryInfo[data->library].imageNames[data->imageIndex];
                if (asset && strstr(asset, "pausescreen\\BlkBkgrnd")) {
                    for (auto& v : verts)
                        v.x = 320.0f + (v.x - 320.0f) * g_nativeWideScale;
                }
            }
            NativeHintIcon(LibraryInfo[data->library].images[data->imageIndex])""",
    )
    # The sprite backend truncates to signed 16-bit positions. For a noninteger
    # margin that exposes a strip at each edge, including outside a rifle scope.
    sprite = game + "sprite.cpp"
    edit(
        sprite,
        "void CSprite::Link(CDmaTag* tags, CDmaPacket& packet) {",
        """static inline float EnhancedOverlayX(float x, float margin) {
    if (margin > 0.0f) {
        float left = x + margin;
        float right = x - (640.0f + margin);
        if (left > -0.001f && left < 0.001f) return x - 1.0f;
        if (right > -0.001f && right < 0.001f) return x + 1.0f;
    }
    return x;
}

void CSprite::Link(CDmaTag* tags, CDmaPacket& packet) {""",
    )
    edit(
        sprite,
        "GXPosition3s16(v.x, v.y, 10);",
        "GXPosition3s16(EnhancedOverlayX(v.x, g_nativeWideMargin), v.y, 10);",
    )
    ui = game + "UserInterface.cpp"
    edit(
        ui,
        '#include "game/UserInterface.h"',
        '#include "game/UserInterface.h"\nextern "C" float EnhancedHudOffset(float);',
    )
    edit(
        ui,
        """            // Widescreen: the ammo and weapon name out at the right edge, the
            // compass at the left, no further out than at 16:9.
            float shift = g_nativeWideMargin < 104.0f ? g_nativeWideMargin : 104.0f;""",
        """            // Anchor both HUD groups, leaving crosshairs and messages centered.
            float shift = EnhancedHudOffset(g_nativeWideMargin);""",
    )

    # The displayed texture tells us whether the *current frame* is wide.
    # Menus, movies and split screen keep the original 480-line scanout.
    display = "platform/src/gx/display.mm"
    edit(
        display,
        '#include "gx_metal.h"',
        '#include "gx_metal.h"\n#include "../Framing.hpp"',
    )
    edit(
        display,
        """        if (wide * 3 > tall * 4) {
            double aspect = (double)wide / tall;
            screenW = std::min(w, h * aspect);
            screenH = screenW / aspect;
        }
        double frameH = screenH * std::min(1.0, frame.height / 480.0);""",
        """        double frameH = screenH * std::min(1.0, frame.height / 480.0);
        if (!yuv && tall && wide * 3 > tall * 4) {
            const int stride = int((wide * 480 + tall / 2) / tall);
            const auto viewport = framing::fit(w, h, stride);
            screenW = viewport.width;
            frameH = viewport.height;
        }""",
    )
