# Widescreen in Frontline Enhanced

[Choose a preset](../README.md#widescreen) · [Run the D-Day checks](Validation.md#widescreen-checks)

## Which frames change

The app sets one campaign aspect when you press Play. The Apple runtime
reserves enough space for the wider image at startup. It switches the
camera and render width together after a single-player level has loaded.
Movies, the main menu, loading screens and split screen use the original
path. A paused mission keeps the world wide, with the objectives centered.

The four choices follow [Rising Sun Enhanced's display settings](https://github.com/lifewillbeokay/moh-rising-sun-mac-enhanced/blob/e110bbbbcc1f8c05c185b39d9c20ac55664eb706/docs/Playing.md#display).
The camera, weapon, sky, sprite projections and scope mask build on
[Frontline: Rewritten's Mac work](https://github.com/chocoguy/FrontlineRewritten/blob/5ca3f6afdb80f3cd696253ef735341c981674c01/docs/port/phase2-status.md#widescreen-rewritten-levels-only).
The overlay enables these display changes independently. Both apps still
select Classic gameplay.

## Matching the camera to the picture

The original video signal is 480 lines tall, including 32 lines outside the
640 × 448 active image. Classic keeps that layout. Wide presets use the full
height of the fitted picture. Their horizontal projection factor is
`requested aspect × 448 / 640`. A 70° horizontal field of view at the
original setting becomes about 82° at 16:9. The vertical angle stays fixed.

The buffer for 16:9 is 800 × 448 before scaling because the graphics interface
aligns width to groups of 16. The exact logical width is about 796.44.
The camera, weapon and HUD use that logical width. Metal uses the actual
frame's dimensions to recognize the transition and fits the result to the
requested aspect without cropping. This also works when a menu and the
mission share a window.

## HUD, pause and scope

- **Screen edges** moves compass, health and hit indicators left and the
  weapon name and ammunition right. The full margin applies at 21:9 too.
  **4:3 center** sets both offsets to zero. The reticle stays centered.
- The pause overlay and D-Day intro use translucent backdrops. Only those
  quads expand. Objective text, icons and menu entries keep their positions.
- The scope mask draws a strip on either side from the texture's black corner.
  Sprite vertices use signed integer coordinates. A fractional edge can round
  inward and expose a narrow strip of the world. The overlay rounds the
  outside vertices outward before conversion. The same correction applies
  to full-width message backgrounds and the pause backdrop.
- If a view extends past the sky, the renderer replaces a bright magenta
  clear with the level fog color. The value stored by the game stays intact.

[Kyle's Frontline PC port](https://github.com/kyleckroeger/moh-frontline-pc/blob/bc840d858ae5009ac2bca0ace0eee7ce02a88a10/docs/TECHNICAL.md#resolution)
informed the HUD options, pause backdrop and sky correction. Its separate
render pass restores game state after drawing beyond the original view.
The Apple runtime uses one wider camera frustum. This may cause additional
objects to be drawn or animated. Exact game-state parity across aspects
remains unverified.
