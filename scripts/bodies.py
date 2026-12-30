"""Observe original campaign cleanup and capture only complete Metal draws."""


def integrate_bodies(edit, files, root):
    game = "FrontlineDecompiled/src/game/"
    mesh = "platform/src/mesh/"
    for name in ("Bodies.hpp", "BodyRenderer.hpp", "BodyEvents.hpp"):
        files[mesh + name] = (root / "apple" / name).read_text()
    header = "BodyHooks.hpp"
    files[game + header] = (root / "apple" / header).read_text()

    def hook(name, before, after):
        path = game + name + ".cpp"
        edit(path, before, after)
        if '#include "BodyHooks.hpp"' not in files[path]:
            files[path] = '#include "BodyHooks.hpp"\n' + files[path]

    edit(
        "apps/shared/Bridge/FrontlineBridge.h",
        "void EnhancedSetLook(float aim, float scope);",
        "void EnhancedSetBodies(bool on);\nvoid EnhancedSetLook(float aim, float scope);",
    )
    files["platform/src/settings.cpp"] += """
// Matched headless windows, including an inverted second pass. This clock
// selects synthetic draws only. It never advances a game object.
extern "C" int EnhancedCrowdSize() {
    static const int sizes[] = {0,1,8,16,16,8,1,0};
    long long t = BenchMicros()/1000000;
    return measuring && t >= 88 && t < 152 ? sizes[(t-88)/8] : -1;
}
"""
    headless = "apps/headless/main.cpp"
    edit(
        headless,
        "int main(int argc, char** argv) {",
        'extern "C" void EnhancedBodyTest(bool, int);\nint main(int argc, char** argv) {',
    )
    edit(
        headless,
        "    frontline::StartGame(gameMain);\n    if (const char* rate",
        """    if (std::getenv("FE_SMOKE") && std::getenv("FE_BODIES")) {
        const char* crowd = std::getenv("FE_TEST_CROWD");
        EnhancedBodyTest(std::atoi(std::getenv("FE_BODIES")) == 1, crowd ? std::atoi(crowd) : -1);
    }
    frontline::StartGame(gameMain);
    if (const char* rate""",
    )

    draw = mesh + "mesh_draw.mm"
    edit(draw, "#include <algorithm>", '#include "Bodies.hpp"\n#include <algorithm>')
    edit(
        draw,
        "bool Call(const uint8_t* list, uint32_t size) {",
        """#include "BodyRenderer.hpp"
#include "BodyEvents.hpp"

bool Call(const uint8_t* list, uint32_t size) {""",
    )
    edit(
        draw,
        "    if (b.vertices != buffer) {",
        """    if (frozen::scene && !frozen::gotFog && g_bin == NATIVE_BIN_WORLD)
        frozen::noteFog(frag);
    if (frozen::linked.pose) {
        auto& tag = frozen::linked;
        if (!tag.pose->failed && !frozen::capture(*tag.pose,tag.part,*mesh,buffer,vx,px))
            tag.pose->failed = true;
        tag = {};
    }
    if (b.vertices != buffer) {""",
    )
    edit(
        mesh + "mesh.cpp",
        "void frontline::os::ResetMeshes() {",
        """extern "C" void FEBodiesReset();
void frontline::os::ResetMeshes() {
    FEBodiesReset();""",
    )

    start = "    NativeCorpsesLevelStart(g_bInMultiplayerMode);"
    hook("mainloop", start, start + "\n    FEBodiesLevel(!g_bInMultiplayerMode);")
    for call in ("Shutdown", "Reset"):
        anchor = (
            "    NativeCorpsesReset();\n#endif\n    g_AnimObjFactory." + call + "();"
        )
        hook("mainloop", anchor, "    FEBodiesReset();\n" + anchor)
    hook(
        "objcreate",
        "    ArmSoldier(soldier);",
        "    ArmSoldier(soldier);\n    FEBodySpawn(soldier, data->m_team);",
    )
    hook(
        "objcreate",
        "void BSGO_Soldier::Destroy() {",
        "void BSGO_Soldier::Destroy() {\n    FEBodyForget(m_soldier);",
    )
    hook(
        "anim_obj",
        "    ISubject::MarkForDestruction(flags);",
        "    FEBodyMark(this);\n    ISubject::MarkForDestruction(flags);",
    )
    hook(
        "scene",
        "        m_numAnim--;",
        "        m_numAnim--;\n        FEBodyUnlink(anim);",
    )

    # Retire synchronously on detach and on insertion, even if a block is
    # immediately reused for a compartment with the same address and ID.
    hook(
        "world_object",
        "                old.m_drawEnabled = false;",
        "                FEBodyUnload(&old);\n                old.m_drawEnabled = false;",
    )
    init = "            c.Init(req.m_index, req.m_block, req.m_cpt, req.m_cdb);"
    hook("world_object", init, "            FEBodyUnload(&c);\n" + init)
    hook(
        "anim_obj",
        "    return lift;",
        """    if (FEBodyTracking(this)) {
        const void* floor = NULL;
        if (result != CLSN_NONE && clsn.m_pContacts && g_pWorld) {
            for (auto* c = g_pWorld->m_compartments.begin(); c != g_pWorld->m_compartments.end(); c = c->next) {
                if (clsn.m_pContacts->m_pVolume == c->value.GetLocalBoundingVolume((ISceneNode::EVolumeType)0)) {
                    if (floor) { floor = NULL; break; }
                    floor = &c->value;
                }
            }
        }
        FEBodyFloor(this, floor);
    }
    return lift;""",
    )
    files[game + "anim_obj.cpp"] = (
        '#include "game/world_object.h"\n#include "game/mainloop.h"\n'
        + files[game + "anim_obj.cpp"]
    )

    hook(
        "scene",
        "        NativeFrameView(view,",
        "        FEBodyView(&view[0][0]);\n        NativeFrameView(view,",
    )
    hook(
        "renderlist",
        "        FinishBin(bin);",
        """        FinishBin(bin);
        // Last opaque bin. The world alpha bin is 4, the weapon clears depth at 8.
        if (bin->m_type == 3 && (!bin->m_pNext || bin->m_pNext->m_type > 3)) FEBodyFinish();""",
    )
    # Also revoke an accepted pose on a change of allegiance, revival,
    # fall or teleport while the soldier is outside the camera.
    update = "int CSoldierObject::BeginUpdate(float dt) {"
    hook(
        "Soldier_object",
        update,
        """static bool BodyEligible(CSoldierObject* s) {
    if (!FEBodyTracking(s)) return false;
    auto* filter = s->m_aiDoodad.m_pFilter;
    auto* ai = filter ? filter->m_pAIObject : NULL;
    return FEBodyValid(s, s->m_tm.m[3], ai ? ai->m_status.m_vars[5] : -1,
        ai ? ai->m_status.m_vars[13] : -1, ai ? ai->m_status.m_vars[0] : -1,
        s->field_0x2454, s->m_falling, s->CAnimObject::m_attached || s->m_attachedToLocation,
        s->m_fading && s->m_pScriptObject && !g_cheats.field_0xF);
}

int CSoldierObject::BeginUpdate(float dt) {
    BodyEligible(this);""",
    )
    hook(
        "Soldier_object",
        "    CAnimObject::Draw(local);\n    m_face.Draw(local);",
        """    bool observe = m_fading && BodyEligible(this) &&
        FEBodyBegin(this, m_tm.m[3], GetFrameCount(), m_fadeTime, m_fadeDuration);
    CAnimObject::Draw(local);
    if (observe) FEBodyPart(2);
    m_face.Draw(local);
    if (observe) FEBodyPart(0);
    u32 bodyHead = observe ? FindAttachPoint("head") : (u32)-1;""",
    )
    hook(
        "Soldier_object",
        "            if (obj->IsDrawEnabled()) {\n                mesh->Draw(local, 0);",
        """            if (obj->IsDrawEnabled()) {
                if (i == bodyHead) FEBodyPart(4);
                mesh->Draw(local, 0);
                if (i == bodyHead) FEBodyPart(0);""",
    )
    hook(
        "Soldier_object",
        "            mesh->Draw(local, 0);\n            break;",
        """            if (i == bodyHead) FEBodyPart(4);
            mesh->Draw(local, 0);
            if (i == bodyHead) FEBodyPart(0);
            break;""",
    )
    hook(
        "Soldier_object",
        "    m_shadow.Draw(ctx);",
        "    if (observe) FEBodyEnd();\n    m_shadow.Draw(ctx);",
    )
    hook(
        "animated",
        "    if (m_animFlags & 0x100) {",
        "    if ((m_animFlags & 0x100) && !FEBodyOpaque()) {",
    )

    # Match by packet address, not by texture, mesh ID or actor address.
    # Different soldiers can share every material and even the same face.
    hook(
        "dmesh",
        "    memcpy(packet.m_ptr, data, sizeof(DMRenderObject_T));",
        "    if (m_numLists) FEBodyTag(packet.m_ptr);\n    memcpy(packet.m_ptr, data, sizeof(DMRenderObject_T));",
    )
    hook(
        "dmesh",
        "            if (morphed) {\n                GXCallDisplayList",
        "            FEBodyLink(data);\n            if (morphed) {\n                GXCallDisplayList",
    )
    hook(
        "dmesh",
        "        GXSetProjectionv(proj);",
        "        FEBodyLink(NULL);\n        GXSetProjectionv(proj);",
    )
    hook(
        "staticmesh",
        "        memcpy(packet.m_ptr, modelView, sizeof(modelView));",
        "        if (m_chunks->m_list) FEBodyTag(packet.m_ptr);\n        memcpy(packet.m_ptr, modelView, sizeof(modelView));",
    )
    hook(
        "staticmesh",
        "                GXCallDisplayList(list->m_list, list->m_size);",
        """                FEBodyLink(&data[i]);
                GXCallDisplayList(list->m_list, list->m_size);
                FEBodyLink(NULL);""",
    )
