// MSL inserted into the mesh library, sharing its vertex output and GX
// fragment stage. Keep contraction off for the game math, as in its C++.
// The final projection follows the platform's normal GX math mode.
struct FEEmitter {
    float4 position, positionRange, velocity, velocityRange;
    float4 systemVelocity, systemAcceleration, acceleration;
    float4 start, startRange, end, endRange;
    float4 right, up, forward, size;
    float angle, angleRange, growth;
    uint rotate;
    float4 view[3];
    float projection[7];
    uint preview;
    float4 turn[3];
};
struct FEParticle {
    uint seed;
    float progress, age, systemAge, sine, cosine;
};

static float feRandom(thread uint& state) {
    state = 0x41c64e6du * state + 0x3039u;
    return float(state & 32767u) * 0.00003051851f;
}

static float3 feRotate(float3 v, float3 axis, float s, float c) {
#pragma METAL fp contract(off)
    const float3 k = (1.0f - c) * axis;
    const float3 diag = k * axis + c;
    const float3 turn = axis * s;
    const float xy = k.x * axis.y, xz = k.x * axis.z, yz = k.y * axis.z;
    return v.x * float3(diag.x, xy + turn.z, xz - turn.y)
         + v.y * float3(xy - turn.z, diag.y, yz + turn.x)
         + v.z * float3(xz + turn.y, yz - turn.x, diag.z);
}

static float3 feCorner(constant FEEmitter& e, FEParticle p, bool right, bool bottom,
                       thread uint4& rgba) {
#pragma METAL fp contract(off)
    uint seed = p.seed;
    float3 pos, vel;
    for (int i = 0; i < 3; ++i) pos[i] = e.positionRange[i] * feRandom(seed) + e.position[i];
    for (int i = 0; i < 3; ++i) vel[i] = e.velocityRange[i] * feRandom(seed) + e.velocity[i];
    float4 birth = e.startRange * feRandom(seed) + e.start;
    float4 death = e.endRange * feRandom(seed) + e.end;
    rgba = uint4((1.0f - p.progress) * birth + p.progress * death) & 255u;
    float width = e.size.y * feRandom(seed) + e.size.x;
    float height = e.size.w * feRandom(seed) + e.size.z;
    float3 origin = p.systemAge * e.systemVelocity.xyz +
                    (p.systemAge * p.systemAge) * e.systemAcceleration.xyz;
    float3 at = origin + (pos + (vel * p.age + (p.age * p.age) * e.acceleration.xyz));
    float3 r = e.right.xyz, u = e.up.xyz;
    if (e.rotate) {
        r = feRotate(r, e.forward.xyz, p.sine, p.cosine);
        u = feRotate(u, e.forward.xyz, p.sine, p.cosine);
    }
    float halfScale = 0.5f * (e.growth * p.progress + 1.0f);
    r *= halfScale * width;
    u *= halfScale * height;
    return (right ? at + r : at - r) + (bottom ? -u : u);
}

vertex VOut fe_particle(uint index [[vertex_id]],
                        constant FEEmitter& e [[buffer(0)]],
                        const device FEParticle* particles [[buffer(1)]],
                        constant float* unorm [[buffer(2)]]) {
    uint pid = index >> 2, vid = index & 3u;
    const bool right = vid == 1 || vid == 2;
    const bool bottom = vid >= 2;
    uint4 rgba;
    float3 point = feCorner(e, particles[pid], right, bottom, rgba);
    float3 eye;
    for (int i = 0; i < 3; ++i) {
        float4 row = e.view[i];
        eye[i] = row.x * point.x + row.y * point.y + row.z * point.z + row.w;
    }
    constant float* p = e.projection;
    VOut out;
    out.pos = float4(p[1]*eye.x + p[2]*eye.z, p[3]*eye.y + p[4]*eye.z,
                     p[5]*eye.z + p[6], -eye.z);
    out.pos.z += out.pos.w;
    if (e.preview) {
        // Match GX's Moved operation on the pending mouse turn. The game
        // has already positioned each corner relative to the latched eye.
        float4 v = float4(fast::divide(out.pos.x - p[2]*eye.z, p[1]),
                          fast::divide(out.pos.y - p[4]*eye.z, p[3]), eye.z, 1.0f);
        eye = float3(dot(e.turn[0], v), dot(e.turn[1], v), dot(e.turn[2], v));
        out.pos = float4(p[1]*eye.x + p[2]*eye.z, p[3]*eye.y + p[4]*eye.z,
                         p[5]*eye.z + p[6], -eye.z);
        out.pos.z += out.pos.w;
    }
    out.color0 = float4(unorm[rgba.x], unorm[rgba.y], unorm[rgba.z], unorm[rgba.w]);
    out.color1 = 0;
    if (kHasTex0) out.tex0 = float4(float(right), float(bottom), 1.0f, 0.0f);
    return out;
}
