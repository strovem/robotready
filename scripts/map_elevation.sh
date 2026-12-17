#!/bin/sh
# Regenerate pilot display only. Never use DSM pixels as footway grades.
set -eu
echo "3f2b17d9b39b0ea4414204068bec5cd5de7c4604e4ee3c0741e0a8ee10d50b9d  $1" | sha256sum -c -
work=$(mktemp -d)
cat > "$work/colors" <<'EOF'
780 35 117 201
810 53 200 170
850 247 213 102
950 196 80 114
EOF
gdalwarp -q -t_srs EPSG:3857 -te_srs EPSG:4326 -te 30.495 39.754 30.547 39.795 -ts 188 148 -r near "$1" "$work/display.tif"
gdaldem color-relief -q "$work/display.tif" "$work/colors" web/src/atlas/eskisehir-dsm.png -of PNG
