# SinergIA VialLab · análisis de videos de tráfico para calidad del aire

Pipeline para convertir video de una cámara de tráfico fija en **series de tiempo de alta resolución** (10 s) de
conteo por tipo de actor, velocidad, densidad, composición de la flota y **emisiones**. Están pensadas para
cruzarlas con mediciones de contaminantes del aire. Lo desarrolla el laboratorio SinergIA (Departamento de Ingeniería Civil y Ambiental,
Universidad de los Andes) con un caso de estudio en Bogotá: 8 de septiembre de 2023, 07:40–10:00, 28 videos de 5 minutos.

**Resultados, visores y descargas:** <https://sinergiavialab.cuadreb.com>
(hubs de conteo y flota, doble validación, paradas de bus, sentidos, patrones y dispersión, descargas CSV y metodología).

> Este repositorio contiene **solo el código y la documentación**. No incluye los videos, los recortes de vehículos,
> las detecciones ni los pesos de los modelos. Tampoco credenciales ni datos personales: el pipeline **no lee ni guarda placas**.

---

## Qué produce

| Producto | Descripción |
|---|---|
| Conteo por tipo | carro, moto, bus, camión, bicicleta, patineta, persona, en 3 calzadas y 2 sentidos, cada 10 s, 1 min y 5 min |
| Doble validación | dos juegos independientes de 3 líneas transversales (A y B), cruzados actor por actor, con verificación de motos «nuevas» para no contar doble |
| Velocidad y cinemática | velocidad por actor (regla de marcas de carril + punto de fuga), aceleración, VSP y modo de operación MOVES |
| Densidad | vehículos presentes en la zona de medición cada segundo (distingue flujo bajo por trancón de flujo bajo por vía vacía) |
| Flota | ficha por vehículo con un modelo de visión local (tipo, servicio, marca, modelo, año, combustible), clasificador de buses por librea y forma |
| Emisiones | NOx, PM2.5, CO, COVNM y CO₂ con factores EMEP/EEA 2023 (Tier 2), normas Euro de Colombia por año-modelo y flota oficial del SITP; fuerza de fuente lineal Q (g/km/s) |
| Patrones y dispersión | ciclo semafórico (autocorrelación y espectro), perfil por fase del ciclo, modelo gaussiano de fuente lineal hacia la acera por escenario meteorológico |
| Paradas de bus | detección de paradas, espera y arranque; exceso de NOx/PM por frenar, esperar y arrancar |
| Evaluación humana | página de conteo manual por segmentos de 5 min (botones o clic sobre el video, con anti-doble conteo), tablero /admin y métricas contra el modelo |

## Cómo funciona (resumen)

1. **Escena** (`scenes/<día>.json`): zona de medición, calzadas, líneas de conteo transversales trazadas hacia el punto de fuga lateral y regla de escala por marcas de carril. Cambia con cada cámara o día y se define a mano.
2. **Detección y seguimiento** (`track.py`): YOLO11x (imgsz 1280, conf 0,2) + BoT-SORT con ReID. La versión v3 (`track_ens.py`, `ens_*.py`) fusiona YOLO11x, YOLO11x en mosaico y RF-DETR (Weighted Boxes Fusion) y sigue por separado cada familia de clase: cuatro ruedas, dos ruedas y personas.
3. **Análisis** (`analyze.py`): punto de apoyo dentro de la zona, cruce de líneas, unión de fragmentos del mismo actor, nivel de validación por líneas cruzadas, conductores de moto/bici y decisiones humanas.
4. **Velocidad** (`calib_ruler.py`, `kinematics.py`): calibración proyectiva 1D con el periodo de las marcas de carril y autocalibración de la perspectiva (±15 %).
5. **Clase fina y ficha** (`classify_vlm.py`, `extract_crops.py`, `vehicle_attrs.py`): VLM local (Ollama, qwen3.8:27b) sobre recortes. Las motos eléctricas solo se aceptan si una persona las confirma, porque en la revisión humana ~80 % de las «eléctricas» del modelo eran de combustión.
6. **Emisiones** (`parse_eea.py`, `build_factores.py`, `emisiones.py`, `sensibilidad_normas.py`): factores EMEP/EEA verificados contra el PDF, tabla año→norma de Colombia (Res. 910/2008, 1111/2013, Ley 1972/2019, Res. 762/2022) y mezcla oficial de la flota del SITP para buses (`flota_sitp_resumen.py`).
7. **Doble validación** (`cross_validate.py`, `verify_new.py`, `build_ab.py`).
8. **Extensiones**: `paradas.py`, `sentidos.py`, `buses_*.py`, `patrones_dispersion.py`, `eval_metrics.py`, `export_cajas_clic.py`.
9. **Visores y exportes**: `render*.py` (videos anotados), `export_hub*.py`, `export_review.py`, `export_dataset.py`, `export_datos.py` + `docs_datos.py`, y `site/` (páginas estáticas servidas con `serve.py`).

El método completo, con parámetros, resultados, limitaciones y las 50+ decisiones tomadas (y por qué), está en
[`docs/METODOLOGIA.md`](docs/METODOLOGIA.md) y [`docs/REGISTRO_DE_DECISIONES.md`](docs/REGISTRO_DE_DECISIONES.md).
La investigación del parque automotor de Bogotá usada como información previa está en [`docs/parque_automotor_bogota.md`](docs/parque_automotor_bogota.md).

## Estructura

```
*.py, *.sh            pipeline (ver tabla de etapas arriba)
botsort_vial.yaml     seguimiento v2;  ens_botsort.yaml: seguimiento v3 por familia
scenes/               geometría de la escena del caso de estudio (zonas, líneas A y B, regla de escala)
ref/                  factores EMEP/EEA 2023 curados, priors del parque de Bogotá, resumen de la flota SITP 2023
site/                 páginas estáticas: hubs, descargas, evaluación humana, admin, patrones, metodología
hub/, hub2/           plantillas de los hubs de conteo y de flota
docs/                 metodología, registro de decisiones e investigación del parque automotor
```

## Requisitos

- Linux, Python 3.12, GPU NVIDIA (se usó una RTX 5090; el seguimiento v2 corre en GPUs más pequeñas), `ffmpeg`.
- Paquetes: ver [`requirements.txt`](requirements.txt). RF-DETR (solo v3) va en un entorno aparte (`requirements-rfdetr.txt`).
- Pesos: `yolo11x.pt` (Ultralytics los descarga la primera vez).
- VLM opcional: [Ollama](https://ollama.com) con `qwen3.8:27b` en una máquina de la red. Se configura con `--endpoints http://<host>:11434=<hilos>`. En los scripts el host por defecto es `atom.local`.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

## Uso (caso de estudio)

```bash
V=/datos/20230908            # carpeta con los videos *.mp4 del día
R=runs/20230908_v2           # carpeta de la corrida
H=$V/resultados              # sitio local

# detección y seguimiento
ls $V/*.mp4 | xargs -d '\n' -P 5 -I{} .venv/bin/python track.py "{}" --out $R --day 20230908
# análisis (líneas A) y velocidad
.venv/bin/python analyze.py $R --scene scenes/20230908_v2.json
.venv/bin/python kinematics.py $R
# ficha con el VLM (opcional, reanudable)
for v in $V/*.mp4; do .venv/bin/python extract_crops.py $R "$v"; done
.venv/bin/python vehicle_attrs.py $R --endpoints http://atom.local:11434=3 --clases bus,camion,moto,carro
# emisiones y sensibilidad
.venv/bin/python emisiones.py $R --escenario probable --buses flota
.venv/bin/python sensibilidad_normas.py $R
# doble validación con las líneas B
.venv/bin/python analyze.py $R --scene scenes/20230908_v2_B.json --tag B
.venv/bin/python cross_validate.py $R && .venv/bin/python verify_new.py $R --clase moto
# patrones, ciclo semafórico, dispersión y paradas
.venv/bin/python paradas.py $R --scene scenes/20230908_v2.json --site $H/paradas
.venv/bin/python patrones_dispersion.py $R
# visores y CSV
./finalize.sh $V $R scenes/20230908_v2.json $H/hub
VIALAB_RUN=$PWD/$R .venv/bin/python export_datos.py
python3 serve.py 8765 $H     # http://localhost:8765
```

La secuencia completa, con la versión v3 y la evaluación humana, está en la sección 24 de `docs/METODOLOGIA.md`.
**Para otro día u otra cámara**, empieza por crear su `scenes/<día>.json` (zona, líneas transversales y regla de escala).

## Resultados del caso de estudio (resumen)

- Unos 8.600 actores contados en 2 h 20 min (v3). Acuerdo entre los juegos de líneas A y B: ~90 %.
- **Ciclo semafórico de 120 s**: el flujo llega en pelotones; la emisión de NOx varía ~12 veces dentro de cada ciclo.
- Buses y camiones: ~85 % del NOx. El 5 % de los segundos concentra el 54 % del NOx.
- Cada parada de bus suma ~1 g de NOx, sobre todo por el arranque. Las paradas añaden un 17–18 % de NOx en los 100 m de los paraderos principales.

Cifras completas, incertidumbres y supuestos en el sitio y en la metodología.

## Limitaciones principales

Velocidades ±15 %. La ficha del VLM es aproximada para marca y año. Emisiones con factores Tier 2 promedio, solo de escape.
La dispersión usa escenarios meteorológicos supuestos, sin química NO→NO₂ ni cañón urbano.
Ver la sección de limitaciones de la metodología.

## Créditos y citas

- Factores de emisión: EMEP/EEA *Air pollutant emission inventory guidebook 2023* (actualización 2024), 1.A.3.b.i-iv Road transport, Tier 2.
- Flota del SITP: TransMilenio S.A., *Flota vinculada del SITP*, datosabiertos.bogota.gov.co (CC-BY-4.0).
- Detección: Ultralytics YOLO11, RF-DETR (Roboflow). Seguimiento: BoT-SORT.
