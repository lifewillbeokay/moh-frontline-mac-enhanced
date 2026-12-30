// Included beside BodyEvents.hpp. Keep live Metal objects out of the arena.
namespace frozen {
struct Archive {
    Cache<Pose> bodies;
    Pending requests[pendingLimit];
    bool active;
};
static Archive saved[6];

static bool copyPose(const std::unique_ptr<Pose>& src, std::unique_ptr<Pose>& dst) {
    if (!src) return true;
    dst.reset(new (std::nothrow) Pose(*src));
    return dst != nullptr;
}

extern "C" bool FEStateBodies(int slot, bool load) {
    if (slot < 0 || slot >= 6) return false;
    Archive& state = saved[slot];
    const auto& src = load ? state.bodies : cache;
    Archive copy{};
    copy.active = load ? state.active : enabled;
    copy.bodies.nextSerial = src.nextSerial;
    for (int i = 0; i < 32; ++i) copy.bodies.actors[i] = src.actors[i];
    for (int i = 0; i < capacity; ++i) {
        copy.bodies.entries[i] = src.entries[i];
        if (!copyPose(src.poses[i], copy.bodies.poses[i])) return false;
    }
    for (int i = 0; i < pendingLimit; ++i) {
        const Pending& from = load ? state.requests[i] : pending[i];
        Pending& to = copy.requests[i];
        to.address = from.address;
        to.floor = from.floor;
        to.serial = from.serial;
        if (!copyPose(from.previous, to.previous) || !copyPose(from.current, to.current))
            return false;
    }
    if (load) {
        clearTags();
        gotFog = scene = false;
        enabled = copy.active;
        cache = std::move(copy.bodies);
        for (int i = 0; i < pendingLimit; ++i)
            pending[i] = std::move(copy.requests[i]);
    } else {
        state = std::move(copy);
    }
    return true;
}

extern "C" void FEStateDropBodies() {
    for (auto& state : saved) state = {};
}
} // namespace frozen
