# INST-021 · Dependencias de los productos institucionales

Inventario del piloto para PIB trimestral (PIBSEC), FIX (TIPOCAMBIO) y remesas (REMESAS), comprobado el 2 de diciembre de 2026. La selección automática de archivos sigue pendiente de integración con INST-020.

| Producto | Insumos que determinan el contenido | Regla para el piloto |
|---|---|---|
| Excel individual y maestro | Series, unidades, metadatos impresos, reglas de cálculos y gráficas. A4 usa fecha_consulta, last_checked o last_updated, y la fecha de edición disponible. El libro general también depende del orden y de otras series y hojas. | Rehacer el individual afectado y el maestro cuando cambie su contenido. La huella actual del maestro cubre solo columns, observations, observations_acumulado y policy_decisions; no basta por sí sola para decidir reutilización. Acordar si la fecha impresa expresa la comprobación o la edición del producto antes de omitir una generación. |
| Nota de PIB trimestral | Boletín oficial completo en PDF, trimestre, fecha, URL citada, plantilla, configuración y generadores. | El generador ya compara una huella y comprueba la integridad del Word. Una URL distinta puede exigir cambiar la referencia aun si el PDF tiene bytes idénticos. Validar ese caso al integrar. |
| Notas individuales de FIX y remesas | Último dato y KPI, fuente y enlace, seis observaciones tabuladas, gráfica de hasta 260 observaciones para FIX o 24 para remesas. FIX compara los dos últimos días. Remesas usa además variación anual, acumulado y variación anual del acumulado del último mes. | Una revisión antigua puede modificar el acumulado o comparativo vigente. Comparar los valores derivados y los insumos visibles de cada nota. Comprobar archivo y huella antes de reutilizarlo. |
| Resumen en pantalla | La interfaz arma el resumen con los datos publicados. Lee para PIB trimestral la última variación anual desestacionalizada disponible y para FIX el último nivel diario. El resumen usa también otros indicadores y el próximo evento del calendario. | Actualizar la versión de los datos utilizada por la interfaz. No hay documento independiente que regenerar para esta vista. |
| Word de Panorama general o por fuente | Se arma en el navegador al pulsar la descarga, con la plantilla institucional, indicadores de la sección, KPI, periodos y fecha de corte. El FIX aparece en el bloque financiero y la tabla; remesas entra en la tabla general y de Banxico. | Preservar la coherencia entre series y KPI antes de publicar el JSON. El Word se construye en la descarga; queda fuera de la cola de documentos precalculados. |

## Comprobación reproducida

Con los cuatro indicadores de la muestra aislada (PIB oportuno, PIB trimestral, FIX y remesas) se ejecutaron las funciones reales `panoramaFacts` y `panoramaDocx` con la plantilla institucional. Se abrieron los dos DOCX como paquetes ZIP, se comprobó su integridad y se leyó su XML. El ejemplar con el corte institucional matutino presentó $19.65 y el de la captura posterior $19.61. El cuadro de remesas presentó 6,069 mdd en ambos. La muestra acreditó el cambio de datos entre cortes.

Prueba integral del 2 de diciembre con la edición institucional de la mañana: se abrió una copia local del tablero en Chromium a 1440 y 390 px y se pulsó el botón de Panorama en ambos tamaños. Las dos descargas produjeron Nota_Panorama_panorama.docx con 20 filas de indicadores más encabezado, FIX de $19.65, remesas de 6,069 mdd y gráfica PNG de 1400 × 440 vinculada en el documento. Se verificaron integridad ZIP, XML y relación de la imagen. El cuerpo XML y la gráfica fueron idénticos entre tamaños. LibreOffice abrió el Word de escritorio y lo convirtió a dos páginas carta. En esta prueba local se bloquearon las dependencias externas de presentación; la comprobación del botón en el sitio publicado es independiente.

[Edición institucional](https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/commit/53fefb69) · [Generador de Excel](../../scripts/build_excel.py) · [Notas financieras](../../scripts/build_financial_notes.py) · [Nota de PIB](../../scripts/build_gdp_notes.py) · [Resumen](../../assets/js/resumen-general.mjs) · [Word de Panorama](../../assets/js/panorama-note.mjs)

Verificación en GitHub Pages, 2-dic: el botón público de Panorama descargó el DOCX en Chromium a 1440 y 390 px. Los dos archivos pasaron la comprobación ZIP y contenían 20 indicadores y la gráfica PNG de 1400 × 440. Coincidieron el cuerpo XML y el PNG entre tamaños. El Word de escritorio se abrió con LibreOffice y se exportó en dos páginas carta. Edición pública comprobada: 07:17:48 CDMX. El alcance cubre Panorama; la generación selectiva de los archivos precalculados sigue pendiente.

## Pruebas del 3 de diciembre de 2026

La vía opcional de generación selectiva del PR #50 usa la fecha de consulta que se imprime en A4 y comprueba el archivo antes de reutilizarlo. Incluye los datos impresos, la configuración de hojas y gráficas, los insumos estatales del maestro y los recursos del generador. El piloto se ejecutó en un directorio de salida aislado.

| Escenario | Resultado comprobado |
|---|---|
| Edición idéntica | 0 de 21 libros regenerados en 0.10 s. |
| Revisión simulada de julio en remesas | Cambiaron cuatro filas mensuales. Se regeneraron el individual de remesas y el maestro en 40.81 s. |
| Comparación con generación completa | Los 21 libros y sus 85 gráficas coincidieron por componente del paquete, salvo las dos marcas internas de tiempo. La construcción completa de referencia tomó 85.5 s. |
| Descargas estatales públicas | Se cotejaron 96 archivos con el manifiesto de 10:30:51 CDMX. Se abrió y verificó el PDF de una página, el Excel y la tarjeta de 1080 × 1350 de cada entidad. |
| Fallo en la quinta nota financiera | El piloto del PR #51 conservó los cinco Word vigentes y los dos JSON. El reintento validó cinco PDF de una página y cinco Word. |

[Prueba de Excel nacional](https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/50) · [Prueba de notas financieras](https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/pull/51) · [Comparación de fuentes para PIBT](https://github.com/luisbuendiag/Indicadores_macroeconomicos_Mex/actions/runs/47175694255/job/144511339237).
