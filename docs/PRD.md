# Dashboard Institucional | PRD maestro

Versión 1.2.3 · 2 de enero de 2027 · Secretaría de Economía · Directorio y calendario de reservas
Fuente de edición en GitHub
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/blob/main/docs/PRD.md

## 1. Necesidad y alcance

El equipo técnico de la Subsecretaría de Industria y Comercio necesita identificar en menos de dos minutos qué cambió en la coyuntura, qué cifras siguen pendientes y cuál es el documento vigente para una reunión o una gira. Cada afirmación debe poder rastrearse hasta el periodo, la serie y la publicación oficial que la respalda.

La portada sirve para decidir qué revisar. La ficha permite explicar el movimiento sin inferir causalidad. El análisis territorial aporta contexto para una entidad o un socio comercial. El calendario anticipa entregas. La descarga debe reproducir la edición consultada, incluso cuando una fuente revise el histórico.

El sitio público de GitHub Pages ofrece datos y productos institucionales autorizados. Los borradores de gira, archivos locales, materiales de trabajo, credenciales y datos restringidos quedan fuera de Pages. La identidad usa Noto Sans, verde y guinda SE, encabezado, pie, fuentes oficiales y lenguaje técnico neutral. Se excluyen suscripciones comerciales, promoción, marcas de agua comerciales y piezas para captación.

## 2. Estado y criterios de éxito

La rama dot/tablero-coordinacion mantiene el registro de trabajo mediante el PR #28. Al 1 de enero, 102 de los 109 tickets constan completos, seis en revisión y uno bloqueado. El PR #28 permanece como referencia del tablero. Para comprobar una entrega se requiere evidencia de main y de la edición publicada pertinente. Los resultados históricos citados no sustituyen una prueba en vivo de la edición siguiente.

Criterios de salida: ningún producto visible mezcla periodos o versiones, toda cifra tiene fuente y unidad, cada rezago está explicado y todos los enlaces ofrecidos abren la edición anunciada. Validar el objetivo de dos minutos pidiendo localizar el último cambio, una publicación pendiente y su nota desde el inicio. Medir el tiempo en escritorio y celular. La línea base de esa prueba sigue por documentar.

La edición de referencia comprende 20 indicadores con notas, 32 entidades y 89 socios para tarjetas horizontales. Son universos de prueba al corte. La generación y las pruebas futuras deben obtener los conteos del catálogo de la edición, conservar diferencias justificadas y alertar ante pérdidas inesperadas.

## 3. Consulta ejecutiva

SE-01 · Portada. INST-043 a INST-045, 053, 056 y 079. Mostrar indicadores principales, balance de mejoras y deterioros, alertas, publicaciones del día, revisiones, próximo dato y acceso al Excel. Distinguir publicación nueva, corrección histórica y cambio de fecha. Comparar IGAE e IMAI mediante variaciones mensuales equivalentes. Revalidar al regresar a la pestaña y al cambiar el día civil de México.
Prueba: si la portada ligera falta o corresponde a otra edición, cargar la base íntegra compatible. Si no hay datos nuevos, conservar la última edición válida y su fecha. El periodo observado nunca se sustituye por la hora de consulta.

SE-02 · Ficha y Tarjeta Indicador. INST-049, 054, 058, 082 a 084, 088 y 102. Mostrar nombre completo, sigla, unidad, periodo, variación, fuente, estatus y acceso a serie, metodología, tarjeta y descargas disponibles. El buscador debe anunciar la opción activa completa y permitir teclado. Los enlaces profundos y vistas previas deben funcionar bajo el subdirectorio de Pages. Evitar que una falla de gráficas bloquee el texto. El directorio debe enlazar indicadores nacionales relacionados desde las fichas de indicador, estado y socio solo si existe el destino. Conservar la ruta institucional, sin redirecciones ni rastreo comercial.
Prueba: validar a 390 y 1440 px, con nombres largos, sin fotografía y al girar el teléfono. Apilar paneles y conservar selección. Simular un error transitorio, reintentar la carga y ofrecer una salida legible. Probar lector de pantalla y navegación atrás. PR #78, #84 y #87. INST-092 y 093 añaden al cotejo las remesas con unidad única y separador de miles, el orden estatal anunciado al lector de pantalla, los faltantes al final, la tabla de IED accesible por teclado y la fecha completa de la tasa. PR #90. Para INST-102 comprobar también los enlaces por teclado sin JavaScript a 320 y 1440 px y conservar el acceso a los comparadores y las descargas.

SE-03 · Análisis de coyuntura. INST-005, 009, 013 a 019, 061 a 069 y 086. El núcleo comprende PIB oportuno, PIB trimestral, SIC, IOAE, IGAE, IMAI, IMOAM, EMIM, EMOE, ENOE, INPC, INPP, consumo privado, inversión fija y BCMM. Complementar con entorno financiero, IED, confianza, remesas y empleo según catálogo. Separar porcentajes, puntos porcentuales, puntos de índice y montos. Documentar si la serie es original, desestacionalizada, estimada, preliminar o revisada.
Prueba: contrastar PIB oportuno con la edición trimestral posterior sin sobrescribir su estimación original. Comparar IOAE con IGAE observado bajo el mismo ajuste. Conservar las revisiones de remuneraciones reales EMIM y el acumulado BCMM. En INPP explicitar uso intermedio sin petróleo. Para INPC admitir boletines de seis o siete páginas verificando el contenido antes de extraer.

En el directorio, mostrar el FIX de la observación fechada con cuatro decimales y unidad de pesos por dólar. Si no se confirma la observación, señalar la ausencia. Distinguir inflación anual y variación mensual del INPC. Identificar el ajuste de la tasa de desocupación según la fuente.
Prueba: cotejar el FIX con la cifra original, antes del redondeo de portada. Cambiar de forma aislada la columna, el periodo o la escala del INPC. En cada caso omitir la tasa mensual incompatible y conservar la anual si sigue validada. Verificar que la etiqueta de desocupación coincide con la serie. INST-102, PR #101.

SE-04 · Empleo, confianza y vehículos. INST-037 y 038. Diferenciar ENOE, empleo formal IMSS y confianza del consumidor ENCO. No extrapolar coberturas poblacionales ni equiparar puestos con personas. Aislar temporales de ENCO fuera de los datos publicados. RAIAVL mantiene edición manual de ventas, producción y exportación de vehículos ligeros hasta comprobar el registro completo en origen. Separar avance y reporte mensual.
Prueba: reproducir las tres series y sus variaciones en gráfica, CSV, Excel y PDF con la misma edición. Un tiempo de espera agotado o una respuesta parcial no reemplazan la edición completa. PR #63, #64 y #73.

## 4. Panorama estatal e inversión

SE-05 · Estados. INST-018, 023, 025, 030, 039 a 042, 046, 049 y 103. Mapa, tabla y ficha para las 32 entidades con lectura ejecutiva, silueta, lugar, participación y comparación nacional. Cubrir PIB estatal, actividad, mercado laboral, IMSS, INPC, IED, informalidad y contratación pública según disponibilidad. Distinguir VAB informal, puestos remunerados por sector SCIAN y contratos de gobiernos estatales. No interpretar el número de contratos como gasto.
Prueba: revisar las 32 fichas y sus PDF, Excel y PNG. Comparar PIBE real con el cuadro oficial, conservar tasas negativas y explicar el sentido del rango de desocupación. Una ficha sin dato en una serie debe abrir y conservar el resto de las descargas. En el corte de INST-042 se documentaron dos páginas de PDF y ocho hojas de Excel para Chiapas.
Exportaciones estatales, INST-103. Se restauró el 3T-2026 en Pages tras integrar el PR #103. El lector de ETEF admite comas o espacios en los importes del cuadro 1. Ante un PDF ilegible, se conserva la última edición disponible y el registro local guarda enlace y motivo. El histórico conserva las cifras de cada edición. La ficha y el Excel explican la base comparable de la variación anual. Mostrar participaciones a dos decimales y usar «<0.01 %» para las positivas inferiores a ese umbral, preservando el valor numérico.
Prueba y cierre: el 30 de diciembre se cotejaron en Pages el cuadro 1 de INEGI 809/26, las 32 fichas, el mapa y el comparador. Se conciliaron las 32 entidades y el total de 216,881.7 mdd. Se verificaron 96 descargas canónicas y sus 96 copias con nombre institucional. Las 132 observaciones históricas de ETEF y las 264 de los otros ocho indicadores se conservaron.

SE-15 · Programas de desarrollo social por entidad. INST-094 y 099. Conservar el ejercicio 2025 del CNGE y distinguir número de programas, presupuesto ejercido, recursos propios y montos no informados. Para reglas de operación, padrón y contraloría social identificar las cinco categorías de respuesta y sus denominadores. Una respuesta negativa y un mecanismo sin identificar deben conservarse por separado.
Prueba: reconciliar 32 entidades y 1,419 programas en el total nacional. Morelos debe mantener sus 66 programas aunque falte el presupuesto. Verificar los 96 desgloses por ancho a 390 y 1440 px, con teclado y sin alterar el resto de las fichas. Evidencia de publicación y cotejo en INST-094 y 099, PR #91 y #96.

SE-06 · IED nacional, estatal y por origen. INST-002, 018, 028, 035, 068 y 071. Mostrar 1T, 1S, 9M o año completo y comparar con igual acumulado del año anterior. Separar fecha del comunicado, disponibilidad del archivo estatal y corte efectivamente incorporado. Distinguir cifras originales y revisadas, flujos negativos y componentes. Conservar valores de origen para conciliar antes del redondeo. No restar acumulados de ediciones diferentes ni calcular tasas con base cero.
INST-104. Usar la fecha y el alcance del comunicado oficial de IED al cambiar de año. En Pages se comprobó que el 24 de noviembre corresponde al acumulado a septiembre de 2026 y que el cuarto trimestre sigue por anunciar. El cotejo incluyó la ficha, las 32 entidades y la suscripción, con las cifras intactas.
Prueba: para la edición de referencia de INST-068 reproducir 43,090.271 mdd en 9M26 frente a 40,905.614 mdd en 9M25. Verificar total, componentes, entidad, nota, Excel y comparador con el mismo corte. Si el archivo estatal tiene rezago, mantener su propio periodo y el aviso aunque el dato nacional sea nuevo.

SE-07 · Nota de gira interna. INST-085. Generar borrador en Word y PDF con secciones respaldadas, fuentes y periodos por indicador. Conservar la separación entre cifras nacionales y estatales. Requiere revisión humana antes de circular.
Prueba: repetir Ciudad de México, Puebla y Chiapas con cobertura distinta. El tablero documenta seis salidas de dos páginas y cotejo de 54 celdas. Comprobar que el paquete público no las contenga.

## 5. Panorama Mundial y comparadores

SE-08 · Socios. INST-024, 026 a 029, 052, 055 y 081. Mapa interactivo, tabla, búsqueda, ficha histórica, tarjeta horizontal y archivos por socio. Cargar el detalle al solicitarlo. Calcular saldo como exportaciones menos importaciones en la misma unidad y mes. Aplicar la atribución metodológica de Banxico CE85 y CE86 según periodo, incluidos intervalos mixtos. Identificar aparte la IED por origen y su temporalidad.
Prueba: seleccionar un socio con saldo negativo y otro con nombre largo. Revisar nombre, monto, unidad, fuente y periodo en pantalla, tarjeta y Excel general e individual. Un dato bilateral ausente no debe impedir consultar la ficha ni presentarse como cero.

SE-09 · Comparación. INST-031 a 033, 035, 046 a 048 y 080. Comparar estados o socios dentro del mismo universo. Preservar selección, medida y periodo en URL, historial y Excel descargado. Para estados mostrar participación y rango. Para socios mostrar comercio, balanza, variación anual e IED en su propio corte.
Prueba: abrir el enlace de Estados Unidos, Canadá, Alemania y Japón de septiembre de 2026, recargar y cotejar las 24 tasas interanuales cuando haya base. Verificar mes inválido, ceros, ausencias y enlaces anteriores. PR #56 a #58, #72 y #79. Desde el directorio, explicar que falta sumar otra entidad o socio para activar la comparación. Conservar la consulta individual y ofrecer solo archivos disponibles. La evidencia de INST-100 registra 141 rutas y seis Excel de dos, tres y cuatro selecciones verificados en Pages sin rastreo comercial. PR #96.

## 6. Agenda y documentos

SE-10 · Calendario institucional. INST-008, 012, 050, 051, 072 a 075, 078 y 089. Buscar por sigla y filtrar semana y disponibilidad de nota. Distinguir tentativo, programado, confirmado y reprogramado. Confirmar con publicación oficial, folio, fecha y documento verificable. Un evento informativo no activa una nueva descarga de datos. Conservar archivo por edición y suscripción iCal con UID estable, estado y fechas de Ciudad de México.
Prueba: reprogramar un evento sin duplicar la suscripción. Comprobar IMOAM, decisión sin cambio de tasa y dos publicaciones el mismo día. El PR #86 registra PIB trimestral real de 3T 2027 para el 24 de noviembre junto con IGAE. Tratarlo como agenda futura sujeta a cambios. Para IMOAM conservar los doce eventos mensuales de 2026 sin duplicados. Para reservas exigir la serie SF43707, la semana exacta, un único saldo válido y una fecha de publicación ya alcanzada. Hacer coincidir los estados de agenda, ficha e iCal. INST-090 y 091, PR #89.
Para reservas separar la fecha programada de difusión de la semana del saldo. Sin cierre explícito en el título o el enlace de la fuente, mostrar «Semana por confirmar». El viernes anterior solo sirve para conservar el identificador de iCal. Antes de marcar la publicación como confirmada exigir que el saldo corresponda a un cierre anterior a la difusión.
INST-108. Si título y enlace discrepan sobre el cierre, conservar la fecha de difusión y dejar la semana por confirmar. Cierres distintos mantienen enlace, saldo y estado propios en iCal. Pages, JSON de agenda, iCal y Word mostraron el 29 de diciembre con cierre del 24 de diciembre y el 5 de enero con semana por confirmar. En la edición verificada del 1 de enero se conservaron las 343 citas y sus identificadores.
Prueba: simular una difusión de fin de año sin semana explícita. Conservar la cita y su UID sin asignar un saldo por deducción. Rechazar cierres posteriores o iguales a la difusión, registros duplicados y saldos ausentes. Al confirmar el cierre, actualizar esa misma cita. INST-070, PR #102.

SE-11 · Notas y libros. INST-021, 022, 057, 076 a 078 y 087. Mantener Word editable y PDF de las notas, Excel general e individuales, panorama y calendario exportables. Incluir periodo y versión de contenido en nombres institucionales. Regenerar solo los productos afectados. Preservar encabezado y pie SE, Noto Sans, unidad, fuentes, paginación y gráficas legibles. El texto ejecutivo debe expresar el dato y su comparación con neutralidad.
Prueba: cotejar los 20 pares de referencia con sus bases y huellas. Si un PDF está vencido o falta, ocultar ese enlace y conservar la salida válida identificada. Para boletines cargados localmente, comprobar que el archivo no sale del navegador. El PDF local es rasterizado. Si falla la conversión, mantener el Word y explicar la incidencia.

En las 15 notas de INEGI distinguir fecha de difusión, periodo, ajuste y acumulado. Una variación no comparable no equivale a cero y no debe detener la generación si es opcional. Los datos esenciales faltantes sí la bloquean. Evitar atribuir una dirección a una variación que redondea a cero. Contrastar en el boletín 808/26 de BCMM de noviembre el saldo original de 1,257.9 mdd y el ajustado de 783 mdd. Preservar la edición de octubre. INST-096 a 098 y PR #92, #94 y #96.

SE-16 · Vigencia del membrete institucional. INST-095 y 101. Para las 15 notas de INEGI validar el año de publicación del boletín. Para las cinco notas de Banxico e IED usar el año civil de emisión en Ciudad de México, aun si el periodo observado es del año anterior. Exigir el Word oficial y su huella autorizada. Una plantilla ausente, alterada o caducada impide emitir la nota afectada y permite continuar la actualización de series. Conservar los archivos previos y mostrar como vigente solo la edición que aún coincida en periodo, contenido, fuente e integridad.
Prueba: simular enero sin plantilla de 2027, con cambios solo en tasa y reservas dentro de las cinco notas financieras. Esas dos quedan pendientes y las otras tres conservan su vigencia si los controles pasan. Repetir con una plantilla alterada y con el Word autorizado, verificando recuperación, Word, PDF e historial. Los PR #92 y #100 integraron los controles. El tablero acredita 20 juegos de Word, PDF y Excel y 49 ediciones conservadas. El cambio de año se probó en simulación. La emisión real de notas de 2027 depende del nuevo Word oficial y la validación de su huella.

## 7. Actualización, separación y recuperación

SE-12 · Fuentes y revisión. INST-010, 011, 020 a 022, 044 y 059. Priorizar INEGI, Banxico, Secretaría de Economía e IMSS según materia. Reutilizar capturas públicas versionadas de PIBT, FIX y remesas solo tras validar periodo, serie, unidad, procedencia y revisión. Ante incompatibilidad consultar la fuente oficial. Registrar cambios históricos y evitar consultas duplicadas. Mantener separados almacenes, secretos y material editorial. Comprobar datos y productos finales con el recibo de edición y sus huellas SHA-256.
Prueba: simular un año incompleto del BIE y una revisión de IOAE. Impedir mezcla de ediciones y falsos rezagos. Ante fallo crítico detener el despliegue, conservar la edición válida y documentar recuperación. PR #29, #70, #75 y #77.

SE-13 · Operación. INST-003, 006, 016, 036 y 056. El workflow update-data.yml programa de lunes a viernes 01:17, 07:17, 09:17 y 13:17 de Ciudad de México al corte. Distinguir fuente pendiente, dato rezagado y falla de proceso. Para FIX aplicar días hábiles bancarios. Con más de 60 minutos de retraso y sin ejecución activa, aplicar la recuperación autorizada por corte. Respetar máximo de dos recuperaciones y 90 minutos por corrida.
INST-105. Cada integración en main debe generar una sola publicación automática ordinaria. La recuperación manual y la activada por vigilancia siguen disponibles desde main. Antes de recuperar, comprobar los metadatos del paquete y que main conserve la misma revisión. Se verificó un solo despliegue tras la integración y se probaron los casos de recuperación en simulación.
Prueba: verificar que una ejecución activa impida duplicación. Confirmar el resultado en Pages cotejando periodo, edición y una descarga. No confundir ejecución satisfactoria con disponibilidad pública.

SE-14 · Paridad. INST-034 y 060. Para nuevas funciones compartidas, exigir evidencia de PR o commit probado en MacroMéxico antes de adaptar. Evaluar utilidad institucional, probar con bases SE y conservar enlaces. Transferir selectivamente la función, nunca el repositorio, permisos, colores comerciales o automatizaciones. Las correcciones específicas del tablero se verifican con sus propias fuentes. PR #59.

## 8. Seguimiento y pendientes

INST-038 · Cotejar el siguiente RAIAVL mensual completo y documentar la primera consulta automática efectiva en origen. Mantener edición manual hasta entonces.

INST-060 · Completar INST-038 para cerrar la auditoría de paridad. El PR #88 se cerró sin fusionar porque el PR #90 ya incluyó la corrección del SIC. El cotejo publicado conserva la diferencia de −0.001409 puntos en la serie y la presenta como 0.00 en tono neutro. La edición 8836235b del 25 de diciembre permitió verificar 20 juegos de Word, PDF y Excel, 96 productos estatales y 413 mundiales. Los pilotos comerciales quedan fuera del conteo.

INST-070 · Tras el cotejo en Pages de INST-108, sigue pendiente verificar el primer saldo de 2027 contra la última observación semanal válida de diciembre. Ante una semana sin saldo, conservar la base anterior.

INST-071 · Mantener deshabilitado el aviso trimestral de IED hasta probar archivo nuevo, repetido, vacío y enlace roto. Exigir autorización para activarlo y emitir como máximo un aviso técnico por corte.

INST-073 · Cotejar el próximo comunicado efectivo de Banxico. Conservar los PDF históricos y probar anuncio futuro, decisión sin cambio, repetición y caída de fuente.

INST-106 e INST-107 · Al 1 de enero se verificaron 19 notas vigentes. TASA quedó sin descarga vigente y conserva la nota del 31 de diciembre en el archivo histórico. La serie se sigue actualizando. Para reanudar la emisión, se requiere el Word oficial de 2027 de la Subsecretaría, su autorización de uso y la validación del encabezado, pie, año y huella. Probar la nota retenida y las demás afectadas, preservando el acceso a las ediciones históricas.

## 9. Evidencia y mantenimiento

INST-102 · Completo al 25 de diciembre de 2026. El tablero registra que la edición 3196ef35 pasó el cotejo en Pages de 141 fichas, 260 enlaces relacionados, 121 accesos al comparador y 20 Excel contra el recibo. Se verificaron la navegación desde el FIX, su descarga y la precisión de las cifras visibles. Los conteos corresponden a la edición cotejada.

https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/blob/dot/tablero-coordinacion/docs/coordination/tablero.csv
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/blob/main/ARCHITECTURE.md
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/blob/main/config/update_policy.json
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/blob/main/.github/workflows/update-data.yml
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/90
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/91
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/92
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/96
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/99
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/100
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/101
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/102
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/actions/runs/51901252343
https://luisbuendiag.github.io/Indicadores_macroeconomicos_Mex/#panorama

Historial v1.2.3 · 2 de enero de 2027. Se registran las verificaciones de IED, recuperación de Pages, agenda de reservas y vigencia de las notas tras integrar los PR #104, #105 y #106. La emisión de TASA queda pendiente por INST-106. La comprobación del primer saldo de reservas de 2027 sigue abierta.
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/104
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/105
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/106
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/actions/runs/53195497270

Historial v1.2.2 · 31 de diciembre de 2026. Se incorpora en SE-05 la corrección de lectura y presentación de ETEF y el cierre de INST-103 tras el cotejo del 30 de diciembre en Pages, edición d704d814.
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/103
https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/actions/runs/52801858503

Historial v1.2.1 · 26 de diciembre de 2026. Se incorpora el cotejo público registrado en INST-070 e INST-102 para la edición 3196ef35, publicada mediante la ejecución 51901252343. Se cierra INST-102. El primer saldo de reservas de 2027 sigue pendiente de cotejo.

Historial v1.2.0 · 25 de diciembre de 2026. Se precisan SE-02, SE-03 y SE-10 con los cambios integrados en c1f7c27 y 0bc6ea5. La integración no acredita por sí sola la comprobación en Pages.

Historial v1.1.0 · 25 de diciembre de 2026. Se incorporan programas sociales, validación de membretes, consulta desde el directorio y criterios de agenda, accesibilidad y redondeo. Se revisan los cinco cierres pendientes.

Historial v1.0.0 · 21 de diciembre de 2026. Primera consolidación de decisiones, tablero de coordinación, fuentes, arquitectura y PR institucionales de noviembre y diciembre de 2026. Las pruebas enunciadas son criterios de aceptación salvo resultados históricos atribuidos al tablero. Mantener el mismo archivo de GitHub y su copia de Drive. Registrar por separado cambios integrados, publicados y pendientes.
