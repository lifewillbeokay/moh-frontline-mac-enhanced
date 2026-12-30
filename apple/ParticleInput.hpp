// Included in RenderSystem after the game's culling, emission rate,
// distance fade, camera setup and texture binding. A failed submission
// leaves the seed and count alone and continues through the GX loop.
auto vector3 = [](const CVector3& v) -> particles::Vec { return {v.x, v.y, v.z, 0}; };
auto rgba = [](const float* v) -> particles::Vec { return {v[0], v[1], v[2], v[3]}; };
particles::Emitter emitter = {
    vector3(pos0), vector3(posRange), vector3(vel0), vector3(velRange),
    vector3(sysVel), vector3(sysAccel), vector3(accel),
    rgba(start), rgba(startRange), rgba(end), rgba(endRange),
    vector3(right), vector3(up), vector3(fwd),
    {size0.x, widthRange, size0.y, heightRange}, rot0, rotRange, growth, rotate
};
const particles::Timeline timeline = {
    (int)m_emitTime, delay, rate, lastEmit, tStep, ageStep, sysAgeStep,
    {uint32_t(seed), t, age, sysAge, 0, 1}
};
const auto submitted = EnhancedParticles(&emitter, &timeline, &g_CurrentSeed, &g_ParticleCounter);
if (submitted == particles::Rendered) {
    GXSetCurrentMtx(0);
    return 1;
}
