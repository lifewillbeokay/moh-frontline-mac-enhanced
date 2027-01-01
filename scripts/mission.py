"""Campaign pause, save handoff and live controller preferences."""

from sources import BRIDGE, GAME, MAC, SETTINGS, Sources


def integrate_mission(files: Sources) -> None:
    files.install(GAME, "MissionMenu.hpp", "MissionSave.hpp")
    files.install("platform/src/", "Stick.hpp")
    files.after(BRIDGE, "void EnhancedControls(bool preview, bool hold);", """
void EnhancedMission(bool enabled);
int EnhancedStickGet(int index);
void EnhancedStickSet(int index, int value);
bool EnhancedStickChanged(void);
bool EnhancedTakeSettings(void);""")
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
    files.edit("apps/headless/main.cpp", anchor, ('extern "C" void EnhancedMission(bool);\n'
        + anchor
        + """
    if (std::getenv("FE_SMOKE") && std::getenv("FE_MISSION")) EnhancedMission(true);"""))
    files.before("apps/shared/PadBindingsView.swift", "            if gamepads.isEmpty {",
                  "            if !Profile.classic { StickSection() }\n")
    files.after(MAC + "Renderer.swift", "            let menu = GameMenu.shared",
                 "\n            if !Profile.classic { menu.pollMission() }")

    player = GAME + "player.cpp"
    files.after(player, 'extern "C" float EnhancedLookScale(bool, bool, bool);', """
extern "C" bool EnhancedMissionEnabled();
extern "C" void EnhancedStickLook(bool, bool, float, float, float*, float*);""")
    files.before(player, "    const NativeInput& in = NativeFrameInput(player->m_controllerPort);",
                  """    if (EnhancedMissionEnabled() && !g_bInMultiplayerMode && !player->m_onMG && limit == 0.0f) {
        const int vertical = player->m_zoomed && AltControls(player) ? INPUT_LOOK_ALT : INPUT_LOOK;
        EnhancedStickLook(player->m_zoomed, player->m_scopeView, InputValue(player, INPUT_TURN),
                          InputValue(player, vertical), &pitch, &yaw);
    }
""")
    integrate_pause(files)
    integrate_save(files)


def integrate_pause(files: Sources) -> None:
    pause = GAME + "Pause.cpp"
    files.before(pause, "// Paused: the menu, then the objectives (a checkbox and the text per row).",
                  '#include "MissionMenu.hpp"\n\n')
    files.after(pause, "        m_studio.iSirenActivateScreen(0, 1);",
                 "\n        if (mission::enabled()) mission::reset();")
    files.edit(pause, """        m_studio.iSirenDrawProcessFnc(frames);
        if (!field_0x94) {
            int y = 100;""", """        const bool custom = mission::enabled();
        mission::drawing = custom;
        m_studio.iSirenDrawProcessFnc(frames);
        mission::drawing = false;
        if (custom) mission::draw(m_pFont);
        if (custom ? mission::objectives() : !field_0x94) {
            int y = custom ? mission::objectiveY() : 100;""")
    files.before(pause, "                    m_box[0].y = row + 1;",
                  """                    const int step = custom ? mission::objectiveStep() : 24;
                    if (custom) {
                        m_pFont->SetScale(1, step / 24.0f);
                        m_box[1].x = m_box[2].x = 28 + step;
                    }
""")
    for corner in (2, 3):
        files.edit(
            pause,
            f"m_box[{corner}].y = row + 0x18;",
            f"m_box[{corner}].y = row + step;",
        )
    files.edit(pause, "row + 6, objective.m_text", "row + step / 4, objective.m_text")
    files.edit(pause, "                    y += 0x18;", "                    y += step;")
    files.before(pause, "    } else if (field_0x88 >= 3 && field_0x88 < 6) {",
                  "        if (custom && m_pFont) m_pFont->SetScale(1, 1);\n")
    files.before(GAME + "IStudio.cpp", "    pointer::process(m_ui);",
                  """    extern bool EnhancedPauseEvents(UISInfo_t*);
    if (EnhancedPauseEvents(m_ui)) return;
""")
    anchor = "    font->SetColor(CColor(mul[0] * (data->color[0] + add[0]), mul[1] * (data->color[1] + add[1]),"
    files.edit(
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
    files.edit(GAME + "input.cpp", anchor, """        extern bool EnhancedPauseActive();
        if (EnhancedPauseActive()) {
            pressed |= NATIVE_ACTION_MENU_B;
        } else {
"""
        + "\n".join("    " + line for line in anchor.splitlines())
        + """
        }""")


def integrate_save(files: Sources) -> None:
    shell = GAME + "ShellMenu.cpp"
    files.before(shell, "bool CShellMenu::CheckIfThisIsTheLastLevelForTheMission()",
                  '#include "MissionSave.hpp"\n\n')
    main = GAME + "Moh2.cpp"
    files.before(main, "static void RestartGame() {", """extern int EnhancedRestartReason(LoadElf*, int);
extern bool EnhancedReadRestore();

""")
    files.edit(main, "    elf->m_reason = reason;", "    elf->m_reason = EnhancedRestartReason(elf, reason);")
    files.after(main, "    g_Shell.LoadData();", """
    const bool restoring = EnhancedReadRestore();""")
    files.edit(main, "    g_uiGameState |= GAMESTATE_IN_SHELL;\n    for (;;) {",
                """    g_uiGameState |= GAMESTATE_IN_SHELL;
    if (restoring) {
        g_Shell.ResetAudio();
        g_Shell.TurnShellOff();
    }
    while (!restoring) {""")
    files.edit(main, "    if (EnhancedTestStageTwo() && !g_bInMultiplayerMode) {",
                "    if (!restoring && EnhancedTestStageTwo() && !g_bInMultiplayerMode) {")
