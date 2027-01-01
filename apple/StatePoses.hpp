// The native slot is immutable while the private writer owns it. No Objective-C
// references, pointers, Metal handles or C++ ownership objects cross processes.
namespace frozen {
extern "C" uint32_t FEStateAddr(const void*);
extern "C" void* FEStatePtr(uint32_t);
extern "C" id<MTLDepthStencilState> FEStateDepth(uint32_t);
extern "C" id<MTLSamplerState> FEStateSampler(uint32_t);
extern "C" id<MTLRenderPipelineState> FEStatePipeline(const gx::FragUniforms*, const uint32_t*);
static void requirePose(bool ok, int line) {
    if (!ok) {
        fprintf(stderr, "[pose] rejected at %d\n", line);
        throw int(-7);
    }
}
#define REQUIRE_POSE(x) requirePose((x), __LINE__)
struct PoseFile {
    int fd;
    bool reading;
    uint64_t hash = 14695981039346656037ull;
    size_t bytes = 0;
    unsigned poses = 0, parts = 0;
    void raw(void* dst, size_t n) {
        auto* p = (uint8_t*)dst;
        bytes += n;
        REQUIRE_POSE(bytes <= 96u << 20);
        if (fd >= 0)
            for (size_t off = 0; off < n;) {
                auto x = reading ? ::read(fd, p + off, n - off) : ::write(fd, p + off, n - off);
                REQUIRE_POSE(x > 0);
                off += x;
            }
        for (size_t i = 0; i < n; ++i)
            hash = (hash ^ p[i]) * 1099511628211ull;
    }
    template <class T> void field(T& v) { raw(&v, sizeof(v)); }
    void key(Key& v) {
        uint32_t encoded = reading || !v ? 0 : FEStateAddr((void*)v);
        field(encoded);
        if (reading) v = encoded ? (Key)FEStatePtr(encoded) : 0;
    }
    void texture(Part& p) {
        uint32_t dims[3]{};
        if (!reading) {
            auto t = p.texture;
            REQUIRE_POSE(t.pixelFormat == MTLPixelFormatRGBA8Unorm &&
                         (t.storageMode == MTLStorageModeShared || t.storageMode == MTLStorageModeManaged));
            dims[0] = t.width;
            dims[1] = t.height;
            dims[2] = t.mipmapLevelCount;
        }
        field(dims);
        auto w = dims[0], h = dims[1], levels = dims[2];
        REQUIRE_POSE(w && h && w <= 2048 && h <= 2048 && levels && levels <= 12);
        if (reading) {
            auto* d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
                                                                         width:w
                                                                        height:h
                                                                     mipmapped:levels > 1];
            d.mipmapLevelCount = levels;
            d.storageMode = MTLStorageModeShared;
            d.usage = MTLTextureUsageShaderRead;
            p.texture = [gx::Device() newTextureWithDescriptor:d];
            REQUIRE_POSE(p.texture != nil);
        }
        std::unique_ptr<uint8_t[]> bytesOwner(new uint8_t[w * h * 4]);
        void* buf = bytesOwner.get();
        REQUIRE_POSE(buf);
        for (unsigned l = 0; l < levels; l++) {
            auto region = MTLRegionMake2D(0, 0, w, h);
            if (!reading) [p.texture getBytes:buf bytesPerRow:w * 4 fromRegion:region mipmapLevel:l];
            raw(buf, w * h * 4);
            if (reading) [p.texture replaceRegion:region mipmapLevel:l withBytes:buf bytesPerRow:w * 4];
            w = std::max(1u, w / 2);
            h = std::max(1u, h / 2);
        }
    }
    void pose(std::unique_ptr<Pose>& ptr) {
        uint8_t present = !!ptr;
        field(present);
        REQUIRE_POSE(present <= 1);
        if (!present) return;
        ++poses;
        if (reading) ptr = std::make_unique<Pose>();
        Pose& p = *ptr;
        if (reading) p.restored = true;
        field(p.root);
        field(p.radius2);
        field(p.parts);
        field(p.bytes);
        field(p.mask);
        field(p.expected);
        field(p.update);
        field(p.failed);
        REQUIRE_POSE(p.parts <= maxParts && p.bytes <= maxBytes && p.complete());
        parts += p.parts;
        size_t total = 0;
        for (unsigned i = 0; i < p.parts; ++i) {
            Part& t = p.data[i];
            field(t.vertices);
            field(t.indices);
            field(t.kind);
            field(t.cull);
            field(t.keys);
            field(t.vertex);
            field(t.fragment);
            field(t.lights);
            auto size = t.vertices * sizeof(MeshVertex) + 2ull * t.indices;
            total += size;
            REQUIRE_POSE(total <= maxBytes && t.vertices && t.indices && t.keys[1] <= 3);
            if (reading) {
                t.geometry = [gx::Device() newBufferWithLength:size options:MTLResourceStorageModeShared];
                t.depth = FEStateDepth(t.keys[2]);
                t.sampler = FEStateSampler(t.keys[3]);
                StartLibrary();
                t.pipeline = FEStatePipeline(&t.fragment, t.keys);
            }
            REQUIRE_POSE(t.geometry && t.geometry.length == size && t.depth && t.sampler && t.pipeline);
            raw(t.geometry.contents, size);
            texture(t);
        }
        REQUIRE_POSE(total == p.bytes);
    }
    void archive(Archive& a) {
        field(a.active);

        field(a.bodies.nextSerial);
        for (auto& actor : a.bodies.actors) {
            key(actor.address);
            key(actor.floor);
            field(actor.serial);
            field(actor.reservation);
            field(actor.marked);
            REQUIRE_POSE(actor.reservation >= -1 && actor.reservation < capacity);
        }
        for (int i = 0; i < capacity; i++) {
            auto& e = a.bodies.entries[i];
            field(e.serial);
            key(e.floor);
            field(e.position);
            field(e.radius);
            field(e.confirmed);
            pose(a.bodies.poses[i]);
            REQUIRE_POSE(bool(e.serial) == bool(a.bodies.poses[i]));
        }
        for (auto& q : a.requests) {
            key(q.address);
            key(q.floor);
            field(q.serial);
            pose(q.previous);
            pose(q.current);
        }
    }
};
// Transfer unique ownership before dispatch so unloading a level and clearing
// the session slots cannot invalidate a background read of the old scene.
static Archive writer;
extern "C" void FEStateClearBodies() { writer = {}; }
extern "C" void FEStateTakeBodies() { writer = std::move(saved[0]); }
extern "C" void FEStateBodyFile(int fd, bool reading) {
    @autoreleasepool {
        Archive& a = reading ? saved[0] : writer;
        if (reading) a = {};
        PoseFile f{fd, reading};
        f.archive(a);
        if (!reading) writer = {};
        if (reading) {
            PoseFile check{-1, false};
            check.archive(a);
            REQUIRE_POSE(check.hash == f.hash && check.bytes == f.bytes);
        }
        fprintf(stderr, "[pose] %s poses=%u parts=%u bytes=%zu hash=%llx\n", reading ? "rebuilt" : "saved",
                f.poses, f.parts, f.bytes, f.hash);
    }
}

#undef REQUIRE_POSE
// On the first frame after a cold start, avoid the GX fallback only for a
// packet that must be compared with a restored pose from the previous tick.
// Other actors and the world keep the usual mesh decode budget.
static bool needsPrevious() {
    if (!linked.pose) return false;
    for (const auto& q : pending)
        if (q.current.get() == linked.pose && q.previous && q.previous->restored)
            return q.previous->update + 1 == linked.pose->update;
    return false;
}
} // namespace frozen
