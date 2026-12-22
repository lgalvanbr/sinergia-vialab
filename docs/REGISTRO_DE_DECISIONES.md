# Registro de decisiones y errores

**Proyecto:** Tráfico y emisiones a partir de video (Bogotá, 8-sep-2023), grupo SinergIA, Universidad de los Andes.
**Periodo cubierto:** 21-oct-2026 al 16-dic-2026. **Última actualización:** 16-dic-2026.

**Cómo leer este registro**
- Las entradas van en orden cronológico. Las horas son las de la conversación de trabajo, en UTC (Bogotá = UTC−5).
- **Tipos de entrada:**
  - **D** = decisión de método o de diseño;
  - **E** = error encontrado y corregido;
  - **H** = hallazgo que motivó decisiones;
  - **O** = decisión operativa (infraestructura, publicación).
- **Quién decidió:**
  - **Usuario**: el investigador responsable lo pidió o lo eligió;
  - **Claude, aprobado por el usuario**: propuesta del asistente que el usuario confirmó;
  - **Claude (técnica)**: decisión de implementación que se informó al usuario en el mismo mensaje;
  - **Agente, verificado**: entrega de un subagente que el orquestador revisó.
- **Archivos:** el proyecto no tiene control de versiones (no hay commits). Cada entrada cita los archivos afectados. Las rutas sin prefijo son relativas a `/opt/vialab/`; `resultados/` es `/datos/20230908/resultados/`.
- **Detalle técnico:** está en `METODOLOGIA.md`. La transcripción interna de la conversación está disponible a solicitud.

---

## 21-oct-2026: Arranque, detección, geometría de la escena y conteo multilínea

**D-01 · 21:03–21:06 · Plan de trabajo y prioridad de ejecución**
- **Decisión:** se propuso un plan por fases. La fase 0 es el entorno; la 1, contar y seguir actores; la 2, velocidad y densidad; la 3, clases finas; la 4, el visor. El usuario pidió empezar de inmediato, sin esperar a cerrar el plan, y usar a fondo la GPU.
- **Alternativas:** el cronograma por semanas que se propuso al inicio.
- **Quién:** usuario.
- **Impacto:** se procesó todo el día de una vez y se refinó por iteraciones con validación visual.

**D-02 · 21:06 · IA de visión local para los casos borde**
- **Decisión:** usar un modelo de visión y lenguaje (`qwen3.8:27b` en Ollama) en el equipo Atom para clasificar motos eléctricas, patinetas, etc., en paralelo con YOLO en la RTX 5090.
- **Alternativas:**
  - detector de vocabulario abierto (YOLO-World o Grounding DINO);
  - reentrenar YOLO con 1–2 mil recortes etiquetados (queda como trabajo futuro; ver D-32).
- **Quién:** usuario.
- **Archivos:** `classify_vlm.py`.

**E-01 · 21:16 · Falta de memoria en el equipo Atom**
- **Qué pasó:** al cargar `qwen3.8:27b` (~18 GB), el Atom se quedó sin memoria y el kernel detuvo un servicio ajeno (`llama-server`, ~62 GB).
- **Corrección:**
  - no se reinició el servicio ajeno, porque se desconocían sus parámetros;
  - se adoptaron salvaguardas: revisar la memoria libre antes de cargar, un vigilante que detiene los procesos propios por debajo de ~8 GB libres, y no tocar las rutas publicadas del usuario.
- **Quién:** el usuario indicó que el servicio no era crítico y pidió no afectar sus otros servicios publicados.
- **Impacto:** ninguno en los datos. La regla quedó en la memoria del proyecto (`atom-cuidado-memoria.md`).

**D-03 · 21:19–21:20 · Primera medición completa para validar a ojo**
- **Decisión:** correr YOLO en los 28 videos con 4 procesos en paralelo (~60 cuadros/s por proceso), mientras el VLM clasifica los recortes que van saliendo.
- **Quién:** usuario.
- **Archivos:** `track.py`, corrida `runs/20230908` (v1).

**D-04 · 21:20 · Configuración v1 del detector**
- **Decisión:** YOLO11x con pesos COCO, imagen a 1280 px, confianza ≥ 0,2, clases persona, bicicleta, carro, moto, bus y camión. Seguimiento ByteTrack con tolerancia a oclusiones de 3 s.
- **Razón:** es el detector estándar más preciso disponible en Ultralytics. La resolución de 1280 px es la nativa del video.
- **Quién:** Claude (técnica).
- **Archivos:** `track.py`, `bytetrack_vial.yaml`.

**D-05 · 21:03–21:20 · Reloj de los datos**
- **Decisión:** la hora de cada cuadro se calcula como la hora del nombre del archivo más el número de cuadro dividido por 20 fps.
- **Alternativa propuesta y no ejecutada:** contrastarla con OCR de la hora impresa en la imagen [pendiente].
- **Quién:** Claude (técnica).
- **Archivos:** `track.py` (`start_time`).

**D-06 · 21:37 · Escala de velocidad sin medidas de campo**
- **Decisión:** calibrar el periodo de las marcas de carril con la distancia entre ejes de vehículos identificables: Toyota Fortuner (2,75 m) en la calzada cercana y Hyundai Atos (2,38 m) en la lejana.
- **Incertidumbre declarada:** ±15 %.
- **Alternativa:** medir la longitud real de las marcas. Se pidió al usuario y no estaba disponible; queda pendiente medirla en campo o con ortofoto.
- **Quién:** Claude, aprobado por el usuario.
- **Archivos:** `scenes/20230908_v2.json` (`_calibracion`).

**H-01 · 21:37 · Peatones inflados**
- **Hallazgo:** se registraron ~2.500 "apariciones" de peatones en 1 h, porque el seguimiento se corta y la misma persona se cuenta varias veces.
- **Corrección:** los peatones se reportan como apariciones con un track de al menos 1 s, y las personas sobre motos o bicicletas se marcan como conductores (`analyze.py`: `mark_riders`).
- **Quién:** Claude (técnica).

**H-02 · 21:41 · La marca de las motos no es legible**
- **Hallazgo:** el VLM devolvió "desconocida" en el 100 % de las motos.
- **Decisión:** no usar la marca de las motos como variable.
- **Quién:** Claude (técnica).

**E-02 · 21:41 · Los videos de validación no se veían**
- **Causas:**
  - se guardaron fuera de la carpeta de trabajo del usuario;
  - al MP4 le faltaba la opción `faststart`, que un reproductor web necesita para empezar a reproducir sin descargar el archivo completo.
- **Corrección:** las salidas van a `resultados/` y todos los MP4 se codifican con `-movflags +faststart`.
- **Impacto:** ninguno en los datos.

**D-07 · 21:46–21:49 · Horizonte, zona de detección y opciones de línea**
- **Decisión:** el usuario pidió que la línea de conteo quedara cerca de la cámara, para evitar dobles conteos de actores lejanos, y que no se escaparan los actores tapados. Se propusieron:
  - cuatro horizontes de exclusión (H0–H3);
  - cuatro opciones de línea (L1–L4), medidas sobre el día completo en cruces, dobles sospechosos, cruces frágiles y motos.
- **Evidencia:** L2, la línea cercana, casi reduce a la mitad los dobles conteos (182 frente a 329), pero cuenta ~290 motos menos. 951 actores cruzaron solo L1 y 493 solo L2. La unión simple de dos líneas sobrecuenta.
- **Quién:** usuario (pidió las propuestas); Claude (midió).
- **Archivos:** `resultados/propuesta_lineas.jpg`, `resultados/propuesta_horizonte.jpg`.

**E-03 / D-08 · 21:51–21:52 · Líneas oblicuas trazadas a ojo, reemplazadas por transversales al punto de fuga lateral**
- **Qué pasó:** las líneas propuestas tenían pendiente ≈ −0,6 elegida sin una regla geométrica. Cruzaban cada carril en un punto distinto a lo largo de la vía, lo que desincroniza el conteo entre carriles. El usuario dibujó una línea roja y preguntó por el criterio.
- **Decisión:** toda línea de conteo es transversal a la vía en el suelo, es decir, apunta al punto de fuga lateral VP2 ≈ (1430, 188), sobre el horizonte y ≈ 188.
- **Evidencia:** la línea del usuario coincide con la transversal teórica y con el cierre pintado de la bahía del paradero.
- **Quién:** usuario (criterio y línea); Claude (formalización geométrica).
- **Archivos:** `scenes/20230908_v2.json` (`vp_transversal`, `horizonte_y`, `gates`), `resultados/criterio_transversal.jpg`.

**D-09 · 21:52–21:53 · Líneas del juego A (primera versión)**
- **Decisión:**
  - la línea principal es la línea roja del usuario;
  - la secundaria es una transversal cercana que pasa por (560, 720);
  - el límite lejano de la zona va por (300, 420);
  - se descarta lo que está por encima del horizonte.
- **Quién:** usuario ("listo, haz eso").

**E-04 · 21:58 · La máscara gris empeoraba la detección**
- **Qué pasó:** pintar de gris lo que queda fuera de la zona antes de pasar el cuadro a YOLO bajó la confianza de un bus de 0,90 a 0,40 e hizo desaparecer motos.
- **Corrección:** YOLO recibe la imagen completa y la zona se aplica después, filtrando por el punto de apoyo en el suelo. La corrida v2 se reinició sin máscara.
- **Quién:** Claude (técnica), informado al usuario.
- **Archivos:** `track.py` conserva la opción `--scene`, pero la corrida vigente no la usa. `analyze.py` aplica `in_roi`.
- **Impacto:** se descartó la primera versión de la corrida v2.

**D-10 · 21:55–21:59 · Seguimiento v2: BoT-SORT con re-identificación**
- **Decisión:** BoT-SORT con re-identificación por apariencia y 5 s de tolerancia a oclusiones (`track_buffer` 100), sin compensación de movimiento porque la cámara es fija. 5 procesos en paralelo.
- **Evidencia:** en el clip de prueba los tracks bajaron de 209 a 60.
- **Alternativa:** ByteTrack con 3 s de tolerancia (v1).
- **Quién:** Claude, aprobado por el usuario.
- **Archivos:** `botsort_vial.yaml`, `runs/20230908_v2/`.

**O-01 · 21:59 · Servidor propio con soporte de *Range***
- **Decisión:** el servidor estándar de Python no permite saltar a un punto del video, y con un video de 2 h 20 min eso es necesario.
- **Quién:** Claude (técnica).
- **Archivos:** `serve.py`.

**D-11 · 21:53–22:01 · Time-lapse con multiplicadores y contador acumulado**
- **Decisión:** generar un video del día completo en tiempo real y un time-lapse ×10, con multiplicadores de ×0,5 a ×16 (hasta ×160 sobre el time-lapse), un panel de conteo acumulado por tipo y franja, y un "+1" en cada cruce.
- **Quién:** usuario.
- **Archivos:** `render.py`, `finalize.sh`, `hub/`.

**D-12 · 22:05–22:06 · Tercera línea, la lejana (F2)**
- **Decisión:** se evaluaron cuatro candidatas (F1–F4) por la cobertura de los 6.927 actores que cruzan la línea principal. Se eligió F2 por (300, 490), con 95,8 % de cobertura. F4 pierde 1 de cada 5 actores en la calzada cercana.
- **Quién:** Claude propuso; el usuario aceptó y pidió además validar con las tres líneas.
- **Archivos:** `resultados/propuesta_linea_lejana.jpg`, `scenes/20230908_v2.json`.

**D-13 · 22:08 · Validación por actor con tres líneas y más campo de recolección**
- **Decisión:**
  - cada actor recibe un nivel: validado en 3 líneas en orden coherente, 2 líneas o recuperado con 1;
  - los fragmentos del mismo actor con distinto ID se unen;
  - la zona de recolección se amplía hasta la transversal por (215, 300) para seguir a los vehículos antes de la primera línea;
  - la densidad se mide desde la línea lejana hacia la cámara.
- **Razón (del usuario):** "si ese elemento pasa por las 3 líneas está correcto". Además, deja más campo de recolección a los vehículos que van entrando.
- **Quién:** usuario (idea); Claude (implementación).
- **Archivos:** `analyze.py` (`merge_fragments`, `validate`), `scenes/20230908_v2.json` (`roi`, `zona_medicion`).

**E-05 · 22:10 · 35 % de actores con "orden dudoso"**
- **Causa:** no se asignaba el sentido de marcha, así que los actores que vienen hacia la cámara se evaluaban como si se alejaran.
- **Corrección:** asignar el sentido. Con 10 videos, el orden dudoso bajó al 0,2 % y el 83 % de los actores quedó validado en 3 líneas.
- **Archivos:** `analyze.py`.

**E-06 · 22:17 · Panel lateral del video desbordado**
- **Qué pasó:** con todas las categorías visibles, la sección de validación se cortaba y una etiqueta se montaba sobre su número.
- **Corrección:** se compactó el panel.
- **Archivos:** `render.py`.

**E-07 · 22:27 · Bucle de espera bloqueado**
- **Qué pasó:** un bucle esperaba a que terminara un proceso buscándolo con `pgrep`, pero `pgrep` encontraba la línea de comando del propio bucle y la espera no terminaba nunca.
- **Corrección:** esperar por el número de proceso.
- **Impacto:** ninguno.

**D-14 · 22:15–22:28 · Traslado de las clasificaciones del VLM entre corridas**
- **Decisión:** trasladar a v2 las clases de v1. Cada recorte viejo se asigna al track nuevo con mayor IoU (≥ 0,5) en el mismo cuadro. Se trasladaron 1.170 de 1.186.
- **Razón:** no repetir horas de inferencia en el Atom.
- **Quién:** Claude (técnica).
- **Archivos:** `remap_vlm.py`.

**D-15 · 22:35–22:37 · Página de revisión humana de casos borde**
- **Decisión:**
  - solo se revisan los casos borde (patinetas, motos y bicicletas eléctricas, bicitaxis y "otros");
  - la página muestra el recorte, el cuadro completo, la hora, la franja, la velocidad, el nivel de validación y la clase, confianza y razón del VLM;
  - la decisión humana tiene prioridad sobre la IA en el análisis.
- **Quién:** usuario.
- **Archivos:** `hub/revision.html`, `export_review.py`, `serve.py`, `resultados/hub/revision/validaciones.json`.

**E-08 · 22:37 · Dos clasificadores simultáneos en el Atom**
- **Qué pasó:** el clasificador de v1 arrancó otra vuelta con los IDs viejos y le quitaba velocidad al de v2.
- **Corrección:** se detuvo el de v1.
- **Impacto:** ninguno en los datos.

**D-16 · 22:40–22:42 · Indicadores de velocidad**
- **Decisión:** reportar la mediana, el percentil 85, el % sobre 50 km/h (límite urbano) y el % bajo 10 km/h, por tipo y calzada. Incluye histograma de 2 km/h, velocidad frente a flujo y frente a densidad por minuto.
- **Quién:** usuario (pidió el análisis); Claude (eligió los indicadores).
- **Archivos:** `hub/index.html`, `export_hub.py`.

**H-03 · 22:42 · Día sin congestión fuerte**
- **Hallazgo:** como máximo hubo ~3 vehículos a la vez en la zona de medición. El día sirve como línea base. El caso de "poco flujo y mucha densidad" habrá que buscarlo en otro día.

**E-09 · 22:43–22:57 · Desfase de hasta 3,3 s al concatenar los videos**
- **Qué pasó:** algunos archivos traen unos cuadros de menos que 6.000. Al concatenar los 28 segmentos renderizados, el video del visor se adelantaba frente a las gráficas: duraba 8.396,65 s en vez de 8.400 s.
- **Corrección:** cada segmento renderizado dura exactamente 5 min.
- **Impacto:** solo en la visualización. Los datos no se afectaron, porque cada cuadro lleva su hora real.
- **Archivos:** `render.py`.

**E-10 · 22:43 · Regeneración sobre el video en uso**
- **Qué pasó:** el video se escribía directamente sobre el que sirve el visor, y se cortaba si alguien lo estaba viendo.
- **Corrección:** se genera aparte y se reemplaza de una vez al final.
- **Archivos:** `finalize.sh`.

---

## 22-oct-2026: Clases finas, ficha técnica, emisiones y revisión humana

**H-04 · 00:09 (22-oct) · Las patinetas pasaron de 3 a 85**
- **Hallazgo:** el VLM reclasificó como patinetas a personas que YOLO había detectado como peatones o conductores.
- **Decisión:** priorizar la revisión humana en este orden: patinetas, bicicletas eléctricas, bicitaxis y una muestra de 30–40 motos eléctricas.
- **Quién:** Claude, aprobado por el usuario.

**O-02 · 03:09–14:52 · Publicación temporal del visor**
- **Decisión:** se publicó el visor con un servidor de solo lectura que rechaza escrituras (403). Solo se agregó una ruta propia, sin reemplazar las rutas publicadas del usuario, y se verificó la configuración antes y después. Cuando el servidor se detuvo, se quitó solo esa ruta y se comprobó que la configuración quedara idéntica a la original.
- **Quién:** usuario (lo pidió); Claude (restricciones).

**D-17 · 14:53 · Ficha técnica para todos los vehículos motorizados**
- **Decisión:** el VLM estima tipo, servicio, marca, modelo, rango de año, combustible, cilindraje y norma, con confianza, a partir de dos recortes por vehículo y sin leer placas.
- **Orden de procesamiento:** buses y camiones (por su peso en las emisiones), motos, una muestra de 1.500 carros estratificada por bloques de 10 min y luego el resto de carros.
- **Ejecución:** corrió de noche con un vigilante de memoria, y un actualizador recalculaba los visores cada 30 min.
- **Quién:** el usuario pidió "sacar hasta las marcas de los vehículos y motores" (21-oct 21:19); Claude diseñó la ficha.
- **Archivos:** `vehicle_attrs.py`, `extract_crops.py`, `actualizar.sh`.

**D-18 · 14:59 · Factores de emisión EMEP/EEA 2023 Tier 2**
- **Decisión:** usar la guía oficial EMEP/EEA 2023 (actualización 2024, COPERT 5.8), capítulo 1.A.3.b.i-iv, tablas Tier 2 3-17 a 3-26, en g/km por tecnología.
- **Razón:** es una fuente oficial, pública y trazable, con categorías de bus urbano (midi, estándar, articulado, GNV, híbrido) y de motos.
- **Alternativas no adoptadas por ahora:** factores dependientes de la velocidad (Tier 3/COPERT) y factores modales de MOVES (trabajo futuro).
- **Quién:** Claude, aprobado por el usuario (que lo aceptó al revisar el Hub 2.0).
- **Archivos:** `parse_eea.py`, `build_factores.py`, `ref/factores_emision_eea2023.json`.

**E-11 · 15:00–15:05 · Errores de lectura de las tablas EMEP/EEA**
- **Qué pasó:**
  - en las tablas de PM, el valor viene en una línea aparte encima de la fila, y el parser automático lo asociaba mal;
  - el **PM2.5 de los buses Euro IV** quedó mal leído;
  - la fila de camiones de gasolina de más de 3,5 t tiene PM = 0.
- **Corrección:**
  - extracción bloque por bloque y curaduría manual;
  - verificación de varios valores contra el texto original;
  - corrección del PM2.5 de los buses Euro IV;
  - la fila de camiones de gasolina > 3,5 t no se usa.
- **Control:** un bus articulado diésel Euro V queda con NOx 6,26 g/km y PM2.5 0,101 g/km.
- **Impacto:** se corrigió antes de publicar las emisiones.

**D-19 · 15:05 · Supuestos iniciales de emisiones**
- **Decisión:**
  - **Norma:** la declarada por el VLM; si no la declara, se deduce del año con las fechas de la UE. Se documentó desde el principio que este supuesto **subestima** las emisiones (revisado en D-45).
  - **Vehículos sin ficha:** promedio de su clase y calzada.
  - **Eléctricos:** 0 en escape.
- **Quién:** Claude (técnica), declarado al usuario como supuesto.
- **Archivos:** `emisiones.py`.

**D-20 · 15:05 · Fuerza de fuente**
- **Decisión:** la emisión por intervalo se expresa como `Q = Σ EF_i / Δt` (g/km/s) para los vehículos que cruzan la línea principal.
- **Razón:** es comparable entre intervalos y utilizable directamente en un modelo de dispersión.
- **Quién:** Claude (técnica).

**E-12 / D-21 · 14:55–15:08 · Aceleración sesgada por la regla de perspectiva**
- **Qué pasó:** con el término de perspectiva ajustado solo a las pocas marcas de un tramo corto, un vehículo a velocidad constante parecía acelerar o frenar según su sentido. Los carros de la calzada cercana salían "frenando" a −3,6 m/s² de mediana.
- **Corrección (autocalibración):** se elige el término `c` para que la aceleración mediana de carros y motos validados sea ~0, y se reajustan `a` y `b` a las marcas. Resultado:
  - cercana: de −3,59 a −0,08 m/s²;
  - lejana: de +0,76 a +0,07 m/s².
- **Supuesto:** en flujo libre, carros y motos no aceleran en promedio.
- **Verificación:** los buses frenan al llegar al paradero (−1,6 m/s²) y aceleran al salir (+2,4 m/s²). Las motos conservan un sesgo, así que su aceleración individual es indicativa.
- **Quién:** Claude (técnica), informado al usuario.
- **Archivos:** `calib_ruler.py`, `scenes/20230908_v2.json` (`c_fijo`; la escena previa está en `20230908_v2.antes_calib.json`), `analyze.py` (`Ruler`).

**D-22 · 14:54 · Cinemática, VSP y modos MOVES**
- **Decisión:**
  - ajuste de movimiento uniformemente acelerado por vehículo, con rechazo de atípicos y aceleración acotada a ±4 m/s²;
  - VSP de livianos con la fórmula de Jiménez-Palacios (1999);
  - potencia de tracción escalada de MOVES para buses y camiones;
  - modos de operación de MOVES.
- **Razón:** el VSP es la variable con más probabilidad de correlacionar con los contaminantes a 10 s.
- **Quién:** Claude (técnica).
- **Archivos:** `kinematics.py`.

**E-13 · 15:07 · Conflicto de nombres en el visor**
- **Qué pasó:** una variable llamada `top` chocaba con la global del navegador `window.top`.
- **Corrección:** se renombró.
- **Archivos:** `hub2/`.

**D-23 · 15:07–15:08 · Hub 2.0 separado y cruce con contaminantes en el navegador**
- **Decisión:** un visor aparte para flota y emisiones. El cruce con contaminantes se calcula en el navegador, sin que el archivo salga del equipo, con desfases de −120 a +180 s.
- **Verificación:** con datos sintéticos retrasados 60 s, el cálculo encontró exactamente ese desfase.
- **Quién:** Claude (técnica).
- **Archivos:** `export_hub2.py`, `hub2/`.

**D-24 · 21:17 · Botón de un clic "Moto combustión" en la revisión**
- **Decisión:** la corrección más frecuente se hace con un solo clic (tecla 4). Las 28 correcciones anteriores se migraron a ese botón.
- **Quién:** usuario.
- **Archivos:** `hub/revision.html`.

**E-14 / D-25 · 21:18–21:38 · El VLM sobredetecta motos eléctricas**
- **Evidencia:**
  - primera muestra: 6 de 31 motos eléctricas eran correctas;
  - revisión completa: **20 de 251 (~8 %)**.
  - En cambio, las patinetas fueron 81 de 85 correctas.
- **Decisión:** una moto solo cuenta como eléctrica si una persona la confirmó. Las demás pasan a combustión, marcadas `electrica_no_confirmada`, en el conteo y en las emisiones, incluso cuando la ficha dice "eléctrica". La regla quedó en la memoria del proyecto para los próximos días de medición.
- **Razón:** aceptar la IA habría inflado los eléctricos y bajado las emisiones de forma artificial.
- **Quién:** el usuario aportó la evidencia; Claude propuso la regla y el usuario la aceptó.
- **Impacto:** las motos eléctricas del Hub 1 pasaron de 254 a 6 (y luego a 20) confirmadas. En las emisiones, 57 "eléctricas" de la ficha pasaron a combustión.
- **Archivos:** `analyze.py`, `emisiones.py`, `ia-sobredetecta-motos-electricas.md`.

**D-26 · 21:35–21:39 · Conjunto de datos etiquetado de Bogotá**
- **Decisión:** guardar todas las fotos etiquetadas para entrenar modelos propios.
- **Fuente de cada etiqueta:**
  - oro = revisión humana (442 actores);
  - plata = IA;
  - bronce = solo YOLO.
- **Recomendaciones:**
  - dividir por video y no por imagen, porque los recortes consecutivos son casi idénticos;
  - enmascarar el fondo;
  - juntar más días para las clases raras.
- **Quién:** usuario (lo pidió); Claude (diseño).
- **Archivos:** `export_dataset.py`, `resultados/dataset_bogota_20230908/`.

---

## 23-oct-2026: Completar la ficha y doble validación con el juego B

**E-15 · 09:10 · 2.131 fallos en la pasada nocturna de la ficha**
- **Causas:**
  - ~1.570 respuestas cortadas: el modelo devolvía JSON con formato y el límite de 140 tokens lo truncaba;
  - 557 fallos de conexión con el Atom bajo carga.
- **Corrección:**
  - el límite pasó a 320 tokens;
  - un rescate conserva los pares clave–valor completos;
  - se reintentaron solo los fallidos, sin errores.
- **Resultado:** 6.533 vehículos con ficha; 244 (3,7 %) con factor imputado.
- **Archivos:** `vehicle_attrs.py`, `runs/20230908_v2/ficha/`.

**H-05 · 09:12–15:06 · Los pesados dominan las emisiones locales**
- **Hallazgo (supuesto anterior):** buses y camiones son el 14 % del tráfico y aportan ~87 % del NOx y ~79 % del PM2.5 de escape. Los carros dominan el CO y el CO₂.
- **Lectura:** si el NO₂ o el PM2.5 responden a algo, debería verse en la serie de pesados más que en el conteo total.

**D-27 · 15:32 · Segundo juego de tres líneas (B), independiente**
- **Decisión:** el usuario observó que "algunas motos y vehículos se escapan" y pidió tres líneas más lejanas, procesadas de forma independiente, manteniendo las actuales, para ver cuánto varían.
- **Implementación:** transversales a VP2 por (238, 345), (252, 385) y (270, 430).
- **Quién:** usuario.
- **Archivos:** `scenes/20230908_v2_B.json`, `analyze.py --tag B`.

**D-28 · 15:34 · Emparejamiento A/B**
- **Decisión:**
  1. primero, emparejar por mismo seguimiento (6.625 pares);
  2. después, por hora, franja, sentido y grupo, con el desfase típico y una tolerancia de 1,5 s, uno a uno (210 pares).
- **Evidencia:**
  - acuerdo total del 86,7 %; motos 69,9 %; carros 96,5 %; correlación por minuto de 0,905;
  - hojas de contacto de muestras de "solo A" y "solo B" confirmaron que son vehículos reales.
- **Quién:** Claude (técnica). Propuso adoptar el combinado A+B como conteo oficial; quedó sujeto a la verificación de D-29.
- **Archivos:** `cross_validate.py`, `runs/20230908_v2/cruce_AB/`.

**D-29 · 15:35 · Verificación vehículo a vehículo de las motos nuevas de B**
- **Decisión:** el usuario pidió cruzar vehículo a vehículo para que las motos que parecen nuevas lo sean realmente y no se cuenten dos veces. Criterios:
  - candidatas de A a ±6 s en el mismo video, franja y sentido;
  - coexistencia en el cuadro (prueba fuerte de que son distintas);
  - continuidad de la trayectoria;
  - similitud de apariencia;
  - juez visual (VLM) con las dos fotos.
- **Quién:** usuario (lo pidió); Claude (criterios).
- **Archivos:** `verify_new.py`.

**E-16 · 15:49 · El juez visual era permisivo y había un error en la prueba de continuidad**
- **Qué pasó:**
  - la primera pasada marcó 74 duplicados;
  - al revisar a ojo, el juez decía "misma moto" ante motos distintas (roja contra negra, incluso una bicicleta contra una moto);
  - la prueba de continuidad permitía saltos de ~800 px;
  - 43 motos no tenían recorte guardado.
- **Corrección:**
  - salto máximo de 80 px + 40 px por segundo de brecha;
  - un duplicado exige juez "misma" con confianza ≥ 0,8 **y** similitud de apariencia ≥ 0,75;
  - las 43 motos se recortaron del video.
- **Resultado:** 210 nuevas confirmadas, 29 posibles duplicados y 6 dudosas.
- **Lección:** el VLM no sirve como juez de identidad con conductores de casco y chaqueta oscuros. Su veredicto "misma" requiere evidencia adicional.

**D-30 · 15:50 · Revisión humana de pares y regla del combinado**
- **Decisión:**
  - una página muestra cada par A–B para marcar "misma moto", "distintas" o "no sé", y la decisión humana tiene prioridad;
  - el combinado oficial es todo A + las nuevas confirmadas de B;
  - los duplicados y los dudosos no suman hasta revisarse.
- **Quién:** Claude, aprobado por el usuario.
- **Estado al 16-dic:** 1 de 35 pares revisado.
- **Archivos:** `hub/revision_pares.html`, `resultados/hub/revision/pares.json`.

---

## 24-oct al 5-nov-2026: Navegación, comparación de detectores y conteo manual

**E-17 · 24-oct 19:07 · El servidor local "se cayó"**
- **Causa:** los servidores lanzados desde el panel del navegador de la aplicación de escritorio se cierran cuando la aplicación cierra ese panel.
- **Corrección:** el servidor corre como proceso independiente (`setsid nohup`). Se ofreció instalarlo como servicio del sistema; queda pendiente de decisión.
- **Impacto:** ninguno en los datos; se conservaron las 443 validaciones.

**D-31 · 3-nov 21:14 · Navegación común y página "Líneas A/B"**
- **Decisión:**
  - una barra igual en todas las páginas y una portada;
  - una página con el video de los dos juegos de líneas, donde cada actor lleva un color según su estado;
  - contadores A, B y combinado, y el acuerdo por minuto.
- **Estado "solo B sin verificar":** las clases que no se verificaron vehículo a vehículo (142 actores) suman, marcadas.
- **Quién:** usuario (lo pidió); Claude (diseño de estados).
- **Archivos:** `nav.js`, `build_ab.py`, `render_ab.py`, `site/lineas/`.

**E-18 · 3-nov 21:18 · Sobreconteo del combinado en la portada**
- **Qué pasó:** la portada mostraba 14.685 porque sumaba también los actores de B que A ya había contado.
- **Corrección:** se corrigió a 7.850, el mismo valor de la página A/B.
- **Impacto:** solo en la presentación.

**D-32 · 4-nov 17:57–18:06 · Comparación de detectores, con LocateAnything como auditor**
- **Decisión:** el usuario propuso NVIDIA LocateAnything-3B. Se recomendó usarlo como **auditor de lo que pierde YOLO, no como detector**, por su costo: ~2 s por cuadro frente a 14 ms, y hay ~168.000 cuadros. Se compararon 5 modelos en 308 cuadros:
  - YOLO11x;
  - YOLO26x;
  - RF-DETR Large;
  - YOLO11x con mosaico;
  - LocateAnything-3B.
- **Referencia:** un objeto es real si lo ven 2 o más modelos. Los objetos que ve un solo modelo pasan a revisión humana.
- **Quién:** usuario (autorizó las descargas y la prueba); Claude (diseño).
- **Archivos:** `bench_*.py`, `bench/`.

**E-19 · 4-nov 18:18–18:29 · Descarga del modelo de NVIDIA colgada**
- **Qué pasó:** la descarga del primer archivo de pesos se quedó en 1,08 GB. El cliente de Hugging Face no avanzaba con el almacenamiento Xet.
- **Corrección:** descarga con `curl` con reintentos y reanudación, y verificación de la huella SHA-256 contra la publicada.
- **Impacto:** ninguno.

**O-03 · 4-nov · Entornos separados para modelos nuevos**
- **Decisión:** RF-DETR va en `.venv_rf` y LocateAnything en `.venv_la`, para no tocar el entorno que ya funciona.
- **Quién:** Claude (técnica).

**H-06 · 4-nov 19:08 · Resultados del benchmark [provisional, sin revisión de los objetos únicos]**
- **Recall total:**
  - YOLO11x + mosaico 92,2 %;
  - YOLO11x 87,7 %;
  - YOLO26x 86,7 %;
  - RF-DETR 86,4 % (el mejor en motos, 92,1 %);
  - LocateAnything 78,7 %, unas 130 veces más lento y con confusiones de clase.
- **Recomendación:** combinar el mosaico y RF-DETR. LocateAnything solo es para investigación no comercial, por su licencia.
- **Pendiente:** la revisión humana de 169 objetos únicos.
- **Archivos:** `bench/comparacion.csv`.

**D-33 · 5-nov 04:44–04:50 · Visor para evaluadores humanos**
- **Decisión:**
  - página separada, **sin resultados ni anotaciones del modelo**, para no sesgar a los evaluadores;
  - video original con solo la línea roja de conteo, la misma línea principal del modelo;
  - botones con las categorías definidas por el usuario (carro, camioneta, moto, bus, camión, bicicleta, patineta, otro). Claude agregó "Otro" para lo que no encaje;
  - cada clic guarda el segundo exacto, para comparar evento por evento.
- **Quién:** usuario (categorías); Claude (diseño).
- **Archivos:** `site/evaluacion/`, `render_eval.py`.

**E-20 · 5-nov 04:50 · La hora salía "NaN:NaN:NaN" en la evaluación**
- **Causa:** la hora se tomaba del nombre `seg_0810` sin quitar el prefijo `seg_`.
- **Corrección:** se quitó el prefijo y se borraron todos los datos de prueba.
- **Impacto:** ninguno, porque no había conteos reales.

---

## 10-dic-2026: Datos descargables y producción

**E-21 · 15:52 · Servidor apagado después del reinicio del equipo (9-dic)**
- **Corrección:** se relanzó como proceso independiente. Sigue pendiente decidir si se instala como servicio del sistema.

**D-34 · 15:52–15:55 · Exportación de todos los datos**
- **Decisión:** 17 tablas CSV (después 22) más los videos, con un diccionario de columnas y un zip.
- **Verificación:** las series maestras suman lo mismo que los visores: 7.498 con el juego A y 7.850 combinados.
- **Quién:** usuario (lo pidió).
- **Archivos:** `export_datos.py`.

**D-35 · 15:57–15:59 · Botón "CSV" en cada gráfica**
- **Decisión:** descarga exactamente lo que se ve, con los filtros activos. Usa punto decimal y UTF-8 con BOM para que Excel abra bien las tildes.
- **Quién:** usuario (lo pidió); Claude (formato).
- **Archivos:** `csvdl.js`.

**E-22 · 15:58 · El botón CSV aparecía en lugares indebidos o con datos incompletos**
- **Qué pasó:**
  - el detector automático de tablas ponía botón a las leyendas de las gráficas;
  - dos gráficas (año de modelo y VSP) solo tienen algunas etiquetas en el eje, así que su CSV salía con filas sin nombre.
- **Corrección:** se excluyeron las leyendas y esas gráficas se registraron con todas sus etiquetas.

**O-04 · 15:59–16:02 · Paso a producción**
- **Decisión:** el usuario pidió pasar a producción. Se publicó en https://sinergiavialab.cuadreb.com, servido desde el Atom:
  - `rsync` sin `--delete`, con simulación previa;
  - comparación previa de las páginas de producción con las locales;
  - producción en modo de solo lectura.
- **Quién:** usuario.

**E-23 · 16:01 · Caché de Cloudflare**
- **Qué pasó:** producción seguía entregando la barra vieja y sin botones CSV, porque Cloudflare guardaba los `.js` en caché y no hay acceso a su panel para limpiarla.
- **Corrección:** se agregó un parámetro de versión (`?v=AAAAMMDD`) a esos archivos en todas las páginas. Queda como regla al cambiar `nav.js` o `csvdl.js`.

**D-36 · 16:16–16:24 · Sitio de descargas documentado**
- **Decisión:** una página solo para descargar, con una ficha por cada CSV:
  - qué es;
  - de dónde sale (cadena de pasos P1–P9);
  - cómo se calcula;
  - advertencias, columnas y una imagen representativa.
- Se agregaron CSV para las gráficas que no tenían uno propio.
- **Quién:** usuario.
- **Archivos:** `docs_datos.py`, `export_datos.py`, `make_thumbs.py`, `site/descargas/`.

---

## 16-dic-2026: Preparación del artículo, trabajo en paralelo y decisiones de hoy

**D-37 · 19:45 · Diseño del estudio de conteo humano supervisado**
- **Decisión:**
  - cada segmento de 5 min lo cuentan 2 personas de forma independiente, y 6 segmentos las 3, para poder medir el acuerdo entre personas;
  - un segmento de práctica común con protocolo escrito;
  - orden aleatorio por evaluador;
  - evaluadores ciegos al modelo;
  - emparejamiento evento a evento a ±2 s;
  - adjudicación de desacuerdos con clips de ±3 s.
- **Métricas propuestas:** ICC o α de Krippendorff, κ de Cohen, MAE/MAPE, Bland–Altman, precisión/recall/F1 por evento y matriz de confusión.
- **Recomendación:** contar tipos principales en el conteo y dejar las subclases para una segunda pasada sobre fotos, porque las subclases vuelven el conteo más lento y bajan el acuerdo entre personas [decisión del usuario pendiente de confirmar].
- **Quién:** Claude propuso; el usuario respondió "empieza con eso".

**D-38 · 20:49 · Frentes de trabajo en paralelo**
- **Decisión del usuario:** conteo supervisado con registro de actividad en `/admin`, medición por tramo, más cómputo de detección para "no perder nada", sentidos de circulación, modelo de buses por color y forma, e investigación del parque automotor para mejorar la ficha. Todo con agentes en paralelo coordinados.
- **Reglas de coordinación (Claude):**
  - cada agente trabaja en sus propios archivos;
  - en la GPU, solo un trabajo pesado: detección hasta ~20 GB y buses hasta ~8 GB;
  - el Atom no se toca hasta tener un plan;
  - el despliegue, la navegación común y el trabajo del Atom los integra el orquestador;
  - no se descarga nada sin autorización.
- **Quién:** usuario (frentes); Claude (coordinación).

**D-39 · 21:01 · Conteo supervisado: asignación, acceso y tablero**
- **Asignación (semilla 20230908):**
  - práctica común en `seg_0740`, excluida de las métricas;
  - 27 segmentos con 2 evaluadores, 7 por cada pareja;
  - 6 triples (07:55, 08:15, 08:45, 09:00, 09:20, 09:40);
  - 20 segmentos por evaluador.
- **Acceso:** clave por evaluador, con comparación en tiempo constante y espera ante fallos, y cuenta de administración para `/admin`.
- **Registro:** cada guardado queda en `log.jsonl`.
- **Tablero:** avance, ritmo, humano frente al modelo (A y A+B), acuerdo (r e ICC(2,1)) y F1 por evento a ±2 s.
- **Quién:** agente, verificado por Claude. El usuario aprobó desplegarlo en D-44.
- **Archivos:** `serve.py`, `eval_metrics.py`, `config/asignaciones.json`, `site/evaluacion/`, `site/admin/`.
- **Pendientes:**
  - los conteos y `estado.json` se pueden leer públicamente (no tienen datos personales);
  - las métricas no tienen todavía una versión reproducible en Python.

**H-07 · 21:05 · Investigación del parque automotor**
- **Hallazgos:**
  - el supuesto de las fechas de la UE subestima las emisiones (por ejemplo, un camión de 2018 sale Euro VI cuando en Colombia sería Euro IV);
  - TransMilenio troncal no tenía buses eléctricos en sep-2023;
  - los taxis son amarillos por norma desde 1987;
  - las motos eléctricas fueron el 0,33 % de las ventas de 2022;
  - ~30 % de lo que circula en Bogotá está matriculado fuera;
  - no hay una tabla de Bogotá por combustible, año y marca.
- **Archivos:** `resultados/investigacion/parque_automotor_bogota.md`, `ref/priors_bogota.json`.

**E-24 · 21:14 · La detección preliminar de paradas inflaba la zona del fondo**
- **Causa:** el umbral de "detenido" era de 6 px/s. Al fondo la escala baja a ~0,7–1,3 px/m, así que el umbral equivalía a varios m/s y contaba como detenidos a buses que avanzaban despacio.
- **Corrección:** escala en m/s por franja de 10 px de altura, a partir del p85 de los carros, con umbral < 1 m/s durante ≥ 2 s. Las detenciones pasaron de 237 a 177.
- **Hallazgo asociado:** la "zona C" preliminar eran tres sitios: dos paraderos (C1 y C2) y un semáforo (C3).
- **Quién:** agente, verificado.
- **Archivos:** `paradas.py`, `runs/20230908_v2/analysis/paradas_*.csv`.

**E-25 · 21:14 · Contravías falsas en las calzadas**
- **Qué pasó:** 78 "contravías" de calzada eran tracks de 3 a 8 cuadros, recuperados con una sola línea, en los que el signo del desplazamiento es ruido.
- **Corrección:** una contravía confirmada exige un track de al menos 1 s, un desplazamiento de al menos 50 px y no haber sido recuperada con una sola línea. Quedaron 83 confirmadas, 77 de ellas en la ciclorruta.
- **Archivos:** `sentidos.py`.

**E-26 · 21:14–21:31 · La ficha llamó "TransMilenio articulado" a buses rígidos**
- **Evidencia:** dos agentes independientes (paradas y clasificador de buses) encontraron que los buses rojos y blancos con frente verde, padrones de ~12 m sin fuelle, estaban etiquetados como articulados troncales. Son ~60 % de los buses rojos, y no apareció ningún articulado real porque la vía no es troncal.
- **Impacto:** se les aplicaba el factor de bus articulado, más alto que el de un padrón.
- **Corrección:** ver D-46.

**E-27 · 21:31 · Lectura errónea de color en vistas frontales de buses**
- **Qué pasó:** en las vistas frontales, el reflejo del parabrisas salía como "azul" y el acento verde lima del frente como "amarillo".
- **Corrección:** reglas que tratan el azul-cian poco saturado como vidrio y el lima poco saturado como acento.
- **Archivos:** `buses_rasgos.py`.

**D-40 · 21:31 · Clasificador de buses: validación y aceptación**
- **Decisión:**
  - validación cruzada de 4 pliegues por segmento de 5 min, para no mezclar tracks ni segmentos entre entrenamiento y validación;
  - se usa el último checkpoint, para no elegir el modelo mirando la validación;
  - las métricas se reportan como "contra etiquetas débiles": 94,6 % de exactitud por track y 88,4 % balanceada;
  - los 46 "eléctricos candidatos" **no se aceptan sin confirmación humana**, por analogía con D-25;
  - el nivel de modelo de chasis (64 %) no se usa para emisiones.
- **Quién:** agente, verificado.
- **Archivos:** `buses_*.py`, `runs/20230908_v2/buses/`.

**D-41 · 20:49–21:40 · Reprocesamiento con detector en conjunto (v3)**
- **Decisión:** reprocesar el día con YOLO11x en imagen completa, YOLO11x en mosaico (cada 2 cuadros) y RF-DETR Large, fusionados por cuadro con Weighted Boxes Fusion y seguidos con BoT-SORT sin ReID. La configuración se ajustó con un barrido en el benchmark.
- **Quién:** el usuario pidió "más cómputo, no perder nada"; el agente lo implementa.
- **Estado:** **en curso**; no hay informe final.
- **Riesgo documentado:** las decisiones humanas están indexadas por el `track_id` de v2. Hay que trasladarlas antes de adoptar v3.
- **Archivos:** `ens_*.py`, `track_ens.py`, `ens_botsort.yaml`, `runs/20230908_v3/`.

**D-42 · 21:40 · Autorizaciones del usuario**
- **Decisión:** el usuario autorizó en un mismo mensaje:
  - el despliegue a producción del conteo con clave y de las páginas nuevas;
  - A (normas colombianas);
  - B (descarga de datos abiertos);
  - C (prueba nocturna del prompt v2);
  - la corrección de los buses;
  - documentar todas las decisiones y guardar la conversación, porque "la metodología es muy importante".
- **Quién:** usuario.

**D-43 · 21:40 · Conservación de la conversación como fuente metodológica**
- **Decisión:** se archivó la conversación completa (mensajes, herramientas y subagentes) como respaldo de este registro. Es material interno y está disponible a solicitud.
- **Quién:** usuario.

**D-44 · 16-dic · Producción con escritura protegida**
- **Decisión:** producción pasa de solo lectura a escritura **solo** para el conteo de evaluadores con clave. `/admin` y las páginas de revisión quedan protegidos con la cuenta de administración (`proteger_validaciones`). No se sobrescriben conteos existentes. El servicio se reinicia por su PID, sin afectar otros servicios.
- **Quién:** usuario (autorizó); Claude (ejecución).
- **Ejecución:** se hizo la tarde del 16-dic-2026. Producción corre como servicio systemd (`vialab.service`) con `serve.py --config`. Se verificó que `/metodologia/chat/` responde 404 en producción.
- **Archivos:** `serve.py`, la configuración de evaluadores (con permisos restringidos; las claves no se documentan) y `nav.js` (versión `?v=20261216b`).

**D-45 · 16-dic · Normas de emisión: de las fechas de la UE a la normativa colombiana (A)**
- **Decisión:**
  - el nivel Euro de cada vehículo se deduce de su **año estimado** con la tabla colombiana de `ref/priors_bogota.json`, construida con la Res. 910/2008, la Res. 1111/2013, la Ley 1972/2019 y la Res. 762/2022;
  - la norma declarada por el VLM ya no tiene prioridad, porque la infería con calendario europeo, y solo se usa si no hay año;
  - hay tres escenarios: **probable** (central), **mínimo legal** (pesimista) y **fechas UE** (supuesto anterior, solo para sensibilidad).
- **Alternativas:**
  - mantener las fechas de la UE: descartado porque subestima;
  - usar solo el mínimo legal: descartado como escenario central porque muchos importados superaban el mínimo; se conserva como cota pesimista.
- **Resultado** (`runs/20230908_v2/analysis/emisiones_sensibilidad_normas.csv`, con los buses del SITP según la flota oficial, D-50):
  - NOx: 4.628 g/km (central), 5.825 (pesimista) y 3.787 (UE);
  - PM2.5: 64,1 / 74,4 / 40,7 g/km.
- **Pendiente:** tomar la flota troncal del catálogo de buses. La del SITP ya se resolvió en D-50.
- **Quién:** Claude propuso (a partir de la investigación); el usuario aprobó.
- **Archivos:** `emisiones.py` (`tabla_norma`, `--escenario`), `docs_datos.py` (P8).

**D-46 · 16-dic · Corrección de buses rígidos: de articulado a padrón**
- **Decisión:** un bus que la ficha llamó `bus_articulado_transmilenio` y que el clasificador de buses no asigna a `tm_troncal_articulado` se reasigna a `bus_urbano_sitp`. Así pasa al factor "Urban Diesel Buses Standard 15–18 t" y queda marcado `_corregido_articulado`.
- **Quién:** Claude propuso; el usuario aprobó.
- **Archivos:** `emisiones.py`, `runs/20230908_v2/buses/predicciones.csv`.
- **Reinterpretación de los mismos buses:** ver E-28.

**D-47 · 16-dic · Descarga de datos abiertos (B)**
- **Decisión:** descargar:
  - el Informe 87 de TransMilenio (ago-2023), con la flota por norma y edad;
  - los aforos de la Secretaría Distrital de Movilidad, con la composición del tráfico;
  - el parque automotor del RUNT (datos.gov.co `vsbi-pju6`), revisando antes su licencia.
- **Quién:** usuario.
- **Resultado:**
  - **Flota vinculada del SITP** (datosabiertos.bogota.gov.co, `flota-vinculada-del-sitp`, CC-BY-4.0): descargada. Son 3 archivos (cortes de junio y noviembre de 2023 y el diccionario), ~2,5 MB, sin matrículas, en `datos_externos/flota_sitp_tm/`. Se usa en D-50.
  - **Informe 87:** la URL conocida responde 404. Lo reemplaza la flota vinculada.
  - **RUNT `vsbi-pju6`:** el portal exige iniciar sesión, así que no se descargó. Queda pendiente de que el usuario dé acceso.
  - **Aforos de la SDM:** el portal CKAN ya no lista "Conteo Vehículos CGT"; la organización SDM solo publica 5 datasets. No se descargó.

**D-48 · 16-dic · Prueba nocturna del prompt v2 de la ficha (C)**
- **Decisión:**
  - comparar v2 (con catálogo, rasgos visuales y priors) frente a v1, **solo sobre vehículos con etiqueta humana**;
  - 2–3 hilos en el Atom con el vigilante de memoria;
  - se adopta solo si no empeora ningún campo y mejora 5 puntos o más en marca o norma.
- **Quién:** usuario.
- **Ejecución** (`ficha_v2.py`):
  - 1.062 actores: los 443 con etiqueta humana más los buses contables;
  - temperatura 0 y `num_ctx 4096` (el prompt tiene ~1.670 tokens);
  - vigilante de memoria con umbral de 8 GB.
- **Evaluación** (`priors_apply.py` → `resultados/evaluacion/priors_v2.md`): bootstrap con IC del 95 % y post-proceso bayesiano con un prior de moto eléctrica entre 0,2 % y 1 % y suavizado de Laplace.
- [actualizar tras prueba v2]

**D-49 · 16-dic · Documentación metodológica**
- **Decisión:** redactar `METODOLOGIA.md` (borrador de Métodos y material suplementario) y este registro, y publicarlos como página web junto a las descargas y los visores.
- **Quién:** usuario (lo pidió).

**D-50 · 16-dic · Buses del SITP: factor esperado por servicio con la flota oficial**
- **Decisión:** la norma de los buses del SITP ya no sale del año que estima la IA. Cada bus recibe el factor **esperado** de su servicio:
  - el servicio se reconoce por la librea, con `buses/predicciones.csv`;
  - el factor se pondera con la mezcla real de tipo, combustible y norma de la flota vinculada oficial (cortes de junio y noviembre de 2023);
  - "(<) A EURO IV" se toma como Euro III (supuesto conservador) y "Euro V con filtro" como Euro V de la EEA.

  578 buses usan la mezcla.
- **Alternativas:**
  - el año de la ficha de la IA: se conserva como `--buses ficha`, solo para sensibilidad;
  - el Informe 87: no disponible.
- **Evidencia:** la flota oficial confirma casi exactamente las cifras de la flota zonal que la investigación había extraído del buscador: Euro V 43 %, Euro VI GNC 16,5 % y eléctricos 14,7 %.
- **Efecto** en el escenario central: el NOx total pasa de 5.058 a 4.628 g/km y el PM2.5, de 80,2 a 64,1. Los pesados aportan el 86,6 % del NOx y el 72,7 % del PM; los buses solos, el 67,8 % del NOx.
- **Consecuencia:** los 46 buses que la IA llamó eléctricos, sin confirmación humana, reciben el factor esperado de su servicio y ya no cuentan como cero (`quien_emite.csv`: 240 g/km de NOx).
- **Quién:** orquestador (Claude), dentro de la autorización A/B del usuario.
- **Archivos:** `emisiones.py` (`factores_flota`, `SERVICIO_SITP`, `--buses flota|ficha`), `sensibilidad_normas.py`, `datos_externos/flota_sitp_tm/`.

**E-28 · 16-dic · Los buses rojos no son padrones "duales"**
- **Qué pasó:** los 222 "zonales rojos" (rojo con frente verde) se habían descrito como padrones duales.
- **Corrección:** al revisar un recorte (`08.25.00-08.30.00`, track 3728) se concluyó que son **buses zonales rígidos con la librea nueva de TransMilenio**. Se tratan como servicio zonal URBANO.
- **Pendiente:** confirmación humana.
- **Archivos:** `emisiones.py` (`SERVICIO_SITP`).

**O-05 · 16-dic · Publicación solo con script**
- **Decisión:** producción se publica **solo** con `sincronizar_produccion.sh`. El script:
  - baja de producción los conteos de los evaluadores, porque producción es la fuente de verdad de esos datos;
  - sube lo demás sin `--delete`;
  - **nunca sube `metodologia/chat/`**.
- **Razón:** evitar publicar la transcripción interna y evitar sobrescribir conteos reales.
- **Quién:** orquestador (Claude).

**D-51 · 16-dic · La comparación con las cifras anteriores no está aislada**
- **Decisión:** declarar como limitación que, entre el 23-oct y hoy, cambiaron cuatro cosas a la vez:
  1. la prioridad año/norma;
  2. la tabla de normas;
  3. la corrección a padrón;
  4. la flota oficial.

  La tabla de sensibilidad solo aísla parcialmente los cambios 2 y 4. Queda pendiente una ablación paso a paso (METODOLOGIA §21.1).
- **Quién:** orquestador (Claude).

**D-52 · 16-dic · Conteo humano por clic sobre el video**
- **Pedido del usuario:** contar tocando la pantalla sobre cada vehículo mientras corre la escena, en lugar de tocar botones, cambiando de categoría con la rueda del mouse; que no se cuente doble y que quede qué se encontró y dónde.
- **Decisión:** segundo modo en la misma página de evaluadores ("Clic en el video"). Cada clic guarda segundo, punto (x, y) en píxeles del video 1280×720, categoría, subcategoría y el actor del seguimiento que había bajo el punto (cajas a 5 por segundo, fragmentos ya unidos por actor; `export_cajas_clic.py` → `evaluacion/cajas/`). Un segundo clic sobre un actor ya contado, o sin caja a menos de 60 px y 1,2 s de otro clic, se guarda con `dup = true` y no suma (ni en la página, ni en el servidor, ni en /admin).
- **Por qué:** registra la posición de cada observación humana, lo que permite medir por separado los actores que el modelo no detectó (clic sin caja) y los errores de clase (`clase_modelo` frente a la categoría humana). Las cajas no se muestran al evaluador para no sesgar el conteo.
- **Limitación:** el anti-doble conteo depende del seguimiento: si el modelo partió un actor en dos ID no unidos, un segundo clic sí sumaría. Los clics `dup` se conservan para medirlo.
- **Quién:** usuario (idea) y orquestador (Claude) (diseño).

**D-53 · 17-dic · Patrones periódicos, dispersión y paradas de bus (`patrones_dispersion.py`, página /patrones/)**
- **Pedido del usuario:** análisis de patrones y movimientos periódicos, modelo del comportamiento y la dispersión de la contaminación en el tiempo, y efecto de las paradas de bus (detención y arranque) en la calidad del aire.
- **Decisiones:**
  1. Periodicidad por autocorrelación del flujo por segundo (suavizado de 10 s) y pico interpolado entre 60 y 200 s. Resultado: ciclo semafórico de 119,8 s (v3: 119,7 s), estable entre 116 y 122 s en ventanas de 20 min.
  2. Emisión como fuente lineal Q [g/m/s] = Σ FE/1000 de los vehículos que cruzan en cada segundo.
  3. Dispersión con fuente lineal gaussiana a nivel del suelo con reflexión, σz urbano de Briggs (McElroy-Pooler) más σz0 = 1,5 m, retardo x/u y suavizado σy/u. Seis escenarios meteorológicos supuestos (no hay viento medido); geometría supuesta con centros de calzada a 5, 12 y 20 m.
  4. Paradas: modelo de potencia del bus (16 t, CdA 6 m², Cr 0,008, ρ 0,95, η 0,30, ralentí 0,58 g/s de diésel, frenado 1 m/s²) frente a pasar sin parar. El exceso de combustible se convierte con FE/(CO2/3,16) del propio bus; los eléctricos suman cero.
- **Por qué:** el pulso de 120 s es la firma más clara para cruzar con las mediciones de 10 s; el modelo es simple, transparente y calibrable con esas mediciones (medido ≈ fondo + k·modelado).
- **Límites:** sin meteorología, sin química NO→NO₂, sin cañón urbano, PM2.5 solo de escape. La concentración en el andén del paradero supone pluma estacionaria (cota superior). La corrida v2 subcuenta motos (3 % del NOx).
- **Quién:** usuario (pregunta) y orquestador (Claude) (método).

---

## Resumen de errores encontrados y corregidos

| ID | Fecha | Error | Corrección | ¿Afectó datos publicados? |
|---|---|---|---|---|
| E-01 | 21-oct | Falta de memoria en el Atom detuvo un servicio ajeno | vigilante de memoria y límite de hilos | no |
| E-02 | 21-oct | videos sin `faststart` y en una carpeta no accesible | `resultados/` + `faststart` | no |
| E-03 | 21-oct | líneas de conteo oblicuas trazadas a ojo | transversales al punto de fuga lateral | sí: definió el conteo vigente |
| E-04 | 21-oct | la máscara gris empeoraba YOLO | imagen completa y filtro por punto de apoyo | sí: se rehízo la corrida v2 |
| E-05 | 21-oct | 35 % de "orden dudoso" por sentido no asignado | asignación del sentido; 0,2 % | sí: se corrigió antes de publicar |
| E-06 | 21-oct | panel del video desbordado | compactación | no |
| E-07 | 21-oct | espera con `pgrep` que se encontraba a sí misma | espera por PID | no |
| E-08 | 21-oct | dos clasificadores simultáneos en el Atom | se detuvo el de v1 | no |
| E-09 | 21-oct | desfase de hasta 3,3 s al concatenar videos | segmentos de exactamente 5 min | solo la visualización |
| E-10 | 21-oct | regeneración sobre el video en uso | reemplazo atómico | no |
| E-11 | 22-oct | PM2.5 de buses Euro IV mal leído (PM en línea aparte) | curaduría manual y verificación | sí: se corrigió antes de publicar |
| E-12 | 22-oct | aceleración sesgada (−3,6 m/s² en carros) | autocalibración de perspectiva (`c_fijo`) | sí: aceleración y VSP |
| E-13 | 22-oct | variable `top` chocaba con `window.top` | renombrada | no |
| E-14 | 22-oct | sobredetección de motos eléctricas (20/251) | solo cuentan las confirmadas por una persona | sí: conteo y emisiones |
| E-15 | 23-oct | 2.131 fallos de la ficha (truncamiento y conexión) | 320 tokens, rescate y reintento | sí: cobertura de la ficha |
| E-16 | 23-oct | juez visual permisivo; continuidad de ~800 px | criterio estricto y 80 px + 40 px/s | sí: combinado A+B |
| E-17 | 24-oct | servidor cerrado junto con la aplicación de escritorio | proceso independiente | no |
| E-18 | 3-nov | combinado de la portada en 14.685 (doble suma) | 7.850 | solo la presentación |
| E-19 | 4-nov | descarga de pesos colgada | `curl` con reanudación y SHA-256 | no |
| E-20 | 5-nov | hora "NaN" en la evaluación (prefijo `seg_`) | se quitó el prefijo | no |
| E-21 | 10-dic | servidor apagado tras reiniciar el equipo | relanzado | no |
| E-22 | 10-dic | botones CSV en leyendas y ejes incompletos | exclusión y registro completo | no |
| E-23 | 10-dic | caché de Cloudflare servía `.js` viejos | versión `?v=` en las URL | no |
| E-24 | 16-dic | paradas infladas al fondo (umbral en px/s) | escala en m/s por franja; 237 → 177 | provisional |
| E-25 | 16-dic | contravías de calzada por ruido de tracks cortos | criterio de confirmación | provisional |
| E-26 | 16-dic | buses rígidos etiquetados como articulados | reasignación a padrón (D-46) | sí: emisiones de buses |
| E-27 | 16-dic | color de buses mal leído en vista frontal | reglas de vidrio y acento | provisional |
| E-28 | 16-dic | buses rojos descritos como padrones "duales" | zonales rígidos con la librea nueva de TM (servicio URBANO) | sí: emisiones de buses (pendiente de confirmación humana) |
| — | 22-oct a 16-dic | supuesto de normas UE (subestima las emisiones) y norma de los buses tomada del año que estima la IA | tabla colombiana con tres escenarios (D-45) y flota oficial del SITP (D-50) | sí: emisiones; NOx central 4.628 g/km |
| — | 21-oct | unión simple de dos líneas sobrecuenta | unión de fragmentos por `t_ref` | sí: definió el conteo vigente |
| — | 21-oct | peatones inflados por cortes de seguimiento | track ≥ 1 s y conductores excluidos | sí: serie de peatones |

**Conteo:** 53 decisiones de método y diseño (D-01 a D-53), 5 decisiones operativas (O-01 a O-05), 7 hallazgos (H-01 a H-07) y 31 errores o supuestos corregidos (E-01 a E-28, más tres correcciones de diseño).
