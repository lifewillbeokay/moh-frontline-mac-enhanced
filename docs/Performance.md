# Frontline at 60 Hz

For the M1, start with **Accelerate geometry with Metal**, 3× resolution
and MSAA off. The switch is on by default in Enhanced. Turn it off to
compare rendering paths at the same resolution. Classic keeps the original
GX path at 1×. Both paths use Metal for output.

## Mac window timing

On a 16 GB Apple M1, the Enhanced window delivered every frame in two
135-second D-Day runs at the original **59.94 Hz**. Metal reported 8,100
presentations per run on the built-in 60 Hz display. Eight were expected
repeats. The original timers also held this cadence in the control run.
Game updates were more evenly spaced with precise timers, although
the longest interval in the first run exceeded the control.

| D-Day, seconds 45–180 | Original timers | Precise timers | Repeat |
|---|---:|---:|---:|
| Displayed fresh frames per second | 59.939 | 59.939 | 59.939 |
| 99th percentile update interval | 20.586 ms | 16.851 ms | 16.825 ms |
| Longest update interval | 25.020 ms | 28.297 ms | 23.975 ms |
| 99th percentile fresh picture interval | 16.668 ms | 16.668 ms | 16.668 ms |
| Longest fresh picture interval | 33.336 ms | 33.335 ms | 33.335 ms |
| Dropped drawables / skipped frame IDs | 0 / 0 | 0 / 0 | 0 / 0 |
| Combined scene updates | 0 | 0 | 0 |
| Simulation ticks / video retraces | 8,091 / 8,091 | 8,090 / 8,090 | 8,091 / 8,091 |

These are separate real-time runs of the same scripted opening. A tick can
fall on either side of the window boundary. All three recorded movement on
foot and three successful shots. The scene rendered at 2160 × 1344, 16:10
at 3×, MSAA off, with Metal geometry and all six save slots filled before
measurement. The actual Metal drawable was 1760 × 1256. Audio output was
enabled. Metal's presented timestamps measure the window's output. They
do not measure input-to-photon latency or physical panel response.
An additional run lost sustained presentation for two long intervals
while the game kept updating. The check rejected that incomplete trace.

The [host timer](../apple/Deadline.hpp) waits on the original absolute
Mach deadlines with minimal timer coalescing. The game still counts
retraces at 60,000 / 1,001 Hz. Classic keeps its original wait. The
offscreen display gets a separate timer, while the Mac window continues
to use CAMetalDisplayLink. Small forward corrections to the display
target can skip a queued frame just after a repeat. The
[frame selector](../apple/Pacing.hpp) limits that correction to one game
tick per callback when the overshoot is under 0.5 ms. It resynchronizes
after missed refreshes and display mode changes.

For the separate gameplay comparison, 1,263 fixed-step state samples
matched the previous release across `6_1`, `6_2` and `1_1`, including two
restores per stage. This covered position, health, weapon, ammo, soldiers,
spawns and objectives. The 1× comparison against GX matched 1,200 copies.

At 3× we compared GPU frame hashes on the same seeded D-Day route against
the previous runtime. With the opening fade following real retraces,
one of the first 967 copies differed by one green-channel level at 14
pixels. The previous build alone produced both variants in repeat tests.
Other runs varied during the opening fade as well. In a private comparison
with both the scene and the fade advancing one tick per update, all 805
overlapping copies matched. The shipping app still advances the fade by
elapsed retraces.

Earlier tests under load showed some long pauses in both the game and
an independent timer process. The 394 ms offscreen gap included a 382 ms
interval between game updates. That trace did not identify a specific
process. The window tests cover this route on this machine. They cannot
guarantee every deadline under load or during other missions.

## Measured on Apple M1

On a 16 GB M1 running macOS 26.7.3, Enhanced averaged **59.26 distinct
fps** across 135 seconds of D-Day. At 60 submissions per second the GX
comparison averaged **55.27**. With GPU geometry the number of gaps longer
than 25 ms fell from 569 to 65. Nine exceeded 50 ms, with a worst gap of
154 ms. Most motion is close to the target. Occasional hitches remain.

These were sequential runs of the same forward and fire script using US
revision 0, 16:10 at 3× (2160 × 1344), MSAA off and a 2560 × 1600 offscreen
target. Both used the same display worker priority as the app. The three
windows cover seconds 45–120, 120–145 and 145–180. The craft, landing and
beach labels are approximate. Times are in milliseconds. The two cost
columns are per-frame means. GPU time excludes the final presentation pass.

| Scene and path | Updates/s | Fresh fps | p95 gap | p99 gap | Worst | Gaps >50 ms | CPU | GPU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Craft · GX | 58.68 | 55.46 | 32.5 | 35.1 | 199.7 | 12 | 8.18 | 4.36 |
| Craft · Metal meshes | 59.45 | 59.31 | 18.7 | 20.4 | 148.7 | 3 | 5.47 | 5.27 |
| Landing · GX | 58.02 | 54.84 | 33.0 | 35.2 | 121.9 | 5 | 12.20 | 4.57 |
| Landing · Metal meshes | 59.22 | 59.08 | 18.6 | 20.8 | 153.6 | 2 | 4.86 | 4.11 |
| Beach · GX | 58.51 | 55.17 | 33.1 | 35.5 | 151.1 | 5 | 11.11 | 4.45 |
| Beach · Metal meshes | 59.51 | 59.29 | 18.8 | 21.3 | 67.6 | 4 | 4.31 | 4.36 |
| Full route · GX | 58.52 | 55.27 | 32.8 | 35.1 | 199.7 | 22 | 9.69 | 4.43 |
| Full route · Metal meshes | 59.42 | 59.26 | 18.7 | 20.6 | 153.6 | 9 | 5.09 | 4.82 |

**Timing.** Both routes advanced 8,091 scene ticks over 8,091 video
retraces. Game speed was 100.000% on GX and 100.002% with acceleration.
Updates covering multiple ticks fell from 126 to 32. Repeated submissions
fell from 639 to 100. Both routes recorded movement on foot and three
successful player shots. This checks elapsed game time. A different grouping
of ticks can still produce different outcomes in a particular simulation.

**Rendering.** The separate 1× comparison reported 1,200 matching frame
copies in the opening with no pixel mismatches. The check compares the
two paths inside this runtime. It does not cover the entire campaign or
compare against physical GameCube video.

**120 Hz check.** A 35-second window in `6_2` measured 120.00 offscreen
submissions per second, 58.67 fresh fps and 58.68 scene updates per second.
The game advanced 2,097 ticks over 2,097 retraces at 99.996% speed. The
99th-percentile gap was 27.3 ms and the longest was 144.5 ms. The runner
loaded a temporary copy of the [US profile from GC Saves](https://gc-saves.com/container/276)
through the game's save reader. The test selected the stage directly.
It confirmed walking, but recorded no successful player shot in this
scene. Loading one profile does not establish save round-trip compatibility.

**Variation.** Before matching the display worker to the app and raising
the accelerated drawing thread's priority, another pair of runs averaged
50.08 and 58.84 fresh fps. Each pair is a single observation per path.
The faster GX result in the final pair illustrates how sensitive these
numbers are to load and scheduling. Some large gaps affected both scene
updates and display submissions. The cause of the worst hitches is still
open.

## Which clock drives the game?

Frontline already has a **59.94 Hz** game clock. A new picture every
16.68 ms satisfies the original cadence. On a display refreshing exactly
60 times a second, even perfect pacing needs about one repeat every
16.7 seconds.

- [Kyle's PC port](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/docs/TECHNICAL.md#frame-rate)
  draws extra views above 60 Hz. It can apply recent look input and blend
  transforms for soldiers, vehicles and the held weapon. Aboard the craft
  it keeps the camera and riders in sync. The simulation gets whole steps.
- [Rising Sun Enhanced](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/blob/e110bbbbcc1f8c05c185b39d9c20ac55664eb706/docs/SmoothMotion.md)
  separates Metal presentation from its 29.97 Hz updates. Its fixed 60 FPS
  mode needs one intermediate view per update. We carried over its practice
  of [measuring the game clock and graphics separately](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/blob/e110bbbbcc1f8c05c185b39d9c20ac55664eb706/docs/Performance.md).
- Here the [video interrupt](https://github.com/chocoguy/FrontlineRewritten/blob/5ca3f6afdb80f3cd696253ef735341c981674c01/platform/src/vi.cpp)
  runs at 60,000 / 1,001 Hz. [CScreen::Wait](https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/Screen.cpp#L201)
  counts elapsed retraces. [GameLoop](https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/Moh2.cpp#L330)
  passes that delta to the scene and level timer. Missing a deadline can
  produce a single update covering several ticks. Keeping more updates at
  one tick each is the goal. We leave these calculations intact.

## What changed

Sampling the opening put much of the CPU time in render lists, including
vertex decoding and lighting. The [Apple runtime's mesh path](https://github.com/chocoguy/FrontlineRewritten/blob/5ca3f6afdb80f3cd696253ef735341c981674c01/platform/src/mesh/mesh_draw.mm)
caches geometry and transforms it on the GPU. We enable it independently
of the gameplay preset. The world, props, characters and weapon can all
use it. Unsupported draws fall back to GX. Both corrected lighting and
per-pixel lighting stay off. The game retains per-vertex lighting, the
original draw distance and the original particle emission rates.

The host gives the main drawing thread interactive priority when accelerated.
The [display worker](../apple/Pacing.hpp) estimates how far ahead the display
link schedules its callbacks. Within 2 ms of a video boundary it can use the
already queued texture on the same ordered Metal queue. It only does this
during play and requires a different nonblank framebuffer with a valid GPU
texture. It never advances the video clock or generates intermediate motion.
The display worker reads the video state and changes only its local copy.

## Particle acceleration

**Accelerate geometry with Metal** also draws particle systems. Inspired by
[Chocoguy’s emitter renderer](https://github.com/chocoguy/FrontlineRewritten/blob/b1735aac11c74d2c3dd8d168ba01b68e9b31ca69/game/render/ParticleSystem.cpp#L843-L857),
we upload the live particles of each emitter together. Without MSAA
each emitter takes a single draw. With 4× MSAA, each emission retains its
original draw boundary to preserve rounding along shared edges. The game still
chooses their order and lifetime, halves the rate on single-player D-Day,
and applies its distance fade. The CPU advances the original seed by eleven
draws per particle. It calculates sine and cosine for spinning particles
to keep the same rounding. The [Metal shader](../apple/ParticleShader.hpp)
reconstructs position, velocity, size, color and the four corners, including
the pending mouse turn. It draws into the full-resolution scene using the
existing texture, fog, depth, blending and multisample settings.

Each draw gets fresh data from the current frame. Loading a snapshot
regenerates the particles from game memory. Classic, disabled acceleration,
unsupported GX state and pending pipeline compilation use the original loop.

The [synthetic Metal test](../tests/test_particles.py) runs the same corner
function on 16,384 spinning and stationary particles. It compares all 65,536
positions and RGBA values exactly with independent CPU calculations. For
the in-game comparison, the original loop draws the main picture while the
new path draws the second picture from the same game state. Only the
original loop updates the counter and seed during this check.

### D-Day measurements with six slots populated

On the same 16 GB M1, we replayed the 135-second window at 3×, 16:10,
MSAA off, 60 Hz offscreen. All runs used the campaign script with temporary
cards. CPU times in the table cover just the particle pass, averaged over
the runtime's one-second reports. Distinct fps counts fresh frames.

| Build | Distinct fps | Worst gap | Particle CPU | Particle draws/frame |
|---|---:|---:|---:|---:|
| Previous recorded baseline (4844ad4) | 59.48 | 123 ms | 1.98 ms | 252 |
| Enhanced with GPU particles | 58.56 | 394 ms | 0.17 ms | 11 |
| Same build with CPU particles | 55.89 | 2,110 ms | 2.08 ms | 254 |

The new path advanced 8,091 ticks in 8,091 retraces, recorded three
player shots and confirmed movement on foot. The median interval was
16.65 ms and the 99th percentile was 31.89 ms. Background load increased
during the CPU control. A new run of 4844ad4 had no scene update in
the final 0.94 s of the window. The benchmark rejected that run. These timing
runs show less CPU work in the particle pass, with substantial variation
in frame delivery. We cannot attribute the full fps difference to particles
or guarantee a locked 60 fps.

The fixed-step comparison across 6_1, 6_2 and 1_1 matched the pre-change
position, health, weapon, ammo, soldier counts, spawns and objective flags
in all 1,263 sampled rows, including replays. Each stage passed two restores.
The D-Day picture check matched 1,200 copies at 1×. Isolating particles
during synthetic mouse turns matched 900 copies at 3× and 1,500 copies at
2× with 4× MSAA. These checks cover the sampled scenes.

## Repeat the checks

For a real 60 Hz window, run `python3 scripts/window_check.py` after
building. Leave the window visible and avoid other input for a little
over three minutes. The test launches a temporary copy of the native
app with separate preferences, a disposable card and mouse capture off.
It fills all six session slots and uses the same forward and fire inputs
as the offscreen test. The check reads Metal presented handlers in
submission order, counts zero presentation timestamps as drops and fails
if any handler is missing, a refresh or game frame is skipped, or an update
combines multiple ticks. It allows the expected 59.94-to-60 Hz repeats.
To review the results again, run
`python3 scripts/window_check.py --read .build/window/presented.log`.

### Offscreen checks

After [building](../README.md#build-and-play), run one process at a time.
Give each Omaha run a little over three minutes and keep the Mac awake.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/benchmark.py --renderer gx
python3 scripts/benchmark.py --renderer metal
python3 scripts/benchmark.py --scene parity
python3 scripts/particle_check.py --scale 3
python3 scripts/particle_check.py --scale 2 --msaa
python3 scripts/benchmark.py --states --cpu-particles
python3 scripts/benchmark.py --states
python3 scripts/benchmark.py --scene bunker --hz 120
```

The [synthetic tests](../tests/test_performance.py) exercise the C++
frame selector for two simulated minutes at each refresh rate with jitter
in both callbacks and interrupt delivery. Generated traces cover a skipped
update, double speed, a fractional delta, a missing sample window, blank
frames and a mismatched display rate. They also check that a pixel mismatch
or missing native draws fail the comparison.

The [benchmark](../scripts/benchmark.py) uses the local game module, Metal
and a fresh temporary memory card. It leaves logs under `.build/performance`.
Use `--read .build/performance/omaha-metal-60.log` with the original settings
to repeat the analysis. The `--hz` setting drives the offscreen presenter.
Frame replay and high-refresh motion interpolation stay off at both rates.

- **Omaha** drives the actual menus into `6_1`. It holds forward briefly
  and attempts to fire at five points during the landing. The check requires
  movement on foot and a real player shot. The same inputs run with both
  renderers. Window boundaries are elapsed seconds since starting the runner.
  Use `--states` to fill the quick save and five slots before measurement.
  Add `--cpu-particles` to keep Metal meshes and use the old particle loop.
- **Parity** runs both renderers on the same scene at 1× and compares frame
  copies with native draws. The log must confirm that the GPU particle
  path ran in comparison mode. It reports the last complete group of 300 and
  rejects any reported pixel mismatch, including one after that group. This
  run waits for readback, so it is excluded from performance results.
- **Particle check** isolates particles by using the same GX meshes in both
  images. It injects alternating horizontal and vertical mouse movements on
  Omaha Beach with 16× filtering and checks that at least 300 emitter draws
  received the preview turn. It requires at least 300 identical frame copies
  at the requested scale and sample count.
- **Bunker** selects `6_2` in the headless runner just before loading.
  This isolates a second environment. It does not recreate health and
  ammunition carried over from a completed first stage. An optional
  `--save /path/to/profile.gci` copies a trusted US two-block profile into
  temporary slot A. Header and length checks identify the format. The
  original stays outside the mounted directory. Because an individual
  profile lacks the separate preferences file, the headless runner supplies
  the slot number from its directory entry. The game's original reader must
  load the profile and accept its checksum. Both profiles use normal auto-load.

## Reading the results

A step is an actual call to the scene update. The test compares the sum of
the intervening deltas with elapsed video retraces and with a monotonic
clock. It fails for more than one tick of discrepancy at the endpoints
or more than 0.5% speed error. A change in the framebuffer's retrace ID
counts as a fresh submission. Repeat counts include expected repeats at
120 Hz. The interval percentiles use elapsed time between those fresh
submissions. CPU and GPU costs average the runtime's one-second reports.

F9 counts nonblank framebuffer latches. A high F9 value alone cannot tell
you how evenly those frames reached the display worker. The headless tests measure
offscreen Metal submissions with audio output disabled. They cannot establish
physical scanout, input latency, or identical AI and weapon outcomes under
different sequences of missed deadlines. Random seeds and background load
can vary across runs.
