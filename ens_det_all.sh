#!/usr/bin/env bash
# Detección cruda v3 de los 28 videos (reanudable): RF-DETR en 1 proceso, YOLO completo+mosaico en 2 procesos.
# Uso: nohup ./ens_det_all.sh > runs/20230908_v3/det.log 2>&1 &
set -u
cd /opt/vialab
R=runs/20230908_v3; VIDS=/datos/20230908
mkdir -p $R/det_yolo $R/det_rf
echo "inicio $(date '+%F %T')"
OMP_NUM_THREADS=4 .venv_rf/bin/python ens_det_rf.py "$VIDS"/*.mp4 --out $R/det_rf > $R/det_rf.log 2>&1 &
ls "$VIDS"/*.mp4 | OMP_NUM_THREADS=4 xargs -d '\n' -P 2 -I{} .venv/bin/python ens_det_yolo.py "{}" --out $R/det_yolo --mosaico-cada 2 2>&1 \
  | grep --line-buffered -v deprecated > $R/det_yolo.log
wait
echo "fin $(date '+%F %T')"
