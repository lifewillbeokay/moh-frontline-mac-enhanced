"""Test presentation geometry, the replay validator and optional Apple runtime hooks."""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / ".build/src/FrontlineDecompiled/src/game"
sys.path.insert(0, str(ROOT / "scripts"))
from smoke import validate


def run_cpp(snippet):
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "framing"
        subprocess.run(
            ["c++", "-std=c++17", "-x", "c++", "-", "-o", binary],
            input='#include "apple/Framing.hpp"\n#include <cassert>\n#include <cmath>\n'
            + snippet,
            text=True,
            cwd=ROOT,
            check=True,
        )
        subprocess.run([binary], check=True)


class WidescreenTests(unittest.TestCase):
    def test_window_fit_and_hud(self):
        run_cpp("""
int main() {
    using namespace framing;
    for (int width : {640, 720, 800, 1040}) {
        const float margin = 320 * (scale(width) - 1);
        assert(hudOffset(margin, false) == margin);
        assert(hudOffset(margin, true) == 0);
        if (width == 640) assert(margin == 0);
        else assert(std::abs((640 + 2 * margin) / 448 - aspect(width)) < 0.00001);
        for (int w : {600, 1280, 1920, 3440}) {
            const auto view = fit(w, 1080, width);
            assert(view.width <= w && view.height <= 1080.0001);
            assert(view.width == w || std::abs(view.height - 1080) < 0.001);
            assert(std::abs(view.width/view.height - aspect(width)) < 0.00001);
        }
    }
    assert(fit(1920,1080,800).width == 1920);
    assert(fit(2560,1600,720).height == 1600);
    assert(fit(3440,1440,1040).width == 3360);
    assert(useFog(true,255,0,255));
    assert(!useFog(false,255,0,255));
    assert(!useFog(true,180,200,230));
}
""")

    @unittest.skipUnless((GAME / "player.cpp").exists(), "requires local game build")
    def test_runtime_projection_and_scope_mask(self):
        # Compile the functions from the local build with a recording
        # sprite. This needs no game artwork, save or unlocked sniper rifle.
        player = (GAME / "player.cpp").read_text()
        camera = (GAME / "camera.cpp").read_text()
        self.assertIn("NativeOverlayMargins(current->m_pSprite0,", player)
        mask = re.search(
            r"static inline void SetQuadX\([^\n]+;\n.*?\n}\n#endif\n\nstatic inline void SetQuadX\(.*?\n}",
            player,
            re.DOTALL,
        )
        projection = re.search(
            r"void CCamera::SetPerspective\(.*?\n}", camera, re.DOTALL
        )
        sprite = (GAME / "sprite.cpp").read_text()
        edge = re.search(
            r"static inline float EnhancedOverlayX\(.*?\n}", sprite, re.DOTALL
        )
        self.assertIsNotNone(edge)
        self.assertIn("GXPosition3s16(EnhancedOverlayX(", sprite)
        self.assertIsNotNone(mask)
        self.assertIsNotNone(projection)
        run_cpp(
            """
#define FRONTLINE_NATIVE
struct _spritepolyvert { float u,v,x,y,z; unsigned char color[4]; };
struct CSprite {
    enum EPolyPrimType { quad=5 };
    int draws=0;
    float sides[4]{};
    void DrawPoly(_spritepolyvert* v, int count, EPolyPrimType kind) {
        assert(kind==quad && count==4 && draws<2);
        for(int i=0;i<4;i++) {
            assert(v[i].u==0 && v[i].v==0);
            assert(v[i].y==(i<2 ? 0 : 448));
        }
        assert(v[0].x==v[3].x && v[1].x==v[2].x);
        sides[2*draws]=v[0].x;
        sides[2*draws+1]=v[1].x;
        draws++;
    }
};
struct CCamera {
    float m_xScale,m_yScale;
    bool m_projectionValid,m_frustumValid,m_perspective;
    void SetPerspective(float,float);
};
float g_nativeWideMargin,g_nativeWideScale;
#ifdef FRONTLINE_NATIVE
"""
            + mask.group()
            + "\n"
            + edge.group()
            + "\n"
            + projection.group()
            + """
int main(){
    for(int width : {640,720,800,1040}) {
        CSprite sprite;
        CCamera camera{};
        g_nativeWideScale=framing::scale(width);
        g_nativeWideMargin=320*(g_nativeWideScale-1);
        camera.SetPerspective(0.6f,0.45f);
        assert(std::abs(camera.m_yScale-std::tan(0.45f))<1e-6);
        assert(std::abs(camera.m_xScale-std::tan(0.6f)*g_nativeWideScale)<1e-6);
        NativeOverlayMargins(&sprite,0,0,640,448);
        if(width==640) { assert(!sprite.draws); continue; }
        assert(sprite.draws==2);
        // Integer GX vertex conversion must not open a gap at the far edges.
        const float m = g_nativeWideMargin;
        assert(int(EnhancedOverlayX(sprite.sides[0],m)) <= -m);
        assert(int(EnhancedOverlayX(sprite.sides[3],m)) >= 640+m);
        assert(EnhancedOverlayX(320,m)==320 && EnhancedOverlayX(640,m)==640);
        assert(EnhancedOverlayX(0,0)==0 && EnhancedOverlayX(640,0)==640);
        assert(sprite.sides[0]==-g_nativeWideMargin && sprite.sides[1]==0);
        assert(sprite.sides[2]==640 && sprite.sides[3]==640+g_nativeWideMargin);
    }
}
"""
        )

    def test_replay_rejects_wrong_placement_and_lost_projection(self):
        good = """[check] Metal samples=1
[check] classic=1 scale=1 aa=1 frame=640x448 visible=20 playing=0
[check] opened 6_1
[check] HUD margin=202.667 shift=202.667
[check] classic=1 scale=1 aa=1 frame=1040x448 visible=30 playing=1
[check] forward
[check] forward xy=1,1 attached=0 path=0
[check] forward xy=1,2 attached=0 path=0
[check] fire
[check] player shot
[check] classic=1 scale=1 aa=1 frame=1040x448 visible=35 playing=1
[check] classic=1 scale=1 aa=1 frame=1040x448 visible=40 playing=0
[check] classic=1 scale=1 aa=1 frame=1040x448 visible=50 playing=1"""
        self.assertEqual(validate(good, 1, 1, True, "21:9"), (4, 3))
        for changed in (
            good.replace("640x448", "1040x448"),
            good.replace("shift=202.667", "shift=0.000"),
            good.replace("1040x448 visible=40", "640x448 visible=40"),
            good.replace("visible=50 playing=1", "visible=50 playing=0"),
        ):
            with self.assertRaises(ValueError):
                validate(changed, 1, 1, True, "21:9")
