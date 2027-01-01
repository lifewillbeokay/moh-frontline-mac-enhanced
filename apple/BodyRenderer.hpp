// Included in mesh_draw.mm alongside the native character renderer. All
// calls, including game-side lifecycle events, run on the game thread.
namespace frozen {
using namespace bodies;
using bodies::Point;

extern "C" void FEStateKeys(uint32_t*, id<MTLDepthStencilState>, id<MTLSamplerState>);
struct Part {
    uint32_t keys[4];
    id<MTLBuffer> geometry;
    id<MTLRenderPipelineState> pipeline;
    id<MTLDepthStencilState> depth;
    id<MTLTexture> texture;
    id<MTLSamplerState> sampler;
    MTLCullMode cull;
    MeshUniforms vertex;
    gx::FragUniforms fragment;
    MeshLight lights[8];
    unsigned vertices, indices, kind;
};

#include "StatePixels.hpp"
struct Pose {
    bool restored = false;
    Point root;
    float radius2 = 0;
    unsigned parts = 0, bytes = 0, mask = 0, expected = 3;
    int update;
    bool failed = false;
    Part data[maxParts];

    bool complete() const { return !failed && mask == expected && parts && radius2 > 0; }

    bool matches(const Pose& p) const {
        if (p.update + 1 != update || p.parts != parts || mask != p.mask ||
            (root - p.root).squared() > 0.000025f)
            return false;
        for (unsigned i = 0; i < parts; ++i) {
            const Part& a = data[i];
            const Part& b = p.data[i];
            if (a.kind != b.kind || a.vertices != b.vertices || a.indices != b.indices ||
                (a.texture != b.texture && (!p.restored || !samePixels(a.texture, b.texture))))
                return false;
            auto* v = static_cast<const MeshVertex*>(a.geometry.contents);
            auto* w = static_cast<const MeshVertex*>(b.geometry.contents);
            for (unsigned j = 0; j < a.vertices; ++j) {
                if ((read(v[j].pos) - read(w[j].pos)).squared() > 0.000025f)
                    return false;
            }
            if (std::memcmp(v + a.vertices, w + a.vertices, a.indices * 2))
                return false;
        }
        return true;
    }
};

struct Pending {
    Key address = 0, floor = 0;
    uint64_t serial = 0;
    std::unique_ptr<Pose> previous, current;
};
struct Tag {
    Key packet;
    Pose* pose;
    unsigned part;
};

Cache<Pose> cache;
Pending pending[pendingLimit];
Tag tags[pendingLimit * maxParts];
int tagCount;
Camera camera;
// World and character bins use the same level fog. Update distance and
// color for the current camera without changing the specialized shader.
gx::FragUniforms worldFog;
bool gotFog;
void noteFog(const gx::FragUniforms& frag) {
    worldFog = frag;
    gotFog = true;
}
Pose* recording;
unsigned partKind;
bool hold, configured, enabled, scene, tracing;
int crowd = -1;
Tag linked;
unsigned frames, recorded, rejected, kept, draws, peak;

void clearTags() {
    recording = nullptr;
    linked = {};
    tagCount = 0;
    hold = false;
    partKind = 0;
}

void invalidate(Key key, bool area) {
    for (auto& p : pending) {
        if (!p.serial || (area ? p.floor : p.address) != key)
            continue;
        // The old packet may still be linked later in this render list.
        if (p.current)
            p.current->failed = true;
        p.previous.reset();
        p.serial = 0;
    }
}

// Bake the actual Metal vertices, including transient face morphs, with
// their own weights. Remove the camera before storing relative positions.
// Decoded GX textures are immutable Metal objects. Retain them, never the
// fast-changing texture table entries or a pointer into an upload arena.
bool capture(Pose& pose, unsigned kind, const Mesh& mesh, id<MTLBuffer> buffer, const VertexTaken& vx,
             const PixelTaken& px) {
    const auto& u = vx.u;
    if (pose.parts == maxParts || mesh.index32 || !mesh.numVertices || !mesh.numIndices ||
        !buffer.contents || vx.perPixel || (u.flags & kMeshNormalsFromPosition) ||
        px.frag.texValid != 1 || !px.textures[0] || !px.samplers[0])
        return false;

    size_t vs = size_t(mesh.numVertices) * sizeof(MeshVertex);
    size_t is = size_t(mesh.numIndices) * sizeof(uint16_t);
    if (vs + is > maxBytes - pose.bytes || mesh.vertexOffset + vs > buffer.length ||
        mesh.indexOffset + is > buffer.length)
        return false;

    Part& part = pose.data[pose.parts++];
    part.geometry = [gx::Device() newBufferWithLength:vs + is options:MTLResourceStorageModeShared];
    if (!part.geometry)
        return false;
    auto* src = static_cast<const uint8_t*>(buffer.contents);
    auto* out = static_cast<MeshVertex*>(part.geometry.contents);
    std::memcpy(out, src + mesh.vertexOffset, vs);
    std::memcpy(out + mesh.numVertices, src + mesh.indexOffset, is);
    for (unsigned i = 0; i < mesh.numVertices; ++i) {
        auto& v = out[i];
        unsigned row = u.flags & kMeshCurrentMtx ? u.currentMtx : v.mtx;
        unsigned pos = (row & 63), nrm = (row & 31) * 3;
        if (pos < u.mtxBase || (pos - u.mtxBase) * 4 + 12 > u.nrmStart)
            return false;
        Point local =
            camera.world(transform(vx.matrices + (pos - u.mtxBase) * 4, read(v.pos))) - pose.root;
        float d = local.squared();
        if (!std::isfinite(d) || d > 25)
            return false;
        pose.radius2 = std::max(pose.radius2, d);
        write(v.pos, local);
        if (u.flags & kMeshHasNormals) {
            if (nrm < u.nrmBase || (u.nrmStart + nrm - u.nrmBase + 9) * 4 > vx.matrixBytes)
                return false;
            write(v.nrm, camera.undoRotation(
                             rotate<3>(vx.matrices + u.nrmStart + nrm - u.nrmBase, read(v.nrm))));
        }
        v.mtx = 0;
    }
    part.kind = kind;
    part.vertices = mesh.numVertices;
    part.indices = mesh.numIndices;
    FEStateKeys(part.keys, px.depth, px.samplers[0]);
    part.pipeline = px.pipeline;
    part.depth = px.depth;
    part.cull = px.cull;
    part.texture = px.textures[0];
    part.sampler = px.samplers[0];
    part.vertex = u;
    part.vertex.flags |= kMeshCurrentMtx;
    part.vertex.currentMtx = part.vertex.mtxBase = part.vertex.nrmBase = 0;
    part.vertex.nrmStart = 12;
    part.fragment = px.frag;
    std::memcpy(part.lights, vx.lights, sizeof(part.lights));
    for (auto& light : part.lights)
        write(light.pos, camera.undoRotation(read(light.pos)));
    pose.mask |= kind;
    pose.bytes += vs + is;
    return true;
}

// Concatenate adjacent lists only when the whole draw state agrees. This
// preserves order (including alpha cutouts) without re-skinning every limb.
bool compatible(const Part& a, const Part& b) {
    return a.kind == b.kind && a.pipeline == b.pipeline && a.depth == b.depth && a.cull == b.cull &&
           a.texture == b.texture && a.sampler == b.sampler &&
           !std::memcmp(&a.vertex, &b.vertex, sizeof(a.vertex)) &&
           !std::memcmp(&a.fragment, &b.fragment, sizeof(a.fragment)) &&
           !std::memcmp(a.lights, b.lights, sizeof(a.lights));
}

void compact(Pose& pose) {
    unsigned out = 0;
    for (unsigned start = 0; start < pose.parts;) {
        auto& first = pose.data[start];
        unsigned end = start + 1, vs = first.vertices, is = first.indices;
        while (end < pose.parts && compatible(first, pose.data[end]) &&
               vs + pose.data[end].vertices <= 65535) {
            vs += pose.data[end].vertices;
            is += pose.data[end].indices;
            ++end;
        }
        if (end - start > 1) {
            id<MTLBuffer> buffer = [gx::Device() newBufferWithLength:vs * sizeof(MeshVertex) + is * 2
                                                             options:MTLResourceStorageModeShared];
            if (buffer) {
                auto* v = static_cast<MeshVertex*>(buffer.contents);
                auto* indices = reinterpret_cast<uint16_t*>(v + vs);
                unsigned base = 0;
                for (unsigned i = start; i < end; ++i) {
                    const auto& part = pose.data[i];
                    auto* src = static_cast<const MeshVertex*>(part.geometry.contents);
                    std::memcpy(v + base, src, part.vertices * sizeof(MeshVertex));
                    auto* ids = reinterpret_cast<const uint16_t*>(src + part.vertices);
                    for (unsigned j = 0; j < part.indices; ++j)
                        *indices++ = ids[j] + base;
                    base += part.vertices;
                }
                first.geometry = buffer;
                first.vertices = vs;
                first.indices = is;
            } else {
                end = start + 1;
            }
        }
        if (out != start)
            pose.data[out] = first;
        ++out;
        start = end;
    }
    while (pose.parts > out)
        pose.data[--pose.parts] = {};
}

void finishCaptures() {
    for (auto& p : pending) {
        if (!p.current) {
            p = {};
            continue;
        }
        auto* a = cache.find(p.address);
        if (!a || a->serial != p.serial || a->floor != p.floor || !p.current->complete()) {
            if (tracing && rejected++ < 10)
                std::fprintf(stderr, "[body] rejected parts=%u mask=%u expected=%u failed=%d\n",
                             p.current->parts, p.current->mask, p.current->expected, p.current->failed);
            p = {};
            continue;
        }
        if (!p.previous || !p.current->matches(*p.previous)) {
            p.previous = std::move(p.current);
            continue;
        }
        compact(*p.current);
        Point root = p.current->root;
        float radius = std::sqrt(p.current->radius2);
        if (cache.reserve(*a, camera, root, radius, std::move(p.current)) && tracing) {
            const Pose& pose = *cache.poses[a->reservation];
            ++recorded;
            std::fprintf(stderr, "[body] reserved serial=%llu frame=%d mask=%u parts=%u bytes=%u\n",
                         (unsigned long long)a->serial, pose.update, pose.mask, pose.parts, pose.bytes);
        }
        p = {};
    }
}

void submit(id<MTLRenderCommandEncoder> e, const Pose& pose, Point root) {
    float matrices[21];
    std::memcpy(matrices, camera.view, sizeof(camera.view));
    Point eye = transform(camera.view, root);
    matrices[3] = eye.x;
    matrices[7] = eye.y;
    matrices[11] = eye.z;
    for (int i = 0; i < 3; ++i)
        std::memcpy(matrices + 12 + i * 3, camera.view + i * 4, 12);
    [e setVertexBytes:matrices length:sizeof(matrices) atIndex:kBufferMatrices];
    for (unsigned i = 0; i < pose.parts; i++) {
        const Part& part = pose.data[i];
        MeshUniforms u = part.vertex;
        std::memcpy(u.proj, camera.projection, sizeof(camera.projection));
        MeshLight lights[8];
        std::memcpy(lights, part.lights, sizeof(lights));
        for (auto& light : lights)
            write(light.pos, rotate<4>(camera.view, read(light.pos)));
        [e setRenderPipelineState:part.pipeline];
        [e setDepthStencilState:part.depth];
        [e setCullMode:part.cull];
        [e setFragmentTexture:part.texture atIndex:0];
        [e setFragmentSamplerState:part.sampler atIndex:0];
        auto fragment = part.fragment;
        if (gotFog && fragment.fogType == worldFog.fogType) {
            std::memcpy(fragment.fog, worldFog.fog, sizeof(fragment.fog));
            std::memcpy(fragment.fogColor, worldFog.fogColor, sizeof(fragment.fogColor));
        }
        [e setFragmentBytes:&fragment length:sizeof(fragment) atIndex:0];
        [e setVertexBytes:&u length:sizeof(u) atIndex:kBufferUniforms];
        [e setVertexBytes:lights length:sizeof(lights) atIndex:kBufferLights];
        [e setVertexBuffer:part.geometry offset:0 atIndex:kBufferVertices];
        [e drawIndexedPrimitives:MTLPrimitiveTypeTriangle
                      indexCount:part.indices
                       indexType:MTLIndexTypeUInt16
                     indexBuffer:part.geometry
               indexBufferOffset:part.vertices * sizeof(MeshVertex)];
    }
}

extern "C" int EnhancedCrowdSize();

int draw() {
    auto selected = cache.select(camera);
    if (!selected.count)
        return 0;
    MTLViewport viewport;
    MTLScissorRect scissor;
    if (!gx::EfbRect(&viewport, &scissor))
        return 0;
    auto e = gx::EfbOpen().encoder;
    if (!e)
        return 0;
    [e setViewport:viewport];
    [e setScissorRect:scissor];
    [e setVertexBuffer:g_unorm offset:0 atIndex:kBufferUnorm];
    int target = crowd == -2 ? EnhancedCrowdSize() : crowd;
    int count = target >= 0 ? target : selected.count;
    for (int i = 0; i < count; ++i) {
        int slot = selected.indices[i % selected.count];
        Point root = cache.entries[slot].position;
        if (target >= 0) {
            // Headless stress fixture. Draw captured geometry in a grid
            // in camera space without creating a single extra game actor.
            root = camera.world({(i % 4 - 1.5f) * 2, -1.3f, -7.f - 2 * (i / 4)});
        }
        submit(e, *cache.poses[slot], root);
    }
    g_bound.valid = false;
    gx::EfbForeign();
    return count;
}
} // namespace frozen
