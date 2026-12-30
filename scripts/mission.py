"""Campaign pause, save handoff and live controller preferences."""

from interaction import BRIDGE, GAME, MAC, SETTINGS


def integrate_mission(edit, files, root):
    for name in ("MissionMenu", "MissionSave"):
        files[GAME + name + ".hpp"] = (root / f"apple/{name}.hpp").read_text()
    files["platform/src/Stick.hpp"] = (root / "apple/Stick.hpp").read_text()
    declaration = "void EnhancedControls(bool preview, bool hold);"
    edit(
        BRIDGE,
        declaration,
        declaration
        + """
void EnhancedMission(bool enabled);
int EnhancedStickGet(int index);
void EnhancedStickSet(int index, int value);
bool EnhancedStickChanged(void);
bool EnhancedTakeSettings(void);""",
    )
    files[SETTINGS] += """
#include "Stick.hpp"
static stick::Tuning padLook;
static bool campaignMenu;
static std::atomic<bool> settingsRequest{false}, stickDirty{false};
extern "C" void EnhancedMission(bool enabled) { campaignMenu = enabled; }
extern "C" bool EnhancedMissionEnabled() { return campaignMenu; }
extern "C" void EnhancedOpenSettings() { settingsRequest.store(true); }
extern "C" bool EnhancedTakeSettings() { return settingsRequest.exchange(false); }
extern "C" int EnhancedStickGet(int i) { return padLook.get(i); }
extern "C" void EnhancedStickSet(int i, int value) { padLook.set(i, value); }
extern "C" void EnhancedStickEdit(int i, int value) {
    padLook.set(i, value);
    stickDirty.store(true);
}
extern "C" bool EnhancedStickChanged() { return stickDirty.exchange(false); }
extern "C" void EnhancedStickLook(bool zoom, bool scope, float x, float y, float* pitch, float* yaw) {
    padLook.apply(zoom, scope, x, y, *pitch, *yaw);
}
"""
    anchor = "int main(int argc, char** argv) {"
    edit(
        "apps/headless/main.cpp",
        anchor,
        'extern "C" void EnhancedMission(bool);\n'
        + anchor
        + """
    if (std::getenv("FE_SMOKE") && std::getenv("FE_MISSION")) EnhancedMission(true);""",
    )
    anchor = "            if gamepads.isEmpty {"
    edit(
        "apps/shared/PadBindingsView.swift",
        anchor,
        "            if !Profile.classic { StickSection() }\n" + anchor,
    )
    anchor = "            let menu = GameMenu.shared"
    edit(
        MAC + "Renderer.swift",
        anchor,
        anchor + "\n            if !Profile.classic { menu.pollMission() }",
    )

    player = GAME + "player.cpp"
    anchor = 'extern "C" float EnhancedLookScale(bool, bool, bool);'
    edit(
        player,
        anchor,
        anchor
        + """
extern "C" bool EnhancedMissionEnabled();
extern "C" void EnhancedStickLook(bool, bool, float, float, float*, float*);""",
    )
    anchor = "    const NativeInput& in = NativeFrameInput(player->m_controllerPort);"
    edit(
        player,
        anchor,
        """    if (EnhancedMissionEnabled() && !g_bInMultiplayerMode && !player->m_onMG && limit == 0.0f) {
        const int vertical = player->m_zoomed && AltControls(player) ? INPUT_LOOK_ALT : INPUT_LOOK;
        EnhancedStickLook(player->m_zoomed, player->m_scopeView, InputValue(player, INPUT_TURN),
                          InputValue(player, vertical), &pitch, &yaw);
    }
"""
        + anchor,
    )
    integrate_pause(edit)
    integrate_save(edit)


def integrate_pause(edit):
    pause = GAME + "Pause.cpp"
    anchor = (
        "// Paused: the menu, then the objectives (a checkbox and the text per row)."
    )
    edit(pause, anchor, '#include "MissionMenu.hpp"\n\n' + anchor)
    anchor = "        m_studio.iSirenActivateScreen(0, 1);"
    edit(pause, anchor, anchor + "\n        if (mission::enabled()) mission::reset();")
    edit(
        pause,
        """        m_studio.iSirenDrawProcessFnc(frames);
        if (!field_0x94) {
            int y = 100;""",
        """        const bool custom = mission::enabled();
        mission::drawing = custom;
        m_studio.iSirenDrawProcessFnc(frames);
        mission::drawing = false;
        if (custom) mission::draw(m_pFont);
        if (custom ? mission::objectives() : !field_0x94) {
            int y = custom ? mission::objectiveY() : 100;""",
    )
    anchor = "                    m_box[0].y = row + 1;"
    edit(
        pause,
        anchor,
        """                    const int step = custom ? mission::objectiveStep() : 24;
                    if (custom) {
                        m_pFont->SetScale(1, step / 24.0f);
                        m_box[1].x = m_box[2].x = 28 + step;
                    }
"""
        + anchor,
    )
    for corner in (2, 3):
        edit(
            pause,
            f"m_box[{corner}].y = row + 0x18;",
            f"m_box[{corner}].y = row + step;",
        )
    edit(pause, "row + 6, objective.m_text", "row + step / 4, objective.m_text")
    edit(pause, "                    y += 0x18;", "                    y += step;")
    anchor = "    } else if (field_0x88 >= 3 && field_0x88 < 6) {"
    edit(
        pause,
        anchor,
        "        if (custom && m_pFont) m_pFont->SetScale(1, 1);\n" + anchor,
    )
    anchor = "    pointer::process(m_ui);"
    edit(
        GAME + "IStudio.cpp",
        anchor,
        """    extern bool EnhancedPauseEvents(UISInfo_t*);
    if (EnhancedPauseEvents(m_ui)) return;
"""
        + anchor,
    )
    anchor = "    font->SetColor(CColor(mul[0] * (data->color[0] + add[0]), mul[1] * (data->color[1] + add[1]),"
    edit(
        GAME + "TibText.cpp",
        anchor,
        """    extern bool EnhancedPauseLabel(CFont*, const char*);
    if (EnhancedPauseLabel(font, data->string->text)) return;
"""
        + anchor,
    )
    anchor = """        UISParam_t result;
        GameMessage(2, 0, 0, 0, NULL, &result);
        held &= ~NATIVE_ACTION_MENU_B;
        pressed &= ~(NATIVE_ACTION_PAUSE | NATIVE_ACTION_MENU_B);"""
    edit(
        GAME + "input.cpp",
        anchor,
        """        extern bool EnhancedPauseActive();
        if (EnhancedPauseActive()) {
            pressed |= NATIVE_ACTION_MENU_B;
        } else {
"""
        + "\n".join("    " + line for line in anchor.splitlines())
        + """
        }""",
    )


def integrate_save(edit):
    shell = GAME + "ShellMenu.cpp"
    anchor = "bool CShellMenu::CheckIfThisIsTheLastLevelForTheMission()"
    edit(shell, anchor, '#include "MissionSave.hpp"\n\n' + anchor)
    main = GAME + "Moh2.cpp"
    anchor = "static void RestartGame() {"
    edit(
        main,
        anchor,
        """extern int EnhancedRestartReason(LoadElf*, int);
extern bool EnhancedReadRestore();

"""
        + anchor,
    )
    edit(
        main,
        "    elf->m_reason = reason;",
        "    elf->m_reason = EnhancedRestartReason(elf, reason);",
    )
    anchor = "    g_Shell.LoadData();"
    edit(
        main,
        anchor,
        anchor
        + """
    const bool restoring = EnhancedReadRestore();""",
    )
    anchor = "    g_uiGameState |= GAMESTATE_IN_SHELL;\n    for (;;) {"
    edit(
        main,
        anchor,
        """    g_uiGameState |= GAMESTATE_IN_SHELL;
    if (restoring) {
        g_Shell.ResetAudio();
        g_Shell.TurnShellOff();
    }
    while (!restoring) {""",
    )
    anchor = "    if (EnhancedTestStageTwo() && !g_bInMultiplayerMode) {"
    edit(
        main,
        anchor,
        "    if (!restoring && EnhancedTestStageTwo() && !g_bInMultiplayerMode) {",
    )
