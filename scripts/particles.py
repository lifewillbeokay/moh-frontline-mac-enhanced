"""Adapt Chocoguy's emitter batching idea (b1735aa) to v2's Metal mesh pass."""

from interaction import GAME


def integrate_particles(edit, files, root):
    mesh = "platform/src/mesh/"
    gx = "platform/src/gx/"

    def read(name):
        return (root / "apple" / (name + ".hpp")).read_text()

    files["FrontlineDecompiled/include/native/Particles.hpp"] = read("Particles")
    files[GAME + "ParticleInput.hpp"] = read("ParticleInput")
    files[mesh + "ParticleDraw.hpp"] = read("ParticleDraw")
    game = GAME + "particlesystem.cpp"
    edit(game, '#include "native/render.h"',
         '#include "native/render.h"\n#include "native/Particles.hpp"')
    edit(game, "    g_CurrentSeed = seed;\n    for (int frame",
         '    #include "ParticleInput.hpp"\n    g_CurrentSeed = seed;\n    for (int frame')
    edit(game, "    GXSetCurrentMtx(0);",
         """    if (submitted == particles::Compare) EnhancedParticlesEndCompare();
    GXSetCurrentMtx(0);""")

    draw = mesh + "mesh_draw.mm"
    edit(draw, '#include "mesh_shader.h"',
         '#include "mesh_shader.h"\n#include "native/Particles.hpp"\n#include <vector>')
    edit(draw, "id<MTLBuffer> g_unorm;", "id<MTLBuffer> g_quadIndices;\nid<MTLBuffer> g_unorm;")
    edit(draw, "        float unorm[256];",
         """        // One shared index buffer with GX's original quad diagonal and order.
        std::vector<uint16_t> quad(16384 * 6);
        gx::TriangleIndices<uint16_t>(0x80, 65536, 0, quad.data());
        g_quadIndices = [device newBufferWithBytes:quad.data() length:quad.size()*sizeof(uint16_t)
                                          options:MTLResourceStorageModeShared];
        float unorm[256];""")
    edit(draw, 'constexpr uint32_t kVariantLit = 2;',
         'constexpr uint32_t kVariantLit = 2;\nconstexpr uint32_t kVariantParticles = 3;')
    edit(draw, 'variant == kVariantLit ? @"mesh_vertex_lit" : @"mesh_vertex"',
         '''variant == kVariantParticles ? @"fe_particle" :
                    variant == kVariantLit ? @"mesh_vertex_lit" : @"mesh_vertex"''')
    edit(draw, '#include "BodyRenderer.hpp"',
         '#include "ParticleDraw.hpp"\n#include "BodyRenderer.hpp"')
    edit(mesh + "mesh_shader.cpp", ')msl";', read("ParticleShader") + '\n)msl";')

    # FRONTLINE_PARTICLES=direct remains the original path for paired runs.
    edit(gx + "gx_efb.h", "bool EfbNativeVerify();",
         """bool EfbNativeVerify();
bool CanDrawParticles();
void CountParticleDraw(uint32_t count, bool compare);""")
    edit(gx + "gx_metal.mm", "bool EfbNativeVerify() { return g_nativeVerify; }",
         r"""bool EfbNativeVerify() { return g_nativeVerify; }

bool CanDrawParticles() {
    return g_particles && !g_hfr && !g_verify && !g_uber && !g_particleBatching &&
           g_particleMode == kParticlesAuto && !g_particlesSkipped;
}

void CountParticleDraw(uint32_t count, bool compare) {
    if (g_perf.on) {
        static bool logged;
        if (!logged) {
            logged = true;
            std::fprintf(stderr, "[particles] Metal instances=%u compare=%d\n", count, compare);
        }
    }
    // During verification GX counts the original draws on the main EFB.
    if (compare) return;
    ParticleCounting(1);
    ++g_perf.particleDraws;
    g_perf.particleQuads += count;
    ++g_perf.draws;
    g_perf.triangles += 2 * count;
    g_perf.vertices += 4 * count;
}""")
