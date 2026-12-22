#!/usr/bin/env bash
# Análisis + videos (tiempo real y time-lapse x10) + hub de un día.
# Uso: finalize.sh <carpeta_videos> <run> <scene.json> <destino_hub>
set -euo pipefail
VIDS=$1; RUN=$2; SCENE=$3; DEST=$4
PY=/opt/vialab/.venv/bin/python
cd /opt/vialab
cp "$SCENE" "$RUN/scene.json"
$PY analyze.py "$RUN" --scene "$SCENE" --validaciones "$DEST/revision/validaciones.json"
mkdir -p "$RUN/videos/rt" "$RUN/videos/tl" "$DEST"

render_all() { # $1 = step, $2 = subcarpeta
  ls "$VIDS"/*.mp4 | xargs -d '\n' -P 6 -I{} sh -c \
    'b=$(basename "{}" | cut -d[ -f1); '"$PY"' render.py "{}" --run '"$RUN"' --scene '"$SCENE"' --step '"$1"' --out '"$RUN"'/videos/'"$2"'/$b.mp4 >/dev/null'
  ls "$PWD/$RUN"/videos/"$2"/*.mp4 | sort | sed "s|^|file '|; s|$|'|" > "$RUN/videos/$2/list.txt"
}
render_all 1 rt
ffmpeg -v error -y -f concat -safe 0 -i "$RUN/videos/rt/list.txt" -c copy -movflags +faststart "$RUN/videos/dia_completo.mp4" && mv "$RUN/videos/dia_completo.mp4" "$DEST/"
render_all 10 tl
ffmpeg -v error -y -f concat -safe 0 -i "$RUN/videos/tl/list.txt" -c copy -movflags +faststart "$RUN/videos/timelapse_x10.mp4" && mv "$RUN/videos/timelapse_x10.mp4" "$DEST/"

$PY export_hub.py "$RUN" --out "$DEST"
cp hub/index.html hub/revision.html "$DEST/"
$PY export_review.py "$RUN" --videos "$VIDS" --hub "$DEST"
cp "$RUN"/analysis/*.csv "$RUN/analysis/actores.parquet" "$(dirname "$DEST")/"
echo FINALIZADO
