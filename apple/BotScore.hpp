// Included in UserInterface.cpp. Use the game's multiplayer font, team
// colors and score counters. The upper left stays free for pickup notices.
#pragma once

static void DrawDuelScore(CFont& font, CSprite& back, float minutes) {
    float sx, sy;
    font.GetScale(sx, sy);
    font.SetScale(1, 1);
    float right = CScreen::GetCurrent()->GetWidth() - 22.f;
    // Reserve room for two-digit scores. With three players the clock
    // goes between YOU and B1. With four it goes between B1 and B2.
    float column = g_NumPlayers == 2 ? 72.f : 75.f;
    float left = right - column * (g_NumPlayers + 1) - 12;
    float first = left + column * .5f + 9;
    int timer = g_NumPlayers == 4 ? 2 : 1;
    _spritepolyvert plate[4];
    memcpy(plate, s_quadVerts, sizeof(plate));
    plate[0].x = plate[3].x = left;
    plate[1].x = plate[2].x = right;
    plate[0].y = plate[1].y = 14;
    plate[2].y = plate[3].y = 44;
    for (auto& v : plate) v.color[3] = 82;
    back.DrawPoly(plate, 4, (CSprite::EPolyPrimType)5);

    auto label = [&](float center, const CColor& color, char* text) {
        float x, y, width, height;
        FONT_getrecta(font.m_font, text, &x, &y, &width, &height);
        font.SetColor(color);
        font.DrawText(center - (int)(width * .5f), 18, text);
    };
    char text[32];
    int seconds = minutes > 0 ? (int)ceilf(minutes * 60.f) : 0;
    sprintf(text, "%d:%02d", seconds / 60, seconds % 60);
    label(first + timer * column, seconds <= 30 ? CColor(128, 72, 48, 128) : CColor(128, 128, 116, 128), text);
    for (int i = 0; i < g_NumPlayers; ++i) {
        int score = g_Shell.GetMPPlayerStats(i)->m_goalScore;
        if (!i) sprintf(text, "YOU %d", score);
        else if (g_NumPlayers == 2) sprintf(text, "%d BOT", score);
        else sprintf(text, "B%d %d", i, score);
        label(first + (i < timer ? i : i + 1) * column, teamColors[g_scene.GetPlayer(i)->m_team], text);
    }
    font.SetScale(sx, sy);
}
