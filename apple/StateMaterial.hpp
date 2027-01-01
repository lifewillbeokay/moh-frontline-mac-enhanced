// Reduce native Metal objects to the GX keys used by this build.
extern "C" void FEStateKeys(uint32_t* k, id<MTLDepthStencilState> depth, id<MTLSamplerState> sampler) {
    k[0] = BlendKey();
    k[1] = g_state.numTexGens;
    k[2] = k[3] = UINT32_MAX;
    for (unsigned i = 0; i < 32; i++)
        if (g_depthStates[i] == depth) {
            k[2] = i;
            break;
        }
    for (unsigned i = 0; i < (1u << 14); i++)
        if (g_samplers[i] == sampler) {
            k[3] = i;
            break;
        }
}
extern "C" id<MTLDepthStencilState> FEStateDepth(uint32_t key) {
    if (key >= 32) return nil;
    if (!g_depthStates[key]) {
        auto* desc = [MTLDepthStencilDescriptor new];
        desc.depthCompareFunction = key & 1 ? (MTLCompareFunction)((key >> 1) & 7) : MTLCompareFunctionAlways;
        desc.depthWriteEnabled = (key & 17) == 17;
        g_depthStates[key] = [g_device newDepthStencilStateWithDescriptor:desc];
    }
    return g_depthStates[key];
}
extern "C" id<MTLSamplerState> FEStateSampler(uint32_t key) {
    if (key >= (1u << 14)) return nil;
    TexObj t{};
    t.wrapS = key & 3;
    t.wrapT = (key >> 2) & 3;
    t.minFilter = (key >> 4) & 15;
    t.magFilter = (key >> 8) & 15;
    return Sampler(t, key & 4096, key & 8192);
}
extern "C" id<MTLRenderPipelineState> FEStatePipeline(const FragUniforms* frag, const uint32_t* k) {
    Shape shape;
    MakeShape(*frag, k[1], shape);
    shape.blend = k[0];
    shape.vertex = 1;
    bool sync = g_syncShaders;
    g_syncShaders = true;
    auto pipeline = Specialized(shape);
    g_syncShaders = sync;
    for (int i = 0; i < 1000 && !pipeline; i++) {
        usleep(1000);
        pipeline = Specialized(shape);
    }
    return pipeline;
}
