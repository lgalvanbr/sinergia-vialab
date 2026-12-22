#!/usr/bin/env bash
# Lleva la corrida v3 (ensamble + seguimiento por familia) al mismo nivel que v2, SIN publicar en producción.
# Requiere haber corrido antes: migrar_v3.py runs/20230908_v2 runs/20230908_v3 --validaciones <hub>/revision/validaciones.json
# Escribe en el sitio LOCAL (resultados/; respaldo previo en respaldo_sitio_v2_20261217/) salvo videos y páginas de revisión,
# que quedan en la corrida hasta el cambio definitivo. Log: runs/20230908_v3/pipeline.log
set -u
cd /opt/vialab
R=runs/20230908_v3; V=$R/validaciones_v3.json; PY=.venv/bin/python
VIDS=/datos/20230908; H=$VIDS/resultados; ATOM=usuario@atom.local; MIN_KB=8000000
log() { echo "$(date '+%F %T') $*"; }
paso() { log "$1"; shift; "$@" || log "  ERROR ($?) en: $*"; }

# vigía de memoria de la Atom: si quedan < 8 GB, detiene la ficha (es reanudable) para no tumbar sus servicios
ficha() {
  $PY vehicle_attrs.py $R --clases bus,camion,moto,carro --endpoints http://atom.local:11434=3 >> $R/ficha.log 2>&1 &
  local pid=$!
  while kill -0 $pid 2>/dev/null; do
    kb=$(ssh -o ConnectTimeout=5 $ATOM "awk '/MemAvailable/{print \$2}' /proc/meminfo" 2>/dev/null || echo 99999999)
    if [ "${kb:-99999999}" -lt $MIN_KB ]; then log "  memoria Atom ${kb} kB < 8 GB: detengo la ficha (PID $pid)"; kill $pid; fi
    sleep 60
  done
  wait $pid 2>/dev/null
  return 0
}

log "INICIO v3"
paso "1/9 análisis A (con decisiones humanas trasladadas) y B" \
  sh -c "$PY analyze.py $R --scene scenes/20230908_v2.json --validaciones $V > $R/analyze.log 2>&1 && \
         $PY analyze.py $R --scene scenes/20230908_v2_B.json --tag B > $R/analyze_B.log 2>&1"
paso "2/9 recortes por actor" \
  sh -c "ls $VIDS/*.mp4 | xargs -d '\n' -P 6 -I{} $PY extract_crops.py $R '{}' > $R/crops.log 2>&1"
log "3/9 ficha VLM de los vehículos nuevos (Atom, 3 hilos)"; ficha
log "3b/9 reintento de errores de la ficha"; ficha
log "  fichas: $(cat $R/ficha/*.jsonl | grep -vc '"error"')"
paso "4/9 cinemática" sh -c "$PY kinematics.py $R > $R/cinematica.log 2>&1"
paso "5/9 emisiones (central, pesimista, UE, buses por ficha) y sensibilidad" sh -c "
  $PY emisiones.py $R --validaciones $V > $R/emisiones.log 2>&1 &&
  $PY emisiones.py $R --validaciones $V --escenario pesimista --sufijo _pesimista >> $R/emisiones.log 2>&1 &&
  $PY emisiones.py $R --validaciones $V --escenario ue --sufijo _ue >> $R/emisiones.log 2>&1 &&
  $PY emisiones.py $R --validaciones $V --buses ficha --sufijo _busesficha >> $R/emisiones.log 2>&1 &&
  $PY sensibilidad_normas.py $R >> $R/emisiones.log 2>&1"
paso "6/9 paradas y sentidos" sh -c "
  $PY paradas.py $R --scene scenes/20230908_v2.json --site $H/paradas > $R/paradas.log 2>&1;
  $PY sentidos.py $R --scene scenes/20230908_v2.json --site $H/sentidos > $R/sentidos.log 2>&1"
echo '{}' > $R/pares_humanos_v3.json
paso "7/9 validación cruzada A/B (motos solo-B verificadas con el juez de la Atom)" sh -c "
  $PY cross_validate.py $R > $R/cruce_AB.log 2>&1 &&
  $PY verify_new.py $R --clase moto >> $R/cruce_AB.log 2>&1 &&
  $PY build_ab.py $R --pares-humanos $R/pares_humanos_v3.json --out $H/lineas >> $R/cruce_AB.log 2>&1"
paso "8/9 exportes al sitio local (hubs, datos, patrones, cajas del conteo por clic)" sh -c "
  $PY export_hub.py $R --out $H/hub > $R/exportes.log 2>&1;
  $PY export_hub2.py $R --out $H/hub2 >> $R/exportes.log 2>&1;
  cp $R/analysis/*.csv $R/analysis/actores.parquet $H/;
  VIALAB_RUN=$PWD/$R $PY eval_metrics.py modelo >> $R/exportes.log 2>&1;
  VIALAB_RUN=$PWD/$R $PY export_datos.py >> $R/exportes.log 2>&1;
  VIALAB_RUN=$PWD/$R $PY make_thumbs.py >> $R/exportes.log 2>&1;
  $PY patrones_dispersion.py $R --comparar runs/20230908_v2 >> $R/exportes.log 2>&1;
  $PY export_cajas_clic.py $R >> $R/exportes.log 2>&1"
log "9/9 videos anotados (tiempo real y ×10) en $R/videos (no se mueven al sitio)"
mkdir -p $R/videos/rt $R/videos/tl
for st in 1:rt 10:tl; do
  s=${st%%:*}; d=${st##*:}
  ls $VIDS/*.mp4 | xargs -d '\n' -P 6 -I{} sh -c \
    'b=$(basename "{}" | cut -d[ -f1); '"$PY"' render.py "{}" --run '"$R"' --scene scenes/20230908_v2.json --step '"$s"' --out '"$R"'/videos/'"$d"'/$b.mp4 >/dev/null 2>&1'
  ls "$PWD/$R"/videos/$d/*.mp4 | sort | sed "s|^|file '|; s|$|'|" > $R/videos/$d/list.txt
done
ffmpeg -v error -y -f concat -safe 0 -i $R/videos/rt/list.txt -c copy -movflags +faststart $R/videos/dia_completo.mp4 || log "  ERROR concat rt"
ffmpeg -v error -y -f concat -safe 0 -i $R/videos/tl/list.txt -c copy -movflags +faststart $R/videos/timelapse_x10.mp4 || log "  ERROR concat tl"
log "FIN v3"
