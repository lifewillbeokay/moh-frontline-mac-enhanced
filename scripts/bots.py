"""Offer Enhanced bot matches without changing the native lobby or mission scripts."""

from interaction import BRIDGE, GAME, MAC, SETTINGS


def integrate_bots(edit, files, root):
    files[MAC + "BotSetup.swift"] = (root / "apple/BotSetup.swift").read_text()
    edit("apps/macos/CMakeLists.txt", "    Sources/GameMenu.swift",
         "    Sources/GameMenu.swift\n    Sources/BotSetup.swift")
    # Mac normally merges every pad into player one. Use the existing
    # split-screen port assignments for the original lobby and its match.
    anchor = "        if separatePorts {\n            assignPorts(gamepads)"
    edit("apps/shared/Controllers.swift", anchor, """        #if os(macOS)
        if !Profile.classic {
            let local = EnhancedLocalMultiplayer()
            if separatePorts && !local {
                for port in ports.indices {
                    ports[port]?.playerIndex = .indexUnset
                    ports[port] = nil
                    if port > 0 {
                        send(port, State(), connected: false)
                        rumbles[port].stop()
                    }
                }
                waitForRelease = true
            }
            separatePorts = local
        }
        #endif
""" + anchor)
    # Read the already remapped, latched controller while the setup overlay
    # owns input. Controllers still sends neutral input to the game below.
    anchor = "        let held = holdInput || waitForRelease"
    edit("apps/shared/Controllers.swift", anchor, anchor + """
        #if os(macOS)
        if holdInput && !Profile.classic && GameMenu.shared.settingUpDuel, let pad = states.first?.state {
            GameMenu.shared.duelPad(pad.buttons, pad.stick)
        }
        #endif""")
    for name in ("BotMatch", "BotScene", "BotNavigation", "BotArena", "BotLadder",
                 "BotBrain", "BotSkill", "BotTower", "BotView", "BotScore"):
        files[GAME + name + ".hpp"] = (root / f"apple/{name}.hpp").read_text()
    files["platform/src/BotMenu.hpp"] = (root / "apple/BotMenu.hpp").read_text()
    anchor = "bool EnhancedTakeSettings(void);"
    edit(
        BRIDGE,
        anchor,
        anchor + """
void EnhancedSetDuelBotCount(int count);
void EnhancedSetDuelCharacter(int port, int character);
void EnhancedSetDuelArena(int stage, int weapons);
void EnhancedSetDuelLimits(int minutes, int kills);
void EnhancedDecodeMenuImage(const unsigned char *src, int width, int height, unsigned char *dest);
void EnhancedSetBotSkill(int port, int skill);
void EnhancedSetDuelSplit(bool split);
bool EnhancedDuelAvailable(void);
bool EnhancedMultiplayerAvailable(void);
bool EnhancedLocalMultiplayer(void);
bool EnhancedTakeMultiplayerSetup(void);
void EnhancedDuelSound(int sound);
void EnhancedRequestLocal(void);
void EnhancedRequestDuel(void);""",
    )
    files[SETTINGS] += """
#include "BotMenu.hpp"
#include "gx/gx_texture.h"
extern "C" void EnhancedDecodeMenuImage(const unsigned char* src, int width, int height, unsigned char* dest) {
    frontline::gx::DecodeTexture(src, frontline::gx::kTexCMPR, width, height, nullptr, 0, dest);
}
static duel::Menu duelMenu;
static std::atomic<int> duelStage{1}, duelWeapons{4};
extern "C" void EnhancedSetDuelArena(int stage, int weapons) {
    duelStage.store(stage);
    duelWeapons.store(weapons);
}
extern "C" int EnhancedDuelStage() { return duelStage.load(); }
extern "C" int EnhancedDuelWeapons() { return duelWeapons.load(); }
static std::atomic<int> duelMinutes{5}, duelKills{5};
extern "C" void EnhancedSetDuelLimits(int minutes, int kills) {
    duelMinutes.store(minutes);
    duelKills.store(kills);
}
extern "C" int EnhancedDuelMinutes() { return duelMinutes.load(); }
extern "C" int EnhancedDuelKills() { return duelKills.load(); }
static std::atomic<int> duelBotCount{1};
static std::atomic<int> duelCharacters[4] = {0, 1, 2, 3};
static std::atomic<int> botSkills[4] = {1, 1, 1, 1};
extern "C" void EnhancedSetDuelBotCount(int count) {
    if (count >= 1 && count <= 3) duelBotCount.store(count);
}
extern "C" int EnhancedDuelBotCount() { return duelBotCount.load(); }
extern "C" void EnhancedSetDuelCharacter(int port, int character) {
    if (port >= 0 && port < 4 && character >= 0 && character < 20)
        duelCharacters[port].store(character);
}
extern "C" int EnhancedDuelCharacter(int port) { return duelCharacters[port].load(); }
static std::atomic<bool> duelSplit{false};
extern "C" void EnhancedSetBotSkill(int port, int skill) {
    if (port >= 1 && port <= 3 && skill >= 0 && skill <= 3)
        botSkills[port].store(skill);
}
extern "C" int EnhancedBotSkill(int port) { return botSkills[port].load(); }
extern "C" void EnhancedSetDuelSplit(bool split) { duelSplit.store(split); }
extern "C" bool EnhancedDuelSplit() { return duelSplit.load(); }
extern "C" bool EnhancedDuelAvailable() { return duelMenu.available(); }
extern "C" bool EnhancedMultiplayerAvailable() { return duelMenu.atDesk(); }
extern "C" bool EnhancedLocalMultiplayer() { return duelMenu.inLocal(); }
extern "C" void EnhancedOpenMultiplayerSetup() { duelMenu.openSetup(); }
extern "C" bool EnhancedTakeMultiplayerSetup() { return duelMenu.takeSetup(); }
extern "C" void EnhancedDuelSound(int sound) { duelMenu.cue(sound); }
extern "C" int EnhancedTakeDuelSound() { return duelMenu.takeSound(); }
extern "C" void EnhancedRequestLocal() { duelMenu.request(true); }
extern "C" void EnhancedRequestDuel() { duelMenu.request(); }
extern "C" bool EnhancedPollDuel(bool desk, bool solo, bool* local) {
    return duelMenu.poll(desk, solo, *local);
}
"""
    # Desk clicks and the digital Select button must take the same path.
    edit(GAME + "IStudio.cpp", "UISProcessEvent(m_ui, port + 1, (i), 1, &value, 0);",
         "pointer::button(m_ui, port + 1, (i), &value);")
    anchor = "void NativeExitGameUpdate() {"
    edit("game/native/exit_game.cpp", anchor, "bool EnhancedAtDesk() { return FindMenu(); }\n\n" + anchor)
    shell = GAME + "ShellMenu.cpp"
    anchor = "CShellMenu::CShellMenu() {"
    edit(shell, anchor, '#include "BotMatch.hpp"\n\n' + anchor)
    anchor = "    u16 screen = 0;"
    edit(
        shell,
        anchor,
        anchor + """
    const bool fromDuel = EnhancedMissionEnabled() && LoadElf::Get()->m_reason == duel::returnToDesk;""",
    )
    edit(
        shell,
        "        if (m_mpEnabled == 0) {",
        """        if (fromDuel) {
            screen = 0;
        } else if (m_mpEnabled == 0) {""",
    )
    edit(shell, "if (field_0x18EC && field_0xF)", "if (field_0x18EC && !fromDuel && field_0xF)")

    # Only the vehicle bank uses a parent-relative path on 7_2 through
    # 7_8. Use the same disc-root reference as 7_1 for that bank alone.
    anchor = "    aems_Init(dir, NULL, ADDR_TO_PTR(char, level->fields[10].value), NULL, false);"
    edit(GAME + "sound.cpp", anchor, """    extern bool EnhancedDuelPort();
    char* vehicle = ADDR_TO_PTR(char, level->fields[10].value);
    if (EnhancedDuelPort() && vehicle && !strcmp(vehicle, "../7_1/MPVehBnk.abk"))
        vehicle = "data/7/7_1/MPVehBnk.abk";
    aems_Init(dir, NULL, vehicle, NULL, false);""")

    main = GAME + "Moh2.cpp"
    anchor = "extern int EnhancedRestartReason(LoadElf*, int);"
    edit(
        main,
        anchor,
        anchor + """
extern void EnhancedDuelMenu();
extern bool EnhancedDuelStarted();
extern void EnhancedReleaseBot();
extern int EnhancedDuelReturn();""",
    )
    anchor = "        g_Shell.ShellUpdate(frames);"
    edit(main, anchor, anchor + "\n        EnhancedDuelMenu();")
    edit(
        main,
        "    g_Shell.SaveData();",
        """    if (EnhancedDuelStarted()) EnhancedReleaseBot();
    else g_Shell.SaveData();""",
    )
    edit(
        main,
        "elf->m_reason = EnhancedRestartReason(elf, reason);",
        "elf->m_reason = EnhancedDuelStarted() ? EnhancedDuelReturn() : EnhancedRestartReason(elf, reason);",
    )

    anchor = "u8 CDeviceManager::IsReady(int dev) {"
    edit(
        GAME + "devicemgr.cpp",
        anchor,
        "extern bool EnhancedBotPort(int);\n" + anchor + "\n    if (EnhancedBotPort(dev)) return 1;",
    )
    anchor = "void CInputManager::Update(float frames) {"
    edit(
        GAME + "input.cpp",
        anchor,
        """extern bool EnhancedBotPort(int);
extern void EnhancedBotInput(int, float, NativeInput&);
""" + anchor,
    )
    anchor = "        CDeviceState* state = GetDeviceState(dev);"
    edit(
        GAME + "input.cpp",
        anchor,
        """        if (EnhancedBotPort(dev)) {
            // Discard physical input, including a controller connected mid-match.
            s_native[dev] = {};
            for (u32 i = 0; i < NUM_INPUT_EVENTS; ++i)
                events[i].prev = events[i].value = 0;
            if (Playing() && !g_unplugged) EnhancedBotInput(dev, frames, s_native[dev]);
            ApplyNativeInput(this, dev, events);
            continue;
        }
""" + anchor,
    )
    files[GAME + "scene.cpp"] += '\n#include "BotScene.hpp"\n'
    integrate_view(edit)


def integrate_view(edit):
    # Sample the presentation preference once per simulation step. Keep all
    # player objects, camera updates, weapons and controller assignments live.
    main = GAME + "Moh2.cpp"
    anchor = "static void GameLoop() {"
    edit(main, anchor, '#include "BotView.hpp"\n' + anchor)
    anchor = "            Gameloop_Loop(dt);"
    edit(main, anchor, "            g_duelSingleView = EnhancedDuelPort() && !EnhancedDuelSplit();\n" + anchor)
    anchor = "            if (g_NumPlayers < 3) {"
    edit(main, anchor, """            if (g_duelSingleView) {
                if (i > 0) {
                    UpdateHiddenBotView(i, dt);
                    continue;
                }
                g_viewport = g_mpViewports[0];
                g_viewport.SetRect(0, 0, 1, 1);
            } else if (g_NumPlayers < 3) {""")
    edit(main, "if (g_NumPlayers == 3 && !g_bMPEndLevel)",
         "if (g_NumPlayers == 3 && !g_bMPEndLevel && !g_duelSingleView)")

    for unit in ("mainloop", "player", "player_weapon_object", "UserInterface"):
        path = GAME + unit + ".cpp"
        anchor = '#include "game/player.h"'
        edit(path, anchor, anchor + "\nextern bool g_duelSingleView;")
    half = "if (g_NumPlayers == 2) {"
    edit(GAME + "mainloop.cpp", half, "if (g_NumPlayers == 2 && (i != 0 || !g_duelSingleView)) {")
    weapon = GAME + "player_weapon_object.cpp"
    edit(weapon, half, "if (g_NumPlayers == 2 && !g_duelSingleView) {")
    edit(weapon, "if (g_NumPlayers != 2) {", "if (g_NumPlayers != 2 || g_duelSingleView) {")
    edit(weapon, "if (g_bInMultiplayerMode) {\n            size *=",
         "if (g_bInMultiplayerMode && !g_duelSingleView) {\n            size *=")
    for suffix in ("\n                int side =", "\n                bar =", "\n                    inset ="):
        edit(GAME + "player.cpp", half + suffix, "if (g_NumPlayers == 2 && !g_duelSingleView) {" + suffix)
    hud = GAME + "UserInterface.cpp"
    # In a quarter viewport the ammo icon scales by .75 but its horizontal
    # space halves. Leave the reserve at the right and move the clip left.
    anchor = "void UserInterface::DrawBulletStats() {"
    edit(hud, anchor, "extern bool EnhancedDuelPort();\n" + anchor)
    anchor = "                int sx2 = (int)((float)x * vpWidth) + (int)((float)width * g_viewport.m_left);"
    edit(hud, anchor, anchor + """
                if (vpWidth < 1 && EnhancedDuelPort()) sx2 -= (int)(rw * .5f + 16);""")
    anchor = "        float cx = vpWidth * (0.5f * (v[0].x + v[1].x)) + (float)width * g_viewport.m_left;"
    edit(hud, anchor, anchor + "\n        if (vpWidth < 1 && EnhancedDuelPort()) cx -= 8;")
    # Leave the top of a split-screen death view clear for the kill notice.
    anchor = "    int y = g_viewport.m_top * (float)screen->GetHeight() + margin;"
    edit(hud, anchor, """    const bool compact = !full && g_viewport.m_width < 1 && EnhancedDuelPort();
    if (compact) margin = 72;
""" + anchor)
    edit(hud, "i++, y += 0x30) {", "i++, y += (compact ? 36 : 0x30)) {")
    edit(hud, "if (g_NumPlayers > 2) {", "if (g_NumPlayers > 2 && !g_duelSingleView) {")
    for suffix in ("\n    float centerX =", "\n    if (!g_bInMultiplayerMode)", "\n    if (counts)"):
        anchor = "if (g_bInMultiplayerMode && g_NumPlayers > 2) {\n        scale = 0.75f;\n    }" + suffix
        edit(hud, anchor, anchor.replace("g_NumPlayers > 2", "g_NumPlayers > 2 && !g_duelSingleView"))
    anchor = "void UserInterface::DrawViewportEdge() {"
    edit(hud, anchor, anchor + "\n    if (g_duelSingleView) return;")
    anchor = "void UserInterface::DrawScore() {"
    edit(hud, anchor, '#include "BotScore.hpp"\n' + anchor + """
    if (g_duelSingleView) {
        DrawDuelScore(*smallMPFont, *blackSprite, m_mpTimeRemaining);
        return;
    }""")
