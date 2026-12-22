"""Documentación de cada tabla descargable: qué es, de dónde sale, cómo se calcula y advertencias.

Cadena común (pasos referenciados con P1…P9 en 'origen'):
"""
PASOS = [
    ("P1", "Video", "28 archivos de 5 min de una cámara fija en Bogotá, 8-sep-2023 07:40–10:00, 1280×720 a 20 cuadros/s. La hora sale del nombre de cada archivo más el número de cuadro."),
    ("P2", "Detección y seguimiento", "YOLO11x (pesos COCO de Ultralytics, imagen a 1280 px, confianza ≥ 0,2) detecta persona, bicicleta, carro, moto, bus y camión en cada cuadro; BoT-SORT con re-identificación por apariencia les da un ID que se mantiene hasta 5 s de oclusión. Corre en la RTX 5090 local."),
    ("P3", "Escena y líneas de conteo", "Zona de recolección y tres franjas (calzada cercana hacia la cámara, ciclorruta central, calzada lejana alejándose). Juego A: tres líneas transversales a la vía (lejana, principal = línea roja definida con el usuario, secundaria) dirigidas al punto de fuga lateral. Un actor se cuenta al cruzar; si cambia de ID entre líneas se une; si solo cruza una línea (tapado en las otras) se recupera."),
    ("P4", "Velocidad", "Regla en metros a partir de las marcas de carril (periodo calibrado con la distancia entre ejes de vehículos conocidos) y del punto de fuga; perspectiva autocalibrada para que los carros en flujo libre no muestren aceleración neta. Margen ±15 %."),
    ("P5", "Clase fina con IA de visión", "Modelo de visión local qwen3.8:27b (Ollama, en la Atom) mira el recorte de motos, bicis y personas rápidas y propone clase fina (moto de combustión/eléctrica, patineta, bici eléctrica, bicitaxi…)."),
    ("P6", "Revisión humana", "Una persona revisó los 443 casos borde en la página de revisión; sus decisiones mandan sobre la IA. Regla derivada: una moto solo cuenta como eléctrica si una persona lo confirmó (la IA acertó 20 de 251)."),
    ("P7", "Ficha técnica por vehículo", "El mismo modelo de visión ve dos recortes de cada vehículo motorizado contado (6.533) y estima tipo, servicio, marca, modelo, rango de año, combustible, cilindraje y norma Euro, con confianza. No lee placas."),
    ("P8", "Factores de emisión", "Guía EMEP/EEA 2023 (actualización 2024, COPERT 5.8), tablas Tier 2 3-17 a 3-26, en g/km por tecnología. A cada vehículo se le asigna categoría según su ficha y norma Euro según su AÑO estimado con la tabla de normas de Colombia (Res. 910/2008, Res. 1111/2013, Ley 1972/2019, Res. 762/2022; escenario central 'probable', con 'mínimo legal' y 'fechas UE' como sensibilidad). Los buses rígidos que la IA llamó articulados se corrigen a padrón con el clasificador de buses. Los buses del SITP (servicio reconocido por la librea: zonal, alimentador, complementario, troncal) no usan el año estimado por la IA: reciben el factor ESPERADO de su servicio, ponderado por la mezcla real de tipo, combustible y norma de la flota vinculada oficial de TransMilenio (cortes de junio y noviembre de 2023, datos abiertos CC-BY-4.0). Sin ficha usable: promedio de su clase y franja."),
    ("P9", "Doble validación", "Juego B: tres líneas más lejanas, procesadas de forma independiente. Se cruzan actor por actor con A (mismo seguimiento o misma hora/franja/tipo). Las motos que solo vio B se verificaron una a una (coexistencia en cuadro, continuidad de trayectoria, apariencia y juez visual) para no contarlas dos veces."),
]

DOCS = {
    "serie_maestra_10s.csv": {
        "titulo": "Serie maestra cada 10 s", "grupo": "Series de tiempo",
        "que_es": "Una fila por intervalo de 10 s con todo lo que muestran las gráficas de los hubs: conteo por tipo y calzada, velocidad, densidad, peatones, doble validación y fuerza de emisión. Es la resolución pensada para cruzar con las mediciones de contaminantes de 10 s.",
        "origen": ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9"],
        "calculo": "Conteos = actores que cruzan la línea principal en el intervalo. Velocidades = media de los vehículos que cruzan. Densidad = promedio de vehículos presentes en la zona de medición en cada cuadro. Q (g/km/s) = suma de los factores de emisión de los vehículos que cruzan ÷ duración del intervalo.",
        "advertencias": "Intervalos sin cruces tienen conteo 0 y velocidad vacía. La hora es la de inicio del intervalo."},
    "serie_maestra_1min.csv": {"titulo": "Serie maestra cada 1 min", "grupo": "Series de tiempo", "igual_a": "serie_maestra_10s.csv"},
    "serie_maestra_5min.csv": {"titulo": "Serie maestra cada 5 min", "grupo": "Series de tiempo", "igual_a": "serie_maestra_10s.csv"},
    "densidad_por_segundo.csv": {
        "titulo": "Densidad por segundo", "grupo": "Series de tiempo",
        "que_es": "Cuántos vehículos (carro, moto, bus, camión, bicicleta) hay en promedio dentro de la zona de medición en cada segundo, por calzada. Es la gráfica de densidad del Hub 1.",
        "origen": ["P1", "P2", "P3"], "calculo": "Por cada cuadro se cuentan las cajas cuyo punto de apoyo cae entre la línea lejana y la cámara; se promedian los 20 cuadros de cada segundo.",
        "advertencias": "No incluye peatones. Un vehículo muy tapado en un cuadro puede no estar."},
    "actores_contados.csv": {
        "titulo": "Actores contados (uno por fila)", "grupo": "Actores",
        "que_es": "Cada vehículo, bicicleta o patineta que cruzó la línea de conteo (7.498 con el juego A), con hora, calzada, sentido, clase, velocidad, validación por líneas, ficha técnica, factores de emisión y cinemática. Todas las demás tablas se pueden reconstruir desde aquí.",
        "origen": ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8"], "calculo": "Una fila por actor contado después de unir fragmentos del mismo actor. Los factores de emisión son los de su categoría y norma.",
        "advertencias": "Marca, modelo y año son estimaciones de la IA (buenas para tipo y combustible de buses y taxis, aproximadas para carros). 'ef_imputado' = True indica factor promedio de la clase."},
    "velocidades_por_tipo_calzada.csv": {
        "titulo": "Velocidades por tipo y calzada", "grupo": "Velocidad y cinemática",
        "que_es": "Media, percentiles 15/50/85, mínimo y máximo de velocidad (km/h) por tipo de actor y calzada. Es la gráfica de rangos del análisis de velocidades.",
        "origen": ["P1", "P2", "P3", "P4"], "calculo": "Velocidad de cada actor = pendiente de su posición en metros contra el tiempo dentro de la zona calibrada; luego estadísticos por grupo.",
        "advertencias": "±15 % por la calibración. Los buses de la calzada cercana salen lentos porque frenan en el paradero."},
    "histograma_velocidades.csv": {
        "titulo": "Histograma de velocidades", "grupo": "Velocidad y cinemática",
        "que_es": "Cuántos actores hay en cada tramo de 2 km/h, por tipo. Es el histograma del análisis de velocidades.",
        "origen": ["P1", "P2", "P3", "P4"], "calculo": "Conteo de actores contados por intervalos [v, v+2) km/h.", "advertencias": "±15 %."},
    "cinematica_por_segundo.csv": {
        "titulo": "Cinemática por vehículo y segundo", "grupo": "Velocidad y cinemática",
        "que_es": "Para cada vehículo con al menos 1 s en la zona calibrada: velocidad, aceleración, potencia específica (VSP) y modo de operación MOVES en cada segundo.",
        "origen": ["P1", "P2", "P3", "P4"], "calculo": "Ajuste de movimiento uniformemente acelerado por vehículo en su paso (2–5 s), aceleración acotada a ±4 m/s². VSP de livianos con la fórmula de Jiménez-Palacios; buses y camiones con la potencia escalada de MOVES. Modo MOVES según velocidad, VSP y aceleración.",
        "advertencias": "La aceleración individual es indicativa (ventanas cortas); las distribuciones por clase son más robustas. Las motos muestran un sesgo entre calzadas."},
    "modos_operacion_por_clase.csv": {
        "titulo": "Modos de operación por clase", "grupo": "Velocidad y cinemática",
        "que_es": "Qué fracción del tiempo pasa cada clase en frenado, ralentí, crucero y aceleración (modos de operación del modelo MOVES de la EPA). Es la gráfica de modos del Hub 2.0.",
        "origen": ["P1", "P2", "P3", "P4"], "calculo": "Suma de vehículo-segundos por modo sobre la tabla de cinemática por segundo.", "advertencias": "Mismas de la cinemática."},
    "vsp_histograma.csv": {
        "titulo": "Distribución de potencia específica (VSP)", "grupo": "Velocidad y cinemática",
        "que_es": "Vehículo-segundos por tramo de 2 kW/t de potencia específica, por clase. Es la gráfica de VSP del Hub 2.0.",
        "origen": ["P1", "P2", "P3", "P4"], "calculo": "Histograma de la columna vsp_kwt de la cinemática por segundo, valores recortados a [−20, 40].", "advertencias": "Indicativa."},
    "flota_composicion.csv": {
        "titulo": "Composición de la flota", "grupo": "Flota y emisiones",
        "que_es": "Cuántos vehículos hay de cada clase, tipo, combustible y tecnología/norma. Son las gráficas de combustible, norma y tipos del Hub 2.0.",
        "origen": ["P1", "P2", "P3", "P7", "P8"], "calculo": "Conteo de vehículos con ficha técnica agrupados.", "advertencias": "Estimado por IA a partir de la imagen."},
    "anio_modelo.csv": {
        "titulo": "Año de modelo estimado", "grupo": "Flota y emisiones",
        "que_es": "Cuántos vehículos hay de cada año de modelo estimado, por clase. Es la gráfica de año de modelo del Hub 2.0.",
        "origen": ["P1", "P2", "P3", "P7"], "calculo": "Punto medio del rango de años que estimó la IA, redondeado.", "advertencias": "El año es la estimación menos precisa de la ficha (±3–5 años)."},
    "marcas_modelos.csv": {
        "titulo": "Marcas y modelos", "grupo": "Flota y emisiones",
        "que_es": "Marcas y modelos identificados, con cantidad y año medio. Es la tabla de marcas del Hub 2.0.",
        "origen": ["P1", "P2", "P3", "P7"], "calculo": "Conteo por marca y modelo, excluyendo 'desconocido'.", "advertencias": "Sin placas; identificación visual aproximada."},
    "quien_emite.csv": {
        "titulo": "¿Quién emite? Tráfico frente a emisiones", "grupo": "Flota y emisiones",
        "que_es": "Para cada grupo (carros, motos, buses diésel/GNV, buses eléctricos, camiones): vehículos, % del tráfico y % de NOx, PM2.5, CO y CO₂, y gramos emitidos por km de vía en el día. Es la gráfica 'Quién emite' del Hub 2.0.",
        "origen": ["P1", "P2", "P3", "P7", "P8"], "calculo": "Suma de factores de emisión (g/km) de todos los vehículos de cada grupo = gramos que emite el grupo por cada km de vía recorrido; % sobre el total.",
        "advertencias": "Solo emisiones de escape (no frenos, llantas ni resuspensión). Factores Tier 2 promedio, sin efecto de la velocidad."},
    "factores_emision_eea2023.csv": {
        "titulo": "Factores de emisión EMEP/EEA 2023", "grupo": "Flota y emisiones",
        "que_es": "Los factores de emisión (g/km) usados, por categoría de vehículo y tecnología: CO, COVNM, NOx, CO₂ y PM2.5 de escape.",
        "origen": ["P8"], "calculo": "Extraídos de las tablas Tier 2 3-17 a 3-26 del capítulo 1.A.3.b.i-iv de la guía EMEP/EEA 2023 (upd. 2024) y verificados contra el texto original.",
        "advertencias": "Fuente: https://copert.emisia.com/wp-content/uploads/2024/07/1.A.3.b.i-iv-Road-transport-2024.pdf"},
    "emisiones_sensibilidad_normas.csv": {
        "titulo": "Sensibilidad a la tabla de normas", "grupo": "Flota y emisiones",
        "que_es": "Emisiones totales del día por km de vía y peso de los vehículos pesados con cuatro supuestos: tabla año→norma de Colombia probable (escenario central usado en todo el sitio), Colombia mínimo legal (pesimista), calendario de la Unión Europea (supuesto anterior) y, para los buses, norma por año de la ficha de IA en lugar de la flota oficial del SITP.",
        "origen": ["P7", "P8"], "calculo": "Mismo cálculo de P8 cambiando solo un supuesto por fila.",
        "advertencias": "El calendario UE subestima las emisiones en Colombia porque cada norma se adoptó años después."},
    "flota_sitp_2023.csv": {
        "titulo": "Flota oficial del SITP 2023", "grupo": "Flota y emisiones",
        "que_es": "Composición de la flota vinculada del SITP por servicio (troncal, zonal urbano, alimentador, complementario…), tipo de vehículo, norma de emisión y marca, en junio y noviembre de 2023 (el video es de septiembre). Es la base de la norma de los buses del SITP en las emisiones.",
        "origen": ["P8"], "calculo": "Conteo de buses por grupo en los archivos oficiales 'Buses del SITP en operación' de TransMilenio S.A. (datosabiertos.bogota.gov.co, dataset flota-vinculada-del-sitp, licencia CC-BY-4.0). Sin matrículas.",
        "advertencias": "Es la flota de toda la ciudad, no la que pasa por esta vía; el servicio de cada bus del video se reconoce por su librea."},
    "doble_validacion_por_actor.csv": {
        "titulo": "Doble validación A/B por actor", "grupo": "Validación",
        "que_es": "Cada actor contado por el juego A (líneas cercanas) o por el juego B (líneas lejanas) y su estado: contado por ambos, solo por A, solo por B y nuevo, duplicado, dudoso o sin verificar. Es la página Líneas A/B.",
        "origen": ["P1", "P2", "P3", "P9", "P6"], "calculo": "Emparejamiento por seguimiento o por hora/franja/sentido/tipo con el desfase típico entre juegos (tolerancia 1,5 s). Combinado = todo A + lo nuevo de B.",
        "advertencias": "'Sin verificar' = clases de B aún no verificadas vehículo a vehículo (todas menos motos); suman al combinado."},
    "doble_validacion_resumen.csv": {
        "titulo": "Doble validación A/B: resumen por tipo", "grupo": "Validación",
        "que_es": "Por tipo de actor: conteo de A, de B, combinado y de dónde sale (ambos, solo A, nuevos de B, duplicados, dudosos, sin verificar).",
        "origen": ["P9"], "calculo": "Agregado de la tabla por actor.", "advertencias": ""},
    "verificacion_motos_solo_B.csv": {
        "titulo": "Verificación de motos nuevas (solo juego B)", "grupo": "Validación",
        "que_es": "Las 245 motos que solo contó el juego B, una por fila, con el veredicto (nueva confirmada, duplicado o dudosa) y la evidencia.",
        "origen": ["P9"], "calculo": "Candidatas de A a ±6 s en la misma franja y sentido → coexistencia en cuadro (distintas), continuidad de trayectoria (posible duplicado), similitud de apariencia (características YOLO) y juez visual (qwen3.8 con las dos fotos).",
        "advertencias": "El juez visual tiende a decir 'misma moto' con conductores de ropa oscura; por eso un duplicado exige confianza ≥ 0,8 y apariencia ≥ 0,75."},
    "comparacion_detectores.csv": {
        "titulo": "Comparación de detectores", "grupo": "Validación",
        "que_es": "Qué porcentaje de los objetos reales encuentra cada detector (YOLO11x actual, YOLO26x, RF-DETR Large, YOLO11x con mosaico y NVIDIA LocateAnything-3B), por clase y zona, con su velocidad. Es la tabla de la página Comparar detectores.",
        "origen": ["P1"], "calculo": "308 cuadros de toda la mañana. Objeto real = detectado por ≥ 2 modelos o confirmado por una persona; recall = objetos reales encontrados por el modelo ÷ objetos reales.",
        "advertencias": "Preliminar: los objetos que vio un solo modelo quedan pendientes hasta revisarlos."},
    "objetos_comparacion_detectores.csv": {
        "titulo": "Objetos de la comparación de detectores", "grupo": "Validación",
        "que_es": "Cada objeto encontrado en los 308 cuadros de prueba y qué modelos lo detectaron.",
        "origen": ["P1"], "calculo": "Unión de cajas de todos los modelos con IoU ≥ 0,45.", "advertencias": "Preliminar."},
    "revisiones_humanas.csv": {
        "titulo": "Revisiones humanas", "grupo": "Validación",
        "que_es": "Todas las decisiones tomadas en las páginas de revisión: casos borde (clase correcta o corregida), pares A–B (misma moto o distintas) y detecciones (real o falso).",
        "origen": ["P6"], "calculo": "Copia directa de lo guardado en cada página.", "advertencias": ""},
    "conteos_manuales.csv": {
        "titulo": "Conteos manuales de evaluadores", "grupo": "Validación",
        "que_es": "Cada registro de los evaluadores humanos en el hub de conteo manual: segmento, segundo del video, hora, categoría y subcategoría. En el modo 'clic en el video' también el punto (x, y) donde la persona vio el actor, el actor del modelo que había bajo ese punto y si el clic fue repetido. Sirve para medir el error del modelo (incluidos los actores que el modelo no detectó) y su error de clasificación.",
        "origen": ["P1"], "calculo": "Conteo humano en la misma línea roja que usa el modelo. En el modo clic, cada clic se cruza con las cajas del seguimiento (5 por segundo, fragmentos ya unidos por actor) para marcar repetidos; las cajas no se muestran al evaluador para no sesgarlo.", "advertencias": "Se llena a medida que los evaluadores cuentan. Las filas con dup = True no suman."},
}
