// Included in proxtrig.cpp, where the level's private TriggerData is defined.
#include "game/LoopFade.hpp"
#include <cstring>

LoopFade LoopFade::select(const BSObject* owner, int bank, int flags, int volume) {
    if (!owner || !owner->m_class) return {};
    const char* name = owner->m_class->m_name;
    const bool generic = flags == -1 && !std::strcmp(name, "PlaySoundLoop");
    if (bank == 446) {
        if (generic || (flags == -1 && (!std::strcmp(name, "PlaySoundLoop_1_3_Fire") ||
                                       !std::strcmp(name, "PlayFireLoopParent"))))
            return {volume, owner->m_uniqueID};
        return {};
    }

    // Require both proximity messages. Exclude mission-controlled loops,
    // including the other SoundTrigger_Loop instances with no exit.
    if (!generic && !(flags == 117 && !std::strcmp(name, "SoundTrigger_Loop"))) return {};
    const auto* t = owner->m_trigger;
    if (!t || t->m_object != owner || !t->m_data) return {};
    const auto* d = Data(t);
    const bool proximity = contains(d->m_playerEnter, 66) && contains(d->m_playerLeave, 67);
    const bool activation = contains(d->m_playerEnter, 71) && contains(d->m_playerLeave, 167);
    if (!proximity && !activation) return {};

    LoopFade fade{volume, owner->m_uniqueID};
    if (d->m_shape == TRIGGER_CYLINDER) {
        fade.region = Region::Cylinder;
        fade.radius = Fixed(d->m_size0);
        fade.top = Fixed(d->m_size1);
        fade.bottom = Fixed(d->m_size2);
    } else if (d->m_shape == TRIGGER_BOX) {
        if (t < g_pTriggerObjects || t >= g_pTriggerObjects + g_pNumTriggers) return {};
        fade.region = Region::Box;
        fade.boxIndex = t - g_pTriggerObjects;
        fade.radius = Fixed(d->m_size0) * .5f;
        fade.top = -Fixed(d->m_size2) * .5f;
        fade.bottom = -Fixed(d->m_size1) * .5f;
    } else return {};
    return fade;
}

void LoopFade::mixAmbient(int* event, float x, float y, float z, float scale) const {
    float gain;
    float extent = radius;
    if (region == Region::Box) {
        if (boxIndex >= g_pNumTriggers) return;
        const auto* d = Data(&g_pTriggerObjects[boxIndex]);
        CMatrix m;
        ((const CQuaternion*)d->m_orientation)->GetMatrix(m);
        auto local = [&](int i) { return m.m[i][0]*x + m.m[i][1]*y + m.m[i][2]*z; };
        gain = box(local(0), local(1), local(2));
        extent = std::sqrt(radius*radius + top*top);
    } else {
        gain = cylinder(x, y, z);
    }
    const float distance = std::sqrt(x*x + y*y + z*z);
    event[5] = int(256.f * soften(distance * scale, extent * scale));
    event[9] = int(peak * gain + .5f);
}
