# Metodología: conteo, cinemática, flota y emisiones del tráfico a partir de video (Bogotá, 8-sep-2023)

**Proyecto:** Tráfico y emisiones (grupo SinergIA, Universidad de los Andes), en colaboración con el grupo de calidad del aire que hizo las mediciones de contaminantes.
**Versión del documento:** 16-dic-2026. **Corrida vigente:** `runs/20230908_v2`. **Reprocesamiento con detector en conjunto:** `runs/20230908_v3` (en curso).
**Estado:** documento de trabajo, pensado para convertirse en la sección de Métodos del artículo y en su material suplementario.

**Convenciones**
- Cada cifra lleva su fuente: un archivo del proyecto o la fecha del mensaje de la conversación de trabajo donde se reportó. Las rutas `runs/…`, `scenes/…`, `ref/…` y los scripts `*.py` son relativos a `/opt/vialab/`. Las rutas `resultados/…` son relativas a `/datos/20230908/`.
- **«[actualizar tras recálculo]»** marca cifras que cambian con las decisiones del 16-dic-2026 (normas colombianas, corrección de buses) o con el reprocesamiento v3. **«[actualizar tras prueba v2]»** marca los resultados pendientes de la prueba nocturna del prompt v2. **«[provisional]»** marca resultados que todavía no tienen validación humana.
- Las horas de la conversación de trabajo están en UTC (Bogotá = UTC−5). Las horas del video son hora local de Bogotá, tal como aparecen impresas en la imagen.
- El registro cronológico de decisiones, alternativas y errores está en `REGISTRO_DE_DECISIONES.md`. La transcripción interna de la conversación de trabajo está disponible a solicitud.

---

## 1. Resumen

Desarrollamos un procedimiento semiautomático para extraer, de video de una cámara fija, series de tiempo de tráfico a la resolución de 10 s de las mediciones de contaminantes del aire. Lo aplicamos a 2 h 20 min de video de una vía arterial de Bogotá (8-sep-2023, 07:40–10:00). El procedimiento:

1. detecta y sigue a cada actor vial con YOLO11x y BoT-SORT;
2. lo cuenta al cruzar un juego de tres líneas transversales a la vía, trazadas hacia el punto de fuga lateral de la escena, y une los fragmentos de seguimiento del mismo actor;
3. estima su velocidad con una regla métrica construida con las marcas de carril y una autocalibración de perspectiva;
4. refina su clase con un modelo de visión y lenguaje local (qwen3.8:27b), con revisión humana obligatoria de los casos borde;
5. le asigna una ficha técnica estimada (tipo, combustible, rango de año, norma) y factores de emisión EMEP/EEA 2023 Tier 2;
6. agrega todo en series de 10 s, 1 min y 5 min de flujo, densidad, velocidad y "fuerza de fuente" de emisión (g/km/s).

La robustez del conteo se evalúa con un segundo juego independiente de tres líneas (doble validación), con verificación vehículo a vehículo de los actores que solo detecta uno de los juegos, con una comparación de cinco detectores sobre 308 cuadros y con un estudio de conteo humano supervisado (diseñado, sin datos todavía).

Con el juego de líneas principal se cuentan **7.498 actores** en la mañana (`runs/20230908_v2/analysis/actores.parquet`). El conteo combinado de los dos juegos, sin duplicados, da **7.850** (`runs/20230908_v2/cruce_AB/resumen_estado_ab.csv`). La diferencia se concentra en las motos (+11,7 %). Buses y camiones son el 14 % del tráfico pero aportan el 86,6 % del NOx y el 72,7 % del PM2.5 de escape estimados; solo los buses, el 67,8 % del NOx. Es el escenario central: normas colombianas "probables" y buses del SITP con la mezcla de la flota oficial vinculada (`runs/20230908_v2/analysis/emisiones_sensibilidad_normas.csv`, 16-dic-2026).

---

## 2. Contexto y pregunta de investigación

El grupo de calidad del aire midió varios contaminantes con alta resolución temporal (10 s) en puntos de vía de Bogotá, y grabó video del tráfico durante los periodos de observación. En su correo inicial (reenviado al grupo SinergIA el 21-oct-2026) plantean:

- **Objetivo:** obtener conteos clasificados por tipo de vehículo en la misma escala de 10 s para buscar correlaciones con las concentraciones. Agregar en ventanas de 5 minutos, según su experiencia, "no muestra mayor cosa".
- **Retos que anticipan:**
  - La escena cambia entre días de medición, porque la cámara se ubica en puntos distintos.
  - En días de congestión el flujo puede ser bajo con densidad muy alta. Debería tener un efecto medible en las concentraciones.

**Pregunta operativa de este trabajo:** ¿se pueden producir, de forma reproducible y con error cuantificado, series de 10 s de flujo por tipo de actor, densidad, velocidad, cinemática y emisión estimada, aptas para correlacionarse (con desfase) con las mediciones de contaminantes?

**Alcance del día analizado.** El 8-sep-2023 no hubo congestión fuerte. Como máximo hubo unos 3 vehículos a la vez en la zona de medición (conversación, 21-oct 22:42), así que este día sirve como línea base. El caso de "poco flujo y mucha densidad" tendrá que estudiarse en otro día de medición.

**Requisitos fijados con el usuario.** Identificar personas, tipos de vehículo, bicicletas, motos de combustión y eléctricas, patinetas y otros actores; medir velocidad; ofrecer un visor con time-lapse y granularidad configurable; y documentar todas las decisiones (16-dic-2026).

---

## 3. Datos

### 3.1 Video

| Atributo | Valor | Fuente |
|---|---|---|
| Archivos | 28 videos de 5 min, `HH.MM.SS-HH.MM.SS[…].mp4` | carpeta `/datos/20230908/` |
| Fecha y horario | 8-sep-2023, 07:40:00–10:00:00 (2 h 20 min) | nombres de archivo e impresión en la imagen |
| Resolución y cadencia | 1280 × 720 px, 20 cuadros/s | `track.py` (fps leído del contenedor), `scenes/20230908_v2.json` (`fps`) |
| Cámara | fija, elevada, mirando a lo largo de la vía | inspección visual |
| Cuadros | ≈ 168.000 en total (≈ 5.997–5.999 por archivo) | `runs/20230908_v3/track.log`; conversación, 4-nov |

**Hora de cada cuadro:** hora de inicio del nombre del archivo + número de cuadro / fps (`track.py`, función `start_time`). Algunos archivos traen unos cuadros de menos que 6.000. Por eso, al concatenar los videos anotados, el video del visor se adelantaba hasta 3,3 s al final del día: duraba 8.396,65 s en vez de 8.400 s. Se corrigió forzando que cada segmento renderizado dure exactamente 5 min. Los datos nunca se afectaron, porque cada cuadro lleva su hora absoluta (ver el Registro, 21-oct).

**Supuesto pendiente de verificar:** el segundo 0 de cada archivo coincide con la hora de su nombre. El tablero `/admin` mide el desfase mediano entre los clics de los evaluadores y los cruces del modelo, y servirá para comprobarlo con los primeros conteos reales.

### 3.2 Escena

Es una vía arterial con tres franjas separadas por dos separadores, numeradas desde la cámara hacia el fondo (`scenes/20230908_v2.json`, `separators`):

- **Calzada cercana:** el tráfico va hacia la cámara. Tiene tres carriles y un paradero con bahía achurada.
- **Ciclorruta central:** es bidireccional y está separada por bolardos y un separador elevado.
- **Calzada lejana:** el tráfico se aleja de la cámara. Tiene tres carriles y un paradero.

También se ven un andén peatonal a la izquierda y, al fondo, dos paraderos más y una intersección semaforizada (ver E4).

**Tipo de vía:** no es una troncal de TransMilenio. No apareció ningún bus articulado troncal real (`runs/20230908_v2/buses/taxonomia.json`; informe del clasificador de buses, 16-dic).

### 3.3 Privacidad y ética

- **Qué se conserva:** solo conteos, trayectorias anónimas (cajas por cuadro) y recortes de vehículos.
- **Placas:** no se leen ni se transcriben. El prompt de la ficha técnica lo prohíbe explícitamente (`vehicle_attrs.py`: "NO leas ni transcribas la placa").
- **Números internos de buses:** leer el número interno o el código de ruta de un bus para identificar su modelo exacto queda como opción futura y requiere permiso explícito.
- **Recortes:** los recortes de personas (peatones, conductores) forman parte del conjunto de entrenamiento interno (`resultados/dataset_bogota_20230908/`) y no se publican en el sitio.
- **Evaluadores humanos:** sus conteos se identifican con un seudónimo ("Evaluador 1–3").

### 3.4 Datos externos

| Dato | Uso | Estado |
|---|---|---|
| Guía EMEP/EEA 2023 (upd. 2024), cap. 1.A.3.b.i-iv, Tier 2, tablas 3-17 a 3-26 (COPERT 5.8). [PDF](https://copert.emisia.com/wp-content/uploads/2024/07/1.A.3.b.i-iv-Road-transport-2024.pdf) | factores de emisión | en uso (`ref/factores_emision_eea2023.json`) |
| Normas de emisión de Colombia: Res. 910/2008, Res. 1111/2013, Ley 1972/2019, Res. 762/2022 | año de modelo → norma | en uso desde el 16-dic-2026 (`ref/priors_bogota.json`, `c_normas_colombia`) |
| Investigación del parque automotor de Bogotá (56 fuentes) | priors de flota, catálogo de buses, taxis | `resultados/investigacion/parque_automotor_bogota.md` |
| Flota vinculada del SITP (TransMilenio), cortes de junio y noviembre de 2023: dataset `flota-vinculada-del-sitp` de datosabiertos.bogota.gov.co, licencia CC-BY-4.0. Archivos en `vialab/datos_externos/flota_sitp_tm/`, sin matrículas | mezcla de tipo, combustible y norma de los buses del SITP por servicio | en uso desde el 16-dic-2026 (`emisiones.py --buses flota`) |
| Informe 87 de TransMilenio (ago-2023) | flota por norma y edad | no disponible: el PDF responde 404. Lo reemplaza la flota vinculada |
| Parque automotor RUNT (datos.gov.co `vsbi-pju6`) | priors de marca, línea y modelo | no descargado: el portal exige iniciar sesión. Queda pendiente de que el usuario dé acceso |
| Aforos de la SDM ("Conteo Vehículos CGT") | composición del tráfico | no descargado: el portal CKAN ya no lista ese dataset (la organización SDM solo publica 5) |
| Mediciones de contaminantes a 10 s del 8-sep-2023 | variable respuesta | **no recibidas todavía** |

---

## 4. Infraestructura y entornos

| Recurso | Uso | Detalle |
|---|---|---|
| Estación local, GPU NVIDIA RTX 5090 (32 GB) | detección, seguimiento, render, entrenamiento, benchmark | Python 3.12.3; PyTorch 2.11.0+cu128; Ultralytics 8.4.183; OpenCV 5.0.0; pandas 3.0.6; NumPy 2.5.2; scikit-learn 1.10.0; supervision 0.31.1 (entorno `.venv`) |
| Entorno `.venv_rf` | RF-DETR Large | PyTorch 2.11.0+cu128; transformers 5.22.1; supervision 0.31.4 |
| Entorno `.venv_la` | NVIDIA LocateAnything-3B | PyTorch 2.11.0+cu128; transformers 4.57.1 |
| Equipo "Atom" (NVIDIA GB10, 128 GB de memoria unificada), red local | modelo de visión y lenguaje (VLM) | Ollama, modelo `qwen3.8:27b` (~18 GB, con visión). El equipo es compartido con otros servicios: ver salvaguardas abajo |
| ffmpeg 6.1.1 | concatenación y codificación de videos | `-movflags +faststart` para reproducción web |
| Servidor web propio (`serve.py`) | visores, revisión humana, conteo manual | soporta peticiones *Range* (saltar en videos de 2 h) y modo `--readonly`. Producción: https://sinergiavialab.cuadreb.com |

**Salvaguardas en el equipo Atom** (adoptadas después del incidente del 21-oct, ver el Registro):
- Antes de cargar un modelo se revisa la memoria libre.
- Un vigilante detiene los procesos propios si la memoria libre baja de ~8 GB.
- Los servicios ajenos no se reinician.
- Se usan entre 2 y 4 hilos de inferencia concurrentes.

---

## 5. Visión general del procedimiento

El sitio de descargas (`docs_datos.py`) resume el núcleo del procedimiento en nueve pasos (P1–P9). Después se agregaron extensiones (E1–E7).

| Paso | Nombre | Script(s) | Salida principal |
|---|---|---|---|
| P1 | Video y reloj | — | hora absoluta por cuadro |
| P2 | Detección y seguimiento | `track.py`, `botsort_vial.yaml` | `runs/20230908_v2/tracks/<video>.parquet`, `crops/` |
| P3 | Escena, líneas de conteo, validación multilínea | `scenes/20230908_v2.json`, `analyze.py` | `analysis/actores.parquet`, `serie_{10s,1min,5min}.csv` |
| P4 | Velocidad y cinemática | `analyze.py` (`Ruler`), `calib_ruler.py`, `kinematics.py` | `vel_kmh`, `cinematica_1s.parquet`, `cinematica.parquet` |
| P5 | Clase fina con VLM | `classify_vlm.py`, `remap_vlm.py` | `runs/20230908_v2/vlm/*.jsonl` |
| P6 | Revisión humana de casos borde | `export_review.py`, `hub/revision.html`, `serve.py` | `resultados/hub/revision/validaciones.json` |
| P7 | Ficha técnica por vehículo | `extract_crops.py`, `vehicle_attrs.py` | `runs/20230908_v2/ficha/*.jsonl` |
| P8 | Factores y series de emisión | `parse_eea.py`, `build_factores.py`, `emisiones.py` | `ref/factores_emision_eea2023.json`, `analysis/emisiones_*.csv` |
| P9 | Doble validación con un juego B de líneas | `analyze.py --tag B`, `cross_validate.py`, `verify_new.py`, `build_ab.py` | `runs/20230908_v2/cruce_AB/` |
| E1 | Comparación de detectores | `bench_yolo.py`, `bench_rf.py`, `bench_la.py`, `bench_eval.py` | `bench/comparacion.csv` |
| E2 | Detector en conjunto y reprocesamiento (v3) | `ens_*.py`, `track_ens.py` | `runs/20230908_v3/` (en curso) |
| E3 | Conteo humano supervisado | `eval_metrics.py`, `site/evaluacion/`, `site/admin/` | `config/asignaciones.json`, `resultados/evaluacion/` |
| E4 | Paradas de buses | `paradas.py` | `analysis/paradas_*.csv` |
| E5 | Sentidos, carriles y contravías | `sentidos.py` | `analysis/sentidos_*` |
| E6 | Clasificador de buses por librea y forma | `buses_*.py` | `runs/20230908_v2/buses/` |
| E7 | Priors del parque automotor y prompt v2 | investigación; `ref/priors_bogota.json` | informe e insumos de la prueba nocturna |

Los visores (Hub 1 de conteo y video, Hub 2.0 de flota y emisiones, Líneas A/B, Paradas, Sentidos, Buses, Comparar detectores, Datos y Descargas) se generan con `export_hub.py`, `export_hub2.py`, `build_ab.py`, `render*.py`, `export_datos.py` y `docs_datos.py`.

---

## 6. P2. Detección y seguimiento

### 6.1 Configuración vigente (corrida v2)

- **Detector:** YOLO11x con pesos COCO de Ultralytics, `imgsz=1280`, confianza mínima `conf=0.2` y media precisión (`half=True`) (`track.py`). Clases COCO conservadas:
  - persona (0), bicicleta (1), carro (2), moto (3), bus (5) y camión (7);
  - se descartan las demás.
- **Seguimiento:** BoT-SORT con re-identificación por apariencia (`botsort_vial.yaml`), usando las características del propio detector (`model: auto`). Parámetros:

| Parámetro | Valor | Por qué |
|---|---|---|
| `track_high_thresh` / `track_low_thresh` | 0,3 / 0,1 | asociación en dos etapas (como ByteTrack) |
| `new_track_thresh` | 0,35 | evita abrir tracks con detecciones débiles |
| `track_buffer` | 100 cuadros = 5 s | recupera actores tapados por buses |
| `match_thresh` | 0,8 | — |
| `gmc_method` | none | la cámara es fija y no requiere compensar movimiento |
| `proximity_thresh` / `appearance_thresh` | 0,5 / 0,25 | — |
| `with_reid` | True | menos cortes de ID |

- **Ejecución:** 5 procesos en paralelo en la RTX 5090, a ~60 cuadros/s por proceso (conversación, 21-oct 21:20).
- **Sin máscara:** la corrida v2 se lanzó sin `--scene`, así que YOLO ve la imagen completa. La zona de recolección se aplica después, en el análisis (§7.3).
- **Recortes:** de cada track de 8 o más cuadros se guarda el mejor recorte, el que maximiza área × confianza, con un margen del 15 % (`MIN_FRAMES_CROP = 8`).

### 6.2 Evolución y alternativas descartadas

1. **v1 (21-oct):** YOLO11x con ByteTrack (`bytetrack_vial.yaml`, `track_buffer` 60 = 3 s), 4 procesos en paralelo. Problemas encontrados:
   - cortes de ID, sobre todo en motos tapadas por buses;
   - peatones inflados (~2.500 "apariciones" en 1 h) por los cortes de seguimiento.
2. **Máscara gris fuera de la zona (descartada):** se probó pintar de gris (valor 114) todo lo que queda fuera de la zona antes de pasar el cuadro a YOLO.
   - **Efecto:** empeoró la detección. Un bus bajó de 0,90 a 0,40 de confianza y desaparecieron motos.
   - **Decisión:** pasar la imagen completa a YOLO y filtrar después por el punto de apoyo. El código conserva la opción `--scene` por trazabilidad, pero la corrida vigente no la usa.
3. **BoT-SORT con ReID y 5 s de tolerancia:** en el clip de prueba de 30 s los tracks bajaron de 209 a 60 (conversación, 21-oct 21:55).
4. **Modelos más recientes y detección en mosaico:** ver E1 y E2.

---

## 7. P3. Geometría de la escena y conteo

### 7.1 Líneas transversales y punto de fuga lateral

El conteo se hace en líneas **transversales a la vía en el plano del suelo**. En perspectiva, esas líneas no son paralelas en la imagen.

**Criterio geométrico** (definido con el usuario el 21-oct, ver el Registro):
- Las rectas paralelas a la vía (bordes, marcas de carril, bolardos) convergen en un punto de fuga sobre el horizonte, al fondo a la izquierda.
- Las rectas perpendiculares a la vía convergen en un **segundo punto de fuga**, también sobre el horizonte pero fuera de la imagen a la derecha: VP2 ≈ (1430, 188) px. El horizonte está en y ≈ 188 px (`scenes/20230908_v2.json`: `vp_transversal`, `horizonte_y`).
- Toda línea de conteo es una recta que apunta a VP2.

**Corroboración:**
- La línea trazada a mano por el usuario (la "línea roja") cae casi exactamente sobre la transversal teórica que pasa por ese punto.
- También coincide con una marca transversal real: el cierre naranja de la bahía del paradero.

**Por qué se descartaron las primeras propuestas:** se habían trazado "a ojo" con pendiente ≈ −0,6. Eran oblicuas respecto a la vía, así que cada carril cruzaba la línea en un punto distinto a lo largo de la vía. Eso desfasa el conteo entre carriles y empeora la sincronización con los datos de 10 s.

### 7.2 Juego A: tres líneas

Las líneas se ordenan desde el fondo hacia la cámara (`gates`, `gate_order`):

| Línea | Extremos en la imagen (px) | Origen |
|---|---|---|
| `lejana` (F2) | (0, 570) – (1280, 228); pasa por (300, 490) | elegida entre cuatro candidatas por cobertura (ver abajo) |
| `principal` | (225, 628) – (1160, 293) | línea roja del usuario |
| `secundaria` | (560, 720) – (1280, 280) | transversal cercana, para recuperar oclusiones |

**Selección de la línea lejana** (21-oct 22:06). Se tomaron los 6.927 actores (sin peatones ni conductores) que cruzan la línea principal en el día completo (corrida v1). Para cada candidata se midió qué fracción también la cruza:

| Candidata | Pasa por | Cobertura total | Cercana | Ciclorruta | Lejana |
|---|---|---|---|---|---|
| F1 | (300, 560) | 98,2 % | 98,2 % | 98,5 % | 98,1 % |
| **F2 (elegida)** | (300, 490) | **95,8 %** | 94,5 % | 95,5 % | 96,6 % |
| F3 | (270, 420) | 92,4 % | 89,0 % | 91,9 % | 94,8 % |
| F4 | (245, 360) | 86,5 % | 80,2 % | 84,6 % | 91,2 % |

F2 queda bastante más lejos que la línea principal y conserva ~96 % de cobertura. F4 pierde 1 de cada 5 actores en la calzada cercana, que es la de mayor flujo.

**Comparación previa de una y dos líneas** (corrida v1, día completo, 21-oct 21:48). Esta tabla motivó el diseño multilínea:

| Opción | Cruces | Dobles sospechosos* | Cruces frágiles** | Motos |
|---|---|---|---|---|
| L1, línea media de entonces | 6.969 | 329 | 11 % | 1.527 |
| L2, cercana | 6.511 | 182 | 40 % | 1.234 |
| L3, doble (unión simple) | 7.462 | n/d | 15 % | 1.762 |
| L4, por franja | 6.914 | n/d | 17 % | 1.526 |

\* Mismo tipo y franja, a menos de 1 s y menos de 30 px.
\** El track tiene menos de 10 cuadros antes o después de la línea. En L2 la cifra se infla porque la línea queda junto al borde de la imagen.

**Lectura:** 951 actores cruzaron solo L1 y 493 solo L2. Eso muestra oclusiones y cambios de ID. Además, la unión simple de dos líneas sobrecuenta, porque un actor que cambia de ID entre ellas se cuenta dos veces. Por eso hacía falta unir fragmentos (§7.4).

### 7.3 Zona de recolección, zona de medición y franjas

- **Zona de recolección (`roi`):** es el polígono bajo la transversal que pasa por (215, 300), más allá de la línea lejana, para que el seguimiento empiece antes de la primera línea. Una detección cuenta si su **punto de apoyo** (centro inferior de la caja) cae dentro.
  - Antes la zona llegaba solo hasta la transversal por (300, 420). Se amplió a pedido del usuario para dejar "más campo de recolección" a los vehículos que vienen entrando (21-oct 22:08).
- **Zona de medición (`zona_medicion`):** va de la línea lejana hacia la cámara. Ahí se mide la densidad.
- **Franja de cada detección:** depende de cuántos separadores quedan por debajo de su punto de apoyo. Los separadores son dos polilíneas (`bolardos`, `separador_elevado`).
- **Horizonte (y ≈ 188):** todo lo que está por encima se descarta.

### 7.4 Unión de fragmentos y niveles de validación por actor

Se implementa en `analyze.py` (`merge_fragments`, `validate`).

1. **Cruces:** para cada track se calcula la hora del primer cruce de cada línea, `t_lejana`, `t_principal` y `t_secundaria` (cambio de signo del punto de apoyo respecto a la recta).
2. **Retardo típico de cada línea respecto a la principal:** es la mediana de `t_g − t_principal` en los tracks que cruzan ambas, por franja y sentido. Con eso cada fragmento recibe una hora de referencia `t_ref` en la línea principal.
3. **Unión:** dos fragmentos se unen en un actor si cumplen todo lo siguiente:
   - mismo video, franja, sentido y grupo de clase;
   - no comparten líneas;
   - `|Δt_ref|` ≤ tolerancia;
   - no coexisten más de 1 s, es decir, el ID viejo muere y nace el nuevo.

   La tolerancia es `max(0,6 s; 3 × mediana de la dispersión de t_ref)`. El representante del grupo es el fragmento con más cuadros.
4. **Nivel de validación por actor:**
   - `validado_3_lineas`: cruza las tres líneas en el orden coherente con su sentido. Para quien va hacia la cámara el orden es lejana → principal → secundaria; para quien se aleja, el inverso.
   - `3_lineas_orden_dudoso`
   - `2_lineas`
   - `recuperado_1_linea`: estaba tapado en las otras dos.
5. **Actor contable:** no es conductor ni peatón, tiene `t_cruce` (= `t_ref`) y no fue absorbido por otro fragmento. Las series usan `t_cruce`, la hora del evento referida a la línea principal.
6. **Tiempos de viaje por tramo** (lejana→principal, principal→secundaria): se guardan por actor como indicador de cola.

**Error corregido durante el desarrollo:** la primera versión daba 35 % de actores con "orden dudoso". La causa era que el sentido de marcha no se estaba asignando y los actores que vienen hacia la cámara se evaluaban como si se alejaran. Después de corregirlo bajó a 0,2 % (21-oct 22:10).

**Resultado vigente** (`actores.parquet`, 7.498 actores contables):

| Nivel | Actores | % |
|---|---|---|
| Validado en 3 líneas | 6.277 | 83,7 |
| 2 líneas | 547 | 7,3 |
| Recuperado con 1 línea | 663 | 8,8 |
| 3 líneas, orden dudoso | 11 | 0,15 |

- Se unieron 71 fragmentos.
- Por tipo, con 10 de los 28 videos (21-oct 22:10), el % validado en 3 líneas fue: carros 96,5; buses 89; bicicletas 83; camiones 66; motos 61. Las motos zigzaguean y se tapan entre carros.

### 7.5 Conductores, peatones y densidad

- **Conductores:** una persona cuya caja cae casi entera sobre una moto o bicicleta en al menos el 40 % de sus cuadros se marca como conductor (`mark_riders`). No se cuenta como peatón.
- **Peatones:** se cuentan solo los tracks de 20 cuadros (1 s) o más. Son **apariciones**, no personas únicas.
- **Densidad:** en cada cuadro se cuentan los vehículos (carro, moto, bus, camión, bicicleta) presentes en la zona de medición, por calzada. Luego se promedian por intervalo; un cuadro vacío vale 0. Es densidad en vehículos presentes y no se ha convertido a veh/km [actualizar si se reporta en veh/km].

---

## 8. P4. Velocidad y cinemática

### 8.1 Regla métrica por calzada

Para cada calzada se ajusta una regla unidimensional `s = (a·t + b) / (c·t + 1)`, la homografía 1D de una recta del suelo (clase `Ruler` de `analyze.py`):
- `t` es la coordenada de imagen a lo largo de una línea de carril.
- `s` está en metros.
- El ajuste usa los inicios de los segmentos de la línea discontinua (`dash_starts`) y su periodo en metros (`dash_period_m`).

Cada punto de apoyo se proyecta sobre la línea de carril **siguiendo la transversal que apunta a VP2**, no la perpendicular de la imagen. Así, todos los carriles de una misma sección transversal reciben la misma coordenada `s`.

**Periodo de las marcas.** No había medidas de campo. El periodo se calibró con la distancia entre ejes de vehículos identificables (`scenes/20230908_v2.json`, campos `_calibracion`):

| Calzada | Referencia | Escala local | Periodo adoptado |
|---|---|---|---|
| Cercana | Toyota Fortuner, 2,75 m entre ejes | ~47 px/m junto a la línea | 1,9 m (segmento ~1 m + espacio ~0,9 m) |
| Central | Hyundai Atos, 2,38 m entre ejes | ~34 px/m en la calzada lejana → ~40 px/m en la línea central | 3,0 m |
| Lejana | sin marcas propias visibles | usa la regla de la central | se estima que subestima ~10 % |

- **Zona confiable** (`speed_zone_x`): x ∈ [560, 1280] en la cercana, [700, 1280] en la central y [750, 1280] en la lejana.
- **Velocidad de un actor:** pendiente de la regresión lineal `s(t)` dentro de esa zona, con al menos 10 cuadros y 0,5 s de recorrido, en km/h.
- **Incertidumbre:** se estima en **±15 %**, por la escala derivada de la distancia entre ejes. Para bajarla habría que medir las marcas en campo o con ortofoto.

### 8.2 Autocalibración de perspectiva (corrección del sesgo de aceleración)

**Problema detectado (22-oct):** con `c` ajustado solo a las pocas marcas de un tramo corto, un vehículo a velocidad constante parecía acelerar o frenar según su sentido. Los carros de la calzada cercana salían "frenando" a −3,6 m/s² de mediana.

**Corrección** (`calib_ruler.py`):
- Se elige el término de perspectiva `c` de modo que la **aceleración mediana de carros y motos validados en 3 líneas** sea ~0. Los buses se excluyen porque frenan en el paradero.
- `a` y `b` se reajustan a las marcas medidas para no mover la escala donde sí hay referencia.
- El resultado se guarda como `c_fijo` en la escena:
  - **Cercana:** `c` pasa de 6,775e-4 a 7,746e-5 y la mediana de aceleración, de −3,59 a −0,08 m/s².
  - **Lejana:** `c` pasa de 2,911e-4 a 1,786e-4 y la mediana, de +0,76 a +0,07 m/s².

**Supuesto:** en flujo libre, la aceleración media de carros y motos es nula en el tramo observado.

**Verificación de coherencia:** los buses frenan al llegar al paradero (−1,6 m/s²) y aceleran al salir (+2,4 m/s²) (conversación, 22-oct). Las motos conservan un sesgo de signo opuesto entre calzadas, así que su aceleración individual es solo indicativa. La escena previa a la autocalibración se guardó como `scenes/20230908_v2.antes_calib.json`.

### 8.3 Cinemática, VSP y modos de operación MOVES

Se calcula en `kinematics.py`, para cada actor contable con al menos 1 s en la zona calibrada:

1. **Posición:** `s(t)` en metros.
2. **Ajuste:** movimiento uniformemente acelerado en la ventana de paso (2–5 s), `s = s0 + v0·t + a·t²/2`, con rechazo iterativo de atípicos (|residuo| < 2,5 σ).
3. **Remuestreo a 1 Hz:** velocidad no negativa y aceleración constante en la ventana, acotada a ±4 m/s² (`A_MAX`), que es la cota física para tráfico urbano.
4. **VSP de livianos** (Jiménez-Palacios, 1999), con pendiente 0: `VSP = v·(1,1·a + 0,132) + 0,000302·v³` (kW/t).
5. **Buses y camiones:** potencia de tracción escalada de MOVES (STP), `(A·v + B·v² + C·v³ + m·v·a)/f`:
   - bus: A = 1,0944, B = 0, C = 0,003587, m = 16,556 t, f = 17,1;
   - camión: A = 1,0, B = 0, C = 0,0030, m = 12,0 t, f = 17,1.

   Se reportan en la misma columna, marcados con `vsp_formula`.
6. **Modo de operación MOVES (opMode)** por velocidad, VSP y aceleración:
   - 0 = frenado (a ≤ −2 mph/s);
   - 1 = ralentí (v < 1 mph);
   - 11–16 = 1–25 mph; 21–30 = 25–50 mph; 33–40 = más de 50 mph.

**Salidas:** `analysis/cinematica_1s.parquet` (actor × segundo) y `cinematica.parquet` (resumen por actor).

**Limitación:** las ventanas son cortas (2–5 s), así que la aceleración individual es indicativa. Las distribuciones por clase son más robustas. **Los factores Tier 2 vigentes no usan la cinemática** (§12.7).

### 8.4 Resultados de velocidad (vigentes)

Cálculo sobre `actores.parquet` del 16-dic-2026. Hay 5.839 de 6.533 vehículos motorizados contables con velocidad.

| Indicador (motorizados) | Valor |
|---|---|
| Mediana | 32,3 km/h |
| Percentil 85 | 40,4 km/h |
| % sobre 50 km/h | 1,2 % |
| % bajo 10 km/h | 4,5 % |

| Mediana (km/h) | Cercana (hacia la cámara) | Lejana (alejándose) |
|---|---|---|
| Carros | 31,2 | 32,9 |
| Motos | 35,5 | 37,6 |
| Buses | 15,4 | 26,0 |
| Camiones | 28,1 | 31,0 |

- Las bicicletas en la ciclorruta van a una mediana de 21,4 km/h.
- Los buses de la calzada cercana son lentos porque frenan en el paradero.
- Cifras sujetas a ±15 %.

---

## 9. P5. Clase fina con un modelo de visión y lenguaje (VLM)

**Motivación:** COCO no distingue moto eléctrica de moto de combustión, patineta eléctrica, bicicleta eléctrica, bicitaxi ni tipo de bus.

**Modelo y parámetros:**
- **Modelo:** `qwen3.8:27b`, servido por Ollama en el equipo Atom (`classify_vlm.py`).
- **Llamada:** `temperature 0`, `num_ctx 3072`, `num_predict 160`, `think false`, salida `format: json`.
- **Imagen:** un recorte por actor, con el lado mayor reducido a 448 px.
- **Paralelismo:** se reparte entre los servidores que se indiquen (`--endpoints url=hilos`). En la práctica todo corrió en el Atom. La descarga del modelo a la 5090 quedó pendiente de autorización y no se hizo.

**Candidatos, en orden de prioridad:**
1. motos y bicicletas que cruzan una línea;
2. personas que no son conductores y se mueven a más de 8 km/h (posibles patinetas o bicicletas no detectadas);
3. opcionalmente carros, buses y camiones (`--vehiculos`).

**Salida:** JSON con `clase` (17 clases: peatón, ciclista, bicicleta_electrica, patineta_electrica, patineta_o_skate, moto_combustion, moto_electrica, carro_particular, taxi, camioneta_suv, bus_sitp, bus_transmilenio, buseta_o_microbus, camion, bicitaxi_o_carga, vendedor_o_carreta, otro), `motor`, `marca`, `modelo`, `tipo_carroceria`, `confianza` y una `razon` de 12 palabras como máximo.

**Pistas del prompt:** moto eléctrica = sin tubo de escape ni tanque, motor en el cubo de la rueda; patineta = persona de pie sobre una plataforma con manubrio vertical.

**Uso en el conteo:** la clase del VLM reemplaza la de YOLO si `confianza ≥ 0,5` (`--vlm-min-conf`).

**Traslado entre corridas:** las clasificaciones de la corrida v1 se trasladaron a los IDs de v2 (`remap_vlm.py`). Cada recorte viejo se asigna al track nuevo con mayor IoU (≥ 0,5) en el mismo cuadro: 1.170 de 1.186 (21-oct 22:28).

**Totales:** 2.845 actores con clase fina (21-oct 23:54).

**Hallazgos:**
- La marca de las motos salió "desconocida" en el 100 % de los casos: a esta resolución no es una variable confiable.
- El modelo sobredetecta motos eléctricas (§10).

---

## 10. P6. Revisión humana de casos borde y reglas derivadas

### 10.1 Protocolo

Una página de revisión (`resultados/hub/revision.html`) muestra solo los casos borde: patinetas, motos eléctricas, bicicletas eléctricas, bicitaxis y "otros". Para cada actor presenta:
- el recorte y el cuadro completo con la caja marcada;
- la hora, la franja, la velocidad y el nivel de validación por líneas;
- la clase, la confianza y la razón que dio el VLM.

**Opciones del revisor:**
- **✓ Correcto**, **✗ Incorrecto** (con la clase real) o **No sé**.
- Un botón de un clic **"Moto combustión"**, agregado a pedido del usuario porque era la corrección más frecuente.

Cada decisión se guarda en `resultados/hub/revision/validaciones.json` y **tiene prioridad sobre la IA** en `analyze.py` y `emisiones.py`.

**Revisión completa (22-oct, un revisor: el usuario):** 443 decisiones, de ellas 149 correctas, 293 incorrectas y 1 "no sé" (`validaciones.json`).

### 10.2 Resultados de la revisión

| La IA propuso | Confirmados por la persona | Fuente |
|---|---|---|
| Moto eléctrica | **20 de 251 (~8 %)**; 231 eran de combustión | memoria del proyecto `ia-sobredetecta-motos-electricas.md` |
| Patineta eléctrica | 81 de 85 | ídem |
| Bicicleta eléctrica | 38 de 67 (24 eran bicicletas normales) | ídem |
| Bicitaxi | 12 de 37 (21 eran motos) | ídem |

En la muestra parcial del 22-oct 21:19 la tasa de acierto fue similar: 6 de 31 motos eléctricas.

**Nota de consistencia** [verificar]: el conteo final de `actores.parquet` tiene 41 `bicicleta_electrica` y 15 `bicitaxi_o_carga`, y el conjunto de datos reporta 40 y 15 etiquetas "oro". Las pequeñas diferencias con la tabla se deben a actores corregidos hacia esas clases o fusionados en el conteo. Conviene conciliarlas antes de publicar.

### 10.3 Regla de motos eléctricas (decisión del 22-oct)

**Una moto solo cuenta como eléctrica si una persona lo confirmó.** Las demás "eléctricas" de la IA pasan a combustión y quedan marcadas (`electrica_no_confirmada`). La regla se aplica:
- en el conteo (`analyze.py`);
- en las emisiones (`emisiones.py`, también cuando la ficha técnica dice "eléctrica");
- y se conserva en la memoria del proyecto para futuros días de medición.

**Razón:** aceptar las eléctricas de la IA habría inflado la micromovilidad eléctrica y bajado artificialmente las emisiones. La investigación del parque automotor es coherente con esto: las motos eléctricas fueron el 0,33 % de las ventas de 2022, y para el tráfico se propone un prior de ~0,5 % (estimación).

**Decisión análoga:** los 46 buses "eléctrico candidato" del clasificador de buses no se aceptan sin confirmación humana (E6).

### 10.4 Conjunto de datos de Bogotá

`resultados/dataset_bogota_20230908/` (1,6 GB, 22-oct) contiene:
- 27.213 recortes de 21.497 actores, en carpetas por clase;
- `etiquetas.csv`, con la fuente de cada etiqueta: **oro** = revisión humana (442 actores), **plata** = IA, **bronce** = solo YOLO;
- 4.200 cuadros completos (uno cada 2 s) con cajas en formato YOLO;
- la máscara de la zona y los metadatos.

**Recomendaciones para entrenar con él:**
- Dividir por video (bloques de 5 min) y no por imagen: los recortes consecutivos son casi idénticos.
- Enmascarar el fondo.
- Juntar más días para las clases raras.

---

## 11. P7. Ficha técnica por vehículo

**Modelo y parámetros:**
- **Modelo:** el mismo VLM, `qwen3.8:27b` (`vehicle_attrs.py`).
- **Recortes:** dos recortes del mismo actor por consulta, con el lado mayor a 384 px. Se extraen con `extract_crops.py`, en momentos distintos de su paso separados al menos 0,5 s, con la caja más grande y buena confianza.
- **Llamada:** `temperature 0`, `num_ctx 3072`, `num_predict 320`, `keep_alive 60m`, 4 hilos.

**Campos estimados**, cada uno con su confianza:
- `tipo` (21 tipos: automóvil, taxi, camioneta_suv, pickup, van_furgon, microbus_buseta, bus_urbano_sitp, bus_articulado_transmilenio, …, camión liviano/mediano/pesado, moto scooter/urbana/alto cilindraje/eléctrica, …);
- `servicio`, `marca`, `modelo`, rango `anio_min`–`anio_max`, `combustible`, `cilindraje_cc` y `norma`.

**Contexto del prompt:**
- la flota típica de taxis, SITP, TransMilenio y motos de Bogotá;
- la prohibición explícita de leer placas.

**Orden de procesamiento:**
1. buses y camiones, por su peso en las emisiones;
2. motos;
3. una muestra de 1.500 carros estratificada por bloques de 10 min (`random_state=0`);
4. el resto de carros.

**Ejecución (22–23-oct):**
- **Primera pasada nocturna:** 2.131 fallos de 6.511 consultas.
  - Unas 1.570 eran respuestas cortadas, porque el límite de 140 tokens truncaba el JSON. Se subió el límite a 320 y se agregó un rescate que conserva los pares clave–valor completos.
  - 557 eran fallos de conexión con el Atom bajo carga.
- **Reintento:** sin errores.
- **Resultado:** 6.533 vehículos motorizados con ficha. 244 (3,7 %) usan factor imputado porque la IA no dio un tipo o una norma utilizable (23-oct 15:06).

**Flota observada según la IA** (23-oct 15:06) [provisional; sin validación humana salvo las motos eléctricas]:
- **Carros:** 1.624 particulares, 1.307 taxis, 708 camionetas SUV, 221 vans y 75 pickups.
- **Buses:** 286 SITP diésel, 46 SITP eléctricos, 222 "TransMilenio" y 31 busetas. La categoría "TransMilenio" está mal asignada; ver §12.4 y E6.
- **Camiones:** 191 livianos, 8 medianos y 16 pesados.
- **Motos:** 1.742 de combustión y 20 eléctricas confirmadas.

**Precisión esperada:**
- **Tipo y combustible:** buena en buses y taxis.
- **Marca y modelo:** aproximados en carros.
- **Año:** es la variable menos precisa, ±3–5 años (`docs_datos.py`).
- **Buses:** el VLM no distingue BYD K9 de Mercedes O-500 (E6).

---

## 12. P8. Factores de emisión y series de emisión

### 12.1 Fuente y extracción

**Fuente:** guía EMEP/EEA 2023 (actualización 2024), capítulo 1.A.3.b.i-iv, método Tier 2, tablas 3-17 a 3-26 (COPERT 5.8). Unidades:
- g/km por tecnología;
- NOx como NO₂ equivalente; NMVOC como THC−CH₄;
- PM2.5 solo de escape.

**Extracción:**
1. El PDF oficial (153 páginas) se convirtió a texto con `pdftotext`.
2. `parse_eea.py` separa los bloques de tecnología de cada tabla (`ref/eea2023_tier2_bloques.json`). En las tablas de PM el valor viene en una línea propia encima de la fila y se asocia a la fila siguiente.
3. `build_factores.py` arma la tabla curada de 19 categorías (`ref/factores_emision_eea2023.json`).

**Categorías:**
- Automóviles: gasolina pequeño y mediano, SUV gasolina, diésel mediano, SUV diésel, híbrido, GNV.
- Livianos de carga: gasolina y diésel.
- Camiones rígidos: 7,5–12 t, 12–14 t y 20–26 t.
- Buses urbanos: GNV, midi diésel ≤ 15 t, estándar 15–18 t, articulado > 18 t, híbrido diésel.
- Motos 4T: < 250 cm³ y 250–750 cm³.

**Verificación:** se compararon varios valores contra el texto original.
- **Error detectado y corregido:** el PM2.5 de los buses Euro IV estaba mal leído por un error de lectura de la tabla (22-oct; ver el Registro).
- **Fila sospechosa sin usar:** camiones de gasolina de más de 3,5 t, con PM = 0.
- **Valores de control:** un bus articulado diésel Euro V queda con NOx 6,26 g/km y PM2.5 0,101 g/km. Un bus estándar diésel Euro V tiene NOx 6,17 g/km y PM2.5 0,0792 g/km.

### 12.2 Asignación de categoría y tecnología

Se implementa en `emisiones.py`.
- La categoría sale del `tipo`, el `combustible` y el `cilindraje` de la ficha.
- **Cero emisiones de escape:** eléctricos confirmados, bicicletas y patinetas.
- **Tecnología:**
  - pesados: Conventional, Euro I–V, Euro VI A/B/C;
  - motos: Conventional, Euro 1–5;
  - livianos: (Improved) Conventional, Euro 1–5, Euro 6 a/b/c.
- Si la categoría no tiene la tecnología exacta, se toma la más cercana.

### 12.3 Año de modelo → norma: cambio del supuesto UE a la normativa colombiana (16-dic-2026)

**Supuesto anterior (22-oct a 16-dic):**
- Se usaba la norma que declaraba el VLM.
- Si no la declaraba, se deducía del año con las fechas de adopción de la Unión Europea (`EU_LDV`, `EU_HDV`, `EU_MOTO`).

Se sabía que ese supuesto **subestima** las emisiones, porque Colombia adoptó cada norma años después. Por ejemplo, un camión de 2018 sale Euro VI con las fechas de la UE, cuando en Colombia sería Euro IV.

**Decisión del 16-dic-2026** (autorizada por el usuario):
1. El nivel Euro se deduce del **año estimado** con la tabla colombiana de `ref/priors_bogota.json` (`c_normas_colombia`). Esa tabla se construyó con la Res. 910/2008, la Res. 1111/2013, la Ley 1972/2019 y la Res. 762/2022.
2. La norma que declara el VLM ya no se usa como primera opción, porque el VLM la infería con calendario europeo. Solo se usa si no hay año.
3. Hay tres escenarios (`emisiones.py --escenario`):
   - **probable** (central): estimación de la tecnología real, porque muchos importados superaban el mínimo;
   - **pesimista:** mínimo legal exigido a vehículos nuevos de ese año;
   - **ue:** el supuesto anterior, solo como sensibilidad.
4. Se usan tablas separadas para livianos de gasolina, livianos diésel, pesados diésel, pesados GNV y motos.

**Excepción, ya implementada para el SITP (16-dic-2026):** los buses del SITP no usan la tabla por año. Reciben el factor esperado de la flota oficial de su servicio (§12.5).

**Resumen de los mínimos legales** (`parque_automotor_bogota.md`, §5):

| Tipo | Mínimo para vehículos nuevos | Instrumento |
|---|---|---|
| Livianos gasolina | Euro 2 desde el modelo 2010; Euro 4 desde ~ago-2023 | Res. 910/2008; Res. 762/2022 |
| Livianos diésel | Euro 4 desde 2013–2015; Euro 6 desde 2023 | Res. 1111/2013; Res. 762/2022 |
| Pesados diésel | Euro II desde 2010; Euro IV desde 2013–2015 (fecha discrepante entre fuentes); Euro VI desde 1-ene-2023 | Res. 910/2008; Res. 1111/2013; Ley 1972/2019 |
| Motos | ≈Euro 1 en 2009–2010; ≈Euro 2 desde 2011; Euro 3 desde 2021 | Res. 910/2008; Ley 1972/2019 |

La tabla "probable" es una estimación del agente de investigación con confianza baja. Por eso se reporta junto con el escenario pesimista.

### 12.4 Corrección de buses rígidos mal clasificados como articulados (16-dic-2026)

Dos análisis independientes encontraron el mismo error en la ficha técnica: el de paradas (E4) y el clasificador de buses (E6). El VLM llamó "TransMilenio articulado" a buses **rígidos**, sin fuelle, de librea roja con frente verde. Eso equivale al ~60 % de los buses rojos. Además, la vía no es troncal y no apareció ningún articulado real.

**Qué son esos buses.** Primero se interpretaron como padrones "duales". Al revisar un recorte (`08.25.00-08.30.00`, track 3728) se concluyó que **no son duales**: son buses **zonales rígidos con la librea nueva de TransMilenio** (rojo con frente verde). Los 222 "zonales rojos" contables se tratan como servicio zonal URBANO [pendiente de confirmación humana].

**Decisión** (autorizada el 16-dic): todo bus con `tipo = bus_articulado_transmilenio` cuya clase del clasificador de buses no sea `tm_troncal_articulado` se reasigna a `bus_urbano_sitp`. Pasa así de "Urban Diesel Buses Articulated > 18 t" a "Standard 15–18 t". Queda marcado `_corregido_articulado` (`emisiones.py`; fuente de clase: `runs/20230908_v2/buses/predicciones.csv`). En el escenario central, además, su factor sale de la flota oficial (§12.5).

### 12.5 Buses del SITP: factor esperado de la flota oficial por servicio (16-dic-2026)

**Problema:** la norma de un bus estimada por el año que propone la IA es poco fiable. El VLM no distingue BYD de Mercedes ni lee el año de un bus, y la flota del SITP tiene una composición conocida y oficial.

**Decisión:**
- Cada bus del SITP recibe el **factor de emisión esperado de su servicio**. El servicio se reconoce por la librea, con el clasificador de buses (`runs/20230908_v2/buses/predicciones.csv`; mapeo `SERVICIO_SITP` en `emisiones.py`). Las clases zonal azul, zonal rojo y zonal amarillo se asignan al servicio URBANO.
- El factor esperado es el promedio de los factores EMEP/EEA ponderado por la **mezcla real de tipo, combustible y norma** de la flota vinculada oficial de TransMilenio, con los cortes de junio y noviembre de 2023 (función `factores_flota`).
  - **Fuente:** datosabiertos.bogota.gov.co, dataset `flota-vinculada-del-sitp`, licencia CC-BY-4.0.
  - **Archivos:** `vialab/datos_externos/flota_sitp_tm/buses-en-operacion-{junio,noviembre}-2023.csv` y `diccionario.xlsx`, sin matrículas.
- **Mapeo de normas:**
  - "(<) A EURO IV" se toma como Euro III, un supuesto conservador;
  - "Euro V con filtro" se toma como Euro V de la EEA, que no tiene una fila propia para el filtro.
- Los buses eléctricos de la flota aportan 0 en escape, en la proporción en que están en la mezcla.
- **Cobertura:** 578 buses usan la mezcla. Los demás (vans, especiales o intermunicipales, no_bus) siguen con su ficha.
- **Opción:** `emisiones.py --buses flota` (por defecto) o `--buses ficha`, que es el método anterior y se conserva para sensibilidad.

**Por qué esta fuente.** El Informe 87 de TransMilenio, propuesto antes, no se pudo obtener: su PDF responde 404. La flota vinculada lo reemplaza y confirma casi exactamente las cifras de la flota zonal que la investigación había extraído del buscador: Euro V 43 %, Euro VI GNC 16,5 % y eléctricos 14,7 %.

**Limitación:** es un factor **esperado**, no el del bus individual. Supone que los buses que pasan por esta vía son una muestra representativa de la flota de su servicio. Los buses eléctricos se identifican solo de forma agregada, y los 46 "eléctrico candidato" del clasificador siguen sin confirmar.

### 12.6 Imputación y series

- **Vehículos sin ficha o sin norma utilizable:** reciben el promedio de los factores de los vehículos con ficha de su misma clase YOLO y calzada. Si no hay, el de su clase. La columna `imputado` los identifica.
- **Intensidad de línea ("fuerza de fuente") por intervalo:** `Q [g/km/s] = Σ_i EF_i [g/km] / Δt [s]`, sumando los vehículos que cruzan la línea principal en el intervalo. Se calcula para NOx, PM2.5, CO, NMVOC y CO₂, en total y por grupo (pesados, carros, motos), en 10 s, 1 min y 5 min (`analysis/emisiones_{10s,1min,5min}.csv` y las variantes `_pesimista` y `_ue`).
- **Emisión por km de vía en la mañana:** suma de los factores de emisión de los vehículos del grupo (`quien_emite.csv`).

### 12.7 Limitaciones de emisiones

- **Tier 2:** son promedios por tecnología. No dependen de la velocidad ni de la aceleración, así que la cinemática (§8.3) todavía no entra en el cálculo.
- **Ralentí en paraderos:** no se modela. Medimos 1.624 s de ralentí de buses de combustión (E4), y su factor en g/h (por ejemplo, el opMode 1 de MOVES o mediciones PEMS de la flota SITP) es una fuente pendiente.
- **Cobertura:** solo escape. No incluye frenos, llantas ni resuspensión.
- **Ficha de flota:** se estima por imagen. Esa incertidumbre no se ha propagado todavía (se propone un bootstrap).

---

## 13. P9. Doble validación con un segundo juego de líneas (A/B)

### 13.1 Diseño (23-oct, a pedido del usuario)

**Motivación:** el usuario observó que "algunas motos y vehículos se escapan" y pidió tres líneas más lejanas, procesadas de forma independiente, para medir cuánto varía el conteo.

**Juego B** (`scenes/20230908_v2_B.json`): tres transversales dirigidas a VP2, que pasan por (238, 345), (252, 385) y (270, 430). Todas quedan más lejos que las del juego A. Se analiza con el mismo código y la misma escena base (`analyze.py --tag B` → `analysis_B/`).

**Emparejamiento A–B** (`cross_validate.py`):
1. **Mismo seguimiento:** algún fragmento del actor A es fragmento del actor B. Así salen 6.625 pares.
2. **Si no, por tiempo:** misma franja, sentido y grupo, con el desfase típico A–B y una tolerancia de **1,5 s**, uno a uno. Así salen 210 pares.

**Resultado** (`runs/20230908_v2/cruce_AB/resumen.csv`):

| Clase | A | B | B vs A | En ambos | Solo A | Solo B | Combinado | Acuerdo |
|---|---|---|---|---|---|---|---|---|
| Total | 7.498 | 7.222 | −3,7 % | 6.835 | 663 | 387 | 7.885 | 86,7 % |
| Carros | 3.784 | 3.723 | −1,6 % | 3.684 | 100 | 35 | 3.819 | 96,5 % |
| Motos | 1.782 | 1.661 | −6,8 % | 1.417 | 365 | 244 | 2.026 | 69,9 % |
| Buses | 622 | 606 | −2,6 % | 587 | 35 | 19 | 641 | 91,6 % |
| Camiones | 339 | 287 | −15,3 % | 256 | 83 | 35 | 374 | 68,4 % |
| Bicicletas | 869 | 856 | −1,5 % | 801 | 68 | 54 | 923 | 86,8 % |
| Patinetas | 81 | 75 | −7,4 % | 75 | 6 | 0 | 81 | 92,6 % |

**Lectura:**
- Por minuto, los dos juegos se correlacionan con r = 0,905, con una diferencia media de 3,5 actores por minuto (23-oct 15:34).
- Cada juego pierde en su zona débil:
  - **A pierde en la calzada lejana:** ahí sus líneas quedan junto al borde derecho de la imagen y los vehículos recién entran. 265 de los actores que solo vio B están en esa calzada.
  - **B pierde en la calzada cercana:** sus líneas quedan lejos y las motos se ven pequeñas. 335 de los que solo vio A están ahí.
- Hojas de contacto de muestras de "solo A" y "solo B" confirmaron que son vehículos reales y no falsos positivos (`muestra_solo_A_B_los_perdio.jpg`, `muestra_solo_B_A_los_perdio.jpg`).
- 72 pares tienen clase distinta entre juegos, sobre todo por confusión entre camión, bus y carro.

### 13.2 Verificación vehículo a vehículo de las motos que solo vio B

**Objetivo:** el usuario pidió verificar que las motos "nuevas" de B sean realmente nuevas y no un doble conteo. Se implementa en `verify_new.py`. Para cada moto que solo contó B (245 casos):

1. **Candidatas:** motos contadas por A en el mismo video, franja y sentido, con |Δt| ≤ **6 s** respecto a la hora esperada.
2. **Prueba de coexistencia:**
   - si la moto de B y la candidata aparecen en los mismos cuadros con IoU < 0,3 durante 5 o más cuadros, son vehículos distintos (prueba fuerte);
   - si aparecen con IoU ≥ 0,5 en 5 o más cuadros, son el mismo objeto con dos IDs.
3. **Continuidad:** si uno termina y el otro empieza con una brecha ≤ 3 s y un salto espacial ≤ **80 px + 40 px por segundo de brecha**, pueden ser el mismo vehículo.
4. **Apariencia:** similitud coseno de las características de YOLO entre los mejores recortes.
5. **Juez visual:** para los posibles duplicados y los casos dudosos, el VLM recibe las dos fotos y la pregunta "¿mismo vehículo y conductor?".

**Ajuste de criterios después de la revisión visual (23-oct):**
- La primera pasada marcó 74 duplicados. Al revisar los pares a ojo se vio que **el juez visual era permisivo**: decía "misma moto" ante motos claramente distintas (roja contra negra, incluso una bicicleta contra una moto). Con conductores de casco y chaqueta oscuros, el modelo se confunde con facilidad.
- La prueba de continuidad permitía saltos de hasta ~800 px por un error de implementación. Se acotó a 80 px + 40 px/s.
- **Criterio final para declarar duplicado:** juez "mismo" con confianza ≥ 0,8 **y** similitud de apariencia ≥ 0,75 (`SIM_MIN`). El juez "distinto" exige confianza ≥ 0,6.
- 43 motos sin recorte guardado (tracks muy cortos) se recortaron directamente del video.

**Resultado** (`cruce_AB/verificacion_moto.csv`, 245 filas):

| Veredicto | Motos | Evidencia |
|---|---|---|
| Nueva confirmada | 210 | 155 por coexistencia en el cuadro; 53 sin ninguna moto de A a menos de 6 s; 2 por el juez |
| Posible duplicado | 29 | la trayectoria empalma, la apariencia es similar y el juez dice "misma" |
| Dudosa | 6 | empalma, pero la apariencia no alcanza |

Aun con el criterio estricto, en la hoja de pares quedan "duplicados" que se ven distintos. B ve las motos pequeñas y borrosas. **La decisión final depende de la revisión humana de los 35 pares** (`resultados/hub/revision_pares.html`). Al 16-dic solo hay 1 de 35 revisado (`revision/pares.json`: 1 "distinto").

### 13.3 Estado por actor y conteo combinado

Se calcula en `build_ab.py` → `cruce_AB/estado_ab.parquet` y `resumen_estado_ab.csv`. Estados posibles:
- `ambos`
- `solo_A`
- `solo_B_nueva`
- `solo_B_duplicado`: no suma.
- `solo_B_dudosa`: no suma hasta revisarse.
- `solo_B_sin_verificar`: clases que no se verificaron vehículo a vehículo; suma, marcado.

**Combinado** = todo A + `solo_B_nueva` + `solo_B_sin_verificar`. La revisión humana de pares tiene prioridad sobre la verificación automática.

| | A | B | **Combinado** | Ambos | Solo A | Nuevas de B | B sin verificar | B duplicados | B dudosas |
|---|---|---|---|---|---|---|---|---|---|
| Total | 7.498 | 7.222 | **7.850** | 6.835 | 663 | 210 | 142 | 29 | 6 |
| Motos | 1.782 | 1.661 | **1.991** | 1.417 | 365 | 209 | 0 | 29 | 6 |

- El conteo de motos está entre 1.991 y 2.026, según cómo se resuelvan los 35 pares pendientes (≈ +11,7 % a +13,7 % sobre A).
- **Diferencia con el combinado preliminar:** el combinado de `resumen.csv` (7.885) usa la unión simple antes de la verificación. El oficial es 7.850.
- **Pendiente:** verificar vehículo a vehículo camiones (68 % de acuerdo), bicicletas, carros y buses. Hoy suman como "sin verificar".

---

## 14. E1. Comparación de detectores (4-nov-2026)

**Motivación:** el usuario pidió un modelo "al que no se le escape nada" y propuso NVIDIA LocateAnything-3B. Antes de implementar se investigó el estado del arte y se propuso usar LocateAnything **como auditor, no como detector principal**, porque su costo por cuadro haría inviable procesar los ~168.000 cuadros.

**Diseño:**
- **Muestra:** 308 cuadros de toda la mañana, 112 de ellos con buses en escena, donde ocurren las oclusiones.
- **Modelos:**
  - YOLO11x (el vigente);
  - YOLO26x;
  - RF-DETR Large (entorno `.venv_rf`);
  - YOLO11x con mosaico: imagen completa más 6 recortes de 640 × 420 con solape, ampliados ~2× dentro de la red, fusionados con NMS;
  - LocateAnything-3B (`.venv_la`), con muestreo `temperature 0.7`, `top_p 0.9`, según la ficha oficial. Su salida no es determinista.
- **Integridad:** el archivo de pesos de LocateAnything (7,8 GB) se comprobó con su huella SHA-256 frente a la de Hugging Face. Su licencia es solo para investigación no comercial.
- **Referencia** (`bench_eval.py`):
  - las cajas de todos los modelos sobre el mismo objeto se unen (IoU ≥ 0,45, sin importar la clase);
  - un objeto visto por 2 o más modelos es **real por consenso**;
  - uno visto por un solo modelo queda **pendiente de revisión humana**;
  - solo cuenta lo que tiene el punto de apoyo dentro de la zona de recolección.
- **Recall** = objetos reales encontrados / objetos reales, por clase y por zona.

**Resultado** (`bench/comparacion.csv`, sin revisión humana de los objetos únicos) [provisional]:

| Modelo | ms/cuadro | Recall total | Motos | Personas | Carros | Bus/camión | Pequeños | Hallazgos únicos |
|---|---|---|---|---|---|---|---|---|
| YOLO11x + mosaico | 114,3 | 92,2 % | 90,1 % | 91,1 % | 98,1 % | 87,1 % | 90,3 % | 681 |
| YOLO11x (vigente) | 13,6 | 87,7 % | 87,7 % | 86,4 % | 96,2 % | 73,5 % | 84,2 % | 9 |
| YOLO26x | 13,7 | 86,7 % | 85,7 % | 84,8 % | 94,0 % | 80,0 % | 82,3 % | 78 |
| RF-DETR Large | 13,5 | 86,4 % | 92,1 % | 82,1 % | 96,2 % | 87,7 % | 79,2 % | 631 |
| LocateAnything-3B | 1.826,7 | 78,7 % | 80,6 % | 74,8 % | 91,0 % | 87,7 % | 75,0 % | 275 |

**Conclusiones:**
- LocateAnything-3B es el que más pierde, es unas 130 veces más lento y confunde clases (llamó "patineta" a una moto). Sirve como auditor, no como detector.
- YOLO26x no mejora a YOLO11x en este video.
- El mosaico es el que menos pierde, sobre todo objetos pequeños.
- RF-DETR es el mejor en motos y en buses y camiones.
- Como se complementan, se propuso combinarlos (E2).

**Limitación:** hay 1.674 objetos vistos por un solo modelo cuya realidad no se conoce. La revisión humana de una muestra de 169 objetos (`resultados/hub/revision_detecciones.html`) no se ha hecho: no existe `revision/detecciones.json`. Las cifras de recall pueden cambiar.

---

## 15. E2. Detector en conjunto y reprocesamiento v3 (en curso desde el 16-dic-2026)

**Decisión:** el usuario pidió "meterle más cómputo" para "definitivamente no perder nada" (16-dic). Un agente reprocesa el día en `runs/20230908_v3`.

**Fuentes de detección** (`ens_common.py`):
- **0:** YOLO11x en imagen completa (`imgsz 1280`).
- **1:** YOLO11x en mosaico de 6 recortes de 640 × 420, aplicado cada 2 cuadros (`--mosaico-cada 2`).
- **2:** RF-DETR Large en imagen completa (umbral 0,15).

**Fusión por cuadro:**
- Weighted Boxes Fusion por familia de clase (4 ruedas, 2 ruedas, persona), con IoU ≥ 0,55.
- La clase se decide por voto ponderado.
- Puntaje fusionado o-ruidoso: `1 − Π(1 − w·conf)`, con pesos w = (1,0; 0,9; 1,0).
- Umbral mínimo para cajas vistas por una sola fuente: (0,25; 0,30; 0,35).
- Umbral fusionado: 0,25.
- Supresión de cajas contenidas (IoS ≥ 0,85).
- La configuración final se eligió con un barrido en el benchmark (`runs/20230908_v3/bench_barrido.csv`).

**Seguimiento:** BoT-SORT con los mismos umbrales que v2 y **sin ReID**, porque las cajas fusionadas no traen características del detector (`ens_botsort.yaml`, `track_ens.py`).

**Evaluación prevista** (`ens_finalize.sh`):
- análisis A y B;
- una ablación con solo YOLO11x completo y el seguimiento nuevo;
- comparación v2 vs v3 con hojas de contacto (`ens_compare.py`).

**Resultados preliminares de benchmark** [provisional]:
- En el barrido (`bench_barrido.csv`), la configuración final alcanza un recall de 96,6 % frente a 89,6 % de YOLO11x solo.
- En la tabla `comparacion_con_ensamble.csv` el ensamble queda en 94,4 % frente a 80,3 % de YOLO11x, con un tiempo de 249 ms por cuadro.
- Las dos tablas usan referencias distintas, porque el conjunto de "reales por consenso" cambia al agregar el ensamble como modelo. **No deben compararse con `bench/comparacion.csv`**.

**Estado al cierre de este documento:**
- La detección RF-DETR va en el segmento 09:35–09:40 de 28.
- El seguimiento se completó en 4 de 28 videos (`runs/20230908_v3/det_rf.log`, `track.log`).
- No existe `runs/20230908_v3/REPORTE.md`.

[actualizar tras recálculo: conteos v3, acuerdo A/B y comparación con v2]

**Advertencia:** las decisiones humanas están indexadas por el `track_id` de v2 y no se trasladan automáticamente a v3. Antes de adoptar v3 habrá que trasladarlas (por ejemplo, por IoU como en `remap_vlm.py`).

---

## 16. E3. Conteo humano supervisado (diseño; sin datos todavía)

**Objetivo:** construir una referencia humana para medir el error del modelo, como lo exigiría un revisor del artículo.

**Herramienta** (`resultados/evaluacion/`):
- Muestra el video original **sin anotaciones del modelo**, para no sesgar a los evaluadores, con solo la línea roja de conteo (la línea principal).
- Tiene botones grandes por categoría y subcategoría, definidas por el usuario el 5-nov:
  - **Carro:** particular, taxi amarillo, verde o blanco.
  - **Camioneta:** particular, blanca, taxi amarillo.
  - **Moto:** gasolina, eléctrica.
  - **Bus:** transporte público, TransMilenio, particular, escolar.
  - **Camión:** turbo, furgón, doble eje, tractocamión.
  - **Bicicleta:** normal, eléctrica.
  - **Patineta.**
  - **Otro:** reciclaje u otro.
  - **Paradas de bus:** "Bus se detiene" y "Bus arranca", que no suman vehículos.
- Cada clic guarda el segundo exacto del video.

**Asignación** (`config/asignaciones.json`, semilla 20230908):
- **Práctica:** `seg_0740` es común a los tres evaluadores y se excluye de las métricas.
- **Doble conteo:** los otros 27 segmentos los cuentan 2 evaluadores cada uno, 7 por cada pareja (1–2, 1–3, 2–3).
- **Triples:** 6 segmentos los cuentan los 3 evaluadores, uno al azar en cada sexto de la mañana: 07:55, 08:15, 08:45, 09:00, 09:20 y 09:40.
- **Carga:** 60 conteos, exactamente 20 por evaluador más la práctica, en orden aleatorio para cada evaluador.
- **Protocolo:** se propuso un segmento de práctica con un protocolo escrito (qué cuenta, cuándo cuenta, casos dudosos) [actualizar: redactar y adjuntar el protocolo].

**Métricas** (tablero `/admin`, recalculado cada 30 s):
- **Humano vs. modelo:** por tramo de 5 min, contra el juego A y contra el combinado A+B, por tipo principal. Error absoluto y relativo, y MAE por tramo.
- **Acuerdo entre evaluadores:** sobre celdas minuto × tipo (30 por tramo), con r de Pearson, diferencia media e ICC(2,1), por tramo, por trío y por pareja.
- **Emparejamiento evento a evento:** cada clic contra un cruce del modelo del mismo tipo dentro de **±2 s** (tolerancia ajustable). Da precisión, exhaustividad (recall), F1 y desfase mediano.
- **Propuestas para el artículo:**
  - α de Krippendorff y κ de Cohen para las clases;
  - MAPE y gráficos de Bland–Altman;
  - adjudicación de desacuerdos con clips de ±3 s para formar una referencia adjudicada;
  - la misma evaluación con el combinado A+B.
- **Reproducibilidad pendiente:** `eval_metrics.py` todavía no calcula las métricas en Python, porque se calculan en el navegador. Para el artículo hace falta una versión reproducible.

**Acceso:**
- Desde el 16-dic, el conteo exige una clave por evaluador.
- El tablero `/admin` exige la cuenta de administración.
- Las claves están en un archivo de configuración con permisos restringidos y no se documentan aquí.
- Se desplegó en producción con escritura protegida la tarde del 16-dic-2026. El servicio `vialab.service` (systemd) corre `serve.py` con `--config`. [actualizar con la fecha de inicio de los conteos]

**Estado al 16-dic:** no hay conteos de evaluadores (`resultados/evaluacion/estado.json` = {}).

---

### 16.x Modo de conteo por clic (desde el 16-dic)
Además de los botones, el evaluador puede elegir "Clic en el video": selecciona la categoría con la rueda del mouse (o las teclas 1–8) y hace clic sobre cada actor cuando cruza la línea roja. Cada registro guarda `modo`, `x`, `y` (píxeles del video 1280×720), `obj` (actor del seguimiento bajo el clic, o vacío si el modelo no tenía caja ahí), `clase_modelo` y `dup`. Los clics repetidos sobre el mismo actor, o sin caja a menos de 60 px y 1,2 s de otro, quedan con `dup = true` y no suman. Las cajas (`evaluacion/cajas/seg_HHMM.json`, 5 por segundo, fragmentos unidos) nunca se muestran al evaluador. Ver D-52.

## 17. E4. Paradas de buses (16-dic-2026) [provisional, pendiente de revisión humana]

**Método** (`paradas.py`):
- **Tracks analizados:** 837 tracks de bus (clase YOLO o ficha de tipo bus). Se unieron 22 fragmentos por cambio de ID.
- **Detenido:** velocidad < **1 m/s** sobre el punto de apoyo suavizado, durante **≥ 2 s**.
- **Escala en m/s por franja de altura de 10 px:** `L(y) = p85(px/s de los carros en la franja) / p85(velocidad de los carros según la regla)` (`paradas_escala.json`).
  - **Por qué:** el preliminar usaba un umbral de 6 px/s. Al fondo, donde la escala baja a ~0,7–1,3 px/m, ese umbral equivalía a varios m/s y contaba como detenidos a buses que avanzaban despacio. Con la escala por franja, las 237 detenciones preliminares de ≥ 3 s pasaron a 177 de ≥ 2 s.
- **Zonas:** se obtuvieron por agrupamiento espacial y se interpretaron revisando cuadros extraídos. La "zona C" preliminar resultó ser tres sitios distintos.
- **Clasificación de cada evento:** parada de pasajeros, tráfico o semáforo, o dudosa, según:
  - si los vecinos también están detenidos;
  - cuántos vehículos lo adelantan;
  - la cola que se forma detrás;
  - si está en la bahía.

  En C1–C3 la clasificación sale de la revisión visual de la zona.

**Resultado** (`runs/20230908_v2/analysis/paradas_zonas.csv`):

| Zona | Qué es | Eventos | Mediana (s) | p90 (s) | Máx. (s) | Clasificación |
|---|---|---|---|---|---|---|
| A | paradero con bahía, calzada cercana | 41 | 8,5 | 12,1 | 24,7 | 100 % paradas |
| B | paradero, calzada lejana | 45 | 8,0 | 13,9 | 37,6 | 91 % paradas; en promedio 4,6 vehículos adelantan al bus |
| C1 | paradero al fondo, calzada cercana (señal SITP) | 26 | 7,8 | 14,2 | 19,7 | 100 % paradas |
| C2 | paradero al fondo, calzada lejana (refugio) | 25 | 9,5 | 18,9 | 22,6 | 96 % paradas |
| C3 | línea de pare de una intersección al fondo | 20 | 6,8 | 24,4 | 36,3 | 100 % semáforo |
| Dispersa | detenciones aisladas en el carril de la cercana | 20 | 9,4 | 13,3 | 24,2 | 65 % dudosas |

**Totales:**
- 177 eventos y 28,6 min de bus detenido, de los cuales 1,5 min corresponden a buses eléctricos.
- Por tipo de evento: 78 % paradas de pasajeros, 12 % tráfico o semáforo y 10 % dudosas.
- **1.624 s de ralentí** de buses con motor de combustión.
- La aceleración mediana en los primeros 5 s de la arrancada es de 0,8–1,0 m/s² en A, B y la zona dispersa, y de 0,4–0,7 m/s² al fondo.

**Validación:** hay 177 clips (640 × 360) con los botones "Parada / Tráfico / Falso". Al 16-dic no hay decisiones (`resultados/paradas/revision/paradas.json` = {}).

**Limitaciones:**
- La escala supone un p85 de flujo libre parecido en todo el tramo.
- Los polígonos de bahía se trazaron a mano. Solo el 53 % de los eventos de B cae "en bahía", porque el punto de apoyo es el borde de la caja más cercano a la cámara.
- Los tipos de bus de esta tabla vienen de la ficha del VLM, que confundía padrones con articulados (§12.4).

---

## 18. E5. Sentidos de circulación, carriles y contravías (16-dic-2026)

**Método** (`sentidos.py`):
- **Coordenada lateral:** la posición del cruce a lo largo de cada línea transversal.
- **Carriles:**
  - los centros de carril son los picos de la distribución de cruces de carros, buses y camiones;
  - los límites quedan en el mínimo entre picos;
  - hay 3 carriles en cada calzada y 2 lados en la ciclorruta; el carril 1 es el del separador.
- **Validación con la demarcación:**
  - en la línea principal, el límite entre los carriles 1 y 2 de la cercana cae en t = 0,439, frente a la marca pintada en t = 0,437;
  - en la secundaria la diferencia es de ~28 px.
- **Cambio de carril:** carril distinto entre líneas y desplazamiento lateral ≥ 0,6 carriles.
- **Contravía confirmada:** track ≥ 1 s, desplazamiento ≥ 50 px y no recuperado con una sola línea.

**Resultados** (`analysis/sentidos_actores.csv`, `sentidos_serie_{1,5}min.csv`; los totales cuadran con los 7.498 actores):

- **Por calzada y sentido:**
  - cercana: 2.624 hacia la cámara y 23 en sentido contrario;
  - lejana: 3.828 alejándose y 55 en contrario;
  - ciclorruta: 490 hacia la cámara y 478 alejándose.
- **Reparto por carril (1/2/3):**
  - cercana: 51,5 / 15,7 / 32,8 %; el carril 3, junto al andén, concentra los buses (129);
  - lejana: 45,3 / 46,9 / 7,8 %.
- **Cambios de carril:** 991 de 6.837 actores que cruzan dos o más líneas (14,5 %). Por tipo: buses 33 %, carros 15 %, motos 15 % y bicicletas 1,5 %.
- **Contravías:** 83 confirmadas de 165 candidatas. 77 están en la ciclorruta (bicicletas y patinetas por el lado del otro sentido) y 6 en las calzadas, incluido un bus que conviene revisar.

**Limitación:** la baja participación del carril 2 de la cercana puede ser sesgo de asignación. Las cajas de buses, camiones y patinetas tienen el punto de apoyo desplazado.

---

## 19. E6. Clasificador de buses por librea y forma (16-dic-2026) [provisional]

**Muestra:**
- Todos los tracks de bus contados, más los no contados con 8 o más cuadros.
- Hasta 5 recortes por track, de al menos 90 px, sin tocar el borde y separados al menos 0,6 s.
- En total, 3.084 recortes de 668 tracks (`buses_extraer.py`).

**Rasgos** (`buses_rasgos.py`):
- **Color:** k-means en el espacio Lab sobre la franja central de la carrocería. Se corrigieron dos errores con reglas:
  - el reflejo azul-cian poco saturado del parabrisas se trata como vidrio;
  - el verde lima poco saturado del frente se trata como acento y no como librea.
- **Forma:** longitud aparente estimada usando los carros como regla y reescalada para que la mediana de los padrones sea 12 m. Tiene ±15–20 % de error: separa vans y cajas fusionadas, pero no busetón de padrón.

**Etiquetas débiles** (`buses_etiquetas.py`): combinan color, forma y la ficha del VLM. La ficha solo se usa para camión, van e intermunicipal.

**Clase final**, en este orden de prioridad:
1. la humana, si existe;
2. la de la ficha, para camión o van;
3. la predicción de validación cruzada, si contradice la débil con confianza ≥ 0,7 (20 casos);
4. la débil.

**Modelo** (`buses_entrenar.py`):
- `yolo11s-cls`, 25 épocas, imágenes de 224 px, `seed=0`.
- Validación cruzada de **4 pliegues por segmento de 5 min** (segmento i → pliegue i mod 4), sin compartir tracks ni segmentos entre entrenamiento y validación.
- Se usa el último checkpoint para no seleccionar el modelo mirando la validación.

**Métricas** (`runs/20230908_v2/buses/modelo_servicio/metricas.json`), **contra etiquetas débiles, no humanas**:
- Exactitud por track: 94,6 % (n = 662). Balanceada: 88,4 %. Por pliegue: 93–97,6 %.
- Recall por clase:
  - amarillo 100 %, rojo 98,6 %, azul 92,8 %;
  - van 96,6 %, alimentador 90,5 %;
  - no_bus 73,9 %, especial 66,7 %.
- De 36 discrepancias revisadas visualmente, el modelo acertó en ~22.

**Taxonomía observada** (`taxonomia.json`; las relaciones librea → servicio son hipótesis; desde el 16-dic los rojos se interpretan como zonales con la librea nueva, ver §12.4):

| Clase | Buses |
|---|---|
| SITP zonal azul | 263 |
| Rojo con frente verde: zonal rígido con la librea nueva de TransMilenio (no es dual) | 230 |
| Amarillo con rótulo TransMilenio | 87 |
| Vans y microbuses | 29 |
| Alimentador verde | 20 |
| Especial o intermunicipal | 10 |
| Complementario naranja | 3 |
| TransMilenio troncal articulado | 0 |

- Hay 46 "eléctrico candidato" (BYD K9 según el VLM) que no se aceptan sin confirmación humana.
- El nivel de modelo (familia de chasis) solo llega al 64 % y no distingue BYD K9 de Mercedes O-500. No se usa para emisiones.

**Revisión humana:** la galería está en `/buses/`. Hacen falta al menos 20 etiquetas para reentrenar, y lo ideal son 150–200. Al 16-dic no hay ninguna (`resultados/buses/revision/buses.json` = {}).

---

## 20. E7. Priors del parque automotor, datos abiertos y prompt v2

### 20.1 Investigación del parque automotor

`resultados/investigacion/parque_automotor_bogota.md` (~4.300 palabras, 56 fuentes) y `ref/priors_bogota.json` contienen prevalencias, el catálogo de buses con 7 reglas de consistencia, las normas colombianas y datos de taxis, cada entrada con su fuente y su confianza. Hallazgos relevantes para el método:

- **Parque de Bogotá:** ~2,57 M de vehículos en 2023. Por clase: 80 % autos, camperos y camionetas; 18 % motos; 2 % pesados.
- **Parque ≠ tráfico:** ~30 % de lo que circula en Bogotá está matriculado fuera, sobre todo motos de Funza y Soacha. La mezcla entre clases debe salir de aforos o de etiquetas humanas, no del registro.
- **TransMilenio troncal (jun-2024):** 2.201 buses. Ningún troncal era eléctrico en sep-2023.
- **Buses eléctricos BYD:** los 1.485 son del SITP zonal.
- **Taxis:** amarillos por norma desde 1987. Por eso los botones "taxi verde" y "taxi blanco" del conteo manual probablemente quedarán casi vacíos.
- **Hueco de información:** no hay una tabla pública de Bogotá por combustible, año y marca. Las prevalencias de marca son nacionales.

### 20.2 Datos abiertos (decisión B, 16-dic-2026)

Se autorizó descargar:
- **Informe 87 de TransMilenio (ago-2023): no se obtuvo.** La URL conocida del PDF responde 404. Lo reemplazó la flota vinculada.
- **Flota vinculada del SITP: descargada y en uso.**
  - **Fuente:** datosabiertos.bogota.gov.co, `flota-vinculada-del-sitp`, licencia CC-BY-4.0.
  - **Archivos:** 3 (cortes de junio y noviembre de 2023 y el diccionario), ~2,5 MB, en `vialab/datos_externos/flota_sitp_tm/`, sin matrículas.
  - **Uso:** emisiones de los buses (§12.5).
- **Parque automotor del RUNT (datos.gov.co, `vsbi-pju6`): no descargado.** El portal exige iniciar sesión. Queda pendiente de que el usuario dé acceso.
- **Aforos de la SDM: no descargados.** El portal CKAN ya no lista "Conteo Vehículos CGT"; la organización SDM solo publica 5 datasets. La composición del tráfico sigue saliendo de nuestro propio conteo.

### 20.3 Prueba nocturna del prompt v2 (decisión C, 16-dic-2026)

**Ejecución** (`ficha_v2.py`, equipo Atom):
- **Muestra:** 1.062 actores, que son los 443 con etiqueta humana más los buses contables.
- **Parámetros:** temperatura 0 y `num_ctx 4096`. Se subió desde 3072 porque el prompt v2 tiene ~1.670 tokens.
- **Salvaguarda:** vigilante de memoria con umbral de 8 GB libres.

**Evaluación** (`priors_apply.py` → `resultados/evaluacion/priors_v2.md`):
- intervalos de confianza del 95 % por bootstrap;
- post-proceso bayesiano con un prior de moto eléctrica entre 0,2 % y 1 % y suavizado de Laplace.

**Resultados:** [actualizar tras prueba v2]

**Diseño original** (`parque_automotor_bogota.md` §7):
- **Qué se compara:** el prompt v2, que agrega el catálogo, rasgos visuales y priors, frente al v1, solo sobre vehículos con etiqueta humana.
- **Recursos:** 2–3 hilos en el Atom con el vigilante de memoria. Antes hay que comprobar que el v2 (~700 tokens más) cabe en `num_ctx 3072` con dos imágenes.
- **Post-proceso bayesiano** (propuesto): prior de marcas, prior de edad, prior de 0,5 % para moto eléctrica y reglas duras.
- **Métricas:**
  - exactitud por campo, top-3 de marca, error del año, precisión y recall de motos eléctricas, y calibración;
  - intervalos por bootstrap y validación cruzada de 5 particiones;
  - diferencia de emisiones cada 5 min.
- **Criterio de adopción:** no empeora ningún campo y mejora 5 puntos o más en marca o norma.

[actualizar tras prueba v2]

---

## 20.9 Patrones periódicos y dispersión (17-dic)
Código `vialab/patrones_dispersion.py`, resultados y página en `resultados/patrones/`; decisión D-53.

- **Periodicidad:** el flujo de cruces por segundo tiene un ciclo semafórico de **119,8 s**, con autocorrelación de 0,68 en la calzada lejana, 0,54 en la cercana y 0,35 en la cicloruta. Es estable toda la mañana (116–122 s) y se confirma con la corrida v3 (119,7 s). Los pelotones de la calzada lejana preceden en 26 s a los de la cercana. El agrupamiento (varianza/media a 10 s) va de 1,9 a 2,9.
- **Emisión:** el 5 % de los segundos concentra el 54 % del NOx; buses y camiones aportan el 87 % del NOx. Dentro del ciclo, la emisión varía 12 veces.
- **Dispersión:** fuente lineal gaussiana con escenarios meteorológicos. NOx medio aportado por la vía a 10 m de 43–188 µg/m³ según el escenario (mañana típica: 101). PM2.5 de escape: 1,4 µg/m³. El pulso de 120 s conserva más del 70 % de su amplitud hasta 50 m en la media de 10 s.
- **Paradas de bus:** 138 paradas de pasajeros con espera mediana de 8,5 s. Cada una suma en mediana 1,05 g de NOx frente a pasar sin parar, y el 78 % de ese exceso es el arranque. En los 100 m alrededor de los paraderos A y B, las paradas añaden +17–18 % de NOx y +11–12 % de PM2.5 a su calzada. En el andén, con viento hacia la acera, el orden de magnitud es de ~800 µg/m³ de NOx en ralentí y ~3.000 µg/m³ en promedio durante los ~27 s del evento (pluma estacionaria, cota superior).
- **Supuestos:** todos están en `resumen.json`.

## 21. Resultados actuales (resumen con fuentes)

| Resultado | Valor | Fuente | Estado |
|---|---|---|---|
| Actores contados, juego A | 7.498 | `analysis/actores.parquet` | vigente |
| Por clase final | carros 3.784 (+4 particulares y 1 taxi del VLM); motos de combustión 1.528 + 234 motos sin clase fina; motos eléctricas confirmadas 20; bicicletas 829; bicicletas eléctricas 41; patinetas eléctricas 81; buses 622; camiones 339; bicitaxis 15 | `actores.parquet` (`clase_final`) | vigente |
| Validación por líneas | 83,7 % en 3 líneas; 7,3 % en 2; 8,8 % recuperados; 0,15 % orden dudoso | `actores.parquet` | vigente |
| Conteo combinado A+B | 7.850 (motos 1.991–2.026) | `cruce_AB/resumen_estado_ab.csv` | pendiente la revisión de 35 pares |
| Velocidad motorizados | mediana 32,3 km/h; p85 40,4 km/h (±15 %) | `actores.parquet` | vigente |
| Paradas de bus | 177 eventos; 28,6 min; 1.624 s de ralentí de combustión | `analysis/paradas_*.csv` | provisional |
| Flota de buses por librea | 263 azul, 230 rojo/blanco (padrón), 87 amarillo, … | `buses/taxonomia.json` | provisional |
| Emisiones por km de vía en la mañana, escenario central (Colombia probable + flota SITP oficial) | NOx 4.628 g/km; PM2.5 64,1 g/km; CO 12.135 g/km; CO₂ 1.472 kg/km | `runs/20230908_v2/analysis/emisiones_sensibilidad_normas.csv` (`sensibilidad_normas.py`, 16-dic) | vigente; flota estimada |
| Pesados (buses y camiones) | 14 % del tráfico; 86,6 % del NOx; 72,7 % del PM2.5 | ídem | vigente |
| Solo buses | 67,8 % del NOx | ídem | vigente |

**¿Quién emite? Escenario central** (`resultados/datos/quien_emite.csv`, regenerado el 16-dic-2026; g/km de vía en la mañana):

| Grupo | Vehículos | % tráfico | NOx (g/km) | % NOx | PM2.5 (g/km) | % PM2.5 | % CO | % CO₂ |
|---|---|---|---|---|---|---|---|---|
| Buses (combustión según la flota) | 576 | 8,8 | 2.898 | 62,6 | 27,8 | 43,3 | 6,3 | 27,5 |
| Buses "eléctricos" según la IA (sin confirmar) | 46 | 0,7 | 240 | 5,2 | 2,2 | 3,5 | 0,5 | 2,2 |
| Camiones | 338 | 5,2 | 869 | 18,8 | 16,6 | 25,9 | 5,7 | 9,0 |
| Carros | 3.784 | 57,9 | 493 | 10,7 | 8,8 | 13,7 | 69,8 | 54,7 |
| Motos | 1.789 | 27,4 | 128 | 2,8 | 8,8 | 13,6 | 17,7 | 6,6 |

Los 46 buses que la IA llamó eléctricos ya no cuentan como cero emisiones: no tienen confirmación humana, así que reciben el factor esperado de la flota de su servicio. Ese factor ya incluye la fracción eléctrica oficial. Si una persona los confirma como eléctricos, su aporte pasa a 0.

**Sensibilidad al supuesto de normas y al método de los buses** (`runs/20230908_v2/analysis/emisiones_sensibilidad_normas.csv`, generado con `sensibilidad_normas.py` el 16-dic-2026; g/km de vía en la mañana, 07:40–10:00):

| Escenario | NOx (g/km) | PM2.5 (g/km) | CO (g/km) | CO₂ (kg/km) | % NOx pesados | % PM pesados | % NOx buses | % PM motos |
|---|---|---|---|---|---|---|---|---|
| **Colombia probable + flota SITP oficial (central)** | **4.628** | **64,1** | 12.135 | 1.472 | 86,6 | 72,7 | 67,8 | 13,6 |
| Colombia mínimo legal + flota SITP oficial (pesimista) | 5.825 | 74,4 | 23.243 | 1.467 | 71,3 | 69,0 | 54,0 | 11,8 |
| Fechas UE + flota SITP oficial (supuesto anterior de normas) | 3.787 | 40,7 | 6.111 | 1.474 | 91,1 | 87,2 | 81,3 | 3,8 |
| Colombia probable, buses por el año de la ficha de la IA (central anterior) | 5.058 | 80,2 | 12.205 | 1.543 | 87,7 | 78,1 | 70,5 | 10,9 |

**Lectura:**
- Usar la flota oficial en lugar del año que estima la IA baja el NOx de los buses: el total pasa de 5.058 a 4.628 g/km y el PM2.5, de 80,2 a 64,1. La flota zonal real tiene más Euro VI a GNC y más eléctricos de lo que la IA infería.
- Entre escenarios de normas el NOx varía de 3.787 a 5.825 g/km (−18 % y +26 % sobre el central). En todos, los pesados aportan entre el 71 % y el 91 % del NOx.

**Comparación con lo publicado antes.** El 23-oct se reportaron ~4,7 kg de NOx, ~70 g de PM2.5 y ~1,6 t de CO₂ por km de vía. Esas cifras **no equivalen** al escenario "UE" de la tabla, por tres cambios simultáneos:
- antes la norma declarada por el VLM tenía prioridad sobre el año; ahora manda el año;
- se corrigieron los buses articulados;
- los buses del SITP usan la flota oficial.

Para comparar con la versión anterior hay que aislar cada cambio. La tabla de sensibilidad aísla el efecto de la flota (filas 1 y 4) y el de la tabla de normas (filas 1 a 3).

### 21.1 Limitación: comparación no aislada con las cifras anteriores

Entre las cifras publicadas el 23-oct y las de este documento cambiaron cuatro cosas a la vez:

1. La regla de prioridad: ahora el año manda sobre la norma declarada por la IA.
2. La tabla año → norma: UE → Colombia.
3. La corrección de los buses articulados a padrón.
4. Los factores de los buses del SITP: flota oficial en lugar de ficha.

La tabla de sensibilidad aísla parcialmente los cambios 2 y 4. **No aísla** el 1 ni el 3, ni reconstruye el resultado del 23-oct con el código actual. Por eso la diferencia entre ~4,7 kg/km de NOx (23-oct) y 4.628 g/km (hoy) no debe interpretarse como el efecto de un solo cambio. Dos efectos grandes se compensan en parte: la tabla colombiana sube los factores y la flota oficial los baja.

**Trabajo pendiente:** una ablación paso a paso, aplicando un cambio cada vez sobre la versión del 23-oct, que reporte el efecto marginal de cada uno en NOx y PM2.5 por grupo.

**Reparto de emisiones publicado el 23-oct** (supuesto anterior, solo como referencia histórica): buses diésel/GNV 8,8 % del tráfico y 70,0 % del NOx; camiones 5,2 % y 17,0 %; carros 57,9 % y 10,5 %; motos 27,4 % y 2,5 %. La lectura cualitativa (los pesados dominan el NOx y el PM2.5; los carros, el CO y el CO₂) se mantiene en los tres escenarios.

**Cruce con contaminantes:** no realizado. Faltan las mediciones del 8-sep-2023. El Hub 2.0 incluye un cálculo de correlación con desfase de −120 a +180 s, probado con datos sintéticos retrasados 60 s: recuperó exactamente ese desfase.

---

## 22. Limitaciones y amenazas a la validez

**Validez interna (medición)**
1. **Referencia humana:** no hay todavía conteo humano independiente (E3). El error absoluto del conteo no está medido. La doble validación A/B mide consistencia, no exactitud.
2. **Oclusiones y motos:** el acuerdo A/B en motos es 69,9 %. Las motos son la clase con más incertidumbre: entre 1.782 y 2.026 según el criterio.
3. **Velocidad:** el error es de ±15 % por la escala, que no está calibrada con medidas de campo. La calzada lejana usa la regla de la central y subestima ~10 %. La autocalibración supone una aceleración media nula de carros y motos.
4. **Aceleración y VSP individuales:** son indicativos. Las ventanas son de 2–5 s y las motos tienen un sesgo residual entre calzadas.
5. **Clases finas y ficha:** vienen de un VLM sin validación humana salvo los casos borde. La IA se equivocó de forma sistemática en motos eléctricas (8 % de acierto), en buses articulados (~60 % de los rojos) y en modelos de bus (BYD vs. O-500). Hay que tratar la ficha como una estimación con sesgos conocidos.
6. **Detectores:** el recall de la comparación se mide contra un consenso entre modelos, no contra una referencia humana. Hay 1.674 objetos únicos sin revisar.
7. **Dependencia del revisor:** toda la revisión humana de casos borde la hizo una persona. No hay acuerdo entre revisores.
8. **Reloj:** se supone que el segundo 0 de cada archivo es la hora de su nombre. No se ha contrastado con OCR de la hora impresa, que se propuso el 21-oct y no se ejecutó [verificar].

**Validez de las emisiones**
9. **Factores Tier 2:** no dependen de la velocidad. No hay ralentí, arranques en frío, desgaste ni resuspensión.
10. **Normas:** el mapeo año → norma colombiana "probable" tiene confianza baja. La sensibilidad entre escenarios es grande: con la flota oficial de buses, el NOx varía de 3.787 a 5.825 g/km.
11. **Imputación:** los vehículos sin ficha reciben el promedio de su clase, lo que reduce la varianza aparente.
12. **Buses del SITP:** reciben el factor esperado de la flota de su servicio, no el de cada bus. "(<) A EURO IV" se mapea a Euro III, un supuesto conservador. La interpretación de los buses rojos como zonales con la librea nueva está pendiente de confirmación humana.

**Validez externa**
13. **Un solo día y una sola cámara:** sin congestión fuerte. La escena cambia entre días y cada día requiere su `scenes/<día>.json` (unos 10 minutos de trabajo manual con el usuario).
14. **Parque registrado ≠ tráfico observado:** los priors nacionales y distritales no sustituyen las etiquetas locales.

**Reproducibilidad**
15. **Procesos estocásticos o externos:** LocateAnything usa muestreo. El VLM corre con temperatura 0, pero sus respuestas dependen de la versión del modelo servido. La ficha tuvo reintentos.
16. **Estado de revisión:** varias decisiones humanas viven en archivos JSON indexados por `track_id`. Si cambia la corrida de seguimiento, hay que trasladarlas.

---

## 23. Trabajo futuro

1. Ejecutar el conteo humano supervisado (E3), adjudicar desacuerdos y reportar ICC, α de Krippendorff, F1 por evento, MAE/MAPE y Bland–Altman.
2. Cerrar la revisión de los 35 pares de motos A/B, de los 169 objetos del benchmark, de las 177 paradas y de los buses (incluidos los 46 eléctricos candidatos).
3. Terminar y evaluar el reprocesamiento v3. Decidir si se adopta y trasladar las decisiones humanas a sus IDs.
4. Verificar vehículo a vehículo las clases "solo B sin verificar" (camiones, bicicletas, carros y buses).
5. Medir las marcas de carril en campo u ortofoto para reducir el ±15 % de la velocidad.
6. Emisiones:
   - factores dependientes de la velocidad (Tier 3/COPERT) o modales (opMode MOVES) usando la cinemática ya calculada;
   - factor de ralentí para las paradas;
   - flota troncal de TransMilenio tomada del catálogo (la del SITP ya usa la flota oficial vinculada);
   - ablación que aísle el efecto de cada cambio del 16-dic (§21.1);
   - obtener el RUNT (requiere acceso) y una fuente de aforos de la SDM;
   - propagación de incertidumbre por bootstrap.
7. Evaluar la prueba del prompt v2 de la ficha (E7, `priors_v2.md`) y decidir su adopción con el criterio de 5 puntos.
8. Cruzar con las mediciones de contaminantes (correlación con desfase a 10 s) cuando se reciban.
9. Procesar un segundo día con otra escena para demostrar que el método se generaliza, idealmente uno con congestión.
10. Empaquetar código, configuración y datos con DOI.

---

## 24. Reproducibilidad

### 24.1 Entornos

- **`.venv`:** principal. PyTorch 2.11 + CUDA 12.8, Ultralytics 8.4.183, OpenCV, pandas, scikit-learn, supervision, requests.
- **`.venv_rf`:** RF-DETR.
- **`.venv_la`:** LocateAnything-3B con transformers 4.57.1. Los pesos van en `models/LocateAnything-3B` (verificar la huella SHA-256).
- **Pesos de detección:** `yolo11x.pt` y `yolo26x.pt` en la raíz de `vialab/`. `yolo11s-cls.pt` está en `runs/20230908_v2/buses/pesos/`.
- **VLM:** Ollama con `qwen3.8:27b` en el equipo Atom, accesible en la red local. En los comandos se escribe como `<atom>`.

### 24.2 Comandos, en orden

Todos se ejecutan desde `/opt/vialab`, con `V=/datos/20230908`, `R=runs/20230908_v2` y `H=$V/resultados`.

```bash
# P2: detección y seguimiento (sin máscara; 5 procesos en la GPU)
ls $V/*.mp4 | xargs -d '\n' -P 5 -I{} .venv/bin/python track.py "{}" --out $R --day 20230908

# P3/P4: análisis con la escena v2 (líneas A, zona, reglas con c_fijo ya calibrado)
.venv/bin/python analyze.py $R --scene scenes/20230908_v2.json --validaciones $H/hub/revision/validaciones.json
#   (solo si se recalibra la perspectiva: escribe c_fijo en la escena y hay que repetir analyze.py)
.venv/bin/python calib_ruler.py $R scenes/20230908_v2.json
.venv/bin/python kinematics.py $R

# P5: clase fina con VLM (reanudable; si hay una corrida previa, primero remap_vlm.py <run_viejo> $R)
.venv/bin/python classify_vlm.py $R --endpoints http://<atom>:11434=2

# P7: recortes múltiples y ficha técnica (reanudable; vigilante de memoria en el Atom)
for v in $V/*.mp4; do .venv/bin/python extract_crops.py $R "$v"; done
.venv/bin/python vehicle_attrs.py $R --endpoints http://<atom>:11434=4 --clases bus,camion,moto,carro --muestra-carros 1500

# P8: factores (una sola vez, desde el texto del PDF EMEP/EEA) y emisiones por escenario
pdftotext -layout 1.A.3.b.i-iv-Road-transport-2024.pdf eea.txt
.venv/bin/python parse_eea.py eea.txt > ref/eea2023_tier2_bloques.json   # salida para curar a mano
.venv/bin/python build_factores.py
.venv/bin/python emisiones.py $R --validaciones $H/hub/revision/validaciones.json --escenario probable --buses flota
#   buses del SITP con la flota oficial (vialab/datos_externos/flota_sitp_tm/); --buses ficha = método anterior
.venv/bin/python sensibilidad_normas.py runs/20230908_v2   # lee emisiones_vehiculos{,_pesimista,_ue,_busesficha}.parquet → analysis/emisiones_sensibilidad_normas.csv

# P9: juego B, cruce A/B, verificación de motos y estado por actor
.venv/bin/python analyze.py $R --scene scenes/20230908_v2_B.json --tag B --validaciones $H/hub/revision/validaciones.json
.venv/bin/python cross_validate.py $R
.venv/bin/python verify_new.py $R --clase moto
.venv/bin/python build_ab.py $R --pares-humanos $H/hub/revision/pares.json --out $H/lineas

# Videos, visores y exportaciones
./finalize.sh $V $R scenes/20230908_v2.json $H/hub        # análisis + videos rt/×10 + Hub 1 + lista de revisión
./actualizar.sh $R                                          # refresca análisis, emisiones, Hub 1/2.0 y el dataset
.venv/bin/python export_datos.py                            # 22 tablas CSV + manifiesto + zip (usa docs_datos.py)

# E1: benchmark de detectores (sobre bench/frames)
.venv/bin/python bench_yolo.py yolo11x yolo26x yolo11x_mosaico
.venv_rf/bin/python bench_rf.py
.venv_la/bin/python bench_la.py 3
.venv/bin/python bench_eval.py $H/hub/revision/detecciones.json

# E2: reprocesamiento v3 (detector en conjunto)
nohup ./ens_det_all.sh   > runs/20230908_v3/det.log   2>&1 &
nohup ./ens_track_all.sh > runs/20230908_v3/track.log 2>&1 &
./ens_finalize.sh

# E7: prueba nocturna del prompt v2 (Atom, vigilante de memoria de 8 GB) y su evaluación
.venv/bin/python ficha_v2.py $R --endpoints http://<atom>:11434=3
.venv/bin/python priors_apply.py $R      # → resultados/evaluacion/priors_v2.md

# E3: evaluación humana
.venv/bin/python eval_metrics.py asignaciones   # semilla 20230908 → config/asignaciones.json
.venv/bin/python eval_metrics.py modelo         # eventos del modelo por segmento → resultados/evaluacion/modelo_eventos.json

# E4/E5: paradas y sentidos
.venv/bin/python paradas.py  $R --scene scenes/20230908_v2.json --site $H/paradas   # --sin-clips para omitir videos
.venv/bin/python sentidos.py $R --scene scenes/20230908_v2.json --site $H/sentidos

# E6: clasificador de buses
.venv/bin/python buses_extraer.py && .venv/bin/python buses_rasgos.py && .venv/bin/python buses_etiquetas.py
.venv/bin/python buses_entrenar.py           # --oro cuando haya ≥ 20 etiquetas humanas
.venv/bin/python buses_pagina.py
```

**Servidor local:** `python3 serve.py 8765 $H` (con `--readonly` para producción). Se lanza como proceso independiente de la aplicación de escritorio (`setsid nohup …`) y no arranca solo después de reiniciar el equipo.

### 24.3 Dónde está cada salida

| Salida | Ruta |
|---|---|
| Detecciones por cuadro y recortes | `runs/20230908_v2/tracks/`, `crops/`, `crops_multi/` |
| Clase fina y ficha (JSON por línea) | `runs/20230908_v2/vlm/`, `runs/20230908_v2/ficha/` |
| Actores, series, cinemática, emisiones, paradas, sentidos | `runs/20230908_v2/analysis/` |
| Juego B y cruce A/B | `runs/20230908_v2/analysis_B/`, `runs/20230908_v2/cruce_AB/` |
| Buses | `runs/20230908_v2/buses/` |
| Benchmark de detectores | `bench/` |
| Corrida v3 | `runs/20230908_v3/` |
| Decisiones humanas | `resultados/hub/revision/` (`validaciones.json`, `pares.json`), `resultados/paradas/revision/`, `resultados/buses/revision/`, `resultados/evaluacion/` |
| Tablas descargables documentadas | `resultados/datos/` (manifiesto `manifest.json`) y la página `/descargas/` |
| Conjunto de entrenamiento | `resultados/dataset_bogota_20230908/` |
| Investigación del parque automotor | `resultados/investigacion/parque_automotor_bogota.md`, `ref/priors_bogota.json` |

### 24.4 Publicación

- **Producción:** https://sinergiavialab.cuadreb.com, servido desde el equipo Atom detrás de Cloudflare.
- **Cómo se publica:** **solo** con `vialab/sincronizar_produccion.sh` (primero con `--dry-run`). El script:
  - baja de producción los conteos de los evaluadores (`evaluacion/conteos/`, `estado.json`, `log.jsonl`), porque producción es la fuente de verdad de esos datos;
  - sube todo lo demás con `rsync` sin `--delete`;
  - **nunca sube `metodologia/chat/`**, la transcripción interna.
- **Caché:** Cloudflare guarda los `.js` en caché, así que al cambiar `nav.js` o `csvdl.js` se sube el parámetro `?v=AAAAMMDD` en todas las páginas.
- **Desde la tarde del 16-dic-2026:** producción corre como servicio systemd (`vialab.service`, `serve.py --config`). Admite escritura solo para el conteo de evaluadores (con clave) y protege `/admin` y las revisiones con la cuenta de administración. Se verificó que `/metodologia/chat/` responde 404 en producción.

---

## Anexo A. Parámetros consolidados

| Componente | Parámetro | Valor | Archivo |
|---|---|---|---|
| Detector v2 | modelo, `imgsz`, `conf`, `half` | YOLO11x, 1280, 0,2, sí | `track.py` |
| Seguimiento v2 | buffer, ReID, umbrales | 100 cuadros (5 s), sí, 0,3/0,1/0,35/0,8 | `botsort_vial.yaml` |
| Recortes | mínimo de cuadros por track, margen | 8, 15 % | `track.py` |
| Geometría | VP2, horizonte | (1430, 188), y = 188 | `scenes/20230908_v2.json` |
| Unión de fragmentos | tolerancia, coexistencia máxima | max(0,6 s; 3 × dispersión mediana), 1 s | `analyze.py` |
| Conductores | fracción de cuadros superpuestos | ≥ 40 % | `analyze.py` |
| Peatones | track mínimo | 20 cuadros (1 s) | `analyze.py` |
| Velocidad | puntos y duración mínimos | 10 cuadros, 0,5 s | `analyze.py` |
| Cinemática | cota de aceleración, rechazo de atípicos | ±4 m/s², 2,5 σ | `kinematics.py` |
| VLM clase fina | modelo, temperatura, `num_ctx`, `num_predict`, lado de imagen, confianza mínima | qwen3.8:27b, 0, 3072, 160, 448 px, 0,5 | `classify_vlm.py`, `analyze.py` |
| Candidatos de patineta | velocidad de persona | > 8 km/h | `classify_vlm.py` |
| Ficha técnica | imágenes, lado, `num_predict`, hilos, muestra de carros | 2, 384 px, 320, 4, 1.500 (`random_state` 0) | `vehicle_attrs.py` |
| Ficha v2 (prueba) | actores, temperatura, `num_ctx`, prompt | 1.062, 0, 4096, ~1.670 tokens | `ficha_v2.py` |
| Buses del SITP | fuente de la mezcla, mapeos de norma | flota vinculada jun+nov 2023; "(<) A EURO IV" → Euro III; "Euro V con filtro" → Euro V | `emisiones.py` (`factores_flota`, `SERVICIO_SITP`) |
| Cruce A/B | tolerancia temporal | 1,5 s | `cross_validate.py` |
| Verificación de motos | ventana, brecha, salto, IoU de coexistencia, apariencia mínima, confianza del juez | 6 s, 3 s, 80 px + 40 px/s, < 0,3 (≥ 5 cuadros), 0,75, ≥ 0,8 | `verify_new.py` |
| Benchmark | IoU de unión, consenso | 0,45, ≥ 2 modelos | `bench_eval.py` |
| Ensamble v3 | IoU WBF, pesos, mínimos de una sola fuente, fusionado, IoS | 0,55, (1; 0,9; 1), (0,25; 0,30; 0,35), 0,25, 0,85 | `ens_common.py` |
| Paradas | umbral de detenido, duración mínima | < 1 m/s, ≥ 2 s | `paradas.py` |
| Sentidos | cambio de carril, contravía | ≥ 0,6 carriles; ≥ 1 s y ≥ 50 px | `sentidos.py` |
| Clasificador de buses | modelo, épocas, tamaño, semilla, pliegues | yolo11s-cls, 25, 224 px, 0, 4 por segmento | `buses_entrenar.py` |
| Evaluación humana | semilla, tolerancia de emparejamiento | 20230908, ±2 s | `config/asignaciones.json`, `/admin` |

## Anexo B. Glosario breve

- **Actor:** cualquier usuario de la vía detectado (vehículo, bicicleta, patineta, peatón).
- **Track:** secuencia de detecciones con un mismo ID.
- **Fragmento:** track parcial de un actor cuyo ID cambió.
- **Juego de líneas:** tres líneas transversales de conteo (A: las vigentes; B: las más lejanas).
- **VP2:** punto de fuga de las rectas transversales a la vía.
- **Punto de apoyo:** centro del borde inferior de la caja.
- **VLM:** modelo de visión y lenguaje.
- **VSP:** potencia específica del vehículo (kW/t).
- **opMode:** modo de operación del modelo MOVES de la EPA.
- **Tier 2:** factores de emisión promedio por tecnología, de la guía EMEP/EEA.
- **Fuerza de fuente Q:** emisión por unidad de longitud de vía y de tiempo (g/km/s).
