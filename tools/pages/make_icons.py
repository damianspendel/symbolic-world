#!/usr/bin/env python3
"""The site's icons, from one design: a circumpunct (the sign for Sol, gold and
the self) in the site's palette, --ground #191511 and --gold #d9b44a from
chrome.css (v3.1.0).

Writes into web/public:
  favicon.svg            the browser tab icon, rounded square
  favicon.ico            16 and 32 px, for browsers and crawlers that ask for /favicon.ico
  apple-touch-icon.png   180 px, full square: iOS rounds the corners itself
  icon-192.png           192 px, rounded square, for the web app manifest
  icon-512.png           512 px, rounded square, for the web app manifest
  icon-512-maskable.png  512 px, full square; the ring sits inside the 80% safe zone

The outputs are committed, so the build never runs this. Rerun it only to change
the design. Needs rsvg-convert (librsvg) and Pillow.
  python3 tools/pages/make_icons.py
"""
import io
import os
import subprocess

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "web", "public")
GROUND, GOLD = "#191511", "#d9b44a"


def svg(rounded):
    rx = ' rx="12"' if rounded else ""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            f'<rect width="64" height="64"{rx} fill="{GROUND}"/>'
            f'<circle cx="32" cy="32" r="21" fill="none" stroke="{GOLD}" stroke-width="6"/>'
            f'<circle cx="32" cy="32" r="6" fill="{GOLD}"/></svg>\n')


def png(source, size):
    out = subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size)],
                         input=source.encode(), capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(out)).convert("RGBA")


def main():
    rounded, square = svg(True), svg(False)
    open(os.path.join(OUT, "favicon.svg"), "w").write(rounded)
    png(rounded, 32).save(os.path.join(OUT, "favicon.ico"), sizes=[(16, 16), (32, 32)])
    png(square, 180).save(os.path.join(OUT, "apple-touch-icon.png"), optimize=True)
    png(rounded, 192).save(os.path.join(OUT, "icon-192.png"), optimize=True)
    png(rounded, 512).save(os.path.join(OUT, "icon-512.png"), optimize=True)
    png(square, 512).save(os.path.join(OUT, "icon-512-maskable.png"), optimize=True)
    print("wrote favicon.svg, favicon.ico, apple-touch-icon.png, icon-192.png, icon-512.png, icon-512-maskable.png")


if __name__ == "__main__":
    main()
