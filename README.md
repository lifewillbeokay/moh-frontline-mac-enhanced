# Frontline Enhanced

**A native Apple silicon build of Medal of Honor: Frontline from your own US GameCube disc.**

[Build and play](#build-and-play) · [Widescreen](#widescreen) · [Performance](docs/Performance.md) · [Controls](#controls) · [Feature plan](docs/FeaturePlan.md) · [Test results](docs/Validation.md)

Play the campaign in its original framing or see more of Omaha Beach in
**16:10, 16:9 or 21:9**. Both apps use the Apple runtime's Classic gameplay
mode. Enhanced also checks for enemy guns clipping through solid cover.
This build is experimental. Tests cover parts of D-Day and Seaside Stowaway.
Full campaign progression and save compatibility still need verification.

| | Frontline Enhanced | Frontline Classic |
|---|---|---|
| Internal resolution | 1× through 4×, starts at **3×** | Fixed at 1× |
| Campaign aspect | 4:3 by default, 16:10, 16:9 or 21:9 | Original 4:3 |
| Compass, health and ammo | Screen edges or original center area | Original placement |
| Geometry | GPU transforms and original vertex lighting by default | Original GX path |
| [Persistent bodies](docs/PersistentBodies.md) | Optional for campaign enemies with Metal geometry, off by default | Original fades |
| Anisotropic filtering | Original by default, 2×, 4×, 8× or 16× | Original |
| Enemy fire in the campaign | Checks for clipped muzzles and hits exactly on a wall | Original collision rules |
| Edge smoothing | Optional 4× MSAA, off by default | Off |
| Mouse | [Low-latency look and clickable menus](docs/Input.md), aim and scope sliders, look speed and invert Y | Look speed and invert Y |
| Controls | Hold or toggle crouch, rebind keys and controller buttons | Toggle crouch, rebind keys and controller buttons |
| Performance | F9 for FPS and average frame interval | Same |
| Saves | Enhanced slot A | Separate Classic slot A |

## Build and play

Use an Apple silicon Mac, full Xcode with its command-line tools selected,
Git, a recent Python 3, CMake 3.31 or newer and Ninja. The first build needs
internet access and several GB of free space. The tested setup used macOS
26.7.3 and Xcode 27.3. The deployment target is macOS 14, with older OS and
SDK combinations still to be tested.

Supply a disc image of your own **USA revision 0** copy (`GMFE69`). CISO was
tested. The upstream disc reader also accepts ISO, GCM, GCZ, RVZ, WIA and TGC.
This repository contains only the Mac changes, build scripts, tests and docs.
It supplies no disc, extracted game files or ready-to-play download.

```sh
git clone https://github.com/lifewillbeokay/moh-frontline-mac-enhanced.git
cd moh-frontline-mac-enhanced
./scripts/build.sh "/path/to/your/Frontline.ciso"
./scripts/run.sh
```

Replace the example path with your image path. Both apps open directly into
the game. To compare with Classic, quit and run `./scripts/run.sh --classic`.
You can also open either app from Finder.

Run `./scripts/build.sh` without a path to rebuild using the prepared files.
If the build runs low on memory, use `JOBS=2 ./scripts/build.sh`. To prepare
another image, supply its path again.

## Settings

Press **F1** or **Command + comma** to open or close Settings in the game
window. Choose **Keyboard & Mouse**, **Controller** or **Display**. The Mac
menu **View → Display Settings…** goes straight to the picture options.
Opening Settings during play requests a pause. Use the game's own menu to
resume after closing Settings.

Controls and the FPS counter update immediately. The game reads picture
settings at startup. To apply a change, choose **Restart Game…** or quit
and reopen later. Save your progress first. Restarting returns to the
opening sequence and discards unsaved progress.

## Texture filtering and cover

In **Display**, set **Anisotropic filtering** to **16×** and restart.
Look along a road or across the sand to compare distant detail.
Choose **Original** to switch it off.
Filtering applies to 3D textures that use linear sampling. Menus, movies
and the HUD keep their original filtering.

Enhanced automatically checks the space between an enemy soldier and the
tip of a held gun. If the gun extends through solid cover, the shot starts
on the shooter's side so the game can register the impact. A shot that
lands exactly on a wall also gets a collision check. Materials the game
allows bullets to pass through retain that behavior. See the
[test cases and limits](docs/Validation.md#enemy-fire-and-filtering).

## Persistent bodies

In **F1 → Display**, turn on **Persistent bodies** and restart.
Leave **Accelerate geometry with Metal** on. Enhanced can keep a fallen
enemy visible while that area stays loaded. The copy has no collision,
AI or pickups. Allies and scripted beach casualties keep the original
fades. See the [limits and checks](docs/PersistentBodies.md).

## Widescreen

Choose **Campaign aspect** under **F1 → Display**. Try **16:10** on a
MacBook or **16:9** on a typical external display. Use **21:9** for an
ultrawide view. Select **Screen edges** to move the compass and ammo outward,
or **4:3 center** to keep them in their original positions. The app remembers
both choices across launches.

The camera shows more world to the sides and keeps the vertical view.
The main menu, loading art, movies and split screen keep the original
framing. Pause keeps the wide view behind the centered objectives.
If the window and game differ in shape, the unused area stays black.

| Campaign aspect | Internal image at 1× | At 3× |
|---|---|---|
| Original 4:3 | 640 × 448 | 1920 × 1344 |
| 16:10 | 720 × 448 | 2160 × 1344 |
| 16:9 | 800 × 448 | 2400 × 1344 |
| 21:9 | 1040 × 448 | 3120 × 1344 |

The GameCube graphics interface aligns buffer widths to 16 pixels at 1×.
Metal presents each wide image at the selected ratio. Window size and
render resolution are independent. See [how framing works](docs/Widescreen.md)
and [which scenes were checked](docs/Validation.md#widescreen-checks).

## Performance

For a 60 Hz display, start at **3×** with **Accelerate geometry with
Metal** on and **4× MSAA** off. Turning off acceleration keeps your
resolution and framing so you can compare the same scene. F9 shows how
frequently the game supplies a new framebuffer. The game clock stays at
59.94 Hz even on a 120 Hz display. See [timings and test instructions](docs/Performance.md)
for frame pacing, clock accuracy and limits of the measurements.

## Controls

Press **F1** to edit keyboard, mouse or controller bindings. Press **F9**
to show or hide FPS and frame time. On a Mac keyboard you may need to
hold **Fn**. In Enhanced, open **Keyboard & Mouse** to change **Crouch**
from **Toggle** to **Hold** for the campaign. Low-latency mouse look is on
by default. Both changes take effect immediately.

In Enhanced, point at a desk object or a mission, difficulty, controller
or pause choice and left-click to select it. Right-click sends the game's
Back button. The wheel moves the selection. Use the keyboard or a controller
for other screens, including file selection and name entry.
See [mouse behavior and measured response times](docs/Input.md).

| Action | Default |
|---|---|
| Navigate menus / select / back / Start | Arrow keys / Return / Esc / Space |
| Move / walk | WASD / hold Left Shift |
| Look / fire / aim | Mouse / left click / hold right click |
| Jump / crouch | Space / C or Left Control |
| Use / reload / melee | F / R / V or middle click |
| Change weapon / adjust scope zoom | Mouse wheel, or Q and E to change weapons |
| Hint from HQ / pause | H / Esc |

Enhanced's Aim and Scope sliders multiply the game's zoom-adjusted mouse
speed by 0.25× to 2×. Both start at 1×. Mounted guns retain the game's turn
limit. Controller rebinding comes from the Apple runtime. Physical controller
play and scoped aim still need in-level testing.

## What stays on your Mac

The build fetches pinned source into `.build/upstream`, prepares your disc
under `.build/local` and applies the Mac changes in `.build/src`. It checks
the disc header, four executable hashes and the opening level archive before
compiling and signing the apps locally. The executable checks identify the
version and cover only part of the disc.

Both apps read the same prepared copy in
`~/Library/Application Support/Frontline Mac/Discs/`. Each has its own
preferences and a separate memory card directory under Application Support,
`Frontline Enhanced/Memory Card A` or `Frontline Classic/Memory Card A`.
Back up those folders before experimenting with saves. Keep your apps, disc,
saves and build directory private. The apps include data from your disc.

If the app can't find the prepared copy, rebuild with your image. For a
problem report, include the commit, Mac model, OS, display settings and
steps to reproduce. [Validation](docs/Validation.md) explains how to check
the opening level without using your regular saves.

## Credits and license

This is a companion to [Rising Sun Enhanced](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced).
The native runtime, Metal renderer, input editors and disc preparation come
from chocoguy's [Frontline: Rewritten v2.0.0](https://github.com/chocoguy/FrontlineRewritten/tree/5ca3f6afdb80f3cd696253ef735341c981674c01)
and its [FrontlineDecompiled revision](https://github.com/chocoguy/FrontlineDecompiled/tree/f26b90ca224cbb20a7f078b446df87c2c283a5ff).
Kyle Kroeger's [GameCube decompilation](https://github.com/kyleckroeger/moh-frontline-decomp/blob/cd1cde66c1875f7b10bd020cd64a190c836e3f50/config/GMFE69/target.json)
provides the executable hashes. His [PC port](https://github.com/kyleckroeger/moh-frontline-pc)
informed the separate aim and scope controls and the testing plan.

The M1 helmet icon was generated for this project using OpenAI image generation.
Original project code is [GPL-3.0-or-later](LICENSE), including a source
check adapted from Rising Sun Enhanced. Dependencies retain their own
licenses. This unofficial project was developed with Codex assistance.
Game content and trademarks belong to their respective owners and are
outside the project license.
