# Frontline Enhanced

**A native Apple silicon build of Medal of Honor: Frontline from your own US GameCube disc.**

[Build and play](#build-and-play) · [Controls](#controls) · [Feature plan](docs/FeaturePlan.md) · [Test results](docs/Validation.md)

The first experimental build reaches Omaha Beach. Automated runs at 1× and 3×
confirmed movement on foot and three player shots each.
Both apps use the Apple runtime's **Classic** game mode. Enhanced
lets you raise the internal resolution, smooth edges and tune mouse aim while
keeping the original 4:3 view. Campaign completion and save compatibility are
still unverified.

| | Frontline Enhanced | Frontline Classic |
|---|---|---|
| Internal resolution | 1× through 4×, starts at **3×** | Fixed at 1× |
| Edge smoothing | Optional 4× MSAA, off by default | Off |
| Mouse | Look speed, invert Y, separate aim and scope sliders | Look speed and invert Y |
| Controls | Rebind keys and controller buttons | Rebind keys and controller buttons |
| Performance | F9 for FPS and average frame interval | Same |
| Saves | Enhanced slot A | Separate Classic slot A |

The game image is 640 × 448 at 1×, 1280 × 896 at 2×, 1920 × 1344 at 3× and
2560 × 1792 at 4×. Metal scales that image to the original display shape.
Window size and internal resolution are independent.

## Build and play

Use an Apple silicon Mac, full Xcode with its command-line tools selected,
Git, a recent Python 3, CMake 3.31 or newer and Ninja. The first build needs
internet access and several GB of free space. The tested setup used macOS
26.7.3 and Xcode 27.3. The deployment target is macOS 14, with older OS and
SDK combinations still to be tested.

Supply a disc image of your own **USA revision 0** copy (`GMFE69`). CISO was
tested. The upstream disc reader also accepts ISO, GCM, GCZ, RVZ, WIA and TGC.
This repository contains only the Mac changes, build scripts, tests and docs.
It supplies no disc, extracted game files or ready-to-play download.

```sh
git clone https://github.com/lifewillbeokay/moh-frontline-mac-enhanced.git
cd moh-frontline-mac-enhanced
./scripts/build.sh "/path/to/your/Frontline.ciso"
./scripts/run.sh
```

Replace the example path with your image path. Choose a display scale, check
that **Game data** says **Ready**, then click **Play**. For a comparison,
quit the game and run `./scripts/run.sh --classic`. Both app bundles also
open directly from Finder.

Run `./scripts/build.sh` without a path to rebuild using the prepared files.
If the build runs low on memory, use `JOBS=2 ./scripts/build.sh`. To prepare
another image, supply its path again.

## Controls

Open **Game → Controls…** with **F1**. Press **F9** to show or hide FPS and
frame time. On a Mac keyboard you may need to hold **Fn**. Set resolution
and MSAA before pressing Play.

| Action | Default |
|---|---|
| Navigate menus / select / back / Start | Arrow keys / Return / Esc / Space |
| Move / walk | WASD / hold Left Shift |
| Look / fire / aim | Mouse / left click / hold right click |
| Jump / crouch | Space / C or Left Control |
| Use / reload / melee | F / R / V or middle click |
| Change weapon / adjust scope zoom | Mouse wheel, or Q and E to change weapons |
| Hint from HQ / pause | H / Esc |

Enhanced's Aim and Scope sliders multiply the game's zoom-adjusted mouse
speed by 0.25× to 2×. Both start at 1×. Mounted guns retain the game's turn
limit. Controller rebinding comes from the Apple runtime. Physical controller
play and scoped aim still need in-level testing.

## What stays on your Mac

The build fetches pinned source into `.build/upstream`, prepares your disc
under `.build/local` and applies the Mac changes in `.build/src`. It checks
the disc header, four executable hashes and the opening level archive before
compiling and signing the apps locally. The executable checks identify the
version and cover only part of the disc.

Both apps read the same prepared copy in
`~/Library/Application Support/Frontline Mac/Discs/`. Each has its own
preferences and a separate memory card directory under Application Support,
`Frontline Enhanced/Memory Card A` or `Frontline Classic/Memory Card A`.
Back up those folders before experimenting with saves. Keep your apps, disc,
saves and build directory private. The apps include data from your disc.

If setup can't find the prepared copy, rebuild with your image. For a
problem report, include the commit, Mac model, OS, display settings and
steps to reproduce. [Validation](docs/Validation.md) explains how to check
the opening level without using your regular saves.

## Credits and license

This is a companion to [Rising Sun Enhanced](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced).
The native runtime, Metal renderer, input editors and disc preparation come
from chocoguy's [Frontline: Rewritten v2.0.0](https://github.com/chocoguy/FrontlineRewritten/tree/5ca3f6afdb80f3cd696253ef735341c981674c01)
and its [FrontlineDecompiled revision](https://github.com/chocoguy/FrontlineDecompiled/tree/f26b90ca224cbb20a7f078b446df87c2c283a5ff).
Kyle Kroeger's [GameCube decompilation](https://github.com/kyleckroeger/moh-frontline-decomp/blob/cd1cde66c1875f7b10bd020cd64a190c836e3f50/config/GMFE69/target.json)
provides the executable hashes. His [PC port](https://github.com/kyleckroeger/moh-frontline-pc)
informed the separate aim and scope controls and the testing plan.

Original project code is [GPL-3.0-or-later](LICENSE), including a source
check adapted from Rising Sun Enhanced. Dependencies retain their own
licenses. This unofficial project was developed with Codex assistance.
Game content and trademarks belong to their respective owners and are
outside the project license.
