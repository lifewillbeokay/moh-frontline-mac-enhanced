"""Exercise camera projection and bank voice reuse without a disc or audio device."""

import tempfile
import unittest
from pathlib import Path

from native import check_cpp

ROOT = Path(__file__).resolve().parents[1]

CHECK = r"""
#include "CameraAudio.hpp"
#include "SoftwareBlock.hpp"
#include <cassert>
#include <limits>
using u16 = uint16_t;
using s16 = int16_t;

struct AXVPB {
    bool positioned;
    u16 angle;
    s16 height;
} channel;
struct { struct { AXVPB* axvpb; } voices[61]; } snddrv;
struct Channel {
    int handle, bank, channels, state, renderMode, chanVoice[1];
    u16 azimuth, azimuthBase, distance;
} bank[2];
struct {
    struct { struct { int speakers; } caps; } opts;
    Channel* voices;
    int numVoices;
} sndgs;
struct { int handle; s16 elevation; u16 angle; } sources[mixer::SoftwareBlock::slots];
int numhw() { return 1; }
Channel* chanpub(int i) { return bank+i; }
extern "C" void EnhancedDirection(AXVPB* ax, u16 angle, bool placed) {
    ax->positioned = placed;
    ax->angle = angle;
}
extern "C" void EnhancedElevation(AXVPB* ax, s16 height) { ax->height = height; }
mixer::SoftwareBlock softwareBlock;
mixer::Muffle filter;
bool spatial = true;
bool EnhancedSpatialActive() { return spatial; }
extern "C" void EnhancedOcclusion(AXVPB*, int handle, bool blocked) { filter.set(handle, blocked); }
#include "BankPosition.hpp"

int main() {
    auto& w = mixer::worldAudio;
    float base[4][4] = {{1,0,0}, {0,1,0}, {0,0,1}, {5,10,1}};
    float turn[4][4] = {{0,-1,0}, {1,0,0}, {0,0,1}, {5,10,1}};
    mixer::Origin front{5,20,1,mixer::levelSource}, right{15,10,1,mixer::levelSource};
    front.blocked = right.blocked = true;
    auto id = w.store(0, 10, front);
    auto next = w.store(0, 11, right);
    assert(id && next && id != next && !w.find(id,11));
    w.release(id,11);
    assert(w.find(id,10));
    sndgs.voices = bank;
    sndgs.numVoices = 2;
    sndgs.opts.caps.speakers = 2;
    snddrv.voices[0].axvpb = &channel;
    bank[0] = {27,1,1,1,0x200,{0},0,0,0};
    bank[1] = {28,6,1,1,4,{1},0,0,0};
    UpdateSoundCamera(base);
    BankPosition(0,id);
    BankPosition(1,next);
    assert(channel.positioned && channel.angle == 0 && channel.height == 0);
    assert(sources[0].handle == 28 && sources[0].angle == 16384);
    assert(filter.blocked && softwareBlock.filters[0].blocked);
    // A bank poll mustn't reinstate an old obstruction after the door opens.
    w.voices[0].point.blocked = false;
    BankPosition(0,id);
    assert(!filter.blocked);
    UpdateSoundCamera(turn);
    assert(channel.angle == 49152 && sources[0].angle == 0);
    // Movement and crouch change the direction even at constant yaw.
    base[3][0] = 15;
    UpdateSoundCamera(base);
    assert(channel.angle == 57344);
    base[3][0] = 5;
    base[3][2] = -9;
    UpdateSoundCamera(base);
    assert(channel.height == 4500 && sources[0].elevation == 4500);
    // A moving emitter updates in place. Another event must not hijack it.
    assert(w.store(id, 10, {5,10,1,9000}) == id);
    BankPosition(0,id);
    assert(channel.height == 9000 && !filter.blocked);
    w.release(id,10);
    auto again = w.store(0,12,right);
    assert(again == id && !w.find(id,10));
    UpdateSoundCamera(base);
    assert(channel.height == 9000);
    // The driver initializes a local sound in a recycled hardware slot.
    bank[0].handle = 31;
    channel = {};
    UpdateSoundCamera(turn);
    assert(!channel.positioned && !w.voices[0].point.elevation);
    BankPosition(0,again);
    assert(channel.positioned && filter.blocked);
    BankPosition(0,0);
    UpdateSoundCamera(base);
    assert(!channel.positioned && !channel.height && !filter.blocked);
    spatial = false;
    bank[0].handle = 32;
    BankPosition(0,again);
    assert(filter.blocked && !channel.positioned && !channel.height);
    BankPosition(0,0);
    bank[1].state = 0;
    UpdateSoundCamera(turn);
    assert(!w.voices[1].point.elevation);
    sndgs.opts.caps.speakers = 1;
    BankPosition(0,again);
    assert(!channel.positioned);
    mixer::Bearing out{};
    assert(!w.listener.project({5,10,1,1},out));
    assert(!w.listener.project({0,0,std::numeric_limits<float>::infinity(),1},out));
    base[0][0] = std::numeric_limits<float>::quiet_NaN();
    UpdateSoundCamera(base);
    assert(!w.listener.project(front,out));
    w = {};
    for (int n=0; n<int(w.capacity); ++n) assert(w.store(0,n,front));
    assert(!w.store(0,300,right));
    assert(w.find(1,0)->x == front.x);
}
"""


class CameraAudioTests(unittest.TestCase):
    def test_world_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ea/snd").mkdir(parents=True)
            (root / "ea/snd/CameraAudio.hpp").symlink_to(ROOT / "apple/CameraAudio.hpp")
            check_cpp(CHECK, "-I", root)
