# Parque automotor de Bogotá: priors para la ficha técnica del modelo de visión

Proyecto: conteo vial y emisiones a partir de video (Bogotá, 8 de septiembre de 2023). Es una investigación documental: no se descargaron conjuntos de datos y todas las cifras llevan su fuente. Las etiquetas **[ESTIMACIÓN]** y **[NO VERIFICADO]** marcan lo que no proviene directamente de una fuente.
Archivo de datos estructurados: `/opt/vialab/ref/priors_bogota.json` (secciones a–d, con `fuente` y `confianza` por entrada).

> **Advertencia principal.** El parque *registrado* en Bogotá no coincide con el tráfico *observado*. Según la SDM, cerca del 30 % de los vehículos que circulan habitualmente en Bogotá están matriculados fuera de la ciudad ([SHD, Notas de Hacienda, dic-2025](https://observatoriofiscal.shd.gov.co/sites/default/files/documentos_informacion_destacada/Primera%20Nota%20de%20Hacienda%20Distrital.pdf)). En el registro de Bogotá las motos son solo el 18 %, pero buena parte de las motos que circulan se matriculan en Funza o Soacha. Por eso las prevalencias del registro solo sirven como prior débil para marca y modelo **dentro** de una clase. La mezcla entre clases debe salir de los aforos de la SDM o de las etiquetas humanas del propio video.

---

## 1. Parque automotor registrado

### 1.1 Bogotá
| Indicador | Valor | Año | Fuente | Confianza |
|---|---|---|---|---|
| Parque registrado (RDA) | ~2,57 M (leído del gráfico); 2,6 M en 2024 | 2023/2024 | [SHD](https://observatoriofiscal.shd.gov.co/sites/default/files/documentos_informacion_destacada/Primera%20Nota%20de%20Hacienda%20Distrital.pdf) | media |
| Automóviles, camperos y camionetas | 80 % (2,1 M en 2024) | 2024 | idem | alta |
| Motocicletas | 18 % | 2024 | idem | alta |
| Buses, carga y maquinaria | 2 % | 2024 | idem | alta |
| Crecimiento del parque | 0,9 % (2023), 1,1 % (2024) | | idem | alta |
| Matrículas nuevas fósiles (sin motos) | 21.775 (2023) / 20.508 (2024) | | idem (Andemos) | alta |
| Motos registradas en Bogotá | 511.790 (Funza 373.920; Soacha 296.367) | 2023 | [RUNT 2023](https://www.runt.gov.co/sites/default/files/documentos/Balance%20de%20cifras%20del%20sector%202023%20RUNT.pdf) | media (parece stock por organismo de tránsito) |
| Vehículos de cero o bajas emisiones | 25.729; buses eléctricos 1.485 | ago-2023 | [Alcaldía](https://bogota.gov.co/mi-ciudad/ambiente/en-bogota-ruedan-mas-de-25-mil-buses-de-bajas-emisiones-contaminantes) | alta |

No se encontró una tabla pública y legible del Registro Distrital Automotor por combustible, año-modelo o marca para Bogotá. El [tablero RDA del Observatorio de Movilidad](https://observatorio.movilidadbogota.gov.co/tableros/registro-distrital-automotor) tiene esos cortes (clase, servicio, combustible, carrocería, con datos mensuales desde 2011), pero es interactivo y no se pudo leer. Es la fuente prioritaria que conviene pedir o descargar (ver §8).

### 1.2 Colombia (contexto, RUNT, 31-dic-2023)
- Total: **18.952.113** vehículos. Motos: 11.609.028 (61 %); vehículos: 7.134.588 (38 %); maquinaria y remolques: 208.497 (1 %) ([RUNT](https://www.runt.gov.co/sites/default/files/documentos/Balance%20de%20cifras%20del%20sector%202023%20RUNT.pdf)).
- Matrículas iniciales en 2023: 884.609. Por clase: motos 678.796, camionetas 99.090, automóviles 61.902, otras 44.821. Por combustible: gasolina 812.173, diésel 37.592, híbrido gasolina-eléctrico 27.694, eléctrico 6.297, otros 853 (idem).
- **Edad media por clase** (La República, 5-abr-2024, citando a MinMinas y la ANDI; el periodo no es explícito) ([fuente](https://www.larepublica.co/empresas/edad-promedio-del-parque-automotor-con-corte-a-2023-3834137)):

| Clase | Edad (años) | Clase | Edad (años) |
|---|---|---|---|
| Volqueta | 30,8 | Microbús | 21,2 |
| Camión | 26,7 | Automóvil | 19,3 |
| Bus | 26,3 | Tractocamión | 17,8 |
| Campero | 25,8 | Camioneta | 16,4 |
| Buseta | 25,7 | Motocicleta | 12,3 |

Otras fuentes dan edades medias del parque de 17,5 años (Aladda) y de 21–23 años para la carga. Bogotá tiene un parque más nuevo que el promedio nacional **[ESTIMACIÓN, no verificado]**.

### 1.3 Marcas y líneas de automóviles en el parque (Colombia, corte 2023)
Asopartes y Centro Virtual de Negocios con datos RUNT ([La República, 27-mar-2024](https://www.larepublica.co/empresas/de-cada-10-carros-que-circulan-por-las-vias-de-colombia-tres-son-de-marca-chevrolet-3829154)):

| Marca | Unidades | % | Líneas principales |
|---|---|---|---|
| Chevrolet | 991.147 | 26 | Spark, Swift, Sail, Sprint, Aveo |
| Renault | 755.512 | ~20 | Logan, R9 Brío, Twingo, Sandero, Megane |
| Mazda | 484.960 | 13 | Mazda 3, 323, Mazda 2, Allegro, 626 |
| Hyundai | 294.885 | 8 | Atos, i10, Accent, Grand i10, Elantra |
| Kia | 244.679 | 6 | Picanto, Rio, Cerato, Soul, Sephia |
| Nissan | 208.568 | 5 | – |
| Volkswagen | 158.753 | 4 | – |
| Ford | 124.935 | 3 | – |
| Daewoo | 120.593 | 3 | – |
| Fiat | 75.715 | 2 | – |
| Otras | 433.282 | 11 | – |

La tabla cubre la clase automóvil. Toyota no aparece porque su parque es sobre todo de camionetas y camperos (Hilux, Prado, Fortuner) **[ESTIMACIÓN]**.
Ventas de 2023 (vehículos recientes): 186.826 unidades. Marcas líderes: Renault, Toyota (25.940), Chevrolet (23.838) y Mazda (17.583). Modelos líderes: Renault Duster (~6.400 a noviembre), Toyota Corolla Cross (~5.350), Kia Picanto y Mazda CX-30 ([Cambio](https://cambiocolombia.com/economia/articulo/2024/1/en-2023-se-vendieron-186826-carros-en-colombia-75769-menos-que-en-2022), [La República](https://www.larepublica.co/economia/las-marcas-de-vehiculos-que-mas-compraron-los-colombianos-en-2023-3774732)).

---

## 2. Taxis de Bogotá
| Indicador | Valor | Fuente | Confianza |
|---|---|---|---|
| Taxis con tarjeta de operación | ~50.000; ~40.000 circulan de lunes a sábado (pico y placa) | [La República, sep-2023](https://www.larepublica.co/economia/dia-sin-carro-y-sin-moto-bogota-2023-taxistas-pueden-llegar-a-triplicar-ingresos-diarios-en-la-jornada-3709223) | media |
| Taxis registrados (incluye inactivos) | 87.219 (cierre de 2022) | [La República / Andemos](https://www.larepublica.co/empresas/bogota-solo-tiene-87-219-taxis-inscritos-y-en-promedio-un-millon-de-solicitudes-3535627) | media |
| Taxis eléctricos | ~38 circulando al día (43 matrículas usadas, piloto desde 2013, prorrogado por el Decreto 377 de 2023) | [Alcaldía, 29-ago-2023](https://bogota.gov.co/mi-ciudad/movilidad/distrito-amplia-proyecto-de-taxis-electricos-en-bogota) | alta |
| Color | Amarillo obligatorio desde 1987 | [El Carro Colombiano](https://www.elcarrocolombiano.com/industria/taxis-mas-vendidos-de-colombia-en-2023-flores-amarillas-en-la-via/) | alta |
| Taxi de lujo | Negro con franja lateral a cuadros (Decreto 2297 de 2015); presencia en Bogotá muy baja | [El Heraldo](https://elheraldo.co/nacional/gobierno-reglamenta-servicio-de-transporte-de-lujo-263597) | baja |
| Modelos frecuentes en el parque | Hyundai Atos, Kia Picanto, Hyundai i10, Kia Morning (según Sutax) | [Pulzo](https://www.pulzo.com/carros/cuando-llego-primer-taxi-colombia-por-que-kia-hyundai-claves-2024-PP3832556) | media |
| Ventas de taxis 2023 (ene–ago, país) | Kia Picanto Ekotaxi 1.370; Kia Sephia 691; Renault Logan 542; Hyundai Grand Metro 490; Chevytaxi 30 (total 3.240) | [El Carro Colombiano](https://www.elcarrocolombiano.com/industria/taxis-mas-vendidos-de-colombia-en-2023-flores-amarillas-en-la-via/) | media |
| GNV | Conversión a gas en aumento (Taxis Libres); **no se encontró ninguna cifra oficial** | [La República, nov-2023](https://www.larepublica.co/empresas/las-marcas-que-mas-ponen-carros-para-los-taxis-3750430) | baja |

**Colores no amarillos.** En Bogotá son prácticamente inexistentes (prior ≤0,5 %): taxis eléctricos (verdes o blancos con verde, piloto BYD), de lujo (negros) o vehículos de "servicio especial" (blancos, que no son taxis). En Medellín los taxis verdes son eléctricos y los negros de lujo ([El Colombiano](https://www.elcolombiano.com/antioquia/taxis-en-medellin-son-de-tres-colores-FP12482667)). No se encontró ninguna fuente sobre taxis blancos o verdes de Soacha o Chía **[NO VERIFICADO; en la práctica, los taxis de municipios vecinos también son amarillos]**. Prior propuesto para combustible: gasolina 75 %, GNV o bicombustible 25 % **[ESTIMACIÓN]**.

---

## 3. TransMilenio y SITP en 2023

### 3.1 Tamaño
Junio de 2024: troncal **2.201**, alimentación **948**, zonal **7.410** ([Alcaldía, 10-sep-2024](https://bogota.gov.co/mi-ciudad/movilidad/transmilenio-en-bogota-personas-beneficiadas-flota-viajes-y-mas)). Buses eléctricos en agosto de 2023: **1.485**, todos zonales o alimentadores. En 2023 no había troncales eléctricos en operación regular: los primeros articulados eléctricos llegan en 2025–2026 ([Alcaldía](https://bogota.gov.co/mi-ciudad/movilidad/bogota-pone-rodar-50-buses-duales-articulados-electricos-en-2026)). El SITP Provisional se desmontó por completo en diciembre de 2021 ([Portafolio](https://www.portafolio.co/negocios/empresas/transmilenio-desmonta-por-completo-al-sitp-provisional-559873)).

### 3.2 Troncal (rojo)
Renovación de las fases I y II en 2019–2020, con 1.441 buses ([Alcaldía, adjudicación 2018](https://bogota.gov.co/mi-ciudad/movilidad/buses-de-transmilenio); [Portafolio](https://www.portafolio.co/negocios/vehiculo/transmilenio-renueva-su-flota-asi-evolucionaron-sus-buses-articulados-y-biarticulados-500675); [Volvo](https://www.volvobuses.com/en/news/2018/nov/volvo-to-deliver-700-city-buses-to-bogota-colombia.html)):

| Tipo | Chasis | Carrocería | Cantidad | Combustible y norma | Lotes |
|---|---|---|---|---|---|
| Articulado 18 m | Scania K320 | Marcopolo, Busscar | 179 | GNV, Euro VI | Norte |
| Biarticulado 27 m | Scania F340 | Marcopolo, Busscar | 562 | GNV, Euro VI | Américas 260, Suba 130, Calle 80 112, Norte 60 |
| Articulado 18 m | Volvo B340M | Superpolo | 298 | Diésel, Euro V con filtro | Usme 96, Tunal Sur II 202 |
| Biarticulado 27 m | Volvo B340M | Superpolo | 402 | Diésel, Euro V con filtro | Usme 164, Tunal Sur II 238 |
| Fase III y remanentes (~700) **[ESTIMACIÓN = 2.201 − 1.441]** | Volvo B12M/B340M, Mercedes-Benz O500, híbridos | Superpolo, Busscar, Marcopolo | ~700 | Diésel Euro IV–V; híbrido diésel-eléctrico ~10 % de la troncal | Calle 26, Carrera 10, Soacha |
| Dual (articulado con puertas a los dos lados) | Volvo (2023) | Superpolo | ? | Diésel o híbrido | Carrera 7, Soacha y otros |

El informe de TransMilenio de agosto de 2023 (n.º 87) describe la troncal como ~31 % Euro VI, ~30 % Euro V con filtro y ~10 % híbrida. El texto se extrajo a través de un buscador; el PDF original ([enlace](https://cnnespanol.cnn.com/wp-content/uploads/2023/10/Estadisticas-de-oferta-y-demanda-del-Sistema-Integrado-de-Transporte-Publico-SITP-agosto-2023.pdf)) no se pudo leer (HTTP 451), así que la confianza es media-baja.

**Rasgos visuales de la troncal:** completamente roja; carril central exclusivo y estaciones de plataforma alta; puertas en el **costado izquierdo** y elevadas, sin escalones; el articulado tiene 2 cuerpos con un fuelle y el biarticulado 3 cuerpos con 2 fuelles (~27 m, 2,6 m de ancho, 250–260 pasajeros según [ITDP](https://www.itdp.org/?p=1085)); el dual tiene también puertas a la derecha; letrero LED con código letra+número. **[ESTIMACIÓN visual]** Los Scania a GNV llevan cilindros en el techo, con un volumen visible sobre el techo; los Volvo diésel tienen escape trasero.

### 3.3 Alimentador (verde), zonal urbano (azul), complementario (naranja), especial (vinotinto)
- Colores confirmados por la Alcaldía: troncal rojo, alimentador verde, zonal azul ([fuente](https://bogota.gov.co/mi-ciudad/movilidad/tipos-de-buses-de-transmilenio-bogota-troncal-zonal-y-mas-datos)). Complementario naranja según un documento del SITP ([Ámbito Jurídico](https://www.ambitojuridico.com/sites/default/files/BancoMedios/Archivos/comunicado-apartirdelaentradaenfuncionamientodelsitpdebogotalaimplementaciontotalseraen18meses-12.doc)). Especial vinotinto, solo según [Wikipedia](https://en.wikipedia.org/wiki/Integrated_Public_Transport_System_(Bogot%C3%A1)) (confianza baja).
- Tipologías zonales: **padrón** de 12 m con 80 pasajeros y **busetón** con 50 pasajeros ([Alcaldía, 30-mar-2022](https://bogota.gov.co/mi-ciudad/movilidad/bogota-1061-buses-electricos-y-el-patio-mas-grande-de-latinoamerica)). La buseta (~8–9 m) y el microbús (~7 m) son **[ESTIMACIÓN]**. Puertas al lado derecho.
- **Eléctricos zonales:** chasis **BYD** con carrocería **Marcopolo/Superpolo**, ensamblada en Cota. El lote de Green Móvil (Fontibón, 2022) tenía 271 busetones y 135 padrones. La Rolita, operador distrital, tiene 195 eléctricos. Rasgos: sin tubo de escape, rótulos de "100 % eléctrico" o "cero emisiones" y logos BYD **[rasgos: ESTIMACIÓN visual]**.
- **Norma de la flota zonal (agosto de 2023, informe TM n.º 87, extraído por buscador):** Euro V 43 %, Euro VI GNV 16 %, eléctrico 15 %, Euro IV 13 %, Euro VI diésel 3 %, inferior a Euro IV 9 %, híbrido 1 % (confianza baja-media; la cuota eléctrica no cuadra del todo con los 1.485 buses).
- Chasis diésel zonales típicos: Mercedes-Benz OH/OF, Volvo B7R, Hino, Chevrolet NPR/FRR (busetas), con carrocerías Superpolo, Busscar y Marcopolo **[ESTIMACIÓN, NO VERIFICADO]**.
- Fuera del SITP: buses intermunicipales (colores de cada empresa), escolares (amarillos con el rótulo "ESCOLAR") y de servicio especial (blancos o con logos de empresa) **[NO VERIFICADO]**.

### 3.4 Reglas de consistencia (implementadas en el JSON, `b_catalogo_buses_bogota.reglas_consistencia`)
1. Rojo + articulado o biarticulado → `bus_articulado_transmilenio`, público.
2. Biarticulado → chasis Scania F340 GNV (58 %) o Volvo B340M diésel (42 %).
3. Troncal + "eléctrico" en 2023 → **rechazar**; la alternativa es diésel (62 %) o GNV (38 %).
4. Bus rígido verde → alimentador; bus rígido azul → zonal.
5. Bus del SITP con rótulo "eléctrico", logo BYD o sin escape → eléctrico, marca BYD, año ≥2020.

---

## 4. Motos
- Ventas de 2023: 696.360 según Andemos ([El Carro Colombiano](https://www.elcarrocolombiano.com/industria/20-motos-mas-vendidas-de-colombia-durante-2023/)) o 678.660 según ANDI-Fenalco ([La República](https://www.larepublica.co/empresas/678-660-motocicletas-nuevas-se-vendieron-en-2023-3774991)).
- Marcas en 2023: Yamaha 127.885, Bajaj 113.207, AKT 109.519, Suzuki 98.817, Honda 67.047 ([La República](https://www.larepublica.co/empresas/las-motos-mas-vendidas-en-el-pais-son-de-yamaha-bajaj-y-akt-3806061)). Les siguen TVS, Hero, Victory y KTM **[NO VERIFICADO, sin cifras]**.
- Modelos más vendidos en 2023: AKT NKD 125 (25.608), Suzuki GN 125 (22.784), Suzuki DR 150 (19.392), Yamaha XTZ 125 (16.261), Bajaj CT100 en sus variantes (~38.400 sumadas), Yamaha XTZ 150 (14.722), Yamaha Crypton T115FI (13.267 + 7.270), Yamaha NMAX 155 (11.195 + 6.823), Bajaj Pulsar NS 200 (10.306), TVS Raider 125 (9.164), Suzuki Gixxer 150, Bajaj Pulsar 200 y Yamaha FZ-S 150 (El Carro Colombiano, enlace anterior). **Casi todas son de 100–200 cc, 4T y gasolina** (el cilindraje se dedujo del nombre del modelo **[ESTIMACIÓN]**). Las motos de más de 250 cc son una fracción pequeña.
- **Motos eléctricas:** 2.688 ventas en 2022, el 0,33 % del mercado ([La República](https://www.larepublica.co/especiales/motolombia/las-ventas-de-motocicletas-hibridas-y-electricas-crecieron-tan-solo-0-2-el-ano-pasado-3531432)). En 2023 se reportan 1.556 unidades con un corte parcial ([El Tiempo](https://www.eltiempo.com/economia/sectores/estas-fueron-las-marcas-de-motos-mas-vendidas-en-colombia-en-agosto-808850)). Marcas: Starker (Auteco, ~55 % en julio de 2023), NIU y Super Soco (AKT) ([La República](https://www.larepublica.co/empresas/estos-son-las-marcas-que-estan-liderando-ventas-de-motocicletas-electricas-en-el-pais-3687705)). **Prior en el tráfico: ~0,5 % (rango 0,2–1 %) [ESTIMACIÓN]**, coherente con la revisión humana del proyecto, en la que ~80 % de las "eléctricas" que daba el modelo eran de combustión. Las patinetas y bicicletas eléctricas no son motos.

---

## 5. Normas de emisión en Colombia (año-modelo → norma)
Instrumentos:
- **Res. 910 de 2008**: desde el año-modelo 2010, livianos a gasolina US Tier 1 o Euro 2 y pesados diésel Euro II. Motos con ECE R-40 desde 2009 (≈Euro 1) y desde el 1-ene-2011 límites CO 5,5, HC 1,2/1,0 y NOx 0,3 g/km (≈**Euro 2**) ([texto](https://normas.cra.gov.co/Gestor/Docs/resolucion_minambientevdt_0910_2008.htm); [DieselNet](https://dieselnet.com/standards/co)).
- **Res. 1111 de 2013**: diésel liviano Euro 4 y pesado Euro IV (o Euro V con OBD / EPA 2010). DieselNet da como fecha 09-2013 y la Cancillería el 15-ene-2015; la discrepancia no está resuelta. GNV y GLP pesados en Euro IV ([TransportPolicy](https://www.transportpolicy.net/standard/colombia-hdv-emissions/)).
- **Ley 1972 de 2019**: diésel nuevo **Euro VI desde el 1-ene-2023**, **motos Euro 3 desde el 1-ene-2021** y todo el parque diésel en Euro VI para 2035.
- **Res. 762 de 2022** (vigente desde el 8-ago-2022; deroga la 910): gasolina liviana **Euro 4** a partir de 12 meses de vigencia (≈ago-2023, tabla 13); diésel liviano **Euro 6** desde el 1-ene-2023 (tabla 20); pesados diésel y GNV/GLP **Euro VI** desde el 1-ene-2023 (tablas 17 y 22); la equivalencia Euro V+OBD rige hasta el 31-dic-2022 ([PDF MinAmbiente](https://www.minambiente.gov.co/wp-content/uploads/2022/09/Resolucion-762-de-2022.pdf), leído directamente).

Tabla propuesta (nivel Euro por año-modelo, mínimo legal para vehículos nuevos; la "probable" es **[ESTIMACIÓN]**):

| Familia | Mínimo legal Colombia | Probable (tecnología real) | Supuesto UE actual en `emisiones.py` |
|---|---|---|---|
| Liviano gasolina | ≤1997: 0 **[EST]**; 1998–2009: 1 **[EST]**; 2010–2022: 2; ≥2023: 4 | ≤1995: 0; 96–03: 1; 04–08: 2; 09–13: 3; ≥14: 4 | ≤2005 → 3; 2006–10: 4; 2011–14: 5; ≥15: 6 |
| Liviano diésel | ≤2009: 0; 2010–13: 2; 2014–22: 4; ≥23: 6 | ≤05: 1; 06–12: 3; 13–22: 4; ≥23: 6 | igual que el liviano UE |
| Pesado diésel | ≤2009: 0; 2010–14: II; 2015–22: IV; ≥23: VI | ≤00: 0; 01–09: II; 10–14: III; 15–22: IV; ≥23: VI | 2006–08: IV; 2009–13: V; ≥14: VI |
| Pesado GNV | ≤2009: 0; 2010–22: IV; ≥23: VI | igual | – |
| Moto | ≤2008: 0; 2009–10: 1; 2011–20: 2; ≥21: 3 | 2019–20: ya Euro 3 en muchos modelos con inyección | 2007–16: 3; 2017–20: 4; ≥21: 5 |

**Impacto:** con fechas de la UE, un carro de 2015 queda como Euro 6, cuando en Colombia sería Euro 2 legal (Euro 3–4 probable). Un camión de 2018 queda como Euro VI en lugar de Euro IV. El supuesto actual **subestima** NOx y PM, sobre todo en pesados diésel. Los buses de TransMilenio y del SITP deben salir del catálogo y no de esta tabla.

---

## 6. Camiones de carga urbana
- Edad media nacional: camiones 26,7 años, volquetas 30,8, tractocamiones 17,8 ([La República](https://www.larepublica.co/empresas/edad-promedio-del-parque-automotor-con-corte-a-2023-3834137)). Para el parque de carga en conjunto, la cifra es de ~21 años ([La República 2024](https://www.larepublica.co/economia/edad-del-parque-automotor-de-carga-es-de-21-anos-el-segundo-mas-viejo-de-la-region-3963898)). Según la UPME, los camiones son el 71 % del parque de carga y tienen más de 22 años en promedio.
- Marcas por ventas (septiembre de 2023): Foton 218, Chevrolet 146, International 59, JAC 58, Hino 52 ([La República](https://www.larepublica.co/empresas/como-esta-el-mercado-automotriz-de-los-camiones-en-colombia-3716105)). Entre enero y julio de 2023 se vendieron 6.624 vehículos de carga, un 29 % menos ([Valora Analitik](https://www.valoraanalitik.com/?p=310432)).
- Tipologías urbanas comunes **[ESTIMACIÓN]**: "turbo" o camión liviano de 4–8 t (Chevrolet NHR/NKR/NPR, Foton Aumark, JAC, Hino serie 300, Hyundai HD), furgones sobre esos mismos chasis, sencillo o doble troque de 10–17 t (Chevrolet FTR/FVR, International 4300, Kenworth T370, Hino 500) y tractocamión (Kenworth T800, International ProStar, Freightliner, Volvo FH).
- Bogotá restringe por horario a los camiones con más de 20 años de modelo en toda la ciudad (Decreto 840 de 2019) ([Alcaldía](https://bogota.gov.co/mi-ciudad/te-explicamos-el-decreto-840-de-2019-sobre-restricciones-camiones)). Por eso, en horas pico los camiones viejos deberían estar subrepresentados.
- Norma típica: con edades de 20–27 años, la mediana del parque de camiones es anterior a 2010, es decir, **pre-Euro o Euro I/II** en la tabla colombiana. Los turbos de 2015–2022 serían Euro IV.

---

## 7. Propuesta de trabajo nocturno para el equipo Atom (NO ejecutada)

**Restricciones:** no saturar la memoria de la Atom (el modelo qwen3.8:27b ya cargado, 2–3 hilos como en `vehicle_attrs.py`) y no tocar los funnels de Tailscale.

### 7.1 Pasos
1. **Prompt v2** (texto completo abajo): incluye el catálogo de buses, los colores de taxi, las prevalencias de marcas y la regla de "no inventar eléctricos". Se mantiene la misma salida JSON, a la que se añaden `color_principal`, `rasgos` y `servicio_tm`.
2. **Lote de evaluación primero (~2–3 h):** re-ejecutar el prompt v1 y el v2 solo sobre los actores que ya tienen **etiqueta humana** (motos "eléctricas" revisadas, buses y taxis etiquetados), con `temperature 0`, y guardar en `<run>/ficha_v2/`. Si sobra tiempo, pasar al resto de buses y camiones, en ese orden de peso en emisiones.
3. **Post-proceso bayesiano** (CPU, sin GPU; script nuevo `priors_apply.py` que no modifica el pipeline):
   - Marca: `P(marca | VLM) ∝ P(VLM dice m | marca)^α · P_prior(marca | clase)`. La verosimilitud se estima con una matriz de confusión obtenida de las etiquetas humanas (suavizado de Laplace). Si no hay suficientes etiquetas, se usa `α = c_modelo` del propio modelo como temperatura. Prior de automóviles: `a_prevalencias.top_marcas_automovil_parque_nacional_2023`; de motos: ventas de 2023 por marca; de taxis: `d_taxis.modelos`.
   - Año: se combinan el rango `anio_min–anio_max` del VLM (uniforme ponderada por `c_anio`) con el prior `rango_anio_prior_por_tipo` (log-normal sobre la edad), y se toma la mediana posterior.
   - Combustible y eléctrico: en motos, `P(eléctrica)` se recalcula con el prior de 0,5 % y la sensibilidad y especificidad medidas (hoy ~20 % de precisión); solo se conservan las confirmadas por humano. En buses troncales se aplica la prior GNV/diésel por chasis.
   - Reglas duras de §3.4 (consistencia color–tipo–servicio).
   - Norma: se sustituyen `EU_*` por `c_normas_colombia.tablas.*.probable` y se usa `legal_minimo` como escenario pesimista, de modo que el reporte de emisiones sale con banda [probable, pesimista]. Los buses TM/SITP toman la norma del catálogo.
4. **Evaluación con etiquetas humanas:**
   - Métricas por campo, v1 frente a v2 frente a v2+bayes: exactitud de tipo, servicio y combustible; top-1 y top-3 de marca; exactitud de modelo; error absoluto del año (mediana); exactitud de norma (±1 nivel); precisión y exhaustividad de "moto eléctrica"; calibración (ECE) de `c_*`.
   - Bootstrap por actor (1.000 réplicas) para intervalos de confianza del 95 %; validación cruzada de 5 particiones para estimar la matriz de confusión sin sobreajustar.
   - Impacto en emisiones: ΔNOx, ΔPM2.5 y ΔCO2 por intervalo de 5 minutos entre v1 y v2+bayes, y frente al escenario "legal mínimo".
   - Criterio de adopción: v2+bayes no empeora ningún campo con IC del 95 % y mejora marca top-1 o norma en 5 puntos o más.
5. **Salida de la mañana:** `resultados/evaluacion/priors_v2.md` con una tabla de métricas, ejemplos de errores corregidos (miniaturas) y la recomendación.

### 7.2 Prompt propuesto (v2), para reemplazar `PROMPT` en `vehicle_attrs.py`
```text
Eres experto en el parque automotor de Bogotá, Colombia. Las imágenes son recortes del MISMO vehículo
captado por una cámara de tráfico el 8 de septiembre de 2023 (el detector dijo: "{det}").
Identifica el vehículo para un inventario de emisiones. NO leas ni transcribas la placa.
Responde SOLO JSON compacto, sin texto extra:
{"tipo": una de {TIPOS}, "servicio": "particular|publico|carga|oficial|desconocido",
 "servicio_tm": "troncal|alimentador|zonal|complementario|especial|no_sitp|no_aplica",
 "color_principal": "", "rasgos": "máx 12 palabras con lo que viste (cuerpos, puertas, rótulos, escape, techo)",
 "marca": "", "modelo": "", "anio_min": int|null, "anio_max": int|null,
 "combustible": "gasolina|diesel|gnv|electrico|hibrido|desconocido", "cilindraje_cc": int|null,
 "norma": "pre-Euro|Euro I|Euro II|Euro III|Euro IV|Euro V|Euro VI|no aplica|desconocida",
 "c_tipo": 0-1, "c_modelo": 0-1, "c_anio": 0-1, "c_comb": 0-1}

CATÁLOGO DE BUSES (sep-2023):
- TransMilenio TRONCAL = ROJO, carril central exclusivo, puertas elevadas al lado IZQUIERDO.
  * Biarticulado (3 cuerpos, ~27 m): Scania F340 a GAS natural Euro VI (carrocería Marcopolo o Busscar, 2019-2020)
    o Volvo B340M DIÉSEL Euro V con filtro (carrocería Superpolo, 2019). Algunos Volvo más viejos (2012-2015).
  * Articulado (2 cuerpos, ~18 m): Scania K320 GAS Euro VI (2019), Volvo B340M diésel Euro V (2019),
    o fase III Volvo/Mercedes diésel Euro IV-V o híbrido (2012-2015).
  * Dual: articulado rojo con puertas a AMBOS lados.
  * En 2023 NO había troncales eléctricos: nunca respondas "electrico" para un rojo articulado.
- ALIMENTADOR = VERDE, bus rígido ~12 m, puertas a la derecha, diésel Euro IV-V (pocos a gas/eléctricos).
- ZONAL SITP = AZUL: padrón ~12 m (80 pasajeros), busetón ~10 m (50), buseta/microbús menores.
  Eléctricos: chasis BYD con carrocería Marcopolo/Superpolo (2020-2023), sin tubo de escape, rótulo "eléctrico"
  o "cero emisiones" en el costado. Los demás: diésel Euro IV-V (2012-2019) o gas Euro VI.
  Solo responde "electrico" si ves el rótulo, el logo BYD o la ausencia clara de escape.
- COMPLEMENTARIO = NARANJA; ESPECIAL = VINOTINTO. Buses de otros colores = intermunicipales, escolares (amarillos
  con "ESCOLAR") o especiales: servicio_tm "no_sitp", diésel, en general viejos.

TAXIS: en Bogotá son AMARILLOS (>99 %). Un carro de otro color NO es taxi salvo que lleve aviso de taxi.
Modelos típicos: Hyundai Atos, i10/Grand i10, Kia Picanto/Morning/Ekotaxi, Chevrolet Spark, Renault Logan,
Kia Sephia. Gasolina o GNV (bicombustible); los eléctricos son casi inexistentes.

CARROS PARTICULARES (marcas más comunes del parque): Chevrolet (Spark, Sail, Aveo, Swift, Onix),
Renault (Logan, Sandero, Duster, Twingo, Stepway), Mazda (2, 3, CX-30, CX-5), Hyundai, Kia (Picanto, Rio),
Nissan, Volkswagen, Ford, Toyota (Hilux, Prado, Fortuner, Corolla Cross). Si dudas entre dos marcas, elige
la más común y baja c_modelo.

MOTOS: >95 % gasolina 4T de 100-200 cc. Más comunes: AKT NKD 125, Suzuki GN 125 y DR 150, Yamaha XTZ 125/150,
Bajaj CT100 / Boxer y Pulsar NS 200, Yamaha Crypton 115 y NMAX 155, TVS Raider 125, Honda.
Las motos ELÉCTRICAS son <1 %: responde "moto_electrica" SOLO si ves una señal inequívoca (rótulo o marca
Starker/NIU/Super Soco, hub-motor en la rueda trasera, sin escape ni motor con cilindro). Que no se vea
el escape NO basta.

CAMIONES: parque viejo (mediana de 20-27 años). Camión liviano "turbo"/NHR/NPR, Foton, JAC, Hino, Hyundai HD;
volquetas y tractocamiones (Kenworth, International, Freightliner) casi siempre diésel y antiguos.

AÑO y NORMA (normas COLOMBIANAS, no europeas): estima primero el rango de año por la generación del modelo.
Para "norma" usa: livianos gasolina 2010-2022 = Euro II mínimo legal (los modelos importados recientes suelen ser
Euro III-IV), 2023+ = Euro IV; diésel pesados antes de 2010 = pre-Euro/Euro I, 2010-2014 = Euro II,
2015-2022 = Euro IV, 2023+ = Euro VI; motos 2011-2020 = Euro 2, 2021+ = Euro 3.
Para buses TransMilenio/SITP usa el catálogo de arriba. Si no se distingue, "desconocida" y baja la confianza.
```
Nota de implementación: en el `f-string` real las llaves del JSON deben ir escapadas como en la v1. El texto alarga el prompt en ~700 tokens; con `num_ctx 3072` y 2 imágenes de 384 px conviene **verificar que cabe** (o subir `num_ctx` a 4096 vigilando la memoria de la Atom).

---

## 8. Conjuntos de datos abiertos candidatos (NO descargados; requieren autorización)
| Dataset | URL | Tamaño aprox. | Formato | Licencia | Uso |
|---|---|---|---|---|---|
| Registro Distrital Automotor (tablero del Observatorio de Movilidad) | https://observatorio.movilidadbogota.gov.co/tableros/registro-distrital-automotor | desconocido (tablero; quizá exportable) | Tablero / CSV | No indicada (datos públicos de la SDM) | Prior por clase, combustible, servicio y carrocería **de Bogotá**; idealmente también año-modelo |
| Parque Automotor (RUNT) en datos.gov.co, ID `vsbi-pju6` | https://www.datos.gov.co/d/vsbi-pju6 | desconocido (la API devolvió 403); probablemente decenas de MB | CSV/Socrata | Datos abiertos Colombia (habitualmente CC BY-SA 4.0; verificar) | Conteos por clase, marca, línea, modelo y municipio |
| Crecimiento del parque automotor RUNT 2.0 | https://www.datos.gov.co/Transporte/CRECIMIENTO-DEL-PARQUE-AUTOMOTOR-RUNT2-0/u3vn-bdcy | pequeño (estimado <5 MB) | CSV | Datos abiertos Colombia (verificar) | Series por clase y municipio |
| Parque Automotor 2013–2017 (espejo) | https://data.amerigeoss.org/dataset/parque-automotor-2017 (ID `mi78-gn4c`) | desconocido | CSV | verificar | Respaldo histórico |
| Aforos y conteos vehiculares de la SDM (p. ej. "Conteo Vehículos CGT") | https://datosabiertos.bogota.gov.co/en/organization/sdm?tags=aforo | MB por archivo | CSV/XLSX | Datos Abiertos Bogotá (verificar; suele ser CC BY-SA) | **Prior de composición del TRÁFICO** (motos, buses, camiones) por corredor y hora; el más útil para calibrar |
| Indicador de taxis (OAB) | https://oab.ambientebogota.gov.co/vehiculos-de-transporte-publico-individual/ | <1 MB | CSV/XLSX | OAB (verificar) | Serie anual de taxis con tarjeta de operación |
| Inventario de emisiones de Bogotá 2022 y 2023 (SDA) | https://ambientebogota.gov.co/documents/10184/397082/Inventario+CCrBC+2022.pdf/a05ba2be-fed0-4172-befd-fd0fc485346e ; https://api-aire.ambientebogota.gov.co/documents/10184/397082/INVENTARIO+EMISIONES_2023_w_apnds.pdf | >10 MB cada PDF (2022 superó el límite de lectura; 2023 devolvió 403) | PDF | Documento público | Composición del parque por tecnología y edad usada por la SDA; factores de emisión locales para contrastar con EMEP |
| Estadísticas de oferta y demanda del SITP (TM), informe n.º 87, ago-2023 | https://cnnespanol.cnn.com/wp-content/uploads/2023/10/Estadisticas-de-oferta-y-demanda-del-Sistema-Integrado-de-Transporte-Publico-SITP-agosto-2023.pdf (buscar copia oficial en transmilenio.gov.co) | ~2–5 MB **[estimado]** | PDF | Documento público | Flota troncal y zonal por concesionario, edad y norma **en la fecha del video** |
| Informe ANDI-Fenalco de vehículos eléctricos e híbridos (mensual) | https://andi.com.co (informes mensuales) | <2 MB | PDF | Uso público con cita | Penetración de eléctricos e híbridos por clase y área metropolitana |

Prioridad sugerida: (1) informe TM n.º 87 de agosto de 2023, (2) aforos de la SDM, (3) RUNT `vsbi-pju6` filtrado a Bogotá y municipios vecinos, (4) inventario SDA 2023.

---

## 9. Fuentes principales
- RUNT, Balance 2023: https://www.runt.gov.co/sites/default/files/documentos/Balance%20de%20cifras%20del%20sector%202023%20RUNT.pdf
- SHD, Notas de Hacienda (dic-2025), parque de Bogotá: https://observatoriofiscal.shd.gov.co/sites/default/files/documentos_informacion_destacada/Primera%20Nota%20de%20Hacienda%20Distrital.pdf
- Res. 762 de 2022: https://www.minambiente.gov.co/wp-content/uploads/2022/09/Resolucion-762-de-2022.pdf
- Res. 910 de 2008: https://normas.cra.gov.co/Gestor/Docs/resolucion_minambientevdt_0910_2008.htm
- DieselNet Colombia: https://dieselnet.com/standards/co ; TransportPolicy: https://www.transportpolicy.net/standard/colombia-hdv-emissions/
- Renovación de la troncal en 2018–2019: https://bogota.gov.co/mi-ciudad/movilidad/buses-de-transmilenio ; https://www.portafolio.co/negocios/vehiculo/transmilenio-renueva-su-flota-asi-evolucionaron-sus-buses-articulados-y-biarticulados-500675 ; https://www.volvobuses.com/en/news/2018/nov/volvo-to-deliver-700-city-buses-to-bogota-colombia.html
- Flota TM 2024: https://bogota.gov.co/mi-ciudad/movilidad/transmilenio-en-bogota-personas-beneficiadas-flota-viajes-y-mas
- Eléctricos zonales: https://bogota.gov.co/mi-ciudad/movilidad/bogota-1061-buses-electricos-y-el-patio-mas-grande-de-latinoamerica ; https://bogota.gov.co/mi-ciudad/ambiente/en-bogota-ruedan-mas-de-25-mil-buses-de-bajas-emisiones-contaminantes
- Colores TM: https://bogota.gov.co/mi-ciudad/movilidad/tipos-de-buses-de-transmilenio-bogota-troncal-zonal-y-mas-datos
- Marcas del parque: https://www.larepublica.co/empresas/de-cada-10-carros-que-circulan-por-las-vias-de-colombia-tres-son-de-marca-chevrolet-3829154
- Edad del parque: https://www.larepublica.co/empresas/edad-promedio-del-parque-automotor-con-corte-a-2023-3834137
- Motos 2023: https://www.elcarrocolombiano.com/industria/20-motos-mas-vendidas-de-colombia-durante-2023/ ; https://www.larepublica.co/empresas/las-motos-mas-vendidas-en-el-pais-son-de-yamaha-bajaj-y-akt-3806061
- Taxis: https://www.elcarrocolombiano.com/industria/taxis-mas-vendidos-de-colombia-en-2023-flores-amarillas-en-la-via/ ; https://bogota.gov.co/mi-ciudad/movilidad/distrito-amplia-proyecto-de-taxis-electricos-en-bogota ; https://www.larepublica.co/economia/dia-sin-carro-y-sin-moto-bogota-2023-taxistas-pueden-llegar-a-triplicar-ingresos-diarios-en-la-jornada-3709223
- Carga: https://www.larepublica.co/empresas/como-esta-el-mercado-automotriz-de-los-camiones-en-colombia-3716105 ; https://bogota.gov.co/mi-ciudad/te-explicamos-el-decreto-840-de-2019-sobre-restricciones-camiones
