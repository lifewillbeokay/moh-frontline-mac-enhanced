# Verifying Frontline Enhanced

See [input testing](Input.md) for mouse response measurements, menu navigation
and the fixed-step gameplay comparison against the previous release.

## Source tests

On a Mac with Swift and a C++17 compiler, run the following in the project root.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/check_tree.py
```

The standalone tests use synthetic data. They compile the Swift picture and
FPS logic, C++ mouse and stick multipliers, viewport calculations and frame
selection. The stick test checks all 65,536 signed axis pairs in ordinary,
aimed and scoped views for bitwise identity at defaults. It also checks
dead zone boundaries, inversion, independent gains and full travel.
One extra test uses the local build to exercise the camera and scope code. The suite also
checks rejected disc versions, corrupted
prepared copies, unexpected changes in upstream source, misleading replay
results and files that must stay private. The tree check examines the Git
index, including force-added paths. Review the contents before any push.

## Performance checks

[Performance](Performance.md) covers the 60 and 120 Hz presentation
tests, CPU and GPU timings, the pixel comparison and the optional GCI
fixture. For the separate smoke checks below, add `--metal` to exercise
the Enhanced mesh path. Without the flag they use GX at the chosen scale.

## Companion recovery

The original game can enable pushing within map triggers. An ally still
has a 1 m collision radius against the player's 0.4 m capsule. The same
soldier uses a smaller radius against scenery. A visible gap beside his
shoulder can therefore be impassable.

Enhanced checks contact once per simulation update before solving velocity.
It waits for 75 game ticks of directed pressure with no more than 12 cm
of movement by either character. Only the roaming scripts `AlliedSoldier_A`
and `AlliedBuddy` in their idle or search states qualify. A target, cover,
movement order, mount or scripted attachment takes priority. This can
also help in a tight passage without an actual door object.

The ally tries to move to the side, stepping out of the opening first
if necessary. He can take a shorter step in limited space. The game checks
the floor, scenery, solid objects and nearby actors before moving, then
rechecks each increment. There are at most two attempts per stall. The
change supplies a brief horizontal velocity to the original collision
solver. It leaves animation selection, weapons, mission scripts, push
triggers and collision sizes alone. Classic and multiplayer skip recovery.

### Reproduce the check

After building, run `python3 scripts/companion_check.py`. The private module
replays Seaside Stowaway with the enemy hit fixture from the body tests.
It places the player in a synthetic one-metre opening beside a live ally
and holds forward for 210 updates. Each run has its own temporary card.
The control skips only the recovery call. The probes and extra geometry
are absent from both apps.

| Observation | Control | Enhanced |
| --- | --- | --- |
| First contact | 3535 | 3535 |
| First recovery step | None | 3609 |
| Player passed the ally | Still blocked at 3739 | 3653 |

The paired fixed-step runs matched 3,608 player samples before the step
and 40 prior actor events. Health, weapon slot, ammunition, soldier and
enemy counts and objective flags matched through update 3739. Adding
a solid panel prevented recovery despite 205 contact updates.

### Offscreen timing

The timed runs use fixed input and switch back to the normal clock at
update 3300. This pair used 3× Metal, 2160 × 1344, MSAA off and a 60 Hz
offscreen target. FPS counts distinct frames. Gaps are milliseconds.

| Window | Recovery | FPS | Repeats | p99 gap | Longest gap |
| --- | --- | ---: | ---: | ---: | ---: |
| Doorway, updates 3500–3738 | Off | 60.00 | 0 | 16.76 | 19.22 |
| Doorway, updates 3500–3738 | On | 60.00 | 0 | 16.74 | 16.79 |
| Full sample, updates 3350–3899 | Off | 59.57 | 4 | 17.35 | 55.37 |
| Full sample, updates 3350–3899 | On | 59.57 | 4 | 16.93 | 52.88 |

Each run advanced 553 game ticks in 553 retraces. The most expensive
recovery call took 0.204 ms. Both full samples exceeded the 50 ms gap
limit. The longest gaps ended at update 3756 in the control and 3464
with recovery, outside the staged encounter. The timed check reports
both windows and fails if either Enhanced window misses the target.
Another Enhanced run averaged 59.78 FPS across the full sample with
two repeated frames during passage. These tests establish no guarantee
of a locked frame rate. The exact reported doorway and other missions
still need playtesting.

## Blocked patrols

The guard beside the train in stage `1_4` can finish his approach path
while a solid surface still separates him from the first patrol point.
Collision cancels his movement toward the point. The ordinary arrival
check keeps waiting for the remaining distance to shrink.

Enhanced single player checks for this failure when a soldier's initial
patrol approach is complete and the normal arrival check still fails.
The soldier must be a living enemy playing a movement animation, pressing
against one static surface, 0.5–1.0 world units from the start. Targets,
cover, follow orders, forced movement, falling and contact with another
actor disqualify the attempt. There is no change to movement along a
patrol, completion of a patrol, or other pathfinding modes.

Each soldier must remain within 0.10 units horizontally and 0.10 units
vertically for 1.25 seconds of continuous game time. A missed update,
a change in the wall direction, a new route or a change in the primary
script state restarts the wait. Up to 32 candidates can wait independently.
Additional candidates keep their original behavior while the table is full.
The table stores IDs and measurements, clears with the scene and travels
with the rest of game memory when a state is restored.

The check previews the game's next steering point on a copy of the route
traversal. The point must remain on the first segment, within 1.5 units and
away from the wall. The game checks the floor and body clearance along the
approach, including short inclines. A failed check requires another full wait.
Success allows the ordinary patrol entry event to run. The game controls
turning, motion and collision throughout.

Run `python3 -m unittest discover -s tests -p test_patrol.py -v` for
timing, interruption, concurrent patrol, capacity and blocked-exit tests.
For a manual check, look down the tracks past the flatbed and wait by the
freight car. If the guard gets stuck, watch his feet as he turns and runs up
the ramp. He can spot and attack the player afterward.

## Persistent bodies

[Persistent bodies](PersistentBodies.md) describes the controlled Seaside
route. Its fixed-step replay compares game state and event timing. A
separate real-time run measures frame delivery with up to 16 visible
copies. The profile checks cover the default, Metal dependency and
Classic exclusion.

## Mac settings checks

The two Mac apps opened straight into the game. Enhanced opened its
in-game panel from F1 and **View → Display Settings…**. Command + comma
closed the panel. The Display tab showed the saved aspect, scale, HUD
position, Metal, filtering and MSAA settings. Changing persistent bodies
offered a restart with a warning about unsaved progress. After restarting
at the opening credits, the setting was still on and the restart prompt
was gone. Classic showed a fixed 640 × 448 picture and Classic slot A.
Both signed bundles contained the reviewed helmet icon.

The source suite passed 25 tests, including a check that the panel asks
for a pause only once when play begins. Resume during a mission and
controller rebinding with a physical device still need a playthrough.

## Local Metal checks

[Build both apps](../README.md#build-and-play) first. The headless runner
uses the same game module and Metal renderer with a temporary slot A.
Each run writes a local log under `.build/` and leaves the regular cards
alone. No image dump is requested.

```sh
python3 scripts/verify.py
python3 scripts/smoke.py --scale 2 --msaa
python3 scripts/smoke.py --scale 4
python3 scripts/smoke.py --campaign --scale 1
python3 scripts/smoke.py --campaign --scale 3
```

The short checks sample eight times. Each run requires Classic game mode,
the requested render scale and Metal sample count, at least two observations
at the expected dimensions and an advancing count of nonblank video frames.

The longer route takes a little over three minutes. It presses A through
startup, waits for the opening mission (`6_1`, *Your Finest Hour*), then
sends short forward and fire inputs at several points during the landing.
It checks the level archive, the game's unpaused state and player position.
Two details make the difference between loading a scene and testing it.

- **The landing craft can pass a naive movement test.** The player's world
  coordinates change while attached to it. Ignore that motion and movement
  along scripted paths. Require more than 0.1 world units of displacement
  during one forward hold on foot.
- **Pulling the trigger and firing are different events.** A button press
  can register with no weapon equipped. Record the weapon slot, then count
  a player shot only after the weapon creates its bullets and marks itself
  fired. The replay requires at least one such shot after fire input. NPC
  shots do not count.

The original headless input driver used overlapping values for scripted
mouse directions and some action bits. The Mac overlay moves the synthetic
mouse commands to a separate range so `@FORWARD` reaches the movement path.
This change affects the replay driver only.

## Parked Kübelwagen

In stage 3-1, the original collision box covers the entire passenger
compartment. Enhanced uses the same triangle test as the mortar for
player bullets while the `KubelwagenIdle` model is visible and stationary.
The game keeps the box for moving and hidden cars, even when a scripted
route pauses. Movement, enemy fire, throws, other vehicle classes and
Classic keep their original collision rules.

After building, run `python3 scripts/vehicle_check.py`. A temporary game
module loads stage 3-1 with a disposable card. At update 80 it sends six
segments from each side through the real vehicle box and compares the
first hit with a small target placed just beyond the opposite side.
The check requires all six cabin shots to reach the target in Enhanced
and all six body shots to stop. Classic must stop all twelve. The probe
does not register projectiles in the scene or trigger damage.

For a manual check, stand beside the parked car and aim across the open
cabin at a wall or target beyond it. Then lower the aim onto the body.
The first shot should pass through the open space and the second should
stop at the panel. Solid triangles still count even when their texture
has transparent pixels.

## Mortar collision

In stage 2-1, the mortar operator can be visible in the Springfield scope
while the equipment's solid collision box still covers his shoulder.
Enhanced checks player projectiles against the static mortar's triangles
after the box registers a hit. A gap removes just that candidate. A surface
hit updates the contact point, normal and time before the game selects
the first object along the shot. Triangles are solid on both sides, even
where a material uses texture transparency.

The check uses the current prop transform and the bullet's actual travel
during the update. It runs only in the Enhanced campaign. It skips throws,
AI fire and animated props. Unsupported mesh layouts keep the original
collision. There is no geometry cache to invalidate after loading a save.

Run `python3 -m unittest discover -s tests -p test_prop_collision.py -v` for
synthetic tests of both index widths, strips, separate triangles, two-sided
hits, gaps, finite travel, rotated props, malformed lists and profile gates.

For an in-game check, approach the occupied mortar in stage 2-1. Use the
Springfield at full zoom from the village and aim at the operator's exposed
upper back. Repeat with the crosshair on the tube and base. The operator
should be vulnerable in gaps and protected by the equipment. Spread can
still change the point of impact. Classic should keep the box on every shot.

A private fixed-step comparison restored the same scene before each of
nine firing times. All nine initial projectile directions matched between
builds. The original box stopped seven shots. Two hit the operator. With
triangle testing, all nine hit him. Three additional shots aimed at the
equipment still struck it. This sample describes one position and pose.

## Enemy fire and filtering

Build both apps first. The first command links a temporary test module
with collision probes. The second uses the regular game module. Each
uses temporary card storage.

```sh
python3 scripts/cover_check.py
python3 scripts/smoke.py --metal --aspect 16:10 --scale 3 --cover --anisotropy 16 --campaign
```

The first test replays Seaside Stowaway at 1× with fixed simulation steps.
It runs once with the original settings and again with cover checks and
16× filtering. The probes use a real enemy round's eligibility flag,
a separate door shape and a virtual muzzle across a solid face found in
the loaded level. They leave the live shots and level objects alone.

| Probe | Original | Enhanced |
|---|---|---|
| Closed door with near face at 0.46 m | Starting at 1.00 m missed | Starting at 0.44 m hit |
| Door moved aside, below the barrel, marked for pass-through or excluded by the collision table | Clear | Clear, origin unchanged |
| Virtual muzzle 10 cm beyond a solid level face | Missed | Hit |
| Segment ending or starting exactly on a triangle | Missed both | Hit both |
| Segment crossing the triangle | Hit | Hit |
| Outside the triangle or parallel to it | Missed | Missed |

In one paired run, Enhanced checked 35 live enemy rounds and moved none.
The clipped muzzle was staged. A natural occurrence of the reported
door shot and the resulting player damage remain unverified. The fix
applies to enemy soldiers firing held guns in the campaign. It leaves
player fire, allies, mounted guns, thrown weapons and multiplayer alone.

The D-Day run reached 2160 × 1344, confirmed movement on foot and
recorded three player shots. Metal created two 16× world samplers.
The control run in Seaside created no enhanced samplers. Filtering uses
the pinned renderer's [sampler and mipmap generation](https://github.com/chocoguy/FrontlineRewritten/blob/5ca3f6afdb80f3cd696253ef735341c981674c01/platform/src/gx/gx_metal.mm#L1138-L1306).
These checks verify sampler setup. To judge picture quality, compare
**Original** and **16×** at the same scale, aspect and MSAA setting.
Look for shimmer along the beach as you move and check lettering in the
HUD and menus. Measure frame times separately.

## First local results

The test machine ran macOS 26.7.3 on Apple silicon with Xcode 27.3, CMake
4.4.3 and Python 3.14.5. The input was a US revision 0 CISO. These results
describe one machine and a short route.

| Check | Result |
|---|---|
| Build from an empty work directory | Prepared the disc, fetched both pinned revisions and built two arm64 apps |
| Package check | Both local ad hoc signatures passed deep verification |
| Source checks | Seven tests passed in the initial build |
| 1×, MSAA off | 640 × 448, on-foot movement and three player shots |
| 2×, 4× MSAA | Booted at 1280 × 896 with four Metal samples |
| 3×, MSAA off | 1920 × 1344, on-foot movement and three player shots |
| 4×, MSAA off | Booted at 2560 × 1792 |
| Native app | Enhanced launched from Play, F1 opened Controls and F9 showed a live reading. Classic opened with a fixed 1× display and its own slot A |

At both scales, the first two forward inputs came while attached to the
craft with no weapon selected. On the final two-second hold, on-foot
displacement was about 10.8 world units in each run. Marking all positions
as attached or removing the player shot events made the check fail. These
checks exercise synthetic input through the native game layer. They leave
the physical keyboard and mouse path for the manual pass.

The FPS readout counts nonblank framebuffer latches over the previous
sampling interval, about half a second. Milliseconds are 1000 divided by
that rate. This is an average frame interval. It cannot measure individual
stutters, GPU time, simulation speed or input latency.

## Widescreen checks

After building, run the source tests again. The local projection test compiles
the camera and scope margin routines with a recording sprite. It checks both
edges after conversion to integer vertices, including fractional margins.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/smoke.py --campaign --scale 1
python3 scripts/smoke.py --campaign --aspect 16:10 --scale 2 --msaa
python3 scripts/smoke.py --campaign --aspect 16:9 --scale 3 --hud center
python3 scripts/smoke.py --campaign --aspect 21:9 --scale 1
```

Each wide run must start at the original menu width and transition to the
requested level width. The test checks both the available side margin and
the HUD offset selected by the game. It also pauses and resumes on the beach.
The world behind the pause menu must keep its wide resolution.

### Local results on the US disc

All ten source tests passed after the build. Each of the four D-Day runs
recorded 185 samples, movement on foot and three player shots. All three
wide routes paused and resumed after the first shot.

| Aspect | Scale | MSAA | Level image | HUD |
|---|---|---|---|---|
| Original 4:3 | 1× | Off | 640 × 448 | Original |
| 16:10 | 2× | 4× | 1440 × 896 | Edges |
| 16:9 | 3× | Off | 2400 × 1344 | Center |
| 21:9 | 1× | Off | 1040 × 448 | Edges |

A separate Metal presentation check used a 1280 × 800 target. It showed
the original menu centered and the 16:9 level at 1280 × 720 with 40 pixels
of black above and below. Local 21:9 frame captures showed the centered
reticle, edge HUD and a full-width pause backdrop. The initial backdrop
covered only the middle of the scene. After widening it, a one-pixel gap
remained at the sides during the intro. Rounding the outer sprite vertices
outward closed that gap.

The scope check tests geometry. The textured scope, binoculars and split
screen still need visual checks in gameplay. See [Widescreen](Widescreen.md)
for the rendering details.

## Manual route for the next check

1. Open Enhanced in Finder. In **F1 → Display**, check the profile and
   select 3×. Restart if prompted. Enable the counter with F9.
   Use the arrows and Return to start a new game.
2. Wait until you can leave the landing craft. Release all keys, walk,
   stop and turn. Verify that WASD responds independently of mouse motion.
   Confirm gunfire with ammo loss once equipped. Check reload and pause.
3. Aim by cover. Verify that lean returns to center. In a mission with a
   scope, change just Scope in F1, then compare scoped and unscoped
   turns with the same mouse travel. Check a mounted gun separately.
4. Reach the captain, advance the objective, finish the mission and save
   when the game allows. Quit and resume. Check that Classic starts with
   independent progress. Repeat with a physical controller.
5. Compare 1× and 3× at the same point. Verify that mission events, health,
   pickups and weapon behavior agree. Record any repeatable difference with
   the build commit, input device, scene and settings.

Physical devices, full mission progression, save round-trips, split screen
and console parity all need further testing.

## Enhanced mixer

The Enhanced app uses the interpolation and rear-channel fixes from
[Chocoguy's earlier mixer](https://github.com/chocoguy/FrontlineRewritten/commit/537d4823e649d480059d1be9c1658f4d5e317478).
Classic retains the low 32 bits of the interpolation product and its
two-channel output. Both apps retain the 32 kHz clock, the game's effects
and the same save layout.

Run `python3 -m unittest discover -s tests -p test_mixer.py -v` without
game data. It compares every fractional position for 49 endpoint pairs
against an independent weighted sum, including a jump from −31,241 to
14,751 at fraction 52,640. The old result was −59,836. Enhanced gives
5,700. The other checks exercise silence, both rear polarities, high mix
levels and summing before clipping.

A local 18-second probe per case used temporary cards and scripted movement
and fire. The interpolated samples matched the wide reference in Omaha Beach
(Stereo and Surround) and Seaside (Stereo), including 1,298 products outside
the signed 32-bit range. All 240,027 nonzero rear samples on Omaha Beach
went to both channels at −3 dB each. Both Stereo runs had silent rear buses.
These are internal sample checks. Listening on speakers remains a separate
test.

### Output peaks and missed audio updates

Enhanced uses [Chocoguy's stereo limiter](https://github.com/chocoguy/FrontlineRewritten/blob/5ca3f6afdb80f3cd696253ef735341c981674c01/platform/src/audio_limiter.h)
after the software mix and rear return, before conversion to 16-bit audio.
The left and right channels share one gain. The delay is 47 samples
(1.47 ms). Both profiles keep Classic gameplay. Classic retains its hard
clipping. Set `FRONTLINE_LIMITER=off` at launch to bypass the limiter for
comparison.

Each 5 ms request wakes the game's audio worker. When several arrive
together, [Enhanced](../apple/AudioTiming.hpp) lets the worker finish a fresh
mix before servicing the next one. It keeps the original 200 Hz mixer and
100 Hz sound updates. The callback still runs on the game side. Neither the
timer nor the Core Audio thread runs game code. Restoring a save state
clears pending work, limiter history and queued output.

The output normally starts with 50 ms buffered. Near exhaustion it fades
out over 2 ms. Playback can resume with one device request plus 10 ms in
reserve and fades back in. A stall longer than the buffered audio can
still leave a gap. These fixes cannot repair distortion already present
in individual sounds.

Run the queue and fade tests without game data. After building locally,
run the limiter and in-game checks as well.

```sh
python3 -m unittest discover -s tests -p test_audio_timing.py -v
cmake --build .build/mac --target frontline_limitertest
.build/mac/tests/limitertest/frontline_limitertest
python3 scripts/audio_check.py
```

The [bunker test](../scripts/audio_check.py) builds a temporary game
module and card, then requests forward movement and fire. It stalls the
game side for 25, 45, 80 and 147 ms while the timer continues. It checks
how many times the driver reads the same completed mix, even when two
successive blocks could naturally sound alike. In a local run, Classic
reused 98 blocks in 2,400 reads. Enhanced reused zero and completed
1,200 sound-server updates. Enhanced reached 1.82× full scale before
limiting and zero output samples reached the 16-bit limits. Combat and
timing vary between runs. This check runs without a physical output device.

### Spatial audio

Enhanced passes each positioned mono AX voice’s azimuth to the Mac mixer
before the stereo pan loses its front/back information. The game keeps
control of voice allocation, sample positions, envelope ramps, distance,
auxiliary sends and timing. The original Mono setting bypasses the effect.

Each single-player sound with a world position stores a copy of that
position. A scheduled sound can update it as its owner moves. A gunshot
keeps its firing point. The bank uses a 16-bit index in existing padding
for delayed starts. If all 256 entries are busy, new sources fall back
to their original pan. Each playing voice keeps its own copy and checks
the voice handle before applying it to a channel.

Once per frame, [the sound driver](../apple/BankPosition.hpp) projects
each position onto the camera's right, forward and up axes. This includes
movement, crouch, yaw and pitch. Looking up at the sky puts a level
source below you. Only the dry headphone direction changes. The speaker
mix and the game's distance values stay intact.

The host reserves a separate input for each AX and software slot. At each 5 ms block
it updates that input if the bearing or height has changed. This keeps
each voice's filter history independent as sources move. Apple’s Spatial Mixer
uses the high-quality HRTF algorithm, with its own distance attenuation
and reverb disabled. The original stereo limiter still runs on the sum.

Some mono dialogue plays through the software mixer. For bank voices with
a world position, Enhanced measures each voice’s dry contribution as the
original mixer applies its gain and pan. The voice travels with the same
160 samples the sound worker returns to AX. On success, the host uses the
mix without those dry sends and adds their headphone render. On failure,
the full original return is still available. Streams, stereo material,
local lines and wet sends keep the original route. The software mixer
checks the voice handle so a reused slot cannot inherit an old position.

The app creates the Audio Unit only when asked. If setup fails, Settings
shows that the original mix is playing. A failed render returns the original
direct sends for that block and switches spatial audio off. The game’s
in-memory saves keep the voice directions. The renderer stays on the host
and discards its previous audio when the player loads a state.

Run these on Apple silicon after building. The tests use synthetic impulses,
temporary cards and offscreen Metal. They do not play through the speakers.

```sh
python3 tests/test_spatial.py
python3 scripts/spatial_check.py
python3 scripts/gunfire_check.py
python3 scripts/camera_check.py
python3 scripts/dialogue_check.py
python3 scripts/state_check.py --spatial 6_2 1_1
python3 scripts/benchmark.py --scene bunker
python3 scripts/benchmark.py --scene bunker --spatial
```

The sweep passes a 16,000-unit impulse through the prepared game’s speaker
table, DSP pan ramps, AX mixer and limiter at all 256 azimuth steps. Original
Stereo produced identical left/right pairs for each front angle and its
rear reflection. At 0° and 180° both channels peaked at 11,967. At 90°
only the right channel played, at 270° only the left. Original Surround
gave a centered rear peak of 11,312 after downmixing.

With spatial audio on, a side impulse reached the nearer ear 23–24 samples
earlier (about 0.72–0.75 ms at 32 kHz). The nearer ear received 13–14 dB
more energy. Front and rear waveforms differed, with a normalized correlation
of 0.613 on this Mac. These numbers describe the signal. How reliably a
listener can locate it still depends on the headphones and listener.

The headphone test compares identical impulses above, level and below at
eight bearings. It also checks the two poles and a shallow angle from the
dockyard. On this M1, the +45° and −45° signals had correlations of 0.55
to 0.89. At a bearing of 43°, a source 6.85° up had a correlation of 0.956
with the level signal. This is a much smaller difference.

The software sweep uses the game’s stereo pan table and identical mono
impulses at all 256 bearings. At the front and rear, waveform correlation
moved from 1.000 in the original mix to 0.613 on headphones. At the sides,
the nearer ear led by 23–24 samples. The largest difference from AX in
right/left energy ratio was 0.003 dB. Every corresponding ear waveform
had a zero-lag correlation above 0.99999. Full-waveform comparison avoids
mistaking two peaks tied within one rounding step for a timing change.

The dialogue check plays a dockyard software bank cue at eight bearings
and two extra heights. It checks the directions attached to non-silent
blocks, including level and straight ahead. A local copy stays in the
original mix. The test compares 750 updates with headphones off and on.

The gunfire check starts stage `1_4` with an empty temporary card. It fires
a soldier’s Kar98 from eight virtual muzzle positions around the listener
at elevations from −45° to +45°, including ±7°. It then checks an off-center
player weapon and the original Mono mode. At the
driver, only the eight soldier reports should be positioned with spatial
audio on. With it off, all ten should stay centered. The two runs compare
600 game updates, initial bullet velocities, ammo, event distances and voice
volumes. This checks the weapon and sound bank path that an impulse sweep
alone misses.

The original weapon event supplies a bearing for thrown weapons and tank
guns but leaves regular soldier gunfire centered. Enhanced supplies the
initial bearing and tracks the firing point throughout playback.
Supplying the range too silenced the Kar98 in
a dockyard test at roughly 69 game units. A shot directly ahead uses one
unit of azimuth (about 0.0055°), since the driver treats zero angle at zero
distance as a local sound.

The camera check turns the player 90° right during three simultaneous
sounds in stage 1-4. It checks the rifle from straight ahead to 90° left,
a wall impact from 45° left to 135° left, and a software dialogue cue
from 90° right to straight ahead. Each sweep must keep its voice handle.
The return turn and upward tilt check an already-playing shot and a new
one from the same position. The test compares 500 player updates with
spatial audio on and off.

In an isolated rifle test, the fading shot was 0.11 dB louder on the
left after the turn with the old mixer. With camera tracking it was
3.75 dB louder on the left. These figures measure the direct headphone
output over the same game updates. They exclude reverb and other voices.

The sweep also checks each voice’s AX state and reverb send against the
unmodified routing at every angle. The separate stress test runs 1,200
blocks with 48 moving AX voices and 16 moving software voices. It checks
a reset with an impulse pending, a rejected direction, a failed render
and overlapping voices with clipped stereo and surround returns. In one
run on this M1, the spatial stage took 0.474 ms at p99 and 0.667 ms at worst. This excludes
decoding, reverb, limiting and device output.

In a separate local comparison we rendered an impulse at each of 16
bearings 11.25° apart from the old speaker positions, at elevations of
0°, ±22.5°, ±67.5° and +7°. We also tried the 16 aligned bearings at
+22.5°. Across these 112 points, the mean absolute error in the right/left
energy ratio against a direct Apple HRTF render fell from 1.70 dB to
0.0075 dB. The maximum fell from 4.77 dB to 0.027 dB. The largest error
in the separation between ear peaks fell from 12 samples to zero. The
16 aligned bearings at zero height were controls, within 0.02 dB in
both runs. These measurements describe the renderer. Listener accuracy
can vary.

The fixed-step comparison starts the bunker and Seaside directly with the
same seed. It saves at update 180, walks, turns and requests fire, then
loads at 300. It checks position, health, weapon, ammo totals, soldier
counts and objective flags on every common update. The bunker starts
without ammunition. Seaside verifies a successful player shot. The separate
3× Metal benchmark uses the normal game clock. Compare distinct frames
and game ticks separately. Sound localization still needs a listening test.

### Fire loops

The original dockyard levels contain four fire cylinders in *Eye of the
Storm* and nine in *A Chance Meeting*. The enter message (66) starts a
loop when the script is armed. Leaving sends 67 and ends the voice, even
when the flames are still visible. Moving the trigger itself could change
when the game draws random numbers.

In Enhanced single-player, fixed-position fire loops fade in over 12 game
updates after the original start. When leaving a cylinder with a dedicated
stop message, the [envelope](../apple/FireFade.hpp) reaches half gain
1.5 world units beyond its edge and silence at three. The game continues
to apply distance loss, effects volume, azimuth and elevation. The ramp
limits sudden changes, including vertical exits. Returning during the fade
keeps the voice and its playback position. After silence, the next start
still needs the original enter message. The spatial setting is independent.

The [overlay](../scripts/fire.py) checks the sound table key (446, 57)
and the loop script together. Attached sounds, scripted completion events,
other banks, multiplayer and Classic retain their original behavior. A
fading loop yields its scheduler slot if the queue fills. The game stores
the envelope with each scheduled sound, including in-memory saves.

After building, run these from the repository root.

```sh
python3 tests/test_fire.py
python3 scripts/fire_check.py --stage 1_3
python3 scripts/fire_check.py --stage 1_4
python3 scripts/fire_check.py --timing --stage 1_4
```

The private test module boots each stage with a disposable card and
activates a real fire script. A virtual listener crosses the actual
cylinder. The test moves the source relative to the player for the sound
calculations, leaving the level objects in place. It checks the original
abrupt stop, a partial departure, re-entry and a slow exit through the
whole fade. It reads the scheduled sound and EA bank gain. The player
moves, turns and requests fire. Only the 1_3 run registered a player shot.

The fixed-step tests compare position, health, weapon, ammo totals,
soldier counts, objective flags and all six EA random-state words across
600 updates per stage. The two fade runs use stereo and spatial headphones.
The control disables just the fire option in the private game module.
A separate local save at half gain on 1_3 restored the same envelope,
player samples, trigger crossings and random state for the next 74 updates.

The timing option uses the ordinary game clock and offscreen 3× Metal
at 16:10, with spatial audio enabled. On an M1, comparing the preceding
build (5d74e31) with the change during seconds 12–45 gave these results.

| A Chance Meeting | Distinct fps | Ticks / retraces | Repeats | p99 gap | Longest gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before | 59.879 | 1,977 / 1,977 | 4 | 18.022 ms | 50.964 ms |
| Fire fade | 59.879 | 1,977 / 1,977 | 4 | 16.793 ms | 35.436 ms |

This comparison measures one route. Timing varies by run. Listening at the
actual trucks and checking other missions still require playtesting.
