#!/usr/bin/env bash
# Trabajador YOLO extra que recorre los videos en orden inverso, saltando los hechos o en curso.
cd /opt/vialab
for v in $(ls /datos/20230908/*.mp4 | sort -r | tr ' ' '?'); do
  v=$(ls $v); b=$(basename "$v" | cut -d[ -f1)
  [ -f runs/20230908_v3/det_yolo/$b.npz ] && continue
  ps -eo args | grep "^.venv/bin/python ens_det_yolo.py" | grep -q "$b" && continue
  OMP_NUM_THREADS=4 .venv/bin/python ens_det_yolo.py "$v" --out runs/20230908_v3/det_yolo --mosaico-cada 2 2>&1 | grep --line-buffered -v deprecated
done
