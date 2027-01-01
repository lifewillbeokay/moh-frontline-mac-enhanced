"""Check the shipping Metal corner function with synthetic emitters, without a disc."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APPLE = Path(__file__).resolve().parents[1] / "apple"

KERNEL = """
kernel void check(constant FEEmitter& e [[buffer(0)]],
                  const device FEParticle* ps [[buffer(1)]],
                  device float4* result [[buffer(2)]],
                  uint id [[thread_position_in_grid]]) {
    uint4 rgba;
    float3 at = feCorner(e, ps[id / 4], (id & 1u) != 0, (id & 2u) != 0, rgba);
    result[id * 2] = float4(at, 1);
    result[id * 2 + 1] = float4(rgba);
}
"""

TEST = r"""
#import <Metal/Metal.h>
#include "Particles.hpp"
#include <cassert>
#include <cmath>
#include <vector>

using namespace particles;
int main() {
    @autoreleasepool {
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        if (!device) return 77;
        MTLCompileOptions* options = [MTLCompileOptions new];
        if (@available(macOS 15.0, *)) {
            options.mathMode = MTLMathModeSafe;
        } else {
            options.fastMathEnabled = NO;
        }
        NSError *error = nil;
        const char *source = R"test(__SOURCE__)test";
        auto lib = [device newLibraryWithSource:[NSString stringWithUTF8String:source]
                                      options:options error:&error];
        if (!lib) { NSLog(@"%@", error); return 1; }
        auto pipeline = [device newComputePipelineStateWithFunction:[lib newFunctionWithName:@"check"]
                                                              error:&error];
        assert(pipeline);
        auto queue = [device newCommandQueue];
        const unsigned n = 8192;
        for (unsigned spin : {0u, 1u}) {
            Emitter e = {};
            e.rotate = spin;
            e.position = {-5, -5, -5};
            e.positionRange = {10, 10, 10};
            e.velocityRange = {3, 3, 3};
            e.systemVelocity = {4, 4, 4};
            e.systemAcceleration = {2, 2, 2};
            e.acceleration = {-7, -7, -7};
            e.startRange = {250, 0, 0, 0};
            e.start = {0, 255, 32, 180};
            e.endRange = {0, 0, 200, 0};
            e.end = {15, 30, 0, 0};
            e.right.x = e.up.y = e.forward.z = 1;
            e.size = {0.5f, 2, 1, 3};
            e.growth = 2;
            std::vector<Particle> inputs;
            std::vector<float> expected;
            uint32_t seed = 0xfedcba98u;
            for (unsigned i = 0; i < n; ++i) {
                const float t = float(i % 113) / 112, age = t * 2.5f, sys = float(i % 19) / 13;
                Particle p{seed, t, age, sys};
                float r[11];
                for (float& f : r) {
                    seed = uint32_t(1103515245ULL * seed + 12345);
                    f = float(seed & 32767) * 0.00003051851f;
                }
                assert(nextParticle(p.seed) == seed);
                const float angle = spin ? (r[10] - .25f) * 9 * t : 0;
                p.sine = std::sin(angle);
                p.cosine = std::cos(angle);
                inputs.push_back(p);
                float center[3];
                for (int j = 0; j < 3; ++j)
                    center[j] = (4*sys + (sys*sys)*2) + ((10*r[j]-5) + (3*r[j+3]*age - (age*age)*7));
                float w = (.5f + t) * (.5f + 2*r[8]), h = (.5f + t) * (1 + 3*r[9]);
                for (int corner = 0; corner < 4; ++corner) {
                    float x = corner & 1 ? w : -w, y = corner & 2 ? -h : h;
                    expected.insert(expected.end(), {
                        center[0] + x*p.cosine - y*p.sine, center[1] + x*p.sine + y*p.cosine,
                        center[2], 1, std::trunc((1-t)*(250*r[6]) + t*15),
                        std::trunc((1-t)*255 + t*30), std::trunc((1-t)*32 + t*(200*r[7])),
                        std::trunc((1-t)*180)});
                }
            }
            auto input = [device newBufferWithBytes:inputs.data() length:n*sizeof(Particle)
                                           options:MTLResourceStorageModeShared];
            auto output = [device newBufferWithLength:expected.size()*sizeof(float)
                                             options:MTLResourceStorageModeShared];
            auto cmd = [queue commandBuffer];
            auto enc = [cmd computeCommandEncoder];
            [enc setComputePipelineState:pipeline];
            [enc setBytes:&e length:sizeof(e) atIndex:0];
            [enc setBuffer:input offset:0 atIndex:1];
            [enc setBuffer:output offset:0 atIndex:2];
            [enc dispatchThreads:MTLSizeMake(n*4,1,1) threadsPerThreadgroup:MTLSizeMake(64,1,1)];
            [enc endEncoding];
            [cmd commit];
            [cmd waitUntilCompleted];
            assert(cmd.status == MTLCommandBufferStatusCompleted);
            const float* actual = static_cast<const float*>(output.contents);
            for (size_t i = 0; i < expected.size(); ++i) {
                if (actual[i] != expected[i]) {
                    fprintf(stderr, "spin %u corner %zu component %zu: %a vs %a\n",
                            spin, i/8, i%8, actual[i], expected[i]);
                    return 1;
                }
            }
        }
    }
}
"""


@unittest.skipUnless(sys.platform == "darwin", "requires Metal")
class ParticleTests(unittest.TestCase):
    def test_seed_corners_and_rgba(self) -> None:
        shader = (APPLE / "ParticleShader.hpp").read_text().split("vertex VOut", 1)[0]
        source = "#include <metal_stdlib>\nusing namespace metal;\n" + shader + KERNEL
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "particles"
            subprocess.run(
                ["clang++", "-std=c++17", "-O2", "-ffp-contract=off", "-fobjc-arc",
                 "-mmacosx-version-min=14.0",
                 "-framework", "Metal", "-framework", "Foundation", "-I", APPLE,
                 "-x", "objective-c++", "-", "-o", exe],
                input=TEST.replace("__SOURCE__", source), text=True, check=True,
            )
            result = subprocess.run([exe])
            if result.returncode == 77:
                self.skipTest("no Metal device")
            result.check_returncode()
