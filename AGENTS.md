# Frontline Enhanced development

- Keep the project buildable from an owned US revision 0 GameCube image.
  Put prepared data, diagnostics and dependency checkouts under `.build/`.
  Keep app bundles, game content, saves, extracted symbols, binaries and
  recordings out of Git and issue attachments.
- Both profiles use the Apple runtime's Classic mode. Review new graphics
  options independently of AI, weapon, input and mission behavior.
  Keep the Classic app useful for comparisons.
- Change the Mac layer in `apple/` and the integration in `scripts/overlay.py`.
  The build regenerates `.build/src`. Pin both dependency revisions together
  and update exact source checks when changing the pin.
- Run `python3 -m unittest discover -s tests -v` and the relevant
  [local checks](docs/Validation.md). Describe the tested scene and controls
  precisely. Separate observed results from expectations.
- Before publishing, review `git diff --cached` and run
  `python3 scripts/check_tree.py`. The file check cannot recognize every
  form of game content or personal information.
