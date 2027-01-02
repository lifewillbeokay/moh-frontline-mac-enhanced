# Verifying Frontline Enhanced

See [input testing](Input.md) for mouse response measurements, menu navigation
and the fixed-step gameplay comparison against the previous release.

## Source tests

On a Mac with Swift and a C++17 compiler, run the following in the project root.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/check_tree.py
```

Run `ruff check` and `mypy` from the same directory for the Python scripts
and tests. [Ruff](https://docs.astral.sh/ruff/rules/complex-structure/)
flags functions with cyclomatic complexity above 10 or
[more than 12 branches](https://docs.astral.sh/ruff/rules/too-many-branches/).
Mypy runs in strict mode. Only the optional transcription libraries can
lack type information. These checks were tested with Ruff 0.17.8 and mypy 2.5.0.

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

### App startup

The profile test runs the same Swift executable with and without
`--classic`. It checks the profile name, preferences, memory card override,
directory creation and rejection of a file in place of a folder.

Opening a custom card under Documents once blocked the game thread at a
macOS permission prompt until the interrupt queue filled. The app now
opens the card folder before starting the game clock. A local test of the
generated startup code delayed card access by two seconds. Both profiles
waited before calling the game entry point. A file in place of the card
folder produced one alert and zero calls to the game entry point.

## Multiplayer bots

Build the app with `./scripts/build.sh`. The following checks
use temporary memory cards and an instrumented module under
`.build/bot-check/`. The tests drive the regular match request at the
desk and read the native kill counts for each shooter and victim.

Run `python3 scripts/bot_menu_check.py` to check Multiplayer on the
original US desk. The Enhanced test clicks the soldiers, simulates a
controller A press and checks both setup requests. It exercises Local
Multiplayer from the soldiers and from Play (the F2 route), then joins
two simulated controllers. Classic enters the original lobby directly.
The test checks shell sound events for select, change and back, including
a single native select when entering the local lobby. It does not measure
the volume or use physical gamepads. In a separate Mac input check,
two GameController snapshots had independent buttons in the local
lobby, kept their port numbers when enumerated in reverse order and
returned to shared input at the desk.

### Bot difficulty

The Rising Sun comparison used US GR8E69 and the local decompilation at
`3be87e94`. In `handler_mp_bot_menu.cpp` the menu records a character
selection. `CreateBots.cpp` and `CreateBot.cpp` use the selected character’s
ten traits. The one to four stars appear in the portrait artwork. All
nine versus maps had the same 30 character profiles. Characters with
the same number of stars can differ.

For each star count, [BotSkill.hpp](../apple/BotSkill.hpp) uses the median
of each of six traits relevant to Frontline free-for-all. The column
names describe how Enhanced uses the values.

| Rating | Profiles | Accuracy | Pursuit | Resolve | Camping | Burst | Mobility |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Easy (1) | 7 | 0.10 | 0.30 | 0.40 | 0.20 | 0.30 | 0.20 |
| Normal (2) | 8 | 0.50 | 0.60 | 0.50 | 0.40 | 0.70 | 0.60 |
| Hard (3) | 8 | 0.70 | 0.70 | 0.80 | 0.35 | 0.75 | 0.55 |
| Expert (4) | 7 | 0.80 | 1.00 | 1.00 | 0.00 | 0.90 | 1.00 |

Each rating shares one profile across Frontline’s roster. The starting
ratings in [BotSetup.swift](../apple/BotSetup.swift) are suggestions for
these 20 characters. Existing slot, character and legacy difficulty
settings take priority. The Swift tests cover those preferences and
wrapping the selection between Easy and Expert.

- `BotAim.cpp` and `BotFireCurrentWeapon.cpp` supply the aiming curve,
  movement penalties and target lead. Frontline scales the lateral error
  inside ten metres and caps it at half the range so a bot can turn its
  whole body in a close fight. Losing sight resets aim and firing.
- `BotShootEnemy.cpp` varies burst and pause lengths with the burst trait
  and the weapon’s refire time. There is no fixed reaction delay per star.
- `BotChase.cpp`, `BotStrafeEnemy.cpp` and `BotRetreatHealth.cpp` inform
  pursuit, sidesteps and retreat. Frontline checks its own walkable floor,
  cover and ladder routes. Each bot draws from a separate random stream.

A local comparison ran the original PowerPC `UpdateTargetting` and
`ShootEnemy` routines with controlled clock and random inputs. Across all
four profiles, 1,924 samples of the raw aim curve over eight seconds
differed by less than 0.000003 world units. For 128 combinations of
rating, firing state, refire time and random input, interval lengths
differed by less than 0.0000003 seconds. These checks cover the two
calculations in isolation. Frontline supplies the weapons, movement,
collision and visibility checks. Playing Enhanced requires only Frontline.

In four separate **7_1** openings, a single bot first saw the idle player
at 12.33 metres. With the same starting positions and random seed, the
game recorded its first shot after 1.40 seconds on Easy, 0.65 on Normal,
0.65 on Hard and 0.27 on Expert. The clock started at first sight and
stopped when the native shot count increased. Normal and Hard opened
fire together in this encounter despite having different aim errors and
burst lengths. These observations are specific to that opening.

With the new profiles, an idle human and three bots played set 4 to five
kills. On **7_1**, Easy, Normal and Hard scored 0, 5 and 3 with seven
bot-on-bot kills. On **7_8**, Normal, Hard and Expert scored 3, 5 and 4
with nine bot-on-bot kills. Reproduce the second setup with
`python3 scripts/bot_check.py --stage 8 --weapons 4 --stars 2 3 4`.
Both runs restored the shell and entered **6_2** with bots off. These
matches exercise combat and match cleanup. Difficulty balance against
a human still needs playtesting.

Another **7_1** run with `--stars 2 3 4` finished 4, 4 and 5. The bots
scored ten kills against each other and returned to single-player **6_2**
with the pre-match shell checksum and bots off.

### Match coverage

The shell adapter test checks all 88 valid map and weapon set combinations
and rejects out-of-range choices before saving any shell state. Use
`python3 scripts/bot_check.py --arenas` for the 11 in-game checks below.
Each run checks the stage, all four starting weapons, movement by all
three bots, shots from at least two bots and a kill between bots. It
stops once these conditions hold. The human is idle.

| Stage | Map | Weapon set tested |
| --- | --- | --- |
| 7_1 | Bull’s-eye Bridge | 1, 9, 10, 11 |
| 7_2 | Port Authority | 3 |
| 7_3 | Cleaning House | 2 |
| 7_4 | Rubble Town | 5 |
| 7_5 | Garand Central Station | 4 |
| 7_6 | The Hawks Nest | 7 |
| 7_7 | Trial by Fire | 8 |
| 7_8 | Miner 1945-er | 6 |

Before the four-rating update, the 11 openings above passed with Easy,
Normal and Hard in separate slots. A second pass used the default
characters, three Normal bots and set 4 on all eight maps.
Every map passed the same movement and combat
checks. The two passes covered 18 distinct combinations in the game.

The map titles and weapon sheets come from the prepared disc. The short
set descriptions in setup are local labels for Frontline’s numbered
sets. The game still reads the original weapon and pickup tables.
For stages 7_2 through 7_8 the vehicle effects bank uses a relative path.
Bot matches resolve this reference to the shared bank in 7_1.

Omit `--arenas` for a full match and campaign handoff. For example,
`python3 scripts/bot_check.py --stage 5 --weapons 4` runs Garand Central
Station with the Thompson. In two earlier runs the bots scored 1, 5 and 4,
then 1, 5 and 3. They scored eight and six kills against each other,
respectively. Without arguments the check uses 7_1 and set 4.

| Command | Setup on Bull’s-eye Bridge (7_1) | Observed result |
| --- | --- | --- |
| `python3 scripts/bot_check.py` | Idle human, Easy, Normal and Hard bots | All three bots moved and fired. Normal won with five kills. |
| `python3 scripts/bot_check.py --bots 2` | Idle human, Easy and Normal bots | The Normal bot scored four kills against the Easy bot and one against the human. |
| `python3 scripts/bot_check.py --bots 1` | Aim and fire inputs for the human until the first kill, Normal bot | Both players died and respawned. The bot won 5–1 and used 363 shots. |

The three-bot test selects Manon, Sturmgeist, Jurgen Ramius and Benson.
It checks distinct controller ports and teams, bodies, skills and the
ten-minute, five-kill limits. The camera switches from single view to
split screen and back, and the game pauses and resumes. The tests
check the final score, the restored shell checksum, cleared controller
assignments and the handoff to **6_2** with one player, normal camera
and bots off. A Classic control entered **6_2** with no bot option.
The temporary cards stayed empty.

Separate four-player starts loaded all 20 models in groups of four.
Another run used Sturmgeist in all four slots with three different
skills. Player one scored using aim and trigger inputs. Offscreen
AppKit checks rendered both setup pages at 640 × 480 and loaded all
eight maps and eleven weapon sheets. Mouse input changed the map,
weapon set, bot count, time and kill limits, split screen, all four
characters and each bot’s rating, including Expert. Keyboard and mouse
runs reached **Start Bot Match**. A click on **Local Multiplayer** issued the local
request. The Swift test reopens preferences in an isolated defaults
domain and checks that duplicate characters retain independent ratings.

Run `python3 scripts/bot_routes.py` to exercise two encounters on
Bull’s-eye Bridge. The tower fixture moves only the initial player starts
in the test module. Player one starts on the highest platform and player two
on the street. On Normal, the bot attached to the ladder, stood on each
of three upper landings, scored against player one, then reattached and
returned to street level. The check reads the player's climbing flag,
ground contact, elevation and score. The bot receives no target height
from radar. The second fixture uses the original spawns on Easy. It
observed a retreat from sight, a hold behind the corner, a peek and
renewed fire after visual contact.

Run `python3 scripts/bot_ladders.py` to check floor changes on the other
seven maps. The private test module changes the bots’ initial spawns
and supplies destinations in place of combat targets. It restores the
spawn triggers before the bots scan the map. The game still handles
movement, collision, jumping and attachment.

| Stage | Route check |
| --- | --- |
| 7_2 | 11 ladders, including four crane approaches |
| 7_3 | Three ladders, including two side exits |
| 7_4 | A ramp and two narrow doorways |
| 7_5 | Two routes between the station floors |
| 7_6 | Two ladders |
| 7_7 | Two ladders |
| 7_8 | Three ladders |

Each ladder requires the native climbing flag inside the shaft away
from either end, then ground contact near the destination at the right
height. The check repeats those conditions on the return trip. Walking
routes require the bot to reach both endpoints on foot. The standalone
tests also check a blocked climb, a second ladder when the first is
unavailable, and a diagonal opening between grid cells.

All 21 ladders and five walking routes passed both legs. In two separate
duels, only the initial spawns changed. The human stood still on a crane
in Port Authority and on a platform in The Hawks Nest. In each case a
Normal bot chose the ladder, climbed, scored against the human and
started climbing down. A separate three-bot run on Port Authority used
the original spawns. All three bots climbed during the match.

The 11 combat openings passed again with the ladder changes.
`python3 scripts/bot_check.py --stage 8 --weapons 4` finished with bot
scores of 2, 5 and 3 and nine bot-on-bot kills. It restored the shell
checksum and entered **6_2** with one player and bots off.

Single view skips rendering the bot cameras. Bullet collision reads
bone matrices normally updated when another camera draws the body.
Single view refreshes all player poses and bounds, including bots outside
the human view. A headless run with the signed test module switched
to four quadrants and back. In the split view, Bot 2 and Bot 3 exchanged
kills. The kill notices appeared above the score rows in both views.

The standalone steering tests cover blocked corners, lead against a
moving opponent, firing intervals and loss of sight at 30 and 60 Hz.

After the four-rating update, fixed-input replays matched the pre-bot
build for 767 Enhanced and 791 Classic updates on **1_1**, and 788 Enhanced
and 667 Classic updates on **6_2**. The comparison covered player
position, health, weapon and ammo, soldier counts and objective flags.
The separate `python3 scripts/state_check.py --compare 6_2 1_1` test
also verified an Enhanced quick save and load in each stage. These tests
cover the opening of each level. Full campaign progression, every spawn
pair and physical controller input remain untested.

To check the [bot setup](../README.md#multiplayer)
manually, select **Multiplayer** on the desk. Change **Map** and
**Weapon Set**. Confirm the two preview images and starting weapon
change. Select three bots and open
**Character Select**. Pick the same character twice and set different
star ratings. Check the selection survives a relaunch. Choose **Done**,
then **Start Bot Match**. Move and fire.
Check the four scores, radar colors and timer. Pause and turn on
**Game → Show Bots in Split Screen**. Change Bot 2 under **Game → Bot
Difficulty**. Resume and check the four views. Turn split screen off and
check that all scores and the clock continue. Pause and quit. At the main
desk, use **Game → Set Up Bot Match…** and check that the new round
starts with every score at zero.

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
are absent from both profiles.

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

## Gerrit's escape

In Operation Repunzel (2-3), the player's route back toward the earlier
rooms swaps compartment 14 for 10. The last two legs of Gerrit's escape
depend on 14 for both the balcony floor and the street below. The roof
in 13 can keep the long ground check hitting geometry while the short
check at his feet finds nothing. By the time the player returns, Gerrit
can already be below both floors.

Enhanced uses the soldier's existing halt operation before each movement
attempt on those legs while 14 is being evicted or is absent. The check
uses the current compartment list, so it needs no saved flag. Animation,
script events and streaming continue. The guard ends when collision returns
or the walking order ends. It never sets a position, advances a waypoint
or completes an objective. A save made after the fall still needs a retry
from before the fall.

After building, run `python3 scripts/gerrit_check.py`. A private test
module starts the original prisoner in his cell and sends the release
message. It moves the player between the two corridor triggers for 300
updates while Gerrit approaches the balcony. It runs the normal walk and
the backtrack with the guard enabled and bypassed. The control must fall
on the backtrack. The fix must hold him still and then reach the original
balcony interaction in continuous steps. Both routes compare player
position, health, weapons, ammunition, objectives, soldier counts and
the positions and script states of other soldiers for 6,100 updates.
The uninterrupted walk also compares Gerrit. The last pass uses the
normal clock and 3× offscreen Metal rendering. This check ends before
the player orders the scripted jump.

In a fixed-step replay the control fell to Z −99.10. With the guard,
Gerrit held the same position for all 303 samples with the compartment
absent, then reached the interaction on update 5,870. The largest step on
the final approach was 3.2 cm or less. All 34,195 player and other soldier
samples matched. Without backtracking both runs arrived on update 5,570
and all 35,675 samples matched, including Gerrit.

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

In the earlier two-bundle build, both profiles opened straight into the game. Enhanced opened its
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

[Build the app](../README.md#build-and-play) first. The headless runner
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

## Shooting past rubble

Some simplified collision surfaces extend beyond the visible brick
and concrete. Enhanced checks 35 small patches in three stages. The
list in `apple/RubblePatches.hpp` identifies each patch by its US
revision 0 stage, compartment, collision faces and surface type.

| Stage | Compartments | Patches |
| --- | --- | ---: |
| The Golden Lion (2-2) | 12 | 1 |
| Nijmegen Bridge (3-1) | 1–5 | 15 |
| Arnhem Knights (3-3) | 4, 6–8 | 19 |

Only a single-player round fired by the player can skip a listed face.
The test looks across the full patch even if the current physics step
ends between its faces. The first drawn surface in the loaded compartment
must match a known solid wall or ground triangle within 5 mm. It must
also be more than 25 cm past the **last** crossing and within 4.7 m
of the first. Unsupported geometry or an uncertain result keeps the
original contact. The game still picks the nearest remaining hit, so
an intervening object or soldier can stop the shot.

After building, run `python3 scripts/rubble_check.py`. The test loads
five groups of compartments on disposable cards. It checks 33 additional
openings, three rejected candidates and a nearby solid shot for each.
It also checks the original eight paths near the mounted gun and a
case where the ground clears the front face by 26 cm but the back face
by only 24.8 cm. Both profiles exercise both collision orders, non-player
ownership, enemy rounds, throws and the multiplayer flag.

In Enhanced, the test varies the aim, origin and firing direction around
each of the 72 new paths. These 7,200 paths include the initial shots.
The comparison uses the same bullet with a non-player owner and checks
which angles change. Synthetic rounds advance past shoot-through surfaces
without running effects, applying weapon spread or calling mission scripts.

### Arnhem Knights rubble

Distances to the first blocking surface near the mounted gun, in metres.

| Shot | Classic | Enhanced |
| --- | ---: | ---: |
| Above brick | 1.567 | 4.359 |
| Into brick | 1.581 | 1.581 |
| Adjacent brick | 1.482 | 1.482 |
| Above concrete | 5.807 | 7.459 |
| Into concrete | 5.832 | 5.832 |
| Separate wall | 8.722 | 8.722 |
| End between the two brick faces | 1.567 | Clear |
| End just beyond both brick faces | 1.567 | Clear |

For a manual check, fire across the upper edge of the broken brick
or concrete toward the ground or wall behind it. Lower the aim slightly
and check that the impact returns to the rubble. Weapon spread still
applies during play.

## Fallen chandelier

In stage 2-3, the fallen chandelier has a box around the entire fixture.
Enhanced still uses that box to find possible collisions. For the visible,
stationary wreckage it checks player bullets against the model and uses
the game's triangle collision routine for the player's capsule. The
closest surface supplies the bullet impact. Movement keeps up to three
distinct contact directions so the player can slide along one arm and
stop where several arms meet. Incomplete geometry keeps the box.

Run `python3 scripts/chandelier_check.py` after building. A temporary
module loads the stage on a disposable card and uses its fallen chandelier
model with a synthetic box. It tests a gap and a solid part for both
bullets and walking, including both orders of the player and prop.
Classic must block both sites. Enhanced must clear the gap and retain
one outward contact at the solid site. A separate corner check requires
multiple contact directions when the capsule touches two arms at once.
The contact search must agree with the final movement test.

For a manual check, let the chandelier fall. Fire through an opening
at the wall behind it, then shoot the frame. Walk toward a clear corner
and then into the frame. The player should reach the metal before
stopping or sliding along it. Hanging chandeliers, soldiers, enemy fire,
thrown weapons and multiplayer keep their original collision rules.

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

Build the app first. The first command links a temporary test module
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
| Earlier build from an empty work directory | Prepared the disc, fetched both pinned revisions and built two arm64 apps |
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
two-channel output. Both profiles retain the 32 kHz clock, the game's effects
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

### Audio occlusion

Enhanced single-player checks the straight path from the camera to a
positioned mono source. [The game thread](../apple/SoundPath.hpp) tests
world geometry and solid props at their current transforms, trimming 8 cm
off each end to avoid the emitting surface. It asks for no contacts.
It checks new positions immediately and revisits a quarter of the bank
slots per frame. Each result belongs to a particular voice handle and
position. No collision queries run on the audio worker.

[The filter](../apple/Muffle.hpp) reduces the direct signal before the
stereo or headphone mix. A new obstructed sound starts filtered. A
continuing sound crossfades over 640 samples (20 ms) when its path
changes. Reverb keeps the original signal. A single blocked path gets
one filter regardless of thickness or material. This doesn't simulate
echoes or sound traveling around corners.

After building on Apple silicon, run

```sh
python3 -m unittest discover -s tests -p test_occlusion.py -v
python3 scripts/spatial_check.py
python3 scripts/occlusion_check.py
python3 scripts/occlusion_check.py --timing
```

- The direct signal measured −7.99 dB at 125 Hz and −21.94 dB at 8 kHz
  relative to bypass. The synthetic checks cover software mixer block
  splits, hardware channel reuse, unchanged auxiliary sends and decoder
  state, and exact bypass at the end of a fade.
- The manor probe checks an open path, a wall and both directions
  through a floor. It moves an actual door collision volume clear of
  the ray, restores it and checks disabled collision. Only the disposable
  test module moves that volume.
- The manor and bunker replays use fixed inputs and RNG seeds. A test-only
  control bypasses the ray queries. Both runs include injected footstep
  and loud noise events through the game's normal hearing rules. Compare
  player state, ammo, objectives, soldier positions, random state, sound
  propagation and each AI recipient, loudness and reaction delay. The
  disguise suppresses footstep alerts in the manor.
  The two stages matched over 1,200 updates, 4,196 soldier positions and
  20 hearing events including nine footstep alerts.
- For frame timing, run the manor with the normal game clock, headphones,
  persistent bodies and offscreen Metal at 2160 × 1344. Measure seconds
  10–40 of each run. Two local pairs on M1 gave the results below. The
  second pair ran in reverse order with timing around the collision calls.

| Run | Distinct fps | Game speed | 99th percentile gap | Worst gap |
| --- | ---: | ---: | ---: | ---: |
| Bypass | 59.47 | 100.00% | 16.85 ms | 117.22 ms |
| Occlusion | 58.97 | 100.00% | 24.08 ms | 94.76 ms |
| Occlusion with timing | 59.47 | 100.00% | 18.75 ms | 105.48 ms |
| Bypass with timing | 59.17 | 100.00% | 25.57 ms | 119.22 ms |

The normal collision checks totaled 0.029 ms at the median and 0.115 ms
at the 99th percentile across 700 active frames. Both paths had occasional
stalls. These runs show normal simulation speed and variable presentation
near the 60 Hz target. They do not establish a locked 60 fps.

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

Stage 3-1 sends two messages on entry (52, 66) and two on exit (51,
67). Enhanced recognizes 67 anywhere in the exit list. The game sends
all messages in the original order. The trigger stays the same size.
When a playing fire has no saved bounds, its first audio update looks
up the cylinder by matching the live script owner and its ID.

In Enhanced single-player, fixed-position fire loops fade in over 12 game
updates after the original start. Outside the cylinder the [envelope](../apple/LoopFade.hpp)
reaches half gain at 1.5 world units and silence at three. Returning
during the fade keeps the voice and its playback position. Vertical exits
and scripted stops inside the cylinder use a short timed release. After
silence, the next start still needs the original enter message.

The stage 3-1 fire has a 10-unit radius. The game multiplies distance by
the sound’s range scale, which is 10 for this fire. Its bank gain reached
zero at about 8.9 world units, before the exit message. For fires whose
release extends past 85 scaled units, Enhanced keeps the original curve
through 50 and then gradually limits the distance sent to the bank to
below 85. For this fire the first five world units keep the same gain.
The actual source position still drives direction and occlusion.
Shorter ranges retain the original distance curve.

The [overlay](../scripts/fire.py) checks the sound table key (446, 57)
and the loop script together. Only fires without a completion callback
can carry past the boundary. A fading fire yields its scheduler slot if
the queue fills. The game stores the envelope with each scheduled sound
and preserves it in memory when saving.

After building, run these from the repository root.

```sh
python3 tests/test_fire.py
python3 scripts/fire_check.py --stage 1_3
python3 scripts/fire_check.py --stage 1_4
python3 scripts/fire_check.py --stage 3_1
python3 scripts/fire_check.py --timing --stage 3_1
```

The private test module boots each stage with a disposable card and
activates a real fire script. A virtual listener crosses the actual
cylinder. The probe dispatches the level’s own entry and exit lists and
moves the source relative to the player only for the sound calculations.
It checks the original abrupt stop, a partial departure, re-entry and a
slow exit through the whole fade. It reads the scheduled sound and EA
bank gain between the former cutoff and the stage 3-1 boundary.
The player moves, turns and requests fire during each run.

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

On stage 3-1 the fixed-step probe measured bank gain of 5,070 at nine
units, 4,558 at 9.9, 2,054 at 11.5 and zero at 13. In a separate local
restore, a fire already playing with no cached bounds recovered its
10-unit radius on the next update and kept the same voice through exit.

Using the same timing settings on stage 3-1 gave the following results.
The control switches off the Enhanced fire treatment. All three runs
advanced 1,977 ticks over 1,977 retraces. The first run with the fix
combined two updates once. The repeat had no combined updates.

| Stage 3-1 | Distinct fps | Repeats | p99 gap | Longest gap |
| --- | ---: | ---: | ---: | ---: |
| Control | 59.939 | 2 | 16.999 ms | 33.375 ms |
| Fire fade | 59.909 | 3 | 17.137 ms | 33.335 ms |
| Fire fade repeat | 59.909 | 3 | 17.027 ms | 34.572 ms |

These measurements cover synthetic routes with offscreen rendering.
Listening in-game and checking visible frame pacing still require playtesting.

### Ambient loops

In Enhanced single-player, nine fixed-position sounds fade inside their
original boundaries. A sound can reach zero gain while its script still
owns the voice. The original exit message removes it, including any
completion callback, on the usual update.

[Loop selection](../apple/LoopTrigger.hpp) requires a scheduled positional
loop, one of the two supported script classes and a matching pair of
player messages (66/67 or 71/167). Both lists can contain extra messages.
There is no stage or object list in the runtime. One-shots, attached
sounds, loops without an exit, the level-wide ambience track, Classic
and multiplayer keep their existing behavior.

The [gain calculation](../apple/LoopFade.hpp) uses the nearest boundary
in units of fade width. The fade spans the outer three game units, capped
at half the distance from the centre to each face. It follows the original
cylinder heights and the box's local axes and asymmetric vertical limits.
For large regions the existing fire distance curve keeps the mixer from
falling silent before the fade. Position, direction and wall occlusion
still use the real source location.

After building from the supported disc, run the following checks.

```sh
python3 tests/test_ambient.py
python3 scripts/ambient_check.py
```

The probe uses disposable cards and the stage's own message lists. It
compares a control with the ambient change disabled against stereo and
spatial headphone runs. Each pass approaches the edge, leaves, returns
five updates later, moves back toward the centre and leaves again.
The checks compare player state, soldier counts, objectives, six random
state words, trigger crossings, voice handles, completion events and
close-range mixer gain. The box test covers both horizontal axes and
both vertical faces.

| Stage | Loops | Observed behavior before the change |
| --- | ---: | --- |
| On Track | 1 | The box could cut off early or stop abruptly depending on the face crossed. |
| Clipping Their Wings | 4 | Three abrupt stops and one early cutoff. |
| Enemy Mine | 3 | One abrupt stop and two early cutoffs. |
| Under the Radar | 1 | The loop near the radio stopped abruptly. |

All nine passed in both modes. The box and radio scripts sent event 117
exactly once on each expected exit. Separate input replays through the
opening duct and along the mine cart route measured the following
bank gain values, before final output processing.

| Scene | Previous build | Ambient fade |
| --- | --- | --- |
| Duct panel | 10,586 on update 302 | Zero on 302. Both removed the sound on 303. |
| Mine cart | 8,353 on update 4,845 | Zero on 4,845. Both removed the sound on 4,846. |
| Second distant mine loop | Zero throughout 354 updates | Peak gain 7,664 with the same lifetime. |

The two fixed-step input replays matched the previous build on all 570
duct and 7,200 cart updates. The comparison covered the recorded player
state, health, weapon, ammunition, soldier counts, objectives, sound
requests and removal times.

For timing, the player reversed direction every 150 updates in the duct
after the first 130 updates. On an M1, the tests alternated the previous
build (112eea6) and the fade using the normal game clock, spatial audio
and offscreen 3× Metal at 16:10. During seconds 12–45 of each run, all
1,977 simulation ticks matched the 1,977 expected retraces. Presentation
callbacks ran at 60 Hz with occasional repeated frames.

| Duct route | Distinct fps | Repeats | p99 gap | Longest gap |
| --- | ---: | ---: | ---: | ---: |
| Before 1 | 59.879 | 4 | 16.761 ms | 42.349 ms |
| Fade 1 | 59.697 | 10 | 17.067 ms | 38.994 ms |
| Before 2 | 59.848 | 5 | 17.070 ms | 33.331 ms |
| Fade 2 | 59.819 | 6 | 16.778 ms | 42.479 ms |
| Before 3 | 59.485 | 17 | 17.724 ms | 122.621 ms |
| Fade 3 | 59.939 | 2 | 16.785 ms | 33.366 ms |

To check by ear, use the panel at the end of the first duct and listen
through the transition. On the cart ride, listen for overlap between the
two distant sources as the cart rounds the bend.
