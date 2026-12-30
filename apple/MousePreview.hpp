// Included inside the Metal backend's private namespace. One camera sample
// per solo scene. The game thread also owns the draw list and the uniforms.
struct MousePreview {
    bool armed = false;
    uint32_t first = 0;
    float gain = 1, pitch = 0;
    ReplayMotion motion{};

    void arm(float scale, float angle) {
        // Gameloop_Loop builds the eye BEFORE g_scene.Update applies this
        // tick's mouse input. The last take is still missing from that eye.
        const uint32_t end = frontline::LookTakes();
        first = end ? end - 1 : 0;
        armed = true;
        gain = scale;
        pitch = angle;
    }

    void sample(const float worldToEye[3][4]) {
        const bool ready = armed;
        armed = false;
        if (motion.moves[kDrawWorld]) ++g_vertexGeneration;
        motion = {};
        if (!ready || !frontline::IsPlaying()) return;
        float right = 0, up = 0;
        frontline::PendingLook(first, &right, &up); // read-only, including unsampled counts
        LookTurn turn{};
        if (!controls::turn(gain, pitch, right, up, turn)) return;

        FrameView eye{};
        eye.valid = true;
        eye.flags = kViewLook;
        std::memcpy(eye.view, worldToEye, sizeof(eye.view));
        // No previous pose, velocity, translation or zoom prediction. Use
        // only the rotation about world up and eye right, even for scenery.
        if (FrameMotion(eye, {}, 0, &turn, {}, motion)) ++g_vertexGeneration;
    }

    bool copy(float rows[3][4], const float* projection) const {
        if (!motion.moves[kDrawWorld] || (g_drawClass != kDrawWorld && g_drawClass != kDrawSky) ||
            projection[0] != 0 || projection[1] == 0 || projection[3] == 0) return false;
        std::memcpy(rows, motion.move[kDrawSky], sizeof(motion.move[kDrawSky]));
        return true;
    }
} preview;
