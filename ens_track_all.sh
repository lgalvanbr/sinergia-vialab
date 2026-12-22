#!/usr/bin/env bash
# Sigue (track_ens.py) cada video en cuanto tiene sus dos archivos de detección. Reanudable.
# Uso: nohup ./ens_track_all.sh > runs/20230908_v3/track.log 2>&1 &
set -u
cd /opt/vialab
R=runs/20230908_v3; VIDS=/datos/20230908
while true; do
  pend=0
  for v in "$VIDS"/*.mp4; do
    s=$(basename "$v" | cut -d[ -f1)
    [ -f $R/tracks/$s.parquet ] && continue
    pend=$((pend+1))
    [ -f $R/det_yolo/$s.npz ] && [ -f $R/det_rf/$s.npz ] || continue
    [ -f $R/tracks/.lock_$s ] && continue
    mkdir -p $R/tracks; touch $R/tracks/.lock_$s
    ( OMP_NUM_THREADS=2 .venv/bin/python track_ens.py "$v" --out $R --day 20230908; rm -f $R/tracks/.lock_$s ) &
    while [ "$(jobs -rp | wc -l)" -ge 4 ]; do sleep 5; done
  done
  [ $pend -eq 0 ] && break
  sleep 30
done
wait
echo "seguimiento completo $(date '+%F %T')"
