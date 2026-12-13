#!/usr/bin/env bash
# Draws the website's app icons (static/*.png) from static/favicon.svg, after changing it. Needs
# ImageMagick. The PNGs are committed, so a build doesn't need it.
set -euo pipefail
cd "$(dirname "$0")/static"
im=$(command -v magick || command -v convert)

draw() { # svg size out
	"$im" -background none -density 400 "$1" -resize "$2x$2" -depth 8 -strip "$3"
}

# Rounded corners where the icon is shown as it is (an install prompt, a desktop).
draw favicon.svg 192 icon-192.png
draw favicon.svg 512 icon-512.png

# Square to the edge where the phone cuts its own shape: Android's maskable icon and iOS's home
# screen icon, which mustn't be transparent. The picture stays inside the middle 80% either way.
square=$(mktemp --suffix=.svg)
trap 'rm -f "$square"' EXIT
sed 's/ rx="96"//' favicon.svg >"$square"
draw "$square" 512 icon-maskable-512.png
draw "$square" 180 apple-touch-icon.png
