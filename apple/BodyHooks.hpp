#pragma once
// The game sends observations synchronously to the host. No game pointer is
// dereferenced there. Packet keys expire at the end of the current render list.
extern "C" {
void FEBodiesLevel(bool solo);
void FEBodiesReset();
void FEBodySpawn(const void* actor, int team);
void FEBodyForget(const void* actor);
void FEBodyMark(const void* actor);
void FEBodyUnlink(const void* actor);
bool FEBodyTracking(const void* actor);
void FEBodyFloor(const void* actor, const void* area);
void FEBodyUnload(const void* area);
void FEBodyView(const float* view);
bool FEBodyValid(const void* actor, const float* pos, int team, int status, int health, bool grounded,
                 bool falling, bool attached, bool fading);
bool FEBodyBegin(const void* actor, const float* pos, int update, float elapsed, float duration);
void FEBodyPart(int kind);
void FEBodyEnd();
bool FEBodyOpaque();
void FEBodyTag(const void* packet);
void FEBodyLink(const void* packet);
void FEBodyFinish();
}
