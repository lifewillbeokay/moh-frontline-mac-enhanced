// Included in frontline::mesh with access to the shared vertex library.
// A native draw replaces only the camera-facing quads within RenderSystem.
extern "C" particles::Result EnhancedParticles(particles::Emitter* e, const particles::Timeline* time,
                                                int* seed, int* count) {
    using namespace particles;
    if (!NativeModernRender() || !gx::CanDrawParticles() || !LibraryReady() || g_quadIndices == nil ||
        time->rate <= 0 || time->rate > 16383 || time->delay <= 0 ||
        float(time->first) > time->last || g_state.projection[0] != 0 ||
        g_state.currentPosMtx != 3 || g_state.cullMode != 0 || g_state.numChans != 1 ||
        g_state.chan[0].lighting || g_state.chan[2].lighting ||
        !g_state.chan[0].matSrc || !g_state.chan[2].matSrc || g_state.numTexGens != 1 ||
        g_state.texGen[0].src != 4 || g_state.texGen[0].func != 1 ||
        g_state.texGen[0].mtx != 60 || g_state.texGen[0].normalize) return Fallback;

    MTLViewport viewport;
    MTLScissorRect scissor;
    gx::EfbPass pass = gx::EfbOpen();
    const bool compare = gx::EfbNativeVerify();
    id<MTLRenderCommandEncoder> encoder = compare ? pass.verify : pass.encoder;
    if (encoder == nil || !gx::EfbRect(&viewport, &scissor)) return Fallback;

    gx::FragUniforms frag;
    id<MTLTexture> textures[8];
    id<MTLSamplerState> samplers[8];
    gx::EfbFragUniforms(&frag, textures, samplers);
    auto pipeline = gx::EfbPipeline(frag, 1, kVariantParticles, false);
    if (pipeline == nil) return Fallback; // use GX while it compiles

    // Per-draw scratch. EfbUpload copies it, so a load never needs to save
    // the vector or resume a partially simulated GPU effect.
    static std::vector<Particle> instances;
    instances.clear();
    Particle p = time->initial;
    for (int64_t frame = time->first; float(frame) <= time->last; frame += time->delay) {
        if (instances.size() + time->rate > 16384) return Fallback;
        for (int i = 0; i < time->rate; ++i) {
            const uint32_t next = nextParticle(p.seed);
            if (e->rotate) {
                // libm and Metal can differ by one ulp. Use the same CPU
                // trig as the original for spinning particles only.
#pragma clang fp contract(off)
                const float random = float(next & 32767u) * 0.00003051851f;
                const float angle = p.progress * (e->angleRange * random + e->angle);
                p.sine = std::sin(angle);
                p.cosine = std::cos(angle);
            }
            instances.push_back(p);
            p.seed = next;
        }
        p.progress += time->progressStep;
        p.age += time->ageStep;
        p.systemAge += time->systemStep;
    }

    uint32_t offset;
    auto buffer = gx::EfbUpload(instances.data(), instances.size() * sizeof(Particle), &offset);
    if (buffer == nil) return Fallback;
    std::memcpy(e->view, &g_state.xfMtx[12], sizeof(e->view));
    std::memcpy(e->projection, g_state.projection, sizeof(g_state.projection));

    e->preview = EnhancedProjection(e->turn, e->projection);
    [encoder setRenderPipelineState:pipeline];
    [encoder setDepthStencilState:gx::EfbDepthState()];
    [encoder setCullMode:MTLCullModeNone];
    [encoder setViewport:viewport];
    [encoder setScissorRect:scissor];
    [encoder setVertexBytes:e length:sizeof(*e) atIndex:0];
    [encoder setVertexBuffer:buffer offset:offset atIndex:1];
    [encoder setVertexBuffer:g_unorm offset:0 atIndex:2];
    [encoder setFragmentBytes:&frag length:sizeof(frag) atIndex:0];
    for (int m = 0; m < 8; ++m) {
        if (!(frag.texValid & (1u << m))) continue;
        [encoder setFragmentTexture:textures[m] atIndex:m];
        [encoder setFragmentSamplerState:samplers[m] atIndex:m];
    }
    // Sample coverage on a shared edge can round differently if Metal merges
    // primitives. Preserve GX emission boundaries for multisampled targets.
    const size_t batch = gx::EfbSamples() > 1 ? time->rate : instances.size();
    for (size_t first = 0; first < instances.size(); first += batch) {
        gx::CountParticleDraw(batch, compare);
        [encoder drawIndexedPrimitives:MTLPrimitiveTypeTriangle indexCount:6 * batch
                            indexType:MTLIndexTypeUInt16 indexBuffer:g_quadIndices
                    indexBufferOffset:6 * first * sizeof(uint16_t)];
    }
    g_bound.valid = false;
    gx::EfbForeign();
    if (compare) {
        // The shadow encoder got the GPU version. Let the original update
        // the game's counter and seed exactly once while drawing the main EFB.
        gx::EfbNativeDrew();
        gx::EfbMainOnly(true);
        return Compare;
    }
    *seed = int(p.seed);
    *count += int(instances.size());
    return Rendered;
}

extern "C" void EnhancedParticlesEndCompare() { gx::EfbMainOnly(false); }
