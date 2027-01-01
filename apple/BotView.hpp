// Included in Moh2.cpp. All render passes see the same choice, even if
// the Mac menu is used mid-frame. A paused game retains its projection.
#pragma once
#include "game/animplayer.h"

extern bool EnhancedDuelPort();
extern "C" bool EnhancedDuelSplit();
bool g_duelSingleView;

static void UpdateBodyCollisions() {
    // Bullet collision uses bones normally updated by another camera's
    // draw. Keep every body hittable even in fights outside the human view.
    for (int i = 0; i < g_NumPlayers; ++i) {
        auto* body = g_scene.GetPlayer(i)->m_pBody;
        if (!body || !body->IsDrawEnabled()) continue;
        CVector3 low, high;
        body->m_anim.UpdateSkeletonMatrices(body->m_bones, &low, &high);
        body->UpdateLocalBoundingVolume((ISceneNode::EVolumeType)3, low, high);
    }
}

static void UpdateHiddenBotView(int port, float dt) {
    if (port == 1) UpdateBodyCollisions();
    // Age the hidden player's messages to avoid stale popups when
    // switching back to split screen.
    auto* messages = g_pPopUpMessageHandler[port];
    if (messages && !g_Pause.bIsGamePaused() && !g_bMPEndLevel) {
        auto show = messages->m_show;
        messages->m_show = 0;
        messages->PopUpMessageHandler_Loop();
        messages->m_show = show;
    }
    g_scene.GetPlayer(port)->m_ui.Update(dt);
}
