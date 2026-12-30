# In-memory saves

Enhanced keeps your place within the current single-player stage. Use **F5**
to replace the quick save and **F8** to return to it. Saving during a pause
captures the pause too. Resume with the usual controls. A retry within the
same level keeps the save. Leaving the stage, restarting the app or quitting
discards it. Use the campaign card for lasting progress.

Pause and choose **Save States** to access the quick save and five numbered
slots. Choose **Save State** or **Load State** and then a slot. Empty slots
are marked. A time in 24-hour local time identifies each used slot.
Menu loads and overwrites default to **No**. **F5** and **F8** skip those
prompts. A restore of a paused game opens the main pause page, without
reopening an old confirmation dialog.

On the tested Omaha Beach opening, each snapshot held about 41 MiB of
game and audio data. Memory use depends on the stage and the number of
occupied slots. Retained bodies can keep additional Metal resources alive.

## Implementation

Adapted from [Edgar Zarco's Rewritten rewind implementation](https://github.com/chocoguy/FrontlineRewritten/commit/07f2da25db72b5382188d8481069e5084ae15867)
and [architecture notes](https://github.com/chocoguy/FrontlineRewritten/blob/07f2da25db72b5382188d8481069e5084ae15867/docs/architecture/0015-rewind.md).
The [overlay](../scripts/states.py) targets our pinned v2.0.0 runtime.
There are no objective checkpoints or automatic death restores.

- The Mac menu queues requests. [StatePoint](../apple/StatePoint.hpp) handles
  them once the level has submitted a frame. It waits up to 30 frames for a
  quiet point. Game threads must be waiting for work in the same queues at
  both ends, with no disc transfer in progress.
- [StateHost](../apple/StateHost.hpp) copies nonzero game pages, writable
  module data, heap metadata, the game clock and alarms, voices and audio RAM.
  The live game stack, host thread contexts, card files, desktop settings and
  the original boot snapshot stay separate. The game image contains native
  pointers, so the copies are valid only within one running level.
- A load waits for outstanding Metal work, invalidates cached geometry and
  textures, reinstates the [body records](../apple/StateBodies.hpp), drops
  queued audio, clears transient input and stops rumble. The next frames
  rebuild graphics caches. A short hitch on save or load is possible.
- A saved game includes stage statistics, AI, scripts and current objectives.
  Live options such as volume, subtitles and crosshair survive a load. A
  missing save or failed allocation leaves the current mission intact.

## Reproduction

Build the apps first. The probe uses a separate signed test module, temporary
slot A, synthetic inputs, a fixed random seed and single-tick updates. Its
direct stage selection and forced timing are absent from the shipped module.

```sh
python3 scripts/state_check.py --all
python3 scripts/state_check.py --compare 1_1 6_2
python3 scripts/state_check.py --loads 100 6_2
python3 scripts/benchmark.py --renderer metal --scene omaha
```

The first check saved and restored at the opening of all 19 stages. D-Day
needs an A press to leave its initial briefing. Every restored heap page and
writable game segment matched before the live helper contexts went back.
The next 75 recorded updates matched the first pass for position, health,
weapon, ammo, soldier counts and objective flags. The 100-load run in
Omaha Beach passed the memory comparison on every load and continued playing.
The controls comparison checks play through the save point without a load.

A separate Seaside comparison against the pre-feature build at
`79407f9` matched all 604 common fixed-step player samples. The real-time
benchmark uses an unmodified game clock and no snapshot activity. Compare
its frame rate, game ticks and retraces separately from the fixed-step test.
These checks cover stage openings. Late mission scripts, sound quality,
physical controllers and a full campaign still need a playthrough.

### 3× Metal on Apple M1

The same D-Day route at 16:10 and 3× with MSAA off produced the following
offscreen results during seconds 45–180. Each run walked and fired three
shots. The last run filled all six slots before the measurement window,
holding 291,352,192 bytes (about 278 MiB) of snapshot data. The longest
gap in that run was 122.95 ms. Frame pacing varies between runs.

| Build | Distinct fps | Ticks / retraces | p99 gap | Gaps over 50 ms |
| --- | ---: | ---: | ---: | ---: |
| Before | 59.445 | 8,091 / 8,091 | 20.431 ms | 7 |
| Quick saves enabled | 59.616 | 8,091 / 8,091 | 20.165 ms | 5 |
| All six slots occupied | 59.475 | 8,091 / 8,091 | 19.983 ms | 6 |

### Slot and body checks

```sh
python3 scripts/slot_check.py
python3 scripts/slot_check.py --wide
python3 scripts/state_bodies.py
python3 scripts/benchmark.py --states
```

- On Omaha Beach the 4:3 and 16:10 tests used simulated pointer and pad
  events. They visited an empty slot, filled all six slots, cancelled an
  overwrite of slot 1, replaced slot 2 and loaded all five paused states.
  Each returned to its own recorded frame with the new subtitle setting
  intact. The live quick save loaded before and after a mission retry.
  Quitting cleared all six. The temporary card stayed empty.
- On Seaside a private module reused the [body test](PersistentBodies.md)
  with fixed steps. It saved one retained body at update 2,550. Four
  bodies were present before loading. Both restores brought the count back
  to one, then two after the next fade. The following 180 recorded events
  matched each time, including the next soldier destruction.
- In a separate 3× Omaha Beach timing run without the byte comparisons,
  the snapshot operation took 16.40 ms to save and 8.01–13.52 ms to load
  over 15 loads. These times exclude waiting for a safe frame and drawing
  the next picture. A save or load can interrupt smooth presentation.
