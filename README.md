# Frontline Enhanced

Play *Medal of Honor: Frontline* on an Apple silicon Mac with widescreen
support, a **60 FPS target** in the campaign and free-for-all matches
against up to **three bots** on all eight multiplayer maps.

This unofficial, experimental port builds on [chocoguy’s Frontline: Rewritten](https://github.com/chocoguy/FrontlineRewritten).
It uses **Classic** gameplay to keep the original weapons, enemy behavior
and mission timing. You build the app locally from your own **US GameCube
disc image**. The source tree contains no game data or ready-to-play app.
This project is not endorsed by or affiliated with EA or its licensors.

[Quick start](#build-and-play) · [Multiplayer](#multiplayer) · [First game](#first-game) · [Controls](#controls) · [Settings](#settings) · [Test results](#current-status) · [Report a problem](#report-a-problem) · [Credits](#credits-and-license)

## What Enhanced adds over Classic

- **[Multiplayer bots](#multiplayer).** Select a map, weapon set and
  opponents. Give each bot its own character and difficulty. Choose
  **Local Multiplayer** for the original split-screen lobby.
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
- **[Persistent save states](#save-states-in-enhanced).** Save your exact
  position in Quick or five numbered slots and resume after quitting the app.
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
- **[Gerrit's escape](docs/Validation.md#gerrits-escape).** In Operation
  Repunzel, backtracking past the cells can unload the balcony floor.
  Gerrit now waits for it to return and finishes the walk on foot.
- **[Blocked patrols](docs/Validation.md#blocked-patrols).**
  An enemy running into a wall while trying to start a patrol can turn
  and join the route on foot once the game finds a clear approach.
  This includes the guard beside the train in stage 1-4.
- **[Shooting past rubble](docs/Validation.md#shooting-past-rubble).**
  Player bullets can clear visible gaps at 35 spots across The Golden
  Lion, Nijmegen Bridge and Arnhem Knights. Shots into solid brick or
  concrete still stop there.
- **[Fallen chandelier](docs/Validation.md#fallen-chandelier).**
  In stage 2-3 you can walk up to the wreckage and shoot through the
  openings. The metal frame still blocks movement and gunfire.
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

The same app can run the **Classic** profile for comparison. It keeps
the original 1× resolution, 4:3 framing, camera, collision rules and
multiplayer lobby. Each profile has its own memory card and controls.

## Build and play

You’ll need an **Apple silicon Mac**, full Xcode with its command-line tools
selected, Git, Python 3, CMake 3.31 or newer, Ninja and Homebrew LLVM. The build targets
macOS 14 or later. Testing used macOS 26.7.3 and Xcode 27.3.

Use your own **USA revision 0** disc image (`GMFE69`). We tested CISO.
The reader also accepts ISO, GCM, GCZ, RVZ, WIA and TGC. Replace the
example path below with yours. Skip the [Homebrew](https://brew.sh/)
command if you already have the tools.

```sh
brew install cmake ninja python llvm
git clone https://github.com/lifewillbeokay/moh-frontline-mac-enhanced.git
cd moh-frontline-mac-enhanced
./scripts/build.sh "/path/to/your/Frontline.ciso"
./scripts/run.sh
```

The first build downloads the pinned source, verifies your disc version,
caches the [reviewed English subtitle pack](docs/Subtitles.md) and signs
**Frontline Enhanced.app** locally. Allow several GB of free space.
You don’t need Dolphin installed.

Open **Frontline Enhanced.app** in Finder or run `./scripts/run.sh`.
Enhanced starts by default. To compare with Classic, quit the app and
run `./scripts/run.sh --classic`. Quit and reopen normally to return to
Enhanced.

The pointer tracking pass and the game use the same LLVM installation.
The tested version was LLVM 23.1.2. Set `FRONTLINE_LLVM` to its installation
prefix if it’s outside `/opt/homebrew/opt/llvm`.

To update, keep the existing app in place, quit the game, then run `git pull --ff-only` and
`./scripts/build.sh` in the project folder. This reuses your prepared disc.
Supply the image path again if the prepared files are missing. If memory
runs low, try `JOBS=2 ./scripts/build.sh`.

## Multiplayer

Select **Multiplayer** (the toy soldiers at the top left of the main
desk) to open **Multiplayer Setup**. You can also press **F2** or choose
**Game → Set Up Bot Match…** at the desk.

**For local split screen**, choose **Local Multiplayer** at the bottom
of setup. Connect two to four gamepads and press A on each to join
Frontline’s original lobby. Local matches use their own characters and
rules. Classic goes straight to this lobby.

**For a bot match**, use a keyboard and mouse or one controller. No
second controller is required.

1. Choose **Map** and **Weapon Set**. The arrows cycle through maps
   **7_1–7_8** and all **11** sets. The preview shows the selected map,
   the weapons and the starting weapon. The first match defaults to
   **Bull’s-eye Bridge** and **Set 4** (Thompson). The game remembers
   both choices.
2. Choose **Bots**, time limit, kill limit and split screen. The default
   match has three bots and ends at five kills or five minutes. Each
   bot can attack you and the other bots.
3. Open **Character Select**. Use the arrows beside each portrait to
   cycle through Frontline’s 20 multiplayer characters. Click a star
   under a bot to choose **Easy** (1), **Normal** (2), **Hard** (3) or
   **Expert** (4). Two slots can use the same character at different
   difficulties.
4. Choose **Done**, then **Start Bot Match**.

Click the controls or use Up and Down to move, Left and Right to change
a value, Return to confirm and Esc to go back. The controller equivalents
are the D-pad, A and B. The game remembers the lineup and each
slot’s difficulty for a character. A new slot uses that character’s
last saved rating if available. Each Frontline character also has a
suggested starting rating.

Rising Sun gives each bot character its own traits. Enhanced uses the
[median traits for each star rating](docs/Validation.md#bot-difficulty).
Watch how quickly a bot settles its aim, how long it fires between pauses
and whether it pursues, strafes or looks for cover when hurt. All four
ratings use Frontline’s normal multiplayer weapon damage and health.

Your view fills the game window by default. The upper right shows the
time left and every score. **B1**, **B2** and **B3** match the bot
numbers and radar colors. Use the usual keyboard and mouse or one
controller. The selected set determines everyone’s weapons and pickups.

Press **Esc** or **Start** to pause. The Mac **Game** menu lets you
change these settings during a match.

- **Bot Difficulty** lets you change any bot’s rating during play.
- **Show Bots in Split Screen** shows the other players’ views. One bot
  uses the lower half. Two or three bots use quadrants, with the spare
  quadrant showing the scores in a three-player match.

Each bot picks its own target. It favors a visible opponent it is
already tracking, but can switch to a closer threat. It fires in bursts,
looks for nearby cover under fire or when low on ammo, then peeks
back out. Bots can use stairs, ramps and ladders to change floors.
They can search the three tower landings on Bull’s-eye Bridge and use
the ladders on Port Authority, Cleaning House, The Hawks Nest, Trial by
Fire and Miner 1945-er. Rubble Town and Garand Central Station have
no ladder triggers.

On **7_2–7_8**, bots remember the floor where they last saw an
opponent. Radar has no height information, so they can search the
wrong floor first. They look for another route when a ladder is busy,
back up if they stop making progress and try to return to the entry
if a climb is blocked. Other players can still obstruct narrow exits.
See the [bot match checks](docs/Validation.md#multiplayer-bots)
for coverage.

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
| Choose a saved state in Enhanced | **⇧⌘L** |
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

In single-player, turn right just after a soldier fires straight ahead.
You should hear the rest of the shot on your left. The shot stays where
it was fired, even if the soldier moves. Your own weapon stays centered.

Positioned footsteps, impacts, explosions and dialogue also follow your
in-game camera as you move, turn and look up or down. Try turning away
from a nearby soldier mid-sentence. If the game updates his position
while he speaks, the voice moves with him.

Apple’s headphone renderer changes the timing and tone at each ear.
The game uses the camera for orientation. Physical head tracking is
off. Music, reverb, stereo tracks and lines without a position keep
their usual mix. See the [directional tests](docs/Validation.md#spatial-audio).

### Sound through walls and doors

In Enhanced single-player, a wall, floor or closed door between you and a
sound makes it quieter and duller. Try listening to footsteps on the other
side of a door, then opening it. This works in stereo with **Spatial audio**
on or off. Your own footsteps, music and menu sounds stay clear. Enemy
hearing follows the original game rules.

The [occlusion check](docs/Validation.md#audio-occlusion) uses the game's
collision geometry. A visible surface without collision can let sound
through, and a solid object can block it even if it looks thin.

### Fire and ambient sounds in Enhanced

Walk away from a burning truck in *Eye of the Storm* or *A Chance
Meeting*, or from the fire in stage 3-1. Once the loop starts, the
crackle fades as you leave and can carry up to three game units past
the original boundary. Step back during the fade and the same loop
picks up again. This works with stereo and spatial headphones.
[Fire tests](docs/Validation.md#fire-loops)

Listen as you leave the opening air duct in *Clipping Their Wings* or
ride the cart in *Enemy Mine*. Local sounds fade as you approach the
edge of their area. Nine loops across those stages, *On Track* and
*Under the Radar* use the new fade. The game still starts and stops
each loop on the original script cues.
[Ambient sound tests](docs/Validation.md#ambient-loops)

### Save states in Enhanced

Press **F5** to keep your exact place in a single-player stage. **F8** goes
back to it, even after a death and retry. On a Mac keyboard you may need
**fn**. Both actions are also in the **Game** menu. Saving again replaces
the previous quick save. Loading discards play since that save.

For **five more slots**, pause with **Esc** or **Start** and choose
**Save States → Save State** or **Load State**. Each used slot shows
the local time it was saved. The menu asks before overwriting or loading.
A paused save returns to the pause screen. Choose **Resume** to continue.

**Wait for “State saved” before quitting.** After reopening the app,
choose **Game → Load State…** (**⇧⌘L**) at the desk or press **F8** for
Quick. The saved stage opens automatically. To load a different stage
during a mission, quit to the desk first. State saves leave Memory Card A
alone. Continue to use the card for long-term campaign progress.

Saves require the matching build and picture settings. If you see a
mismatch, the picker shows the settings to restore before restarting.
If the app can’t open the save folder, it warns you at startup and saves
only for that stage.

**Earlier builds.** When you rebuild in place, the build script keeps
the matching engines for earlier saves inside the same app. Choose
**Game → Open Earlier Saves…** at the desk, then **Restart**. After
the restart, use **Game → Load State…**. Quit and reopen the app to
return to the current version. [Implementation and tests](docs/States.md)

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
- [Testing](docs/Validation.md) covers parts of D-Day and Seaside Stowaway
  and multiplayer bot matches. Full progression, other multiplayer modes,
  physical controller play and save compatibility across builds still
  need verification.

## What stays on your Mac

Keep your disc, app, saves and `.build/` folder private. Both profiles
read the same prepared disc under
`~/Library/Application Support/Frontline Mac/Discs/`. Back up your in-game
saves from the appropriate memory card folder.

- `~/Library/Application Support/Frontline Enhanced/Memory Card A/`
- `~/Library/Application Support/Frontline Classic/Memory Card A/`

Back up the app and the entire `Campaign States` folder under
`~/Library/Application Support/Frontline Enhanced/`, including hidden keys.
Keep `Save States` there too if you have saves from the earlier build.

## Report a problem

[Open an issue](https://github.com/lifewillbeokay/moh-frontline-mac-enhanced/issues/new)
with your Mac model, macOS version, commit (`git rev-parse --short HEAD`),
profile, mission or map and steps to reproduce. Include what you expected and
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
  informed the multiplayer setup, bot difficulty, in-game Settings, mouse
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
