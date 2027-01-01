# Frontline feature plan

The opening D-Day replay now checks movement and firing with the original
framing and all three wide presets. The next milestone is to follow the
captain through the first objective and compare mission state with Classic.

## Starting point

[Rising Sun Enhanced at e110bbb](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/tree/e110bbbbcc1f8c05c185b39d9c20ac55664eb706)
provides the model for a local build, separate profiles and familiar shortcuts.
Its static recompilation tools target a different game. Frontline already has
an Apple silicon source port with a Metal implementation of GameCube graphics.
We build that pinned runtime locally, force Classic gameplay in both profiles,
and expose geometry acceleration, resolution, filtering, MSAA, campaign aspect and
HUD placement separately.

[Kyle's Frontline PC port at bc840d8](https://github.com/kyleckroeger/moh-frontline-pc/tree/bc840d858ae5009ac2bca0ace0eee7ce02a88a10)
is the reference for game-specific behavior and validation. The Mac build
uses neither its Windows executable nor its graphics backend.

| Area | Rising Sun Enhanced | Kyle's PC build | Frontline Mac today |
|---|---|---|---|
| Display | 3× default, 1–4×, 4× MSAA, 16× filtering, bicubic artwork | Window or custom height, up to 8× MSAA and 16× filtering | 3× default, 1–4×, optional 4× MSAA and up to 16× filtering. Classic stays at 1× |
| Framing | Wider campaign, menus and split screen at 4:3 | Wide view, configurable HUD placement and scope masking | [Three wide presets](Widescreen.md) and two HUD layouts. Classic stays at 4:3 |
| Controls | F1, rebinding, crouch choices and contextual prompts | Separate aim and scope, lean choices, point-and-click menus | F1 controls, rebinding, mouse preview, [campaign pause, stick tuning and crouch choices](Input.md) |
| Timing | F9, performance settings and scene benchmarks | Smooth camera and object motion between game updates | F9, [Metal geometry and frame pacing checks](Performance.md), original 59.94 Hz clock |
| Saves | Separate cards, backups, F5/F8 and five slots | GameCube saves compatible with Dolphin | Separate GCI directories. [Load Last Save](Input.md#in-mission-changes-and-saves) in Enhanced. Full save round-trip still needs a test |
| Regression checks | Repeatable campaign inputs and scene measurements | Recorded routes, game-state fingerprints, comparisons with Dolphin | Metal boot tests and an opening mission replay |

## What is specific to Frontline

1. **Aiming changes movement.** In the standard layout, strafing while
   aiming leans around cover. Forward and back can raise or lower the player.
   [Kyle's Lean option](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/docs/SETTINGS.md#lean)
   lets keyboard users walk instead. Preserve the original behavior first.
   Test return to center, cover collision, crouch and mounted guns before
   offering a second layout. Our aim and scope sliders adjust the existing
   zoom-scaled mouse response. Kyle uses different gain semantics and defaults.
2. **The landing craft moves the camera.** Kyle [interpolates the craft,
   riders and camera together](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/docs/TECHNICAL.md#frame-rate).
   At high refresh rates, smoothing the soldiers alone can make them slide
   against the boat. Use this scene to check any future ProMotion work.
   Maintain simulation cadence and check the transition to walking on land.
3. **The scope and the HUD need different treatment.** The Mac build follows
   [Kyle’s framing rules](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/docs/TECHNICAL.md#resolution)
   for HUD placement and the pause backdrop. The Apple runtime supplies the
   scope mask. Check the mask with a sniper rifle and binoculars during play.
4. **Menus can use Frontline's own key artwork.** Kyle derives key prompts
   from the [name-entry keyboard on the disc](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/docs/SETTINGS.md#keyboard-and-mouse).
   Check remapped prompts and extend pointer navigation beyond the campaign
   route. File management and name entry still use the original controls.
5. **A gameplay comparison can catch invisible regressions.** Kyle's
   [golden runs and parity checks](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/docs/TESTING.md#golden-fingerprints)
   compare game state. Start with mission flags, ammo and player positions
   on a repeatable route. A working renderer alone cannot prove these match.

## Order of work

- **Finish the opening mission check.** Repeat the [manual route](Validation.md)
  with a mouse and a controller. Reach the captain, complete the first objective,
  then save and reload at a supported point. Confirm the other profile's card
  remains untouched.
- **Follow up on the 3× measurements.** Capture the cause of the longest
  gaps in the [Omaha runs](Performance.md). Compare the same route at
  1× and 3× with MSAA. Check physical presentation and audio under load
  while tracking game updates independently.
- **Extend display coverage.** Check soldiers entering the edges of the view,
  zoom, briefings, cutscenes and split screen in later missions.
  Compare Original and 16× anisotropic filtering on sand and roads.
  Check menu artwork and the HUD for unintended changes.
- **Consider further conveniences.** Prioritize save backups and broader
  game-state comparisons before persistent saves or high refresh.
  [In-memory states](States.md) already cover play within one stage.
  The eight multiplayer maps now support [bot matches](../README.md#multiplayer).
  Optional film looks and camera blur can wait.

## Gameplay changes

Classic is the comparison profile. Both profiles use the original game rules
selected by the upstream Classic mode. The project does not enable Rewritten's
weapon, health or AI changes.

Enhanced addresses two possible causes of
[shots through doors](https://github.com/kyleckroeger/moh-frontline-pc/issues/2).
An enemy's muzzle can protrude past cover, and a round can travel exactly
to a wall between updates. [Controlled tests](Validation.md#enemy-fire-and-filtering)
reproduce both failures. Capturing the reported encounter in normal play
would help determine whether another cause is involved.

Treat [ladder falls](https://github.com/kyleckroeger/moh-frontline-pc/issues/1),
[wall traversal](https://github.com/kyleckroeger/moh-frontline-pc/issues/3) and
[the D-Day captain](https://github.com/kyleckroeger/moh-frontline-pc/issues/4)
as investigation leads. Reproduce each on an unchanged build, isolate the
cause and record a failing and passing route before changing gameplay.
