# Piloto de datos compartidos con MacroMéxico

El piloto usa la edición pública de MacroMéxico como insumo para las series de PIBT, FIX y remesas. La comparación aislada usa los archivos públicos. La actualización institucional conserva las credenciales existentes para verificar las series en la fuente oficial cuando corresponde.

```sh
python scripts/pilot_shared_data.py --institucional data/indicadores.json --salida /tmp/institucional-piloto.json
```

El comando coteja la huella de la edición y los dos archivos con el comprobante publicado. Exige consulta válida de los tres indicadores, el mismo corte y coincidencia de esquema, fuente e historial completo, incluida la serie mensual auxiliar del FIX. Si ocurre una diferencia, sale con error y no abre el archivo de salida. Sin `--salida` imprime el resultado de la comparación.

La edición candidata toma las series del origen comercial y conserva la configuración, métricas y archivos institucionales. La IED conserva su fuente y su corte. El objetivo del piloto es probar que ambas publicaciones pueden utilizar un insumo común sin perder cobertura. La paridad estricta sirve para esta prueba. El uso en corridas programadas requiere comprobar cómo se aceptan cortes nuevos y revisiones oficiales sin retroceder, y cómo se conservan los horarios de publicación de ambos sitios.


## Simular una actualización

```sh
python scripts/pilot_shared_data.py --institucional data/indicadores.json --estado-institucional data/update_health.json
```

Este modo emite una decisión por indicador. Si ambas ediciones coinciden, informa equivalencia. Con una consulta comercial posterior a la última consulta institucional, acepta periodos nuevos o revisiones si coinciden el esquema y la fuente, se conserva todo el historial y ningún valor publicado se sustituye por un nulo. Cualquier corte atrasado o serie incompatible conserva la versión institucional para ese indicador. Los indicadores restantes se evalúan de forma independiente. La simulación no genera productos ni modifica el flujo de publicación.

## Selección por indicador en la actualización institucional

El flujo usa la fuente oficial directa mientras la variable correspondiente esté vacía o tenga el valor `false`. Con valor `true`, `INST_REUTILIZAR_PIBT`, `INST_REUTILIZAR_FIX` e `INST_REUTILIZAR_REMESAS` permiten evaluar la captura por separado. Volver a `false` restablece la consulta directa de esa serie en la siguiente corrida.

El recibo identifica una sola edición durante la corrida. PIBT exige equivalencia del histórico, del boletín y del calendario. El FIX debe cubrir el día hábil esperado y conciliar con la serie mensual. Las remesas deben cubrir el mes exigible en el calendario y sus acumulados deben conciliar. La tasa objetivo y las reservas siguen su conector oficial. Las rutas elegidas constan en `data/update_log.json`. Si fallan tanto la captura como el respaldo, el estado de actualización registra la serie pendiente.
