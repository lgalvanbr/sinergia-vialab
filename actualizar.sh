#!/usr/bin/env bash
# Refresca análisis (con validaciones humanas), emisiones y ambos hubs. Uso: actualizar.sh <run>
set -u
R=$1; H=/datos/20230908/resultados; V=$H/hub/revision/validaciones.json; PY=.venv/bin/python
cd /opt/vialab
$PY analyze.py $R --scene scenes/20230908_v2.json --validaciones $V > $R/actualizar.log 2>&1
$PY export_hub.py $R --out $H/hub >> $R/actualizar.log 2>&1
$PY emisiones.py $R --validaciones $V >> $R/actualizar.log 2>&1
# sensibilidad: normas colombianas mínimo legal, fechas UE, y buses por ficha VLM en vez de flota SITP oficial
$PY emisiones.py $R --validaciones $V --escenario pesimista --sufijo _pesimista >> $R/actualizar.log 2>&1
$PY emisiones.py $R --validaciones $V --escenario ue --sufijo _ue >> $R/actualizar.log 2>&1
$PY emisiones.py $R --validaciones $V --buses ficha --sufijo _busesficha >> $R/actualizar.log 2>&1
$PY sensibilidad_normas.py $R >> $R/actualizar.log 2>&1
$PY export_hub2.py $R --out $H/hub2 >> $R/actualizar.log 2>&1
cp $R/analysis/*.csv $R/analysis/actores.parquet $H/
echo "$(date +%H:%M) $(cat $R/ficha/*.jsonl | wc -l) fichas, $(python3 -c "import json;print(len(json.load(open('$V'))))" 2>/dev/null || echo 0) validaciones" >> $R/actualizador.log
$PY export_dataset.py $R --videos /datos/20230908 --validaciones $V --out $H/dataset_bogota_20230908 >> $R/actualizar.log 2>&1
