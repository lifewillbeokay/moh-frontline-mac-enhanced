# Frontline feature plan

The first goal is to get from a fresh US disc to a controllable D-Day landing
in both apps. The next comparison should show a sharper beach at 3× with
the same route, weapon rules and mission triggers as Classic.

## Starting point

[Rising Sun Enhanced at e110bbb](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/tree/e110bbbbcc1f8c05c185b39d9c20ac55664eb706)
provides the model for a local build, separate profiles and familiar shortcuts.
Its static recompilation tools target a different game. Frontline already has
an Apple silicon source port with a Metal implementation of GameCube graphics.
We build that pinned runtime locally, force Classic gameplay in both apps,
and allow just render scale and MSAA through its graphics settings.

[Kyle's Frontline PC port at bc840d8](https://github.com/kyleckroeger/moh-frontline-pc/tree/bc840d858ae5009ac2bca0ace0eee7ce02a88a10)
is the reference for game-specific behavior and validation. The Mac build
uses neither its Windows executable nor its graphics backend.

| Area | Rising Sun Enhanced | Kyle's PC build | Frontline Mac today |
|---|---|---|---|
| Display | 3× default, 1–4×, 4× MSAA, 16× filtering, bicubic artwork | Window or custom height, up to 8× MSAA and 16× filtering | 3× default, 1–4× and optional 4× MSAA. Classic stays at 1× |
| Framing | Wider campaign, menus and split screen at 4:3 | Wide view, configurable HUD placement and scope masking | Both profiles at 4:3 |
| Controls | F1, rebinding, crouch choices and contextual prompts | Separate aim and scope, lean choices, point-and-click menus | F1 controls, rebinding and two Enhanced mouse multipliers |
| Timing | F9, performance settings and scene benchmarks | Smooth camera and object motion between game updates | F9 shows framebuffer rate and average interval. Original timing path |
| Saves | Separate cards, backups, F5/F8 and five slots | GameCube saves compatible with Dolphin | Separate GCI directories. Save round-trip still needs a test |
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
3. **The scope and the HUD need different treatment.** For the
   [widescreen pass](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/docs/TECHNICAL.md#resolution),
   widen the world while keeping the same vertical framing. Keep optics
   circular, black out the sides of the sniper view and fill the window
   during fades. Move compass and health left, ammo and weapon name right.
   Offer a centered layout and keep menus and films at their authored aspect.
4. **Menus can use Frontline's own key artwork.** Kyle derives key prompts
   from the [name-entry keyboard on the disc](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/docs/SETTINGS.md#keyboard-and-mouse).
   Check remapped prompts and hit testing at every aspect ratio before
   adding pointer navigation to the game's menus.
5. **A gameplay comparison can catch invisible regressions.** Kyle's
   [golden runs and parity checks](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/docs/TESTING.md#golden-fingerprints)
   compare game state. Start with mission flags, ammo and player positions
   on a repeatable route. A working renderer alone cannot prove these match.

## Order of work

- **Finish the opening mission check.** Repeat the [manual route](Validation.md)
  with a mouse and a controller. Reach the captain, complete the first objective,
  then save and reload at a supported point. Confirm the other profile's card
  remains untouched.
- **Measure before tuning.** Collect CPU and GPU time, long frames and shader
  compilation during the landing, heavy smoke and the first bunker at 1×,
  3× and 3× with MSAA. Track game updates independently from presentation.
- **Add wide framing and texture filtering.** Start with 16:10 and 16:9,
  then 21:9. Check clipped soldiers, compass position, zoom, pause, briefings,
  cutscenes and split screen. Test 16× anisotropic filtering on sand and
  roads separately from filtering for menu artwork.
- **Consider further conveniences.** Prioritize hold or toggle crouch,
  save backups and game-state comparison before quick saves or high refresh.
  Kyle also supports solo visits to the eight multiplayer maps, optional
  film looks and camera blur. Those features can wait.

## Gameplay changes

Classic is the comparison build. Both profiles use the original game rules
selected by the upstream Classic mode. The project does not enable Rewritten's
weapon, health or AI changes. A source port can still differ from a console.
Treat [ladder falls](https://github.com/kyleckroeger/moh-frontline-pc/issues/1),
[shots through doors](https://github.com/kyleckroeger/moh-frontline-pc/issues/2),
[wall traversal](https://github.com/kyleckroeger/moh-frontline-pc/issues/3) and
[the D-Day captain](https://github.com/kyleckroeger/moh-frontline-pc/issues/4)
as investigation leads. Reproduce each on an unchanged build, isolate the
cause and record a failing and passing route before changing gameplay.
No fix for these reports is included here.
