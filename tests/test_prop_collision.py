"""Exercise the prop collision filter with synthetic GX geometry and contacts."""

import tempfile
import unittest
from pathlib import Path

from native import check_cpp

CHECK = r"""
#include "PropCollision.hpp"
#include <cassert>
#include <initializer_list>
#include <limits>

using namespace prop_collision;
using Byte = uint8_t;

// Stand-ins for the scene fields read by PropCollisionScene.hpp. No game data.
struct CVector3 {
    float x, y, z;
    CVector3(float x=0, float y=0, float z=0) : x(x), y(y), z(z) {}
};
struct CStaticObject;
struct Node {
    CStaticObject* prop = nullptr;
    bool player = false;
    auto AsStaticObject() { return prop; }
    bool AsPlayerObject() { return player; }
};
struct Line { CVector3 m_start, m_dir; Line& GetLine() { return *this; } };
struct CBullet : Node {
    int m_collisionId = 3;
    Node* m_pFiredBy = nullptr;
    bool projectile = true;
    Line m_worldFiber;
    CBullet* AsProjectile() { return projectile ? this : nullptr; }
};
struct Contact { CVector3 m_point, m_normal; };
struct CCollision {
    Node *m_pNode0, *m_pNode1;
    Contact* m_pContacts;
    int m_numContacts = 1;
    float m_fraction = .1f, m_time = .05f;
};
struct Address {
    unsigned offset;
    const float* data;
    unsigned addr() const { return offset; }
    operator const float*() const { return data; }
};
using MSHVertex_GC = Byte;
struct MSHDisplayList {
    unsigned unk_0x4[2], m_size, m_flags;
    Address m_positions, m_colors;
    const Byte* m_list;
};
struct Chunk { MSHDisplayList* m_list; };
struct Mesh { Chunk* m_chunks; int m_numChunks; };
struct Model { Mesh* m_pData; };
struct CStaticObjectFactory {
    static inline Model* fallen = nullptr;
    static Model* GetStaticMesh(int crc, int index) {
        assert(crc == 0x1943150F && index == -1);
        return fallen;
    }
};
struct Class { const char* m_name; };
struct Script { Class* m_class; };
struct CStaticObject : Node {
    Script* m_pScriptObject;
    Model* m_pMesh;
    enum { PATH_NONE, PATH_MOVING, PATH_PAUSED };
    int m_numAnimFrames = 0, m_flags = 0, m_pathState = PATH_NONE;
    bool visible = true, moving = false;
    bool IsDrawEnabled() const { return visible; }
    bool IsScriptMoving() const { return moving; }
    struct { float m[4][3]; } m_tm;
};
bool enhanced = true, g_bInMultiplayerMode = false;
extern "C" bool EnhancedMissionEnabled() { return enhanced; }

#include "PropCollisionScene.hpp"

void put(Byte* out, float f) {
    uint32_t bits;
    std::memcpy(&bits, &f, 4);
    for (int i = 0; i < 4; ++i) out[i] = bits >> (24 - 8*i);
}

int main() {
    // Square at z=0, translated to (700,10,12) and rotated 90 degrees.
    alignas(float) Byte positions[48]{};
    for (int i = 0; i < 4; ++i) {
        put(positions + i*12, float(i%2));
        put(positions + i*12 + 4, float(i/2));
    }
    Byte list[0x34 + 16]{};
    list[0x31] = 0x98;
    list[0x33] = 4;
    for (int i=0; i<4; ++i) list[0x34+i*4] = i;
    MSHDisplayList part{{4u << 16}, sizeof(list), 5, {16, (const float*)positions}, {64, nullptr}, list};
    Chunk chunks[] = {{&part}, {nullptr}};
    Mesh mesh{chunks, 1};
    Model model{&mesh};
    Class cls{"Mortar"};
    Script script{&cls};
    CStaticObject prop;
    prop.prop = &prop;
    prop.m_tm = {{{0,1,0},{-1,0,0},{0,0,1},{700,10,12}}};
    prop.m_pScriptObject = &script;
    prop.m_pMesh = &model;
    Node player;
    player.player = true;
    CBullet b;
    b.m_pFiredBy = &player;
    b.m_worldFiber = {{699.25f,10.75f,15},{0,0,-4}};
    Contact c{};
    CCollision cl{&prop,&b,&c};
    assert(keep(cl,b,.5f) && cl.m_fraction == .75f && cl.m_time == .375f);
    assert(c.m_point.z == 12 && c.m_normal.z == 1);
    // An actor at fraction .5 is now first. Test reverse pair, inside
    // the box (fraction zero), back face, shared edge and segment end.
    cl = {&b,&prop,&c,1,0,0};
    b.m_worldFiber = {{699.5f,10.5f,11},{0,0,1}};
    assert(keep(cl,b,1) && cl.m_fraction == 1 && c.m_normal.z == -1);
    cl = {&prop,&b,&c};
    b.m_worldFiber.m_dir.z = .9f;
    assert(!keep(cl,b,1)); // surface beyond this simulation step
    b.m_worldFiber = {{699.5f,10.5f,13},{0,0,1}};
    assert(!keep(cl,b,1)); // behind
    b.m_worldFiber = {{699.5f,10.5f,13},{1,0,0}};
    assert(!keep(cl,b,1)); // parallel
    b.m_worldFiber = {{699.5f,11.1f,13},{0,0,-2}};
    assert(!keep(cl,b,1)); // clear space inside original box
    auto unchanged = [&] {
        assert(keep(cl,b,.5f) && cl.m_fraction == .1f && cl.m_time == .05f);
    };
    enhanced=false; unchanged(); enhanced=true;
    g_bInMultiplayerMode=true; unchanged(); g_bInMultiplayerMode=false;
    for (int id : {4,6,9,10}) { b.m_collisionId=id; unchanged(); }
    b.m_collisionId=3;
    player.player=false; unchanged(); player.player=true;
    b.projectile=false; unchanged(); b.projectile=true;
    cls.m_name="MortarShell"; unchanged(); cls.m_name="Mortar";
    prop.m_numAnimFrames=2; unchanged(); prop.m_numAnimFrames=0;
    prop.m_flags=1; unchanged(); prop.m_flags=0;
    mesh.m_numChunks=2; unchanged(); mesh.m_numChunks=1;
    part.m_size--; unchanged(); part.m_size++;
    part.m_colors.offset++; unchanged(); part.m_colors.offset--;
    list[0x34]=4; unchanged(); list[0x34]=0;
    list[0x31]=0; unchanged(); list[0x31]=0x98;
    put(positions, std::numeric_limits<float>::infinity()); unchanged(); put(positions,0);
    assert(!keep(cl,b,1));

    // Sharing a script is insufficient. Only the fallen mesh qualifies.
    cls.m_name="BasicNeutralObject"; unchanged();
    CStaticObjectFactory::fallen=&model;
    assert(!keep(cl,b,1));
    enhanced=false; unchanged(); enhanced=true;
    g_bInMultiplayerMode=true; unchanged(); g_bInMultiplayerMode=false;
    prop.visible=false; unchanged(); prop.visible=true;
    prop.moving=true; unchanged(); prop.moving=false;
    prop.m_pathState=CStaticObject::PATH_PAUSED; unchanged();
    prop.m_pathState=CStaticObject::PATH_NONE;
    part.m_size--; unchanged(); part.m_size++;
    cls.m_name="M2_3_Chandelier"; unchanged();

    // Only the visible, parked Kübelwagen opts into the same surface test.
    for (const char* name : {"Kubelwagen", "KubelwagenIdle2", "TruckDestroy_3_2"}) {
        cls.m_name=name;
        unchanged();
    }
    cls.m_name="KubelwagenIdle";
    assert(!keep(cl,b,1));
    prop.visible=false; unchanged(); prop.visible=true;
    prop.moving=true; unchanged(); prop.moving=false;
    prop.m_pathState=CStaticObject::PATH_PAUSED; unchanged();
    prop.m_pathState=CStaticObject::PATH_MOVING; unchanged();
    prop.m_pathState=CStaticObject::PATH_NONE;
    enhanced=false; unchanged(); enhanced=true;
    g_bInMultiplayerMode=true; unchanged(); g_bInMultiplayerMode=false;
    b.m_collisionId=4; unchanged(); b.m_collisionId=3;

    // The first update reaches the interior of the box. Only the next
    // segment contacts the panel. A closer target still wins at .25.
    b.m_worldFiber={{699.75f,10.25f,13.5f},{0,0,-1}};
    assert(!keep(cl,b,1));
    b.m_worldFiber.m_start.z=12.5f;
    cl={&b,&prop,&c,1,0,0};
    assert(keep(cl,b,.5f) && cl.m_fraction==.5f && cl.m_time==.25f);
    assert(c.m_point.z==12 && c.m_normal.z==1);

    // Two distinct triangles with 16-bit indices. A detached third
    // vertex must not create a strip between them. Keep the nearer hit.
    Byte wide[0x34+6*8]{};
    wide[0x31]=0x90; wide[0x33]=6;
    Byte verts[259*12]{};
    for (int i=0; i<6; ++i) {
        wide[0x34+i*8] = i>=3;
        wide[0x35+i*8] = i%3;
        auto* p=verts+12*((i>=3?256:0)+i%3);
        put(p, i%3==1); put(p+4, i%3==2); put(p+8, i<3 ? 3 : 1);
    }
    auto identity=[](Vec p){return p;};
    auto trace = [&](Hit& hit, auto transform) {
        return triangles(wide,sizeof(wide),0,verts,259,transform,
                         [&](Vec a, Vec b, Vec c) { hit.test({0,0,4},a,b,c); });
    };
    Hit h;
    assert(trace(h,identity));
    assert(h.fraction==.25);
    Hit gap;
    put(verts+256*12,2);
    put(verts+257*12,3);
    put(verts+258*12,2);
    assert(trace(gap,[](Vec p){return p-Vec{1.5,.1,0};}));
    assert(gap.fraction>1);
    wide[0x33]=5;
    assert(!trace(h,identity));
}
"""


class PropCollisionTests(unittest.TestCase):
    def test_player_projectile_filter(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "game").mkdir()
            for header in ("SClsnContact", "projectilebullet", "staticmesh", "staticobjfactory"):
                (root / "game" / f"{header}.h").touch()
            check_cpp(CHECK, "-I", root)
