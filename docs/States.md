# In-memory saves

Enhanced keeps your place within the current single-player stage. Use **F5**
to replace the quick save and **F8** to return to it. Saving during a pause
captures the pause too. Resume with the usual controls. A retry within the
same level keeps the save. Leaving the stage, restarting the app or quitting
discards it. Use the campaign card for lasting progress.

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
offscreen results during seconds 45–180. Both runs walked and fired three
shots. These single runs test for sustained overhead. Frame pacing varies.

| Build | Distinct fps | Ticks / retraces | p99 gap | Gaps over 50 ms |
| --- | ---: | ---: | ---: | ---: |
| Before | 59.445 | 8,091 / 8,091 | 20.431 ms | 7 |
| Quick saves enabled | 59.616 | 8,091 / 8,091 | 20.165 ms | 5 |
