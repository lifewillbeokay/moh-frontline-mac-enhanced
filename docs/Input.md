# Controls and campaign menus

Open **F1 → Keyboard & Mouse** in Enhanced. **Low-latency mouse look**
starts on. **Crouch** starts on **Toggle**. The app remembers both choices.
Classic keeps its original camera, menu and crouch behavior.

## How mouse look works

Frontline already uses direct mouse movement. The game builds the camera
from the previous player pose, then applies input to the player. A mouse
event that misses that input sample can take two updates to reach the view.

Enhanced reads the last mouse sample and the movement still in the input
queue when drawing the world. It uses the Apple renderer's camera rotation
math for the sky, world and retained bodies. This follows the approach in
[Rising Sun Enhanced](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/blob/main/runtime/FreshLook.hpp).
The preview leaves the weapon model, HUD and simulation alone. The game
consumes the input once, at the usual time. Shots still follow the game's
aim on the simulation tick, so the picture can lead a shot during a fast turn.

The preview respects aim sensitivity and the pitch limits. Each axis is
limited to 0.04 radians (about 2.3°) beyond the game's view. Very fast turns
can still reveal a culled edge. The normal camera handles scopes, changing
field of view, ladders, mounted guns, attached movement, pauses and multiplayer.
No interpolation or extra game updates are enabled.

## Campaign controller settings

In Enhanced, open **F1 → Controller** or pause and choose **Settings →
Controller**. The app remembers these preferences for all connected pads.

| Setting | Range | Default |
|---|---|---|
| Look, Aim and Scope speed | 25–300% each | 100% each |
| Extra dead zone | 0–40% | 0% |
| Invert vertical look | On or Off | Off |
| Rumble strength | Off, 25%, 50%, 75%, 100% | 50% |

Look applies to ordinary turns. Aim and Scope independently scale the
game’s existing zoom rates. The extra radial dead zone works on the stick
values after Frontline’s original filtering. It leaves full deflection
available. Vertical inversion reverses the current direction, including
any inversion already selected on the pad or in the game. Resetting
campaign controls restores the values above and leaves button assignments
alone.

Leave **Vibrate** on in the original game for rumble. The Enhanced
strength setting scales the controller’s haptic intensity. It takes effect
when play resumes. **Off** silences the motor without changing the saved
game. Classic uses the same playback fix at full strength. Both profiles
require a controller that macOS exposes with haptics.

The Mac uses the [standard Core Haptics player](../apple/Rumble.swift).
The previous advanced player failed during creation on a DualSense.
The game still decides when to start and stop the motor. Short bounded
patterns renew for a sustained effect and stop on pause, loss of focus,
a controller change or a stalled game. The bridge discards old commands
before restarting and retries failed engines after a delay.

The game applies these adjustments to the campaign stick before adding
mouse movement. The original weapon zoom, recoil, mounted guns, movement
stick and split-screen controls retain their own rules.

## Menu support

Point at a choice to move the highlight. Left-click selects it. Right-click
sends B, which has different effects on different screens. Use the wheel
to browse. The pointer uses the game's original 640 × 448 layout, centered
within the actual display area. Clicks in the black bars are ignored.

- The main desk, Options desk and Personal Records have clickable objects.
  The arrows on the main desk's nameplate cycle through the available choices.
- In Enhanced, the toy soldiers open **Multiplayer Setup**. **Local
  Multiplayer** sends Select to Frontline’s original lobby. Each gamepad
  gets its own port until the players return to the desk. The keyboard
  and mouse continue to control Player 1. **Esc** or **B** backs out of
  setup. In Classic the soldiers lead straight to the original lobby.
- In the Mission Log, select the mission heading and then a level. On a
  fresh card, select the first mission and level, difficulty, a controller
  layout, then the controller diagram to confirm.
- The [campaign pause screen](../README.md#campaign-pause-menu) keeps
  Frontline’s backdrop, title, typeface, objectives and input prompts.
  **Save States** lists the quick save and five numbered slots.
  After restarting, use **Game → Load State…** (**⇧⌘L**) at the desk.
  Restart, menu loads, overwrites and Quit start with **No** selected.
  Enhanced reserves **F5** and **F8** for immediate quick save and load.
  **Esc**, **B** and right-click back out one page at a time.
- Use keys or a controller for other submenus, file management, the new-game
  confirmation and typing. The Mac settings panel has its own controls.

In the front end, clicks send ordinary IStudio navigation events. The code checks the
selection before sending A, and drops queued clicks on a page change. No
cursor movement writes directly to script variables. The hit areas target
the US revision 0 layout. Later unlocked missions and localized text need
more testing.

**Hold** follows the mapped crouch input in the campaign. It requests the
original standing animation when released. The game still checks ground and
headroom. If a low ceiling prevents standing, the request is retried.
A crouch forced by a script is left alone until you use the crouch control.

## In-mission changes and saves

**Subtitles** controls optional captions starting with the next line.
Required disc captions stay visible. In Enhanced, the same toggle also
controls [reviewed English captions](Subtitles.md) for blank
records, including the captain’s opening orders in *Into the Breach*.
Classic continues to use the original disc text.

Sound effects and music use the game’s seven volume steps. These options
and the crosshair belong to the campaign profile. Use the game’s usual
save flow to keep them on the card. Changing a setting in Pause does not
write a save.

**Load Last Save** reads the slot that Frontline’s preferences select
on Memory Card A. A single imported US profile also works without a
preferences file. Where several profiles exist without preferences,
use the regular file menu to select a career. An unreadable save,
failed checksum or invalid campaign destination leaves you in Pause.
The loading screen starts the saved Continue stage with its saved
difficulty and options. **Restart Mission** uses the level retry code.

## Synthetic response test

A private Seaside Stowaway replay injects 60 movements into the same native
accumulator as GCMouse. Each group of 20 uses one injection time. The timer
ends at the first world draw list whose view direction incorporates the
movement. Measurements exclude device polling, the Mac event queue, GPU
execution, frame presentation and display scanout. The rows show median
and 95th percentile milliseconds for each group.

| Event arrives | Before, 2f5d089 | New build, preview off | New build, preview on |
|---|---:|---:|---:|
| Just before the game samples input | 16.953 / 19.741 | 16.892 / 20.851 | 0.370 / 0.485 |
| Just after that sample | 33.205 / 35.027 | 33.955 / 36.047 | 0.385 / 0.505 |
| After the renderer chooses the view | 32.669 / 34.378 | 33.467 / 35.917 | 16.154 / 19.384 |

The preview saved one, two and one updates respectively. An event sent
immediately before the view was prepared had very little time to wait.
These timings cannot predict physical mouse-to-screen latency. The delay
until presentation and the point in the frame at which you move both matter.

The headless test used a 60 Hz offscreen display, 1× Metal geometry,
16:10, original sampling, cover checks and persistent bodies. Each run used
a temporary memory card and identical inputs, random seed and time step.
The old build and both toggle-crouch runs matched at all 1,800 compared
updates for position, yaw, pitch, health, weapon, ammo, enemy counts,
objectives, crouch and eye height. The route included movement and a shot.
The test checked every turn for direction and for a second rotation when
the game caught up. A separate Hold replay verified release instead of a
second press. The 4:3 Classic replay on the original GX graphics path also
matched the earlier build for 1,800 updates with zero preview turns. These
checks cover part of one level.

## Reproducing the checks

After building with the verified local disc, run the following in the
project root.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/menu_check.py
python3 scripts/mission_check.py
python3 scripts/input_check.py
```

For a revision comparison, add `--before PATH` to the input check. Use
the absolute path of the previous checkout's built `.build/mac` directory.
This also runs the original GX renderer and 4:3 Classic settings in both
revisions. The checks compile private probe modules inside `.build`.
No injected input, clock override or test card ships with either profile.

The original menu check enters Options and returns, selects the first campaign
level, chooses difficulty and controls, then pauses, selects Quit, cancels
and resumes. It reads the game's script selections and verifies that the
resume click did not fire a shot. This exercises the native pointer bridge.

The rumble tests use a recording output, with no physical controller.
They check the strength levels, 100 ms pulses at 60 and 120 Hz, stops,
repeated commands, an interrupted engine and failed starts. The mission
check adjusts strength with both directional input and the pointer,
then checks the reset to 50% and the original look defaults.

The Enhanced mission check starts in the D-Day bunker stage (`6_2`)
with a temporary card. It presses Left four times on Subtitles and
checks each toggle. This also exercises the hidden profiler’s handling
of Left at the root. The test covers nested navigation, live audio levels,
controller tuning, the Mac settings request, confirmation cancellation,
retry and load. It checks the returned level and difficulty and compares
every card file before and after each run. Failure cases must allow
resume and quit. The six fixtures cover a preferred slot, one standalone
profile, no save, a broken checksum, an out-of-range stage with a valid
checksum and two profiles without preferences. The last four leave the
running mission intact.

A replay against `00cc308` included two-axis stick movement, the mouse
pulses, crouching and a shot. Enhanced at default sensitivity and Classic
on GX each matched their previous build for 1,800 simulated updates.
Physical mouse, trackpad and controller feel still need hands-on testing.

## Credits

The Mac controller bridge adapts Rising Sun Enhanced’s
[motor transitions](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/blob/e2c38a5ae44a9eb50ac4fc929841d13b640ae729/runtime/Rumble.hpp)
and [controller haptics](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/blob/e2c38a5ae44a9eb50ac4fc929841d13b640ae729/apple/ControllerHaptics.hpp).

The selection offsets and IStudio navigation approach draw on Kyle Kroeger's
[Frontline PC menu research](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/pc/main/menu_screens.inc).
The Mac implementation uses the native runtime's control structures and
AppKit coordinates. The following notice applies to the PC reference material.

```text
MIT License

Copyright (c) 2026 Kyle Kroeger

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

```
