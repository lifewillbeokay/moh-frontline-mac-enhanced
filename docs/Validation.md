# Verifying the first build

## Source tests

On a Mac with Swift and a C++17 compiler, run the following in the project root.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/check_tree.py
```

The tests use synthetic data. They compile the Swift picture and FPS logic
and C++ mouse multipliers. They also check rejected disc versions, corrupted
prepared copies, unexpected changes in upstream source, misleading replay
results and files that must stay private. The tree check examines the Git
index, including force-added paths. Review the contents before any push.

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

## First local results

The test machine ran macOS 26.7.3 on Apple silicon with Xcode 27.3, CMake
4.4.3 and Python 3.14.5. The input was a US revision 0 CISO. These results
describe one machine and a short route.

| Check | Result |
|---|---|
| Build from an empty work directory | Prepared the disc, fetched both pinned revisions and built two arm64 apps |
| Package check | Both local ad hoc signatures passed deep verification |
| Source checks | Seven tests passed |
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

## Manual route for the next check

1. Open Enhanced in Finder, leave 3× selected and enable the counter. Click
   Play. Use the arrows and Return to start a new game. The US revision
   and profile should be visible in setup.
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
