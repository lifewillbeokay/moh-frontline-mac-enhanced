// Included by the sound driver, under its existing sound-system lock.
#pragma once
#include "ea/snd/CameraAudio.hpp"

namespace mixer {
WorldAudio worldAudio;
static_assert(WorldAudio::voiceCount ==
              sizeof(snddrv.voices) / sizeof(snddrv.voices[0]));
}

extern "C" void EnhancedDirection(AXVPB*, u16, bool);
extern "C" void EnhancedElevation(AXVPB*, s16);
extern "C" void EnhancedOcclusion(AXVPB*, int, bool);

static void PlaceBankVoice(int voice, u16 angle, s16 height) {
    auto* v = chanpub(voice);
    if (v->channels != 1 || unsigned(v->chanVoice[0]) >= mixer::WorldAudio::voiceCount) return;
    const bool blocked = height && mixer::worldAudio.voices[voice].point.blocked;
    if ((v->renderMode & 4) && v->chanVoice[0] >= numhw()) {
        unsigned slot = v->chanVoice[0] - numhw();
        if (slot < mixer::SoftwareBlock::slots) {
            sources[slot] = {v->handle, height, angle};
            softwareBlock.filters[slot].set(v->handle, blocked);
        }
    }
    if (v->renderMode & 0x200) {
        auto* ax = snddrv.voices[v->chanVoice[0]].axvpb;
        EnhancedOcclusion(ax, v->handle, blocked);
        if (!EnhancedSpatialActive()) height = 0;
        if (height) EnhancedDirection(ax, angle, true);
        EnhancedElevation(ax, height == mixer::levelSource ? 0 : height);
    }
}

static void FollowCamera(int voice) {
    auto& world = mixer::worldAudio;
    auto& saved = world.voices[voice];
    if (!saved.point.elevation) return;
    const auto* v = chanpub(voice);
    if (!v->state || v->handle < 0 || saved.handle != v->handle || v->bank < 0 || v->channels != 1) {
        saved = {};
        return;
    }
    mixer::Bearing direction{};
    if (world.listener.project(saved.point, direction)) {
        PlaceBankVoice(voice, direction.angle, direction.height ? direction.height : mixer::levelSource);
    } else {
        PlaceBankVoice(voice, v->azimuth, saved.point.elevation);
    }
}

void BankPosition(int voice, u16 originIndex) {
    auto& world = mixer::worldAudio;
    if (unsigned(voice) >= world.voiceCount) return;
    auto& saved = world.voices[voice];
    const auto* v = chanpub(voice);
    if (!originIndex || originIndex > world.capacity || sndgs.opts.caps.speakers == 1 ||
        v->bank < 0 || v->channels != 1) {
        if (saved.point.elevation && saved.handle == v->handle && (v->renderMode & 0x200) &&
            v->channels == 1 && unsigned(v->chanVoice[0]) < world.voiceCount) {
            const bool placed = sndgs.opts.caps.speakers > 1 && v->bank >= 0 &&
                                (v->distance || v->azimuth != v->azimuthBase);
            EnhancedDirection(snddrv.voices[v->chanVoice[0]].axvpb, v->azimuth, placed);
        }
        saved = {};
        PlaceBankVoice(voice, v->azimuth, 0);
        return;
    }
    auto point = world.entries[originIndex - 1].point;
    // The bank polls sustained cues repeatedly. Keep the most recent door
    // test until the emitter moves or the channel starts another sound.
    if (saved.point.elevation && saved.handle == v->handle && saved.point.x == point.x &&
        saved.point.y == point.y && saved.point.z == point.z)
        point.blocked = saved.point.blocked;
    saved = {point, v->handle};
    FollowCamera(voice);
}

// SoundSync runs after the player camera has settled for this frame. Only
// update output filters and headphone inputs. Do not repan the original sends or restart cues.
void UpdateSoundCamera(const float camera[4][4]) {
    auto& world = mixer::worldAudio;
    world.listener.update(camera);
    if (!sndgs.voices || sndgs.opts.caps.speakers == 1) return;
    for (int i = 0; i < sndgs.numVoices && i < int(world.voiceCount); ++i) FollowCamera(i);
}
