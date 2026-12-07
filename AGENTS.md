# Convenciones del proyecto

## Regla obligatoria: primero MacroMéxico

Ninguna función nueva se desarrolla, integra ni activa en el Dashboard Institucional sin que antes se haya implementado y probado con éxito en [MacroMéxico](https://github.com/luisbuendiag/Panorama_Economico_App). Aplica a todos los agentes y a todo ticket de función nueva, incluso si no está etiquetado como tipo N.

Antes de empezar la adaptación institucional, registra en el ticket el enlace al PR o commit de MacroMéxico y la evidencia de las pruebas aprobadas. Una propuesta, un PR abierto sin pruebas o una prueba hecha solo en el Institucional no cumple el requisito. Si falta esa evidencia, deja la función bloqueada por su equivalente en MacroMéxico. La adaptación conserva la identidad, las fuentes y los formatos institucionales; no se trasladan credenciales ni insumos internos o no públicos entre proyectos.

## Porcentajes y escalas

- **Variaciones porcentuales** (variación trimestral, anual, acumulada, anual original y las de actividades económicas del PIB/EOPIBT) se almacenan internamente como **fracciones**.
  - Ejemplo: `+1.5%` se guarda como `0.015`; `+3.3%` se guarda como `0.033`.
- Para mostrarlas se usa el formato `pct-frac`, que multiplica por `100` y añade `%`.
- Los **valores que ya son porcentaje en la fuente** (tasa de desocupación, inflación, tasa de referencia) se almacenan tal cual y se muestran con `pct-raw`.
- Nunca se almacena un valor como `3.3` y se vuelve a multiplicar por `100`; eso produce resultados como `330%`.

## IGAE

- El indicador `IGAE` es el *Indicador Global de la Actividad Económica*, aproximación mensual del PIB.
- Publica **niveles** (índice base 2018=100) para el IGAE total y actividades primarias, secundarias y terciarias.
- La **variación mensual desestacionalizada** del IGAE proviene del boletín oficial del INEGI (dato puntual del mes más reciente).
- La **variación anual** se calcula a partir del índice original del BIE, se almacena como fracción y se muestra con `pct-frac`.
- No se mezclan series: no se deriva una variación mensual desestacionalizada del índice original.

## PIB Oportuno (EOPIBT)

- El indicador `PIB` es ahora la *Estimación Oportuna del Producto Interno Bruto Trimestral*.
- Publica **variaciones** (no niveles absolutos): trimestral desestacionalizado, anual desestacionalizado, anual original y acumulado.
- Las actividades económicas (`sectores`) se guardan en la misma escala fraccionaria que el resto del indicador.
- La sección de actividades económicas se titula *Variación trimestral por actividad económica* y subtitula *Cambio real respecto al trimestre inmediato anterior, cifras desestacionalizadas*.

## IMFBCF (inversión)

- El indicador `IMFBCF` es el *Indicador Mensual de la Formación Bruta de Capital Fijo* (sigla IMFBCF), base 2018=100, frecuencia mensual.
- La fuente de verdad histórica es el **SIE del Banco de México**, cuadro **CR363** (`banxico_sie.py`), que descarga las 22 series del conjunto: total, construcción, residencial, no residencial, maquinaria y equipo nacional/importado, y sus subcomponentes, tanto desestacionalizadas como originales.
- Las variaciones del mes más reciente y el índice total se completan con el **boletín de prensa del INEGI** (`ifb/imfbcf{year}_{mm}.pdf`) a través de `inegi_bulletin.py`.
- El esquema final tiene **40 columnas**: 0-2 (total desestacionalizado), 3-5 (construcción), 6-8 (maquinaria y equipo), 9-12 (residencial / no residencial), 13-24 (maquinaria nacional e importado con subcomponentes), 25-27 (total original), 28-39 (índices originales, variaciones anuales y acumulados ene-mes por componente).
- Todas las variaciones porcentuales se almacenan como fracciones y se muestran con `pct-frac`.
- La ficha presenta el índice total, la variación mensual y anual desestacionalizadas, el acumulado ene-mes, y el desglose por componentes en small multiples.

## IOAE

- El indicador `IOAE` es el *Indicador Oportuno de la Actividad Económica* (nowcast del IGAE), frecuencia mensual.
- La fuente de verdad son los **boletines oficiales de prensa del INEGI** (`ioae{year}_{mm}.pdf`) a través de `inegi_bulletin.py`.
- El esquema final tiene **13 columnas**: 0-2 (nowcast anual del IGAE e intervalo de confianza al 95%), 3 (nowcast mensual del IGAE), 4-9 (nowcast anual e intervalos de secundarias y terciarias), 10 (fecha de publicación del boletín, texto), 11 (carácter de la estimación: estimado / preliminar / revisado, texto), 12 (IGAE observado anual, copiado del IGAE para validar el error).
- Las variaciones porcentuales se almacenan como **fracciones** y se muestran con `pct-frac`.
- La ficha presenta el nowcast anual con su intervalo de confianza, la variación mensual estimada, el desglose por actividades secundarias y terciarias, y el contraste con el IGAE observado cuando ya está disponible.

## IMCP (CONSUMO)

- El indicador `CONSUMO` es el *Indicador Mensual del Consumo Privado* (sigla IMCP), base 2018=100, frecuencia mensual.
- El INEGI no publica IDs de BIE abiertos para la serie base 2018; la fuente de verdad son los boletines oficiales de prensa (`imcpmi{year}_{mm}.pdf`).
- El parser extrae 37 series del boletín: índice, variación mensual/anual desestacionalizada, variación anual original, acumulado ene-mes, y desglose por origen (nacional/importado), bienes, servicios y durabilidad (duradero, semi duradero, no duradero).
- Todas las variaciones se almacenan como fracciones y se muestran con `pct-frac` para evitar doble multiplicación por 100.
- En la ficha se presentan el índice, las variaciones desestacionalizadas, el acumulado ene-mes y un desglose por origen y durabilidad.

## Clasificación de indicadores

A partir de la V3, la clasificación permanente del dashboard separa los indicadores en dos grupos:

### Panorama macroeconómico (indicadores principales, 15)

Orden exacto:

1. **PIB** (EOPIBT)
2. **PIBSEC** (PIB trimestral a precios constantes, sigla PIBT)
3. **SIC** (Sistema de Indicadores Cíclicos)
4. **IOAE**
5. **IGAE**
6. **IMAI**
7. **IMOAM**
8. **EMIM**
9. **EMOE** (Encuesta Mensual de Opinión Empresarial)
10. **DESOCUP** (ENOE)
11. **INPC**
12. **INPP**
13. **CONSUMO** (IMCP)
14. **IMFBCF**
15. **BCMM** (Balanza comercial)

Conceptualmente, Panorama macroeconómico agrupa indicadores de actividad, ciclos económicos, industria, opinión empresarial, mercado laboral, precios, consumo, inversión y sector externo.

### Entorno financiero (indicadores complementarios, 4)

1. **IED** (Inversión Extranjera Directa, Secretaría de Economía)
2. **TIPOCAMBIO** (FIX)
3. **TASA** (tasa objetivo)
4. **RESERVAS** (reservas internacionales)

Entorno financiero contiene la inversión externa reportada por la **Secretaría de Economía** y las variables monetarias y financieras de **Banco de México**. **IED pertenece a Entorno financiero** (no es principal); **EMOE y SIC no pertenecen a Entorno financiero**, ambos son indicadores principales del Panorama macroeconómico.

## SIC (Sistema de Indicadores Cíclicos)

- El indicador `SIC` es el *Sistema de Indicadores Cíclicos* del INEGI (boletín con los Indicadores Compuestos Coincidente y Adelantado), frecuencia mensual.
- La fuente de verdad es el **BIE-BISE del INEGI**: 14 series oficiales — el Indicador Coincidente (`214293`), el Indicador Adelantado (`214307`) y las 12 componentes oficiales (6 de cada compuesto: `214295`, `214297`, `214299`, `214301`, `214303`, `214305` del Coincidente; `214309`, `214311`, `214313`, `214315`, `214317`, `214319` del Adelantado).
- El esquema tiene **18 columnas**: 0-1 (compuestos, puntos), 2-5 (diferencias mensual y a 12 meses de cada compuesto, en **puntos** vía `mom_abs`/`yoy_abs`), 6-17 (componentes cíclicos oficiales, puntos).
- Los valores son **puntos** referenciados a la tendencia de largo plazo (=100), **no** porcentajes ni índices base; las diferencias se expresan en puntos con signo (`emoe` en columnas, `pts`/`pts-signed` en KPI/prosa).
- Las componentes **Tasa de desocupación urbana (TDU), Tipo de cambio real (TCR) y TIIE** son *inversas* a la actividad económica, como indica el boletín oficial.
- El **periodo de referencia** del SIC se alinea al último mes con cifra de los compuestos; los componentes adelantados con cobertura más reciente se conservan dentro de su periodo (ver `compute_sic_metrics` en `scripts/build_data.py`).
- Referencia metodológica oficial: `https://www.inegi.org.mx/programas/sic/` y el Reloj de los ciclos económicos (`https://www.inegi.org.mx/app/relojcicloseconomicos/`).

### Series EMOE confirmadas (para evitar regresión)

- IGOEC: `701401`
- Manufacturas: `701570`
- Construcción: `701407`
- Comercio: `701826`
- Servicios privados no financieros: `701975`

## Notas institucionales (botón NOTA)

- **Regla maestra**: el botón NOTA siempre descarga un Word `.docx` (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`); nunca PDF, HTML, enlace a boletín ni preview.
- **Tres piezas**: `data/source/notas_machote/` guarda los machotes por indicador (`{NOMBRE}_machote.docx`) y `_PLANTILLA_MAESTRA.docx` (fuente de verdad visual institucional); `downloads/indicadores/{KEY}/nota/{KEY}_nota.docx` es la **nota vigente** que descarga el usuario; `config/notas_map.json` mapea indicador → machote + metadatos.
- **El pipeline jamás escribe en `data/source/notas_machote/`**: los machotes son entradas de sólo lectura (`lib_notas.provision_notes` sólo copia *desde* el machote cuando falta la nota vigente).
- **BOLETÍN ≠ NOTA**: BOLETÍN abre el producto oficial INEGI/Banxico/SE; NOTA descarga el documento institucional de la Subsecretaría. Nunca apuntan al mismo archivo.
- Notas vigentes hoy: PIB, PIBSEC (PIBT), SIC, IOAE, IGAE, IMAI, IMOAM, EMIM, EMOE, DESOCUP (ENOE), INPC, INPP, CONSUMO (IMCP), IMFBCF, BCMM — 15 en total. IED, TIPOCAMBIO, TASA y RESERVAS no tienen nota todavía y el botón queda deshabilitado (`nota_disponible=false`, `nota_causa` informativo).
- Metadatos por indicador en `data/indicadores.json`: `ind['nota'] = {available, format:'docx', path, periodo, generated_from:'machote', automatic:false}` además de `nota_disponible`/`url_nota_individual`/`nota_causa` para el frontend.
- `historico/` opcional dentro de `downloads/indicadores/{KEY}/nota/` queda previsto para ediciones pasadas; el botón siempre apunta a la vigente.
- Automatización futura (no implementada): nuevo boletín → datos oficiales → copiar machote → actualizar contenidos/gráficas → validar → `lib_notas.update_nota_vigente`. Sin llamadas a IA en esta fase.

### Regla tipográfica de notas

- **Noto Sans** como fuente base; **cuerpo 11 pt**; DOCX nativo
  (`compatibilityMode=15`, sin `w:useFELayout`); nunca una conversión
  PDF→Word como producto final — si el origen es PDF, reconstruir desde
  `_PLANTILLA_MAESTRA.docx` (ver `scripts/rebuild_pib_nota.py`).
- La nota PIB (2T-2026) fue reconstruida así el 08-sep-2026; sus gráficas
  viven en `data/source/notas_machote/assets/pib/` como assets del machote.

## IMOAM

- Estimación experimental del IMAI manufacturero con cifras originales; índice 2018=100 y variación anual estimada. No calcular variación mensual desestacionalizada.
- Fuente: boletines oficiales INEGI, conector `scripts/sources/imoam.py`, sin token. Seis columnas: índice, IC95 inferior/superior del índice, variación anual e IC95 inferior/superior anual. Variaciones como fracciones.
- Ubicación: Panorama, inmediatamente después de IMAI. Incluye Excel, CSV, calendario y nota Word. IMOAM cuenta con el piloto Python descrito abajo; las demás notas siguen su proceso editorial.


## Piloto de notas automáticas IMOAM

- `scripts/build_auto_notes.py` ejecuta únicamente IMOAM después del aprovisionamiento
  manual. Los otros 14 Word no cambian. Nunca escribir en los machotes.
- Reglas versionadas: `config/notas_reglas/IMOAM.md`; plantilla institucional existente.
  No fijar bases que no estén explícitas en el boletín. Leer todas sus páginas.
- Piloto con Python sin API, modelos ni claves. `config/notas_automaticas.json`
  habilita generación/publicación; `NOTES_PILOT_ENABLED=false` pausa el workflow
  y `NOTES_AUTO_PUBLISH=false` impide sustituir el Word. Las pausas se respetan.
- Solo datos/lógica/estructura/render aprobados permiten publicar. No presentarlos
  como auditoría visual humana o por IA. Cambios metodológicos o discrepancias
  conservan la nota previa y requieren revisión. Candidatas en runner.temp.
- `data/notas/estado.json` conserva estado y última publicación. Cada publicación
  archiva fuente, hechos, trazabilidad, revisión y Word bajo `data/notas/IMOAM/`.
  `provision_notes` debe preservar los metadatos publicados; validar sus hashes.
- El Word de ejemplo en docs es una muestra; cada publicación registra sus controles locales.

## Notas automáticas de actividad

- IMAI e IGAE usan `build_activity_notes.py`, cuadros 1 y 2 del boletín completo.
- Conservar originales/desestacionalizados y edición fechada; no forzar que
  coincidan con las revisiones del BIE. Dos páginas, tablas y dos gráficas.
- Publicación solo desde URL oficial; nunca desde un PDF local. Conservar la
  nota anterior si cambia metodología, periodo, tabla, membrete o render.

## Notas automáticas de encuestas

- EMIM y EMOE usan `build_survey_notes.py`, sin servicios de IA. EMIM lee las
  cuatro variables ajustadas y el universo completo de 21 subsectores originales.
- EMOE corresponde exclusivamente al boletín ICE/IGOEC (`ice`), no pedidos ni
  tendencia. Conservar tipos de serie por sector y componente; cambios en puntos.
- Dos páginas con cuadros nativos y dos gráficas. No reconstruir historias de
  gráficas PDF ni calcular aportaciones sin ponderadores. No publicar un PDF local.
- Cambios en producto, cuadros, universo, método, periodo o render conservan la
  nota previa. Configuración y variables de pausa deben seguir respetándose.

## Notas automáticas de consumo e inversión

- `build_demand_notes.py` genera CONSUMO (IMCP) e IMFBCF desde las cuatro
  páginas de cada boletín. Directorios/ficheros oficiales: `imcp/imcpmi` e
  `ifb/imfbcf`. No sustituir las cifras del boletín por otra edición BIE/SIE.
- Cuadros completos: ajustado y original; mantener jerarquía en filas repetidas
  (bienes, origen, transporte, comprador). NA en compras netas no equivale a cero.
- Para inversión, el comprador público/privado solo procede del cuadro original
  publicado; no inferirlo de construcción ni presentarlo como IED o presupuesto.
- Dos páginas con resumen gris, tablas nativas, dos gráficas y fuente fechada.
  `notas_layout.py` contiene elementos visuales reutilizables sin alterar machotes.
- Cotejar portada/cuadros, periodo, base, estatus y totales repetidos. Los fallos
  preservan el Word anterior. Respetar las pausas globales y no publicar PDF local.

## Notas automáticas de precios

- `build_price_notes.py` genera INPC mensual e INPP incluido petróleo. INPC admite
  exclusivamente el boletín mensual `inpc_2q`; no sustituirlo por la primera quincena.
- INPP fecha el archivo por publicación, un mes después de la referencia. El conector
  comprueba el periodo dentro del PDF; nunca asigna un mes a un archivo solo por existir.
- Variaciones en porcentaje, incidencias oficiales en puntos porcentuales (tres decimales).
  La inflación del mismo mes de un año antes no es la del mes inmediato anterior.
- Los genéricos se leen por columnas para conservar sus etiquetas multilínea. Mostrar
  tres incidencias positivas y tres negativas entre la selección publicada; no asumir
  que esta selección es la canasta completa ni que reconstruye la inflación total.
- La corrección de URL del INPP se publica con la nota validada, con control de carrera
  y rollback. No modifica observaciones BIE ni las confunde con la edición del boletín.
- Dos páginas, resumen gris, tablas nativas y dos gráficas. Conservar pausas, machotes
  de solo lectura, evidencias, periodos, membrete y la última nota ante fallos.

## Notas automáticas del PIB

- `build_gdp_notes.py` genera PIB oportuno y PIBSEC trimestral por separado,
  con sus periodos y ediciones propios. Leer el boletín completo de cuatro/cinco páginas.
- Trimestral, anual y acumulada: tasas reales en porcentaje para Word; las
  observaciones del dashboard conservan su escala fraccionaria y no se sobrescriben.
- Cotejar portada y cuadro ajustado; preservar cuadro original completo con sus
  siete columnas históricas y los 20 sectores SCIAN del PIBT. No inferir niveles
  de gráficas ni contribuciones a partir de tasas. No presentar PIB oportuno como definitivo.
- Dos páginas, resumen gris, tres tablas nativas, dos gráficas. Respetar pausas,
  membrete y machotes de solo lectura; fallos preservan la nota publicada.

## Nota automática del SIC

- `build_cycle_notes.py` ingiere las trece páginas del SIC y los dos cuadros
  completos de doce meses por siete columnas. La excepción de trece páginas es
  propia del SIC; no amplía el piloto IMOAM. No reconstruir niveles desde gráficas.
- Nivel en puntos, tendencia=100; diferencias mensuales en puntos, no porcentajes.
  Coincidente y Adelantado conservan meses propios. TD urbana, TCR y TIIE son
  componentes inversos: mantener sus signos oficiales y explicitar su relación.
- URL por fecha oficial de publicación; comprobar fecha y periodo dentro del PDF.
  La corrección de enlace se publica junto con la nota validada, con rollback y
  control de carrera, sin sobrescribir observaciones BIE ni confundir ediciones.
- Dos páginas, tres tablas, dos gráficas de cambios mensuales, resumen gris.
  Pausas, membrete institucional, machotes inmutables y evidencias como otros módulos.
  Cruce de 100 no constituye por sí solo declaración de recesión.

## Nota automática del IOAE

- `build_nowcast_notes.py` lee las seis páginas y los tres cuadros completos
  (anual, mensual, nivel) para dos meses y tres actividades. No confundir
  estimaciones IOAE con el dato previo observado de secundarias según IMAI.
- El observado sin intervalo conserva bounds nulos, nunca cero. IC al 95% y
  tipos de serie se verifican; destacar los intervalos que abarcan disminuciones.
- Dos páginas, cinco tablas nativas y dos gráficas de intervalos. Niveles en
  puntos del índice; variaciones en porcentaje, sin modificar fracciones del dashboard.
- No inferir contribuciones ni significancia entre sectores desde puntos estimados.
  Conservar pausas, evidencias, machotes y última nota válida ante fallos.

## Nota automática ENOE

- `build_labor_notes.py` procesa DESOCUP desde el boletín mensual completo de
  quince páginas; no el trimestral. Cobertura propia, sin ampliar el piloto IMOAM.
- Cuadros 1, 2, 4 y 7: población por sexo, ocupación, tasas originales y ajustadas
  nacionales/urbanas. Los espacios de millares se validan con diferencias y totales;
  una partición ambigua impide publicar. PEA = ocupados + desocupados.
- Denominadores distintos: 15 años y más, PEA, ocupados y PNEA. Porcentajes no
  equivalen a puntos porcentuales. Conservar diferencias oficiales con precisión
  completa, sin recalcularlas desde tasas redondeadas. No confundir TIL1 y TOSI1.
- Dos páginas, cuatro tablas y dos gráficas. Una caída de desocupación no prueba
  empleo neto: revisar PEA, participación y ocupados. No equiparar personas ENOE
  a puestos IMSS ni empalmar ENOE/ENOEN/ETOE. Base salarial leída del boletín.
- Respetar pausas, machotes y evidencias; fallos preservan el Word anterior.

## Nota automática BCMM y cobertura de notas

- `build_trade_notes.py` completa los 15 indicadores de Panorama. Lee nueve
  páginas del boletín oportuno, cuadros 1–3 completos y tasas/saldos ajustados
  del texto. El cuadro histórico se lee por columnas geométricas, no dividiendo
  enteros por espacios de millares. Cotejar portada, totales y saldos.
- Dólares corrientes: flujos nominales de mercancías, no volúmenes ni servicios.
  Separar originales/desestacionalizados y mes/acumulado. No expresar el cambio
  de signo de un saldo como crecimiento porcentual. S.S. permanece nulo, no cero.
- Mercados: cuota acumulada de exportaciones no petroleras; no es cuota mensual
  ni de todas las exportaciones. Mantener jerarquías automotriz/no automotriz y
  petróleo en consumo/intermedios. No inferir récords, causas ni aportaciones.
- Dos páginas, cuatro tablas nativas y dos gráficas; todas las pausas y evidencia.
- El compositor compartido normaliza fuentes alternativas Noto Sans conservando
  el machote de solo lectura. Los tests de recursos institucionales verifican los
  archivos enlazados y sus hashes, no extensiones o nombres antiguos de imágenes.


## Calendario y Word editable

- Las claves internas (`CONSUMO`, `DESOCUP`, `PIBSEC`) no se sustituyen por las
  siglas visibles (`IMCP`, `ENOE`, `PIBT`). Todos los filtros, fichas y descargas
  usan la clave interna.
- Calendario, agenda, tabla y exportación DOCX comparten `selectRange`: mismos
  meses, filtros y corte. El Word se genera en el navegador desde el mismo
  snapshot; no requiere API, servidor ni credenciales. Tablas OOXML nativas.
- La fecha transcurrida no confirma disponibilidad de boletín ni de nota. No
  enlazar una nota vigente desde otro periodo o una publicación futura.
- ENOE trimestral y difusión BCMM sin boletín se distinguen y no actualizan
  la frescura de la ficha mensual. Conservar publicaciones de periodos distintos
  aunque coincidan clave y fecha. No inventar horarios.
- Probar con `node --test tests/calendar_ui.test.mjs` (Node 24) y pytest
  `tests/test_calendario.py tests/test_calendar_products.py`. Revisar el DOCX
  renderizado cuando cambie su compositor.


## Excel históricos automáticos

- `scripts/excel_layout.py` define bloques por indicador; `build_excel.py` aplica
  el mismo modelo al general y los 19 individuales. No duplicar tablas ni añadir
  síntesis, metodología, control o desgloses de un solo corte como historia.
- Noto Sans, fondo blanco, encabezados grises, fechas numéricas y gráficos nativos
  vinculados a celdas. Sin paneles inmovilizados ni fuentes repetidas por fila.
- Originales y desestacionalizadas no se intercambian. Solo completar huecos de
  tasas cuando existan niveles comparables de la MISMA serie; fórmulas Excel
  visibles, con denominadores positivos y periodos exactos, sin rellenar ceros.
- P/R solo según etiqueta publicada; ausencia de marca no significa definitivo.
  Población ENOE trimestral usa trimestres, FIX/tasa fechas diarias y reservas semanales.
- El porcentaje de cambio del saldo BCMM no se exporta; la población en personas
  no se duplica en millones. Toda otra celda fuente no vacía debe preservarse.
- Las tablas crecen con las observaciones; las gráficas muestran una ventana reciente
  y retienen referencias reales. La fecha del último boletín no se atribuye a toda
  la historia. Cobertura y hashes quedan en `data/excel/estado.json`, fuera del XLSX.
- Generar y validar en staging antes de sustituir archivos; fallos impiden publicar.
  Ejecutar `python -m pytest -q tests/test_excel_historico.py` al cambiar el exportador.

- Las regresiones de boletines/decisiones con cifras fijas deben usar una edición
  fechada o fixtures aislados, nunca asumir que sigue siendo el último periodo.
- Las pruebas de pipeline deben restaurar archivos que modifican; las pruebas
  de ensamblado IED usan un XLSX temporal con el esquema oficial sin depender de red.
- Consultar la historia completa SIE de cada clave confirmada. No empalmar CR362
  (mercado interior) con IMCP actual sin verificar cobertura y metodología.

## Carga local SIC e IOAE

- Doce indicadores admiten PDF recibido. SIC (13 páginas) e IOAE (6) usan
  `bulletin_cycles.mjs`, con contenido y gráficas propios. No publicar el PDF
  ni su nota local en la capa oficial; todo permanece en memoria del navegador.
- SIC: doce cambios mensuales por siete columnas en cada compuesto, meses
  diferenciados, puntos y relaciones inversas. No reconstruir niveles históricos.
- IOAE: tres cuadros íntegros y seis filas por cuadro; conservar observados IMAI
  sin intervalos. Validar superíndices separados por PDF.js, edición y método.
- `tests/bulletin_cycles.test.mjs` cubre ambas lecturas, controles, unidades y
  Word. Cotejar PDFs reales y renderizar las dos páginas de cada salida al
  cambiar composición. Membrete y machotes permanecen intactos.

## Carga local EMOE, ENOE y BCMM

- Los 15 indicadores de Panorama admiten PDF recibido en el navegador.
  `bulletin_final.mjs` comparte validación de edición, fecha y paginación;
  parsers separados: `bulletin_emoe.mjs`, `bulletin_labor.mjs` y `bulletin_trade.mjs`.
- EMOE: solo ICE/IGOEC, siete páginas, cuatro sectores y veinte componentes.
  Ajustes por componente; puntos, no porcentajes. ENOE: mensual, quince páginas,
  cuadros 1, 2, 4 y 7; no reconstruir diferencias de tasas redondeadas.
- BCMM: nueve páginas, tres cuadros completos y tasas/saldos ajustados del texto.
  Historia por geometría, preservando millares y superíndices; S.S. nulo.
- Los tres generan Word de dos páginas con tablas nativas y dos gráficas.
  Probar `tests/bulletin_final.test.mjs`, PDF.js real y render DOCX al cambiar
  composición. El PDF y el Word recibido nunca actualizan la capa oficial.

## Navegación por fuentes y nota general — 10 de noviembre de 2026

Por instrucción del usuario esta organización sustituye las pestañas de Panorama
macroeconómico y Entorno financiero: Resumen general, INEGI, Banco de México,
Secretaría de Economía y Calendario. Fuentes/metodología y descargas siguen en
el pie. Conservar las claves internas y URLs de las 19 fichas. El hash antiguo
`entorno` redirige a Banco de México.

`SOURCE_GROUPS` asigna cada indicador a su institución productora. El buscador
local utiliza `indicator-search.mjs`; inversión distingue IMFBCF e IED y las
siglas IMCP/ENOE/PIBT no sustituyen claves internas.

El botón Nota Panorama General genera un Word desde el mismo snapshot visible,
filtrado por fuente cuando se está en su pestaña. `panorama-note.mjs` conserva
periodos/unidades y utiliza los KPI validados del pipeline antes del fallback.
No utilizar el análisis genérico de una ficha para inferir causas. Comparar
solo tasas mensuales desestacionalizadas en la gráfica y fechar cada barra.
Conservar la precisión de tasa objetivo e inflación; no exportar crecimiento
porcentual del saldo comercial. Notas de fichas: Nota Análisis Indicador.

Probar `tests/source_navigation.test.mjs` y revisar el render del Word al cambiar
el compositor. No presentar las cinco entidades del complemento manual de IED
como ranking nacional ni completar estados/posiciones sin la fuente oficial.

## Notas individuales de Banxico e IED

`build_financial_notes.py` genera FIX, tasa objetivo, reservas e IED después de
los generadores de INEGI. Usa el snapshot oficial, tabla Word nativa y gráfica,
con render de una o dos páginas. IED utiliza `observations_acumulado`, comparando
el mismo acumulado por año; no sustituirlo por el flujo trimestral. Tasas no se
multiplican por cien. Se excluyen observaciones diarias futuras del Word.
`data/notas/financieras.json` conserva periodo y hash del documento; el
aprovisionamiento solo habilita un archivo coincidente. Pruebas:
`tests/test_financial_notes.py`. INPC admite ediciones de seis o siete páginas,
conservando cotejo de portada, cuadros, fechas y metodología de cada página.

## IED por entidad federativa y cifras originalmente publicadas

Por instrucción del usuario, tabla principal y ranking estatal usan el archivo
TI_OR (originalmente publicado), no EF_AC. `ied_estatal.py` valida las hojas
Por Entidad Federativa y Por Tipo de Inversión, sus encabezados internos, las 32
entidades y conciliación nacional/componentes en cada corte. La base original
comienza en 2018 y llega a enero-junio de 2026. `data/ied_estatal_actualizada.json`
conserva por separado los datos revisados desde 2006; nunca empalmar versiones.
No obtener un flujo exclusivo trimestral restando cifras originalmente publicadas
en diferentes ediciones. Los cortes del archivo TI_OR son acumulados desde enero.
La tabla web original, sus componentes y variaciones anuales usan el mismo
archivo; el ranking compara el mismo acumulado del año anterior. Verde al subir,
rojo al bajar y gris sin cambio indican posiciones, no mejora de montos.
Excel incluye hojas distintas para originales nacionales, originales estatales,
ranking y estatal revisada. Se conserva el último archivo validado ante 403,
datos incompletos o retroceso de cobertura de la MISMA versión.
Pruebas: `tests/test_ied_estatal.py` y `tests/ied_ranking_ui.test.mjs`.
