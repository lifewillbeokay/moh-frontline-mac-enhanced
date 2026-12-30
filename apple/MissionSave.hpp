#pragma once
#include "game/Pause.h"

// Included in ShellMenu.cpp to reuse the original CRC, endianness conversion
// and level table. A read never replaces the running mission's shell state.
extern "C" bool EnhancedMissionEnabled();

namespace restore {
alignas(32) static u8 image[SHELL_SAVE_SIZE];
static int slot = -1;
static bool pending;
static constexpr int resumeCampaign = 5;

static int read(CMemoryCard& card) {
    if (!card.OpenSlot(0) || card.IsFormated() != 1 || !card.Is8KCard(0)) return -1;
    int chosen = -1;
    if (card.ArePrefsPresent()) {
        SShellPrefs prefs{};
        if (!card.LoadPrefs((u8*)&prefs, sizeof(prefs)) ||
            memcmp(prefs.m_signature, "Frontline", sizeof(prefs.m_signature)) ||
            prefs.m_saveSlot >= CARD_MAX_FILE) return -1;
        chosen = prefs.m_saveSlot;
    } else {
        // A single imported GCI has no companion preferences. Never guess
        // between multiple careers or fall back from a broken preference.
        for (int i = 0; i < CARD_MAX_FILE; ++i) {
            if (!card.IsSaveGamePresent(i)) continue;
            if (chosen >= 0) return -1;
            chosen = i;
        }
    }
    if (chosen < 0 || !card.Open(chosen, false)) return -1;
    bool ok = card.Read(image, sizeof(image));
    if (!card.Close() || !ok) return -1;
    u32 checksum;
    memcpy(&checksum, image + SHELL_CRC_SIZE, sizeof(checksum));
    if (!g_Shell.CheckDataCRC(image, SHELL_CRC_SIZE, __builtin_bswap32(checksum))) return -1;
    SwapShellSave(image);
    // Use the campaign's Continue destination. The last played map can
    // instead be a replay or a stage which was just completed.
    const int mission = image[offsetof(CShellMenu, field_0xC)];
    const int stage = image[offsetof(CShellMenu, field_0xD)];
    const int layout = image[offsetof(CShellMenu, m_controllerSetting)];
    const int difficulty = image[offsetof(CShellMenu, m_difficulty)];
    if (mission < 1 || mission > 6 || stage < 1 || stage > LastStage(mission) ||
        difficulty < 1 || difficulty > 3 || layout < 1 || layout > 9) return -1;
    if (layout > 5) {
        const u8* buttons = image + offsetof(CShellMenu, m_customButtons) + (layout - 6) * 13;
        for (int i = 0; i < 13; ++i)
            if (buttons[i] >= CONFIG_NUM_CHOICES) return -1;
    }
    return chosen;
}
} // namespace restore

bool EnhancedStageSave() {
    // The normal shell card object has already been released during level load.
    auto* card = new CMemoryCard;
    restore::slot = restore::read(*card);
    if (card->m_mounted[0]) CARDUnmount(0);
    delete card;
    return restore::slot >= 0;
}

void EnhancedConfirmRestore() { restore::pending = restore::slot >= 0; }

// Keep the old shell intact through shutdown. Replace only its saved bytes
// in the normal reboot block. Two unused bytes carry the slot and pad port.
// The memory card CRC was over big-endian bytes. The loader checks host order.
int EnhancedRestartReason(LoadElf* loader, int reason) {
    if (!restore::pending) return reason;
    u32 crc = ShellDataCRC(restore::image, SHELL_CRC_SIZE);
    memcpy(loader->unk_0x0, restore::image, SHELL_CRC_SIZE);
    memcpy(loader->unk_0x0 + SHELL_CRC_SIZE, &crc, sizeof(crc));
    loader->unk_0x300D[0] = restore::slot;
    loader->unk_0x300D[1] = g_FinalSinglePlayerController;
    return restore::resumeCampaign;
}

bool EnhancedReadRestore() {
    LoadElf* loader = LoadElf::Get();
    if (!EnhancedMissionEnabled() || loader->m_reason != restore::resumeCampaign ||
        !g_Shell.field_0x18EC || !g_Shell.CheckDataCRC(NULL, 0, 0)) return false;
    loader->m_reason = 1;
    g_Shell.Set_currentMission(g_Shell.field_0xC);
    g_Shell.Set_currentStage(g_Shell.field_0xD);
    g_Shell.field_0xF = 0;
    g_Shell.m_mpEnabled = 0;
    g_Shell.m_saveSlot = loader->unk_0x300D[0];
    const int port = loader->unk_0x300D[1];
    g_FinalSinglePlayerController = port < 4 ? port : 0;
    return true;
}
