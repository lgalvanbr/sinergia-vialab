#!/usr/bin/env bash
# Análisis v3 + ablación (solo YOLO completo con el seguimiento nuevo) + comparación con v2.
set -u
cd /opt/vialab
R=runs/20230908_v3; PY=.venv/bin/python; VIDS=/datos/20230908
cp scenes/20230908_v2.json $R/scene.json
# sin --validaciones: las decisiones humanas están indexadas por track_id de v2 y no corresponden a los IDs de v3
$PY analyze.py $R --scene scenes/20230908_v2.json > $R/analyze.log 2>&1
$PY analyze.py $R --scene scenes/20230908_v2_B.json --tag B > $R/analyze_B.log 2>&1
# ablación: mismas detecciones YOLO11x imagen completa (conf >= 0.2, como v2) + seguimiento por familia
AB=$R/ablacion_yolo_seguimiento; mkdir -p $AB
for v in "$VIDS"/*.mp4; do echo "$v"; done | xargs -d '\n' -P 8 -I{} sh -c \
  "OMP_NUM_THREADS=2 $PY track_ens.py '{}' --out $AB --det $R --day 20230908 --fuentes 0 --solo-min 0.2,1,1" > $AB/track.log 2>&1
cp scenes/20230908_v2.json $AB/scene.json
$PY analyze.py $AB --scene scenes/20230908_v2.json > $AB/analyze.log 2>&1
$PY analyze.py $AB --scene scenes/20230908_v2_B.json --tag B > $AB/analyze_B.log 2>&1
$PY ens_ab.py $R/base_v2 $AB $R > $R/acuerdo_AB.log 2>&1
$PY ens_compare.py --v2 $R/base_v2 --v3 $R --out $R/comparacion --n 60 > $R/comparacion.log 2>&1
$PY ens_compare.py --v2 $R/base_v2 --v3 $AB --out $R/comparacion_ablacion --n 24 > $R/comparacion_ablacion.log 2>&1
$PY ens_compare.py --v2 $AB --v3 $R --out $R/comparacion_ensamble_vs_ablacion --n 60 > $R/comparacion_ens_abl.log 2>&1
echo FIN $(date '+%F %T')
