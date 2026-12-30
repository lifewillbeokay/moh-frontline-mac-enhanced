# Mouse and crouch controls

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

## Menu support

Point at a choice to move the highlight. Left-click selects it. Right-click
sends B, which has different effects on different screens. Use the wheel
to browse. The pointer uses the game's original 640 × 448 layout, centered
within the actual display area. Clicks in the black bars are ignored.

- The main desk, Options desk and Personal Records have clickable objects.
  The arrows on the main desk's nameplate cycle through the available choices.
- In the Mission Log, select the mission heading and then a level. On a
  fresh card, select the first mission and level, difficulty, a controller
  layout, then the controller diagram to confirm.
- Pause supports Continue, Quit and the Yes or No prompt. Selecting Quit
  still requires the original confirmation.
- Use keys or a controller for other submenus, file management, the new-game
  confirmation and typing. The Mac settings panel has its own controls.

Pointer clicks send ordinary IStudio navigation events. The code checks the
selection before sending A, and drops queued clicks on a page change. No
cursor movement writes directly to script variables. The hit areas target
the US revision 0 layout. Later unlocked missions and localized text need
more testing.

**Hold** follows the mapped crouch input in the campaign. It requests the
original standing animation when released. The game still checks ground and
headroom. If a low ceiling prevents standing, the request is retried.
A crouch forced by a script is left alone until you use the crouch control.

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
python3 scripts/input_check.py
```

For a revision comparison, add `--before PATH` to the input check. Use
the absolute path of the previous checkout's built `.build/mac` directory.
This also runs the original GX renderer and 4:3 Classic settings in both
revisions. The checks compile private probe modules inside `.build`.
No injected input, clock override or test card ships with either app.

The menu check enters Options and returns, selects the first campaign
level, chooses difficulty and controls, then pauses, selects Quit, cancels
and resumes. It reads the game's script selections and verifies that the
resume click did not fire a shot. This exercises the native pointer bridge.
Physical mouse, trackpad and controller feel still need hands-on testing.

## Credits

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
