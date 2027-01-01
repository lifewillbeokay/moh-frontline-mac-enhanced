# Campaign save states

Enhanced writes a quick save and five numbered slots to disk for single-player
missions. **F5** replaces Quick. **F8** loads it. Wait for **State saved**.
After relaunch, use **Game → Load State…** (**⇧⌘L**) at the desk to pick
a slot by stage and date. Quit to the desk before switching stages.

Pause and choose **Save States** to access the quick save and five numbered
slots. Choose **Save State** or **Load State** and then a slot. Empty slots
are marked. Each used slot shows the stage and local time.
Menu loads and overwrites default to **No**. **F5** and **F8** skip those
prompts. A restore of a paused game opens the main pause page, without
reopening an old confirmation dialog.

## Backups and compatibility

Copy the whole `Campaign States` directory from
`~/Library/Application Support/Frontline Enhanced/` together with the app.
Keep the hidden `.state-key` in each build folder. Earlier local builds use
the separate `Save States` directory. Use only your own local saves. These
snapshots can contain game data and are unsuitable for sharing.

The host and game module UUIDs identify one compatible build. The loader also
checks scale, aspect ratio, MSAA, texture filtering, Metal meshes and retained
bodies. The Mac picker reports incompatible settings. If the save folder is
unavailable or already open, the app warns that slots are temporary. In this
mode leaving the stage discards them. The campaign card works separately.

Keep the app in the project folder for rebuilds. The [packaging step](../scripts/state_readers.py)
preserves the earlier signed engine for each build with saves. To use one,
choose **Game → Open Earlier Saves…** at the desk and restart, then choose
**Game → Load State…**. Quit and reopen the app for the latest engine.
Older slots stay with their original engine and its features. A save that
existed only in memory when the app closed cannot be recovered.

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
  the original boot snapshot stay separate.
- [StateCompiler](../apple/StateCompiler.hpp) tracks typed pointer stores,
  static initializers and copies. The [archive](../apple/StateArchive.hpp)
  records offsets for fields whose values match those observations. On load
  it uses the current process’s bases, preserves live imports and helper
  contexts and rebuilds address-based repository lookups. It also restores
  tracking for subsequent saves.
- Saving takes a copy-on-write view of the arena at a frame boundary. One
  worker packs pages, [retained poses](../apple/StatePoses.hpp) and texture
  data. [StateFiles](../apple/StateFiles.hpp) authenticates the contents with
  a local key, flushes the temporary file and atomically replaces the slot.
  An interrupted write leaves the previous completed slot in place. Normal
  quit waits up to five seconds for a pending save.
- On a fresh launch the game loads the saved level before applying the state.
  The loader checks the file, build, memory layout and helper queues before
  replacing live game memory.
- A load waits for outstanding Metal work, invalidates cached geometry and
  textures, reinstates the [body records](../apple/StateBodies.hpp), drops
  queued audio, clears transient input and stops rumble. The next frames
  rebuild graphics caches. A short hitch on save or load is possible.
- A saved game includes stage statistics, AI, scripts and current objectives.
  Live options such as volume, subtitles and crosshair survive a load. A
  missing save or failed allocation leaves the current mission intact.

## Relaunch tests

```sh
python3 scripts/persistence_check.py
python3 scripts/persistence_check.py --bodies
python3 scripts/persistence_check.py --timing
```

The replay probes share a temporary save folder across processes. Each
launch gets a disposable card. A test-only host steps the audio interrupts at 200 Hz against the
NTSC game clock. With wall-clock audio, one door-scene AI thread advanced
a tick earlier in one run. Two uninterrupted runs also differed there.
The controlled clock isolates restore behavior from that scheduling variation.

Each of the following matched 180 updates after reopening. The comparison
covers the player, health, weapon, ammo, objective flags, six random seeds,
soldier positions and script thread states and instruction offsets.

- Stage 6-2 used all six slots at updates 180, 280, 400, 520, 640 and 760.
  After loading Quick, overwriting it at 270 and opening it again, the next
  90 updates matched too.
- Stage 2-3 resumed at update 206. Stage 1-2 resumed at 312 while a scripted
  door was moving. Its transform and collision identifier matched.
- Stage 1-1 resumed at 2,550 with three rebuilt poses and 19 mesh parts.

Against uninterrupted control runs on the preceding build (`8297874`),
the same fields matched for 960 updates of 6-2, 510 of 1-2 and 405 of 2-3.
This check also covers play through the save operations themselves.

A separate signed Mac app test used a temporary home and synthetic inputs.
It requested a normal quit one update after saving, confirmed completion
during shutdown, then loaded the same slot on relaunch. The restored pages
and writable segments matched and play continued for another 240 updates.
A simulated rebuild preserved the signed reader for the previous build.

A separate test navigated the 16:10 pause menu with synthetic mouse and
controller input. Slot 1 returned to its paused update 315 after relaunch
and remained paused at 405.

Keep the replay checks when changing the compiler pass. A discarded
experiment that skipped tracking writes to compiler-local allocations
passed the memory comparison but crashed in collision detection on the
first active frame. Both the Mac app and the offscreen host reproduced
that failure. Restoring the full pass resolved the crash in both tests.

### Real-time performance

On an Apple M1 the offscreen Metal test used a 60 Hz presentation target,
3× internal resolution (2160 × 1344), 16:10, no MSAA, retained bodies
and spatial audio. Each row measures seconds 10–45 in stage 6-2 with
normal audio timing. The test walks, turns and fires, then stays in the
bunker. A write run saves Quick, Slot 1 and Slot 2 at updates 750, 1,400
and 1,900. Resume starts another process from that Quick save. The window
excludes startup and the initial restore.

| Run | Distinct fps | p99 gap | Longest gap | Gaps over 50 ms |
| --- | ---: | ---: | ---: | ---: |
| Previous build | 59.83 | 17.83 ms | 33.36 ms | 0 |
| Persistence enabled, no writes | 59.51 | 17.01 ms | 170.71 ms | 1 |
| Three writes | 58.71 | 22.34 ms | 213.93 ms | 4 |
| Resume | 59.31 | 18.56 ms | 131.97 ms | 2 |
| Previous build, repeat | 59.80 | 16.93 ms | 67.97 ms | 1 |
| Three writes, repeat | 59.66 | 17.09 ms | 83.96 ms | 1 |
| Resume, repeat | 59.77 | 16.91 ms | 37.85 ms | 0 |

All seven windows advanced 2,097 game ticks over 2,097 retraces. Frame
delivery varied. The longest gap came before the first save. One 83 ms
gap overlapped a background write. On repeat, the longest frame gap from
50 ms before through 500 ms after each save was 16.95 ms. Captures took
0.46–4.43 ms on the game thread across both runs. Average reported CPU
time rose from 3.41 ms on the previous build to 4.91 ms while saving
and 4.22 ms after resume on repeat. These measurements do not demonstrate
a locked frame rate or cover the whole campaign.

## Session-only fallback and earlier measurements

The following tests exercise the in-memory path without a campaign state
directory. Their timing figures predate disk persistence.

Build the app first. The probe uses a separate signed test module, temporary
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
