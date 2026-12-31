# Frontline Enhanced

Play *Medal of Honor: Frontline* on an Apple silicon Mac with widescreen
support, higher resolutions and a **60 FPS target** in the campaign.

This unofficial, experimental port builds on [chocoguy’s Frontline: Rewritten](https://github.com/chocoguy/FrontlineRewritten).
It uses **Classic** gameplay to keep the original weapons, enemy behavior
and mission timing. You build the app locally from your own **US GameCube
disc image**. The source tree contains no game data or ready-to-play app.
This project is not endorsed by or affiliated with EA or its licensors.

[Quick start](#build-and-play) · [First game](#first-game) · [Controls](#controls) · [Settings](#settings) · [Test results](#current-status) · [Report a problem](#report-a-problem) · [Credits](#credits-and-license)

## What Enhanced adds over Classic

- **[Widescreen and higher resolution](#widescreen).** See more of Omaha Beach
  on either side. Choose up to **4× internal resolution**, 4× MSAA and
  16× anisotropic filtering.
- **[Metal geometry acceleration](docs/Performance.md).** The GPU transforms
  and lights the scene using the game’s original vertex lighting. It also
  draws smoke, spray and other particles at full resolution with the original
  emission rates. The game clock stays at 59.94 Hz even on a 120 Hz display.
- **[Audio fixes](docs/Validation.md#enhanced-mixer).** Enhanced limits loud
  peaks, prevents short audio loops during hitches and corrects distortion
  when resampling. Surround mixes the rear channel into both speakers.
- **[Spatial audio for headphones](#spatial-audio-for-headphones).** Give
  footsteps, gunfire, impacts and positional dialogue cues for direction
  and height.
- **[Mouse and crouch controls](docs/Input.md).** Click through the campaign
  menus, see mouse turns sooner, tune aim and scope speeds separately and
  choose **Hold** or **Toggle** for crouch.
- **[Campaign pause menu](#campaign-pause-menu).** Restart the current
  level, load your last campaign save or adjust subtitles, sound, the
  crosshair, controller sensitivity and rumble strength during a mission.
- **[Persistent bodies](docs/PersistentBodies.md).** Fallen enemies can stay
  visible while their area is loaded. These copies have no collision, AI
  or pickups. Allies and scripted beach casualties keep their original fades.
- **[Companions in doorways](docs/Validation.md#companion-recovery).**
  Keep walking into a stationary roaming ally for about 1.25 seconds.
  If there's space, he'll try to move aside. Soldiers in combat, on
  scripted walks or holding cover keep their orders.
- **[Blocked patrols](docs/Validation.md#blocked-patrols).**
  An enemy running into a wall while trying to start a patrol can turn
  and join the route on foot once the game finds a clear approach.
  This includes the guard beside the train in stage 1-4.
- **[Parked Kübelwagen](docs/Validation.md#parked-kübelwagen).**
  Shots can cross the open cabin in stage 3-1. The vehicle's body and
  wheels still provide cover.
- **[Firing past mortars](docs/Validation.md#mortar-collision).**
  Player bullets can pass through gaps in the mortar model and hit an
  exposed crew member. Shots that strike the equipment still stop there.
- **[Enemy fire and cover](docs/Validation.md#enemy-fire-and-filtering).**
  When an enemy’s gun sticks through a solid door or wall, the shot starts
  on the shooter’s side so it can hit the cover. The game’s original rules
  still determine which materials a bullet can penetrate.

The build also produces **Frontline Classic** for comparison. It keeps the
original 1× resolution, 4:3 framing, camera and collision rules. Both apps
support remapping keys and controller buttons and have separate memory cards.

## Build and play

You’ll need an **Apple silicon Mac**, full Xcode with its command-line tools
selected, Git, Python 3, CMake 3.31 or newer and Ninja. The build targets
macOS 14 or later. Testing used macOS 26.7.3 and Xcode 27.3.

Use your own **USA revision 0** disc image (`GMFE69`). We tested CISO.
The reader also accepts ISO, GCM, GCZ, RVZ, WIA and TGC. Replace the
example path below with yours. Skip the [Homebrew](https://brew.sh/)
command if you already have the tools.

```sh
brew install cmake ninja python
git clone https://github.com/lifewillbeokay/moh-frontline-mac-enhanced.git
cd moh-frontline-mac-enhanced
./scripts/build.sh "/path/to/your/Frontline.ciso"
./scripts/run.sh
```

The first build downloads the pinned source, verifies your disc version,
caches the [reviewed English subtitle pack](docs/Subtitles.md) and signs **Frontline Enhanced.app** and **Frontline Classic.app** locally.
Allow several GB of free space. Open either app in Finder or run
`./scripts/run.sh --classic` to start Classic. Both launch directly into
the game. You don’t need Dolphin installed.

To update, quit the game, then run `git pull --ff-only` and
`./scripts/build.sh` in the project folder. This reuses your prepared disc.
Supply the image path again if the prepared files are missing. If memory
runs low, try `JOBS=2 ./scripts/build.sh`.

## First game

Click **Play** on the desk. In the Mission Log, select **D-Day**, then
**Your Finest Hour**. Choose a difficulty and controller layout, then
click the controller diagram to confirm.

In [supported menus](docs/Input.md#menu-support), hover to highlight,
left-click to select, right-click for the game’s B button and scroll to
browse. Use the keyboard or a controller for file selection, name entry
and other unmapped screens.

### Controls

| Action | Default |
| --- | --- |
| Open or close Settings | **F1** or **⌘,** |
| Quick save / load in Enhanced | **F5** / **F8** |
| Show FPS and frame time | **F9** |
| Browse menus / select / back / Start | Arrow keys / Return / Esc / Space |
| Move / walk | WASD / hold Left Shift |
| Look / fire / aim | Mouse / left click / hold right click |
| Jump / crouch | Space / C or Left Control |
| Use / reload / melee | F / R / V or middle click |
| Change weapon / adjust scope zoom | Mouse wheel, or Q and E to change weapons |
| Hint from HQ / pause | H / Esc |

Hold **Fn** if the function keys control brightness or volume.
In Enhanced, open **F1 → Keyboard & Mouse** to switch crouch from
**Toggle** to **Hold** or adjust **Aim** and **Scope** from 0.25× to 2×.
**Low-latency mouse look** is on by default. The preview can show a turn
before the game updates your aim. Shots still follow the game’s timing.

## Settings

Press **F1** for Settings or choose **View → Display Settings…** for
picture options. Opening Settings during play requests a pause. Resume
through the game’s pause menu. Controls and the FPS counter update
immediately. Picture changes take effect on restart. Finish a stage and
save to the campaign card before choosing **Restart Game…** to keep
your progress.

### Spatial audio for headphones

In Enhanced, put on stereo headphones and choose **F1 → Audio → Spatial
audio**. The switch starts off, applies when you toggle it and stays set
between launches. Use **Stereo** in the original game’s audio options.
For comparison, try turning around near a stationary enemy, then switch
the effect off in the same spot.

In single-player, you hear soldiers’ gunshots from the direction of the
muzzle when each shot is fired. Your own weapon stays centered. A bullet
passing you or hitting a wall can sound like it comes from a different
direction.

When the game gives a mono voice a world position, you can also hear
where the speaker is standing. Try turning away from a nearby soldier
while he talks. Lines with no position keep the original mix.

Enhanced measures height from your in-game camera. Apple’s headphone
renderer uses the horizontal and vertical angles to change the timing
and tone at each ear. Try listening from the foot of a tower. A distant
shooter just above the horizon gives a subtler cue. There’s no head
tracking. Music, reverb and stereo tracks keep their usual mix. See the
[directional tests](docs/Validation.md#spatial-audio).

### Fire sounds in Enhanced

Walk up to a burning truck in *Eye of the Storm* or *A Chance Meeting*,
then sidestep away. Once the fire has started, its crackle carries up to
three game units past the original sound boundary. It gets quieter as you
move away. Stepping back during the fade brings the same loop back up.
This works with or without spatial audio. [Fire tests](docs/Validation.md#fire-loops)

### Save states in Enhanced

Press **F5** to keep your exact place in a single-player stage. **F8** goes
back to it, even after a death and retry. On a Mac keyboard you may need
**fn**. Both actions are also in the **Game** menu. Saving again replaces
the previous quick save. Loading discards play since that save.

For **five more slots**, pause with **Esc** or **Start** and choose
**Save States → Save State** or **Load State**. Each used slot shows
the local time it was saved. The menu asks before overwriting or loading.
A paused save returns to the pause screen. Choose **Resume** to continue.

**These saves last only for the current stage.** Leaving it, restarting
the app or quitting clears them. They never write to the campaign card.
See [how this was tested](docs/States.md).

### Campaign pause menu

Press **Esc** or **Start** in Enhanced. The pause screen keeps the
mission objectives and offers **Resume**, **Restart Mission**, **Load
Last Save**, **Save States**, **Settings** and **Quit Mission**. Use the D-pad or arrow keys
to navigate, **A** or **Return** to select, and **B** or **Esc** to go back.
You can also click a row or its arrows.

- **Restart Mission** retries the current level from the beginning.
- **Save States** returns to an exact moment within this stage.
- **Load Last Save** starts the saved campaign stage from Memory Card A.
  Frontline saves progress between levels. It won’t restore your exact
  position in the room. If the game can’t identify a usable save, the
  current mission stays paused.
- **Settings** changes subtitles, effects and music volume, the crosshair
  and controller look during play. Use left and right to adjust values.
  **Mac Settings** opens the full **F1** panel without resuming.

**Settings → Controller** and **F1 → Controller** share the same
[stick and rumble settings](docs/Input.md#campaign-controller-settings).
Rumble starts at 50% on supported controllers. Mouse sensitivity stays
under **F1 → Keyboard & Mouse**. Classic keeps the original two-choice
pause screen.

**English subtitles.** The standard build includes [reviewed English
captions](docs/Subtitles.md) for 305 missing cues across nine stages,
including the captain’s opening orders in *Into the Breach*. Enable
**Settings → Subtitles** before the line starts. No speech model or
manual transcription is needed.

### Widescreen

Enhanced starts at **3×, 4:3** on a fresh install. Under **F1 → Display**, try
**16:10** for a MacBook, **16:9** for a typical external display or **21:9**
for an ultrawide. Choose **Screen edges** or **4:3 center** for the HUD.
[Wider views](docs/Widescreen.md) keep the vertical field of view. The
main menu, movies, loading screens and split screen keep their original framing.

### Performance

Start with **Accelerate geometry with Metal** on and **4× MSAA** off.
Try **16× anisotropic filtering** for sharper roads and sand in the distance.
The default is **Original**. **Persistent bodies** starts off and requires
Metal geometry acceleration. If geometry looks wrong, turn off acceleration
and restart to compare the same scene at the same resolution.

## Current status

- The [Mac window test](docs/Performance.md#mac-window-timing) delivered
  **59.94 distinct FPS** over 135 seconds of D-Day on a 16 GB M1 at 3×,
  16:10, MSAA off and all six slots filled. The original game clock needs
  about one repeated frame every 17 seconds on a 60 Hz display. System
  load and more demanding scenes can still cause hitches.
- Across [60 synthetic mouse movements](docs/Input.md#synthetic-response-test),
  turns reached the renderer **one or two updates earlier**. Aim, position,
  health, ammo and objectives matched the previous build across 1,800
  updates in *Seaside Stowaway*. The test excludes device and display latency.
- [Testing](docs/Validation.md) covers parts of D-Day and Seaside Stowaway.
  Full progression, multiplayer, physical controller play and save
  compatibility across builds still need verification.

## What stays on your Mac

Keep your disc, apps, saves and `.build/` folder private. The apps include
data from your disc. Both read the same prepared copy under
`~/Library/Application Support/Frontline Mac/Discs/`. Back up your in-game
saves from the appropriate memory card folder.

- `~/Library/Application Support/Frontline Enhanced/Memory Card A/`
- `~/Library/Application Support/Frontline Classic/Memory Card A/`

## Report a problem

[Open an issue](https://github.com/lifewillbeokay/moh-frontline-mac-enhanced/issues/new)
with your Mac model, macOS version, commit (`git rev-parse --short HEAD`),
app edition, mission and steps to reproduce. Include what you expected and
what happened. For slowdowns, include **F9** readings and display settings.
For build failures, paste the first error with personal paths removed.

## Build and contribute

See the [feature plan](docs/FeaturePlan.md), [contributor instructions](AGENTS.md)
and [test guide](docs/Validation.md). Before pushing, run the relevant tests,
review `git diff --cached` and run `python3 scripts/check_tree.py`.

## Credits and license

- **Edgar Zarco (chocoguy)** created [Frontline: Rewritten v2.0.0](https://github.com/chocoguy/FrontlineRewritten/tree/5ca3f6afdb80f3cd696253ef735341c981674c01)
  and [FrontlineDecompiled](https://github.com/chocoguy/FrontlineDecompiled/tree/f26b90ca224cbb20a7f078b446df87c2c283a5ff).
  This project builds directly on those revisions for the game code,
  native Apple runtime, Metal renderer, input editors and disc preparation.
- **Kyle Kroeger’s** [GameCube decompilation](https://github.com/kyleckroeger/moh-frontline-decomp)
  supplied the [executable hashes](https://github.com/kyleckroeger/moh-frontline-decomp/blob/cd1cde66c1875f7b10bd020cd64a190c836e3f50/config/GMFE69/target.json).
  His [Frontline PC port](https://github.com/kyleckroeger/moh-frontline-pc)
  informed widescreen framing, aim and scope controls, [menu navigation](docs/Input.md#credits)
  and the campaign replay tests.
- **[Rising Sun Enhanced](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced)**
  provided the model for the two Mac editions, in-game Settings, mouse
  preview, persistent bodies, companion recovery and controller rumble.
  We also adapted its source tree check.
- **Chris Sotraidis’s** [BlueWake](https://github.com/chrissotraidis/bluewake),
  [MeleePad](https://github.com/chrissotraidis/meleepad) and
  [SunPad](https://github.com/chrissotraidis/sunpad) inspired the local build
  process and desktop controls that we carried over from Rising Sun.

Original project code is [GPL-3.0-or-later](LICENSE). Dependencies retain
their own licenses. This project was developed with Codex assistance.
The M1 helmet icon was generated with OpenAI image generation.
*Medal of Honor: Frontline* is © Electronic Arts. Game content and
trademarks belong to their respective owners and are outside the project
license.
