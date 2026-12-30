// Included in mesh_draw.mm after BodyRenderer.hpp.
namespace frozen {
extern "C" void EnhancedSetBodies(bool on) {
    configured = on;
}

// Only the offscreen harness calls this. A GUI launch always uses the
// profile's choice, and can never enable the synthetic crowd.
extern "C" void EnhancedBodyTest(bool on, int count) {
    configured = on;
    tracing = true;
    crowd = count >= -2 && count <= drawLimit ? count : -1;
}

extern "C" void FEBodiesReset() {
    clearTags();
    scene = false;
    cache.reset();
    for (auto& p : pending)
        p = {};
    frames = recorded = rejected = kept = draws = peak = 0;
}

extern "C" void FEBodiesLevel(bool solo) {
    FEBodiesReset();
    enabled = configured && solo && NativeModernRender() && !gx::EfbNativeVerify();
    if (tracing)
        std::fprintf(stderr, "[body] active=%d crowd=%d\n", enabled, crowd);
}

extern "C" void FEBodyForget(const void* actor) {
    if (!enabled)
        return;
    invalidate(Key(actor), false);
    cache.forget(Key(actor));
}
extern "C" void FEBodySpawn(const void* actor, int team) {
    if (!enabled)
        return;
    FEBodyForget(actor);
    cache.spawn(Key(actor), team);
}
extern "C" bool FEBodyTracking(const void* actor) {
    return enabled && cache.find(Key(actor));
}
extern "C" void FEBodyFloor(const void* actor, const void* area) {
    if (!enabled)
        return;
    if (auto* a = cache.find(Key(actor))) {
        if (a->floor != Key(area))
            invalidate(Key(actor), false);
        cache.ground(*a, Key(area));
    }
}
extern "C" void FEBodyUnload(const void* area) {
    if (!enabled)
        return;
    invalidate(Key(area), true);
    cache.unload(Key(area));
}
extern "C" void FEBodyMark(const void* actor) {
    if (!enabled)
        return;
    if (auto* a = cache.find(Key(actor)))
        a->marked = true;
}
extern "C" void FEBodyUnlink(const void* actor) {
    if (!enabled)
        return;
    invalidate(Key(actor), false);
    if (cache.unlink(Key(actor)) && tracing)
        std::fprintf(stderr, "[body] kept=%u\n", ++kept);
}

extern "C" void FEBodyView(const float* view) {
    if (!enabled)
        return;
    if (scene) {
        // A second world view before the first list ended is ambiguous.
        FEBodiesReset();
        return;
    }
    std::memcpy(camera.view, view, sizeof(camera.view));
    std::memcpy(camera.projection, g_state.projection, sizeof(camera.projection));
    gotFog = false;
    scene = camera.valid();
}

extern "C" bool FEBodyValid(const void* actor, const float* pos, int team, int status, int health,
                            bool grounded, bool falling, bool attached, bool fading) {
    Observation observation{team, status, health, grounded, falling, attached, fading};
    Actor* a = cache.find(Key(actor));
    if (!a)
        return false;
    if (observation.valid() && cache.settled(*a, read(pos)))
        return true;
    invalidate(Key(actor), false);
    cache.cancel(*a);
    return false;
}

extern "C" bool FEBodyBegin(const void* actor, const float* pos, int update, float elapsed,
                            float duration) {
    if (!scene || !std::isfinite(duration) || duration <= 0)
        return false;
    Actor* a = cache.find(Key(actor));
    if (!a || !a->floor || a->marked)
        return false;
    if (a->reservation >= 0) {
        partKind = 1;
        hold = true;
        return true;
    }
    // A brief view before turning away may be our only chance to sample.
    // finishCaptures still requires two complete, matching poses. Never
    // start a new capture once the original has begun turning transparent.
    if (!(elapsed >= 0 && elapsed <= 0.5f * duration))
        return false;
    Pending* slot = nullptr;
    for (auto& p : pending) {
        if (p.serial == a->serial) {
            slot = &p;
            break;
        }
        if (!p.serial && !p.current)
            slot = &p;
    }
    if (!slot || slot->current)
        return false;
    slot->address = a->address;
    slot->serial = a->serial;
    slot->floor = a->floor;
    slot->current.reset(new (std::nothrow) Pose);
    recording = slot->current.get();
    if (!recording)
        return false;
    recording->root = read(pos);
    recording->update = update;
    partKind = 1;
    return true;
}
extern "C" bool FEBodyOpaque() {
    return hold && (partKind == 1 || partKind == 2);
}
extern "C" void FEBodyPart(int kind) {
    partKind = kind;
    if (recording)
        recording->expected |= kind;
}
extern "C" void FEBodyEnd() {
    recording = nullptr;
    partKind = 0;
    hold = false;
}

extern "C" void FEBodyTag(const void* packet) {
    if (!recording || !partKind)
        return;
    if (tagCount == pendingLimit * maxParts || (tagCount && tags[tagCount - 1].packet >= Key(packet))) {
        recording->failed = true;
        return;
    }
    tags[tagCount++] = {Key(packet), recording, partKind};
}
extern "C" void FEBodyLink(const void* packet) {
    if (!tagCount)
        return;
    if (linked.pose)
        linked.pose->failed = true; // a GX fallback missed this part
    linked = {};
    if (!packet)
        return;
    auto* tag = std::lower_bound(tags, tags + tagCount, Key(packet),
                                 [](const Tag& t, Key k) { return t.packet < k; });
    if (tag != tags + tagCount && tag->packet == Key(packet)) {
        linked = *tag;
    }
}

extern "C" void FEBodyFinish() {
    if (!scene)
        return;
    scene = false;
    FEBodyLink(nullptr);
    // The game also queues packets which produce no opaque lists. Only a
    // submitted list can fail capture. Require every expected body component
    // and the same topology on two updates in finishCaptures().
    clearTags();
    finishCaptures();
    int count = draw();
    if (tracing) {
        ++frames;
        draws += count;
        peak = std::max(peak, unsigned(count));
        if (frames % 60 == 0 || (draws == unsigned(count) && count))
            std::fprintf(stderr, "[body] frames=%u reserved=%u retained=%u draws=%u count=%d peak=%u\n",
                         frames, recorded, kept, draws, count, peak);
    }
}
} // namespace frozen
