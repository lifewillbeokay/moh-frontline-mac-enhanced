# Persistent bodies

In Frontline Enhanced, open **F1 → Display**. Enable **Accelerate geometry
with Metal** and **Persistent bodies**, then restart the game. Both
settings are remembered.
Persistence defaults to off. Classic, split screen and the GX geometry path
always use the original fades.

A fallen enemy can stay where the player saw him fall, even after leaving
the view. Walk and shoot through the copy. It has no weapon, pickup,
collision, shadow, damage receiver, target or script. The game still
controls loot and the number of enemies that can spawn.

- **Lifetime.** A copy can last as long as its section of the map stays
  loaded. Looking away or pausing does not clear it. Loading a new level,
  retrying or unloading the floor under it does. Saves contain no poses.
- **Limits.** Up to 32 retained or reserved bodies. Up to 16 drawn per
  frame, nearest first for selection and in original order for rendering.
  The farthest offscreen copy makes room when needed. All visible copies
  are protected, including those beyond the draw budget. When the cache
  has no safe victim, a new death uses the original fade.
- **Capture.** The renderer checks for a settled pose as soon as
  the enemy’s removal timer starts. Two complete, matching draws on
  consecutive updates are enough. After that, you can look away.
- **Exceptions.** If the enemy is already fading when first seen, the
  original fade continues. A death entirely off camera, an incomplete model,
  a falling or attached actor, or a missing floor contact can leave no
  copy. Scripted replacements and allied deaths keep the original behavior.
  In particular this option does not populate Omaha Beach with fallen GIs.

## How it works

The [Rising Sun feature][rs] supplied the design for [tracking][tracker]
and [freezing a pose][frozen]. The [other implementation in Frontline
Rewritten][native] retains the animated object for 90 seconds and expands
the pool. Its [development notes][cost] describe frame drops and animation
cache pressure with many bodies. Both profiles keep Classic gameplay and
the [original pool size][pool].

The [build overlay](../scripts/bodies.py) inserts callbacks at named
methods in the pinned sources. The host handles them on the game thread.

1. The [observer](../apple/BodyEvents.hpp) tracks an allocation serial
   from [soldier creation][spawn]. It checks enemy allegiance at creation
   and again before capture. Require [AI status variable 13 equal to 15
   and health zero][death], grounded, unattached and fading. A changed
   status or position can cancel a reservation.
2. The existing [foot probe][floor] reports a [contact volume][contact].
   Match this to a loaded compartment as [bullet impacts do][impact].
   Invalidate its entries on [detach][evict] and [insertion][load], before
   reusing its address. [Level teardown and retry][reset] flush the cache.
3. Mark render packets from the [body, face and attached helmet][fade].
   These [packets][packet] reference transient matrices and face morphs.
   The [Metal renderer](../apple/BodyRenderer.hpp) copies vertices and
   indices, removes the camera from the [skinned positions][skin] and
   normals, and retains immutable textures and draw state. Compare the
   complete geometry on consecutive game updates. Eight pending captures
   can hold two samples each, with at most 96 parts and 4 MiB of geometry
   per sample. Adjacent pieces with identical state share one submission.
4. Only a successfully reserved pose bypasses the [visual opacity scale][alpha]
   on the original body and face. The game runs its usual timer and weapon
   cleanup. Require both a [destruction request][mark] and [successful scene
   unlink][unlink]. Only then does the copy draw. [Factory release][release]
   can follow several updates later.
5. The [cache](../apple/Bodies.hpp) selects visible copies using the current
   world view. Replay them with depth testing after opaque geometry and
   before transparent effects and the weapon. The renderer reuses captured
   lighting and updates fog color and distance for compatible fog types.

## Reproduce the checks

Build once from an owned US revision 0 disc. Run from the repository root.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/body_benchmark.py --fixed --scale 1 --seconds 109 --closeup --dump
python3 scripts/body_benchmark.py --fixed --scale 1 --seconds 109 --closeup --dump --anisotropy 16
python3 scripts/body_benchmark.py --modes off sweep --seconds 155
```

The [test driver](../scripts/body_benchmark.py) links a separate module
under `.build/body-tests/` using the local Ninja commands. It loads Seaside
Stowaway with a temporary card, approaches the jeep, turns left, and sends
a synthetic bullet event to a recently drawn enemy at most once per 250
updates. The game decides the outcome. Neither profile contains the injected
hits, camera override or fixed timestep. Do not publish dumps or logs.

**Gameplay comparison.** Use a fixed seed, one simulation tick per update
and the same movement, turn and fire inputs. Compare the first 3,500
updates and intervening events in order with persistence off and on.
`--closeup` moves the test camera only after this window. `--dump` writes
private images about once a second. Neither mode measures frame pacing.

**Timing comparison.** Use the normal clock, Metal geometry, 3× at 16:10,
MSAA off, a 2560 × 1600 offscreen target and 60 Hz presentation.
The first run disables the feature completely. For the second run,
use the same approach and draw captured geometry in a grid at
0, 1, 8, 16, 16, 8, 1 and 0 copies. These are submissions subject to depth
testing. The game receives no new actors. Both runs stop movement inputs
at the jeep. Each block lasts eight seconds. Measure the middle six seconds
and check actual draw counts. Zero measures the observer with replay
suppressed. Use `--modes off on` for separate real-time runs with the normal
movement script and natural copy counts. Use `--modes sweep off` to reverse
the order of the stress test and its control.

## Bunker regression

The renderer used to ignore the first 15% of the removal timer. In a
private *Into the Breach* replay the first enemy stayed in view for
11 updates after the timer began. The test camera turned away and
returned on update 220, about 3.7 seconds later. By then the original
model was fading. The old build missed the pose even though it was
already stable before the turn.

Starting the comparison immediately let the renderer reserve the pose
on update 6, counting from zero. It drew the copy after scene removal.
The full-body check still rejected the first moving samples. With a
fixed seed and timestep, the two builds matched over 2,200 updates and
11 gameplay events. In a 720 × 448 frame after cleanup, 15,780 pixels
changed inside the body region and none outside. A separate *Seaside
Stowaway* replay retained five enemies and matched 3,500 updates and
40 events. These comparisons cover the state and events listed below.

Two pairs of normal-clock bunker replays used a 60 Hz offscreen display,
3× Metal, 16:10, 16× filtering and no MSAA. We reversed build order in
the second pair. From seconds 26–47, covering capture and cleanup, the
previous build delivered 59.95 and 59.52 distinct FPS. The updated build
delivered 59.90 and 59.52. The updated runs each advanced 1,258 game
ticks in 1,258 retraces. Both builds had occasional stalls. The longest
interval in those windows was 113 ms on the updated build, after cleanup.
These measurements do not establish a locked frame rate.

## Local results

**Eligibility.** A 185-second [D-Day replay][inputs] observed 66 soldier
allocations at just 15 addresses. Of 52 soldiers destroyed, 18 had full
health and no fade. All 37 fades started on teams 0 or 1 without the death
status. A Seaside run also saw two attached soldiers fade at full health.
Removal and fading alone both misidentify some live soldiers.

**Gameplay.** The final Seaside replays matched on all 3,500 updates and 40
events in the fixed comparison, including five completed enemy deaths.
The comparison covers player position, health, weapon slot, aggregate
clip and reserve ammo, active soldiers, enemy spawns, objective flags,
and the order and timing of spawn, hit, fade, weapon cleanup and destruction
events. The trace includes the AI status, health and collision ID at soldier
events. It does not establish equivalence for every mission, AI decision or
pickup.

**Visual result.** At 1× the enabled replay kept five poses, each with
body, face and helmet. Geometry occupied 930,658 bytes altogether, excluding
Metal allocation overhead, uniforms and retained texture references.
Combining matching parts left 4–9 draws per pose. A test camera looked at
the first death after all five soldiers had been destroyed. In the paired
720 × 448 frames, 18,132 pixels changed inside the body region and none
outside. The ammo pickup remained in place. The pose stayed on the same
cobblestones from a second angle. A copy can inherit clipping from the
original death pose, including where the arm meets the wall.

**Integration with filtering and cover.** Repeating the comparison with
16× anisotropic filtering and Enhanced cover checks in both runs gave
the same 3,500 matching updates, 40 matching events and five retained
poses. The close-up differed at 18,133 pixels inside the expected region
and zero outside. These fixed steps test state and visuals only.

**Original launcher check.** The Enhanced switch started off, disabled itself with Metal
geometry off and remembered its selection when Metal returned. The Classic
setup offered the original 1× image and FPS switch only. Both apps passed
local signature verification. The game module in each app has no hit
injection or fixed test clock.

**Initial automated checks.** All 21 tests passed. The portable cache and lifecycle
tests also passed with AddressSanitizer and UndefinedBehaviorSanitizer.

## Frame delivery on Apple M1

**The 3× route fell short of a steady 60 FPS, including with the feature
disabled.** The presenter ran at 60 Hz. The FPS column counts distinct
frames. Timing covers seconds 88–152, with the 16-copy portion shown
separately for seconds 112–128. CPU and GPU figures average the runtime's
performance reports. GPU time excludes final presentation. Times are in
milliseconds. Each row had equal tick and retrace counts.

| Run | FPS | Ticks | Speed | CPU | GPU | p99 gap | Worst gap | Gaps >50 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| First sweep | 52.47 | 3,835 | 100.004% | 8.98 | 5.51 | 70.67 | 203.35 | 68 |
| First sweep, 16 copies | 51.18 | 958 | 100.004% | 9.97 | 5.75 | 72.08 | 203.35 | 14 |
| Disabled | 52.31 | 3,836 | 100.000% | 19.14 | 5.06 | 79.79 | 617.84 | 52 |
| Disabled, same 16 seconds | 54.06 | 958 | 99.985% | 6.86 | 4.52 | 67.76 | 250.16 | 9 |
| Repeat sweep | 49.93 | 3,831 | 100.000% | 10.74 | 5.50 | 87.78 | 625.41 | 80 |
| Repeat sweep, 16 copies | 51.93 | 958 | 100.005% | 8.83 | 5.65 | 78.68 | 175.36 | 24 |
| Timed sweep | 57.01 | 3,835 | 100.004% | 6.07 | 5.48 | 36.25 | 276.37 | 25 |
| Timed sweep, 16 copies | 56.50 | 958 | 100.004% | 5.44 | 5.66 | 35.60 | 218.90 | 8 |
| Timed disabled | 58.26 | 3,835 | 99.998% | 5.37 | 5.44 | 32.06 | 278.51 | 12 |
| Timed disabled, same 16 seconds | 58.63 | 958 | 99.992% | 5.20 | 4.99 | 33.38 | 2 |

Each sweep retained 12 poses. Peak process footprint was 357 MB in all
three, versus 349 MB and 346 MB in the disabled runs. The first sweep
passed the eight six-second sampling checks. The repeat failed the
sample window check at 97–103 and 145–151 seconds. The full 64-second
and 16-second measurements passed independently. The disabled runs also
suffered long stalls. The last sweep averaged 1.25 FPS below its disabled
control. These sequential runs under varying load cannot reliably isolate
how much of that difference came from body count.

**Time spent submitting bodies.** The last pair ran in reverse order
with an extra timer around `FEBodyFinish()` in the private module. It
covers finalizing poses, selecting copies and encoding their Metal draws
on the CPU. It excludes the earlier actor and mesh capture callbacks and
GPU execution. All eight windows passed the checks. Each column pair below
shows the first and second six-second windows for that count.

| Copies | Median submission, ms | p99 submission, ms | Distinct FPS |
|---:|---:|---:|---:|
| 0 | 0.0020 / 0.0019 | 0.0106 / 0.0290 | 56.64 / 57.64 |
| 1 | 0.0073 / 0.0068 | 0.0376 / 0.0428 | 57.98 / 58.49 |
| 8 | 0.0425 / 0.0437 | 0.1329 / 0.1451 | 60.00 / 58.47 |
| 16 | 0.0686 / 0.0732 | 0.2100 / 0.2632 | 59.52 / 53.65 |

Across the full 16 seconds at the cap, 907 submissions took a median
0.071 ms, p99 0.340 ms and a maximum 0.704 ms. Frame delivery still had
hitches much longer than the 16.67 ms frame budget. The game advanced
at the expected speed, sometimes combining multiple ticks in one update.
That can affect individual outcomes in real time. The deterministic
gameplay comparison above tests the two settings with identical steps.

[rs]: https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/blob/f2bc9f03c692dcfbb6521f8a76acf018605005f1/docs/PersistentBodies.md
[tracker]: https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/blob/f2bc9f03c692dcfbb6521f8a76acf018605005f1/runtime/BodyTracking.hpp
[frozen]: https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/blob/f2bc9f03c692dcfbb6521f8a76acf018605005f1/runtime/FrozenPose.hpp
[inputs]: ../scripts/smoke.py
[native]: https://github.com/chocoguy/FrontlineRewritten/blob/5ca3f6afdb80f3cd696253ef735341c981674c01/game/native/corpses.cpp#L35-L178
[cost]: https://github.com/chocoguy/FrontlineRewritten/blob/5ca3f6afdb80f3cd696253ef735341c981674c01/docs/port/phase2-status.md#L466-L482
[pool]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/mainloop.cpp#L274-L280
[spawn]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/objcreate.cpp#L699-L791
[death]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/bsbifunc.cpp#L764-L788
[floor]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/anim_obj.cpp#L425-L472
[contact]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/cdbobject.cpp#L286-L299
[impact]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/world_object.cpp#L368-L381
[load]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/world_object.cpp#L349-L356
[evict]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/world_object.cpp#L248-L279
[fade]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/Soldier_object.cpp#L948-L1039
[skin]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/animated.cpp#L97-L119
[packet]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/dmesh.cpp#L47-L192
[alpha]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/animated.cpp#L210-L216
[mark]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/anim_obj.cpp#L854-L857
[unlink]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/scene.cpp#L880-L907
[release]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/objcreate.cpp#L334-L349
[reset]: https://github.com/chocoguy/FrontlineDecompiled/blob/f26b90ca224cbb20a7f078b446df87c2c283a5ff/src/game/mainloop.cpp#L408-L501
