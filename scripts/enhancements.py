"""Keep native bullet and texture handling. Opt in independently at launch."""


def integrate_enhancements(edit, files, root):
    settings = "platform/src/settings.cpp"
    bridge = "apps/shared/Bridge/FrontlineBridge.h"
    launch = "void EnhancedConfigure(bool cover, int anisotropy);"
    edit(
        bridge,
        "void FrontlineSetRenderLines(int lines);",
        launch + "\nvoid FrontlineSetRenderLines(int lines);",
    )
    files[settings] += """
// Configured before StartGame, immutable for the run.
static bool solidCover;
static int textureFilter;
extern "C" void EnhancedConfigure(bool cover, int anisotropy) {
    solidCover = cover;
    switch (anisotropy) {
    case 2: case 4: case 8: case 16: textureFilter = anisotropy; break;
    default: textureFilter = 1; break;
    }
}
extern "C" bool EnhancedCover() { return solidCover; }
extern "C" int EnhancedAnisotropy() { return textureFilter; }
"""
    edit(
        "apps/headless/main.cpp",
        "int main(int argc, char** argv) {",
        'extern "C" '
        + launch
        + """
int main(int argc, char** argv) {
    if (std::getenv("FE_SMOKE")) {
        const char* af = std::getenv("FE_ANISOTROPY");
        const char* cover = std::getenv("FE_COVER");
        EnhancedConfigure(cover && std::strcmp(cover, "1") == 0, af ? std::atoi(af) : 1);
    }""",
    )
    integrate_filter(edit)
    integrate_mixer(edit, files, root)
    integrate_cover(edit, files, root)


def integrate_filter(edit):
    # Use v2's mip builder, texture cache and sampler on both mesh and GX
    # draws. The bin scope is active on both paths. Keep UI and movies out.
    path = "platform/src/gx/gx_metal.mm"

    def patch(before, after):
        edit(path, before, after)

    patch(
        '#include "native/render.h"',
        """#include "native/render.h"
#include "../mesh/mesh.h"
extern "C" int EnhancedAnisotropy();""",
    )
    patch("bool g_filtering;", "int g_anisotropy;")
    patch(
        "g_filtering = NativeGameMode() == NATIVE_MODE_REWRITTEN && !g_originalFiltering;",
        "g_anisotropy = g_originalFiltering ? 1 : EnhancedAnisotropy();",
    )
    # One extra cache bit distinguishes an enhanced 3D sampler from an
    # otherwise identical original UI sampler. Strength is fixed until quit.
    patch("g_samplers[1 << 13]", "g_samplers[1 << 14]")
    patch(
        "Sampler(const TexObj& t, bool mipmapped)",
        "Sampler(const TexObj& t, bool mipmapped, bool filter)",
    )
    patch(
        "(mipmapped ? 1u : 0u) << 12;",
        "(mipmapped ? 1u : 0u) << 12 | (filter ? 1u : 0u) << 13;",
    )
    patch(
        "if (g_filtering && mipmapped && (t.minFilter & 1))", "if (filter && mipmapped)"
    )
    patch("desc.maxAnisotropy = 16;", "desc.maxAnisotropy = g_anisotropy;")
    patch(
        "g_samplers[key] = sampler;",
        r"""g_samplers[key] = sampler;
        if (filter && mipmapped && std::getenv("FE_SMOKE"))
            std::fprintf(stderr, "[check] sampler bin=%d af=%d ready=%d\n",
                         mesh::g_bin, (int)desc.maxAnisotropy, sampler != nil);""",
    )
    patch(
        "Texture(const TexObj& t, uint32_t* levelsOut)",
        "Texture(const TexObj& t, uint32_t* levelsOut, bool filter)",
    )
    patch(
        "g_filtering && stored == 1 && (t.minFilter & 1) && !t.linear",
        "filter && stored == 1",
    )
    patch(
        "id<MTLTexture> texture = Texture(s.texMap[m], &levels);",
        """const TexObj& tex = s.texMap[m];
        const bool filter = g_anisotropy > 1 && mesh::g_bin != NATIVE_BIN_NONE &&
                            !g_plainTextures && !tex.linear && (tex.minFilter & 1);
        id<MTLTexture> texture = Texture(tex, &levels, filter);""",
    )
    patch("Sampler(s.texMap[m], levels > 1)", "Sampler(tex, levels > 1, filter)")


def integrate_cover(edit, files, root):
    game = "FrontlineDecompiled/src/game/"
    for name in ("Cover.hpp", "ShotCover.hpp"):
        files[game + name] = (root / "apple" / name).read_text()
    # Carry eligibility with the round instead of dereferencing a potentially
    # released shooter on later frames. Use one padding byte, keeping offsets.
    edit(
        "FrontlineDecompiled/include/game/projectilebullet.h",
        "u8 unk_0xBD[0x3];",
        "bool m_checkCover; u8 unk_0xBE[2];",
    )
    edit(
        game + "projectilebullet.cpp",
        "    m_pFiredBy = firedBy;",
        "    m_pFiredBy = firedBy;\n    m_checkCover = false;",
    )
    weapon = game + "weapon.cpp"
    edit(
        weapon,
        "void CWeapon::FireBullet() {",
        """#include "ShotCover.hpp"
void CWeapon::FireBullet() {
    CVector3 launch(m_aimOrigin);
    const bool checkCover = cover::prepare(*this, launch);""",
    )
    edit(weapon, "CVector3 origin(m_aimOrigin);", "CVector3 origin(launch);")
    edit(
        weapon,
        "        if (m_pProperties->m_isProjectile == 0) {",
        """        if (checkCover)
            bullet->AsProjectile()->m_checkCover = true;
        if (m_pProperties->m_isProjectile == 0) {""",
    )
    db = game + "cdbobject.cpp"
    edit(
        db,
        '#include "game/cdbobject.h"',
        """#include "game/cdbobject.h"
#include "game/projectilebullet.h"
#include "Cover.hpp"

static bool CoverRound(ISceneNode* node) {
    auto* bullet = node ? node->AsBullet() : nullptr;
    auto* round = bullet ? bullet->AsProjectile() : nullptr;
    return round && round->m_checkCover;
}""",
    )
    # Keep the original broad rejection for other queries. A round ending
    # on a plane needs the existing finite triangle test on that boundary.
    start = "(plane.m_normal[0] * start.x + plane.m_normal[1] * start.y + plane.m_normal[2] * start.z) - plane.m_d"
    end = start.replace("start.", "end.")
    edit(
        db,
        f"    if (({start}) *\n            ({end}) <\n        0.0f) {{",
        f"""    const float a = {start};
    const float b = {end};
    const bool endpoint = (a == 0.f || b == 0.f) && (collision.m_flags & CLSN_FLAG_NEAREST) &&
                          (CoverRound(collision.m_pNode0) || CoverRound(collision.m_pNode1));
    if (cover::visitPlane(a, b, endpoint)) {{""",
    )


def integrate_mixer(edit, files, root):
    # EnhancedMissionEnabled is the app's immutable Enhanced profile flag,
    # independent of the user's renderer or whether a mission is in progress.
    files["platform/src/Mixer.hpp"] = (root / "apple/Mixer.hpp").read_text()
    audio = "platform/src/audio.cpp"
    edit(
        audio,
        '#include "audio_out.h"',
        '#include "audio_out.h"\n#include "Mixer.hpp"\nextern "C" bool EnhancedMissionEnabled();',
    )
    edit(
        audio,
        "void MixVoice(AXPB& pb) {",
        "void MixVoice(AXPB& pb) {\n    const bool enhanced = EnhancedMissionEnabled();",
    )
    edit(
        audio,
        "s0 + (((s1 - s0) * (s32)frac) >> 16)",
        "mixer::interpolate(s0, s1, frac, enhanced)",
    )
    edit(
        audio,
        "    s16 frames[kFrameSamples][2];",
        """    if (EnhancedMissionEnabled())
        mixer::downmix(g_bus[kMain][0], g_bus[kMain][1], g_bus[kMain][2], kFrameSamples);
    s16 frames[kFrameSamples][2];""",
    )
