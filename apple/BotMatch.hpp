// Included in ShellMenu.cpp so the duel uses the game's default MP setup.
#pragma once

extern "C" bool EnhancedMissionEnabled();
extern "C" bool EnhancedPollDuel(bool, bool, bool*);
extern "C" int EnhancedTakeDuelSound();
extern void EnhancedOpenLocalMultiplayer();
extern "C" int EnhancedDuelBotCount();
extern "C" int EnhancedDuelStage();
extern "C" int EnhancedDuelWeapons();
extern "C" int EnhancedDuelCharacter(int);
extern "C" int EnhancedDuelMinutes();
extern "C" int EnhancedDuelKills();
extern bool EnhancedAtDesk();

namespace duel {
static bool started; // Game image state is reset on each level reboot.
static int players, stage;
constexpr int returnToDesk = 6;
}

bool EnhancedDuelStarted() { return duel::started; }
int EnhancedDuelReturn() { return duel::returnToDesk; }

bool EnhancedDuelPort() {
    if (!duel::started || !g_bInMultiplayerMode || g_NumPlayers != duel::players ||
        !g_Shell.m_mpEnabled || g_Shell.m_mpMission != 7 || g_Shell.m_mpStage != duel::stage) return false;
    for (int i = 0; i < duel::players; ++i)
        if (g_Shell.m_mpControllerPort[i] != i) return false;
    return true;
}

bool EnhancedBotPort(int dev) {
    return dev > 0 && dev < duel::players && EnhancedDuelPort();
}

void EnhancedDuelMenu() {
    if (!EnhancedMissionEnabled()) return;
    const bool desk = EnhancedAtDesk() && g_inputMgr.CDeviceManager::IsReady(0);
    bool solo = desk;
    for (int i = 1; solo && i < 4; ++i) solo = !g_inputMgr.CDeviceManager::IsReady(i);
    bool local = false;
    const bool launch = EnhancedPollDuel(desk, solo, &local);
    if (desk) {
        const int sound = EnhancedTakeDuelSound();
        if (sound >= 0) g_Shell.PlayShellSound(sound);
    }
    if (!launch) return;
    if (local) return EnhancedOpenLocalMultiplayer();
    const int count = EnhancedDuelBotCount();
    const int stage = EnhancedDuelStage(), weapons = EnhancedDuelWeapons();
    if (count < 1 || count > 3 || stage < 1 || stage > 8 || weapons < 1 || weapons > 11) return;
    duel::players = 1 + count;
    duel::stage = stage;

    // Keep the pre-match shell in the in-memory reboot block. The match
    // cannot change the career, lobby settings or names restored on exit.
    g_Shell.SaveData();
    ResetMPSetup(&g_Shell);
    int active[] = {1, 1, count >= 2, count == 3};
    g_Shell.Save_ActiveWindowsFromIStudio(active);
    // ResetMPSetup already assigns one distinct team to each slot.
    const char* names[] = {"", "BOT 1", "BOT 2", "BOT 3"};
    for (int port = 0; port < duel::players; ++port) {
        g_Shell.m_mpControllerPort[port] = port;
        int model = EnhancedDuelCharacter(port);
        if (model >= 0 && model < 20) g_Shell.m_players[port].m_character = model;
        if (port) {
            strcpy(g_Shell.m_players[port].m_name, names[port]);
            g_Shell.m_players[port].m_rumble = 0;
        }
    }
    int minutes = EnhancedDuelMinutes(), kills = EnhancedDuelKills();
    int settings[] = {weapons, stage, minutes >= 1 && minutes <= 30 ? minutes : 5,
                      kills >= 1 && kills <= 30 ? kills : 5, 1, 1};
    g_Shell.SetupMultiPlayerLevelSettings(settings);
    g_Shell.m_mpEnabled = 1;
    duel::started = true;
    g_Shell.TurnShellOff();
}
