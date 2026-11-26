#!/usr/bin/env python3
"""Render themes from a plymouth-new module, and make a contact sheet to review.

    run.py MODULE.py OUT_DIR [THEME...]

MODULE.py defines THEMES = {"name": (frame_fn, frame_count, div, description)},
where frame_fn(f, n) returns one frame as an SVG string (black background,
square, any size up to 640x640). Plymouth redraws at 50 Hz and shows a new frame
every `div` redraws (div 2 = 25 fps). Frames are rendered with rsvg-convert into
OUT_DIR/<theme>/ (progress-N.png + .plymouth + .script, same as the real
install), then OUT_DIR/<theme>-sheet.png shows 10 frames spread over the loop
on a 16:9 black "1080p screen" crop so you can judge it.

Shared helpers (Arch path, inside(), logo_transform(), svg(), mix(), ease(), ...)
are in ../make-arch-plymouth-themes.py; load them with:

    import importlib.util, pathlib
    _p = pathlib.Path(__file__).resolve().parent.parent / "make-arch-plymouth-themes.py"
    _s = importlib.util.spec_from_file_location("base", _p); base = importlib.util.module_from_spec(_s); _s.loader.exec_module(base)
"""
import importlib.util
import os
import pathlib
import subprocess
import sys

here = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("base", here.parent / "make-arch-plymouth-themes.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    mod_path, out = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2]
    ms = importlib.util.spec_from_file_location(mod_path.stem.replace("-", "_"), mod_path)
    mod = importlib.util.module_from_spec(ms)
    ms.loader.exec_module(mod)
    names = sys.argv[3:] or list(mod.THEMES)
    base.THEMES.update(mod.THEMES)
    for name in names:
        base.render(out, name)
        d = os.path.join(out, name)
        count = mod.THEMES[name][1]
        picks = [os.path.join(d, f"progress-{int(count * k / 10)}.png") for k in range(10)]
        # each frame placed on a 16:9 black canvas sized like it would sit on a 1080p screen
        subprocess.run(["magick", *picks, "-background", "black", "-gravity", "center",
                        "-extent", "960x540", "-resize", "50%", "-bordercolor", "#444", "-border", "2",
                        "+append", "(", "+clone", "-crop", "50%x100%+0+0", ")", "-delete", "-1",
                        os.path.join(out, f"{name}-sheet.png")], check=True)
        print(f"sheet: {os.path.join(out, name + '-sheet.png')}")


if __name__ == "__main__":
    main()
