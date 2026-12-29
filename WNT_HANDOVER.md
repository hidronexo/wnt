# Traspaso de WNT

## Objetivo y estado

WNT se mantiene en dos ramas: `qgis3` para QGIS 3.44 o superior (versión 1.6.0) y `master` para QGIS 4 (versión 2.0.0). La distribución es un ZIP que el desarrollador sube manualmente a QGIS Plugins. Las normas permanentes están en `AGENTS.md`.

El trabajo reciente eliminó la representación de líneas y nudos genéricos **de la exportación XML**. La importación XML conserva la capacidad de leer redes genéricas. La exportación WNT XML y LandXML toma las seis categorías EPANET. Los exportadores de escenarios de demandas y propiedades de tuberías escriben sus archivos dentro de cada proceso. Ahora también heredan directamente de `QgsProcessingAlgorithm`, sin importar `processes.base`. Se conservaron las traducciones, los identificadores de algoritmo y las entradas antiguas `INPUT_NODES` y `INPUT_LINES` para modelos guardados.

## Refactorización local del 29 de diciembre de 2026

| Plataforma | Referencia inicial | Rama local | Traducciones | Exportadores |
|---|---|---|---|---|
| QGIS 3.44.11 | fecb72f | refactor/qgis3 | eb6ac52 | be13a1c |
| QGIS 4.4.0 | fc45b01 | refactor/qgis4 | 6fd8482 | b8f60bb |

El arranque del complemento selecciona el idioma y gestiona el traductor Qt. El módulo independiente de traducción y su caché de TS se han eliminado. `processes/messages.py` traduce en el contexto `WaterNetworkTools` y aplica el estilo HTML. Los archivos QM se recompilan antes de las pruebas. Véanse el [inventario y los diagramas](docs/mapa-dependencias-wnt.md) y las instrucciones de compilación del README.

## Validación

- En cada plataforma se pasó de 200 a 207 pruebas superadas, sin fallos ni omisiones, con EPANET 2.2 x64. QGIS 3 emitió 729 avisos. Se comprobaron los 317 mensajes compilados y la inclusión del QM en los dos ZIP.
- Se ejecutaron las mismas pruebas de exportación en el código original y el final con idénticas rutas temporales. En cada plataforma coincidieron byte a byte 17 archivos. Se compararon proyectos y catálogos actuales e históricos de Pipe Sizer y PPNO, tres casos adicionales de incendio y duración con sus catálogos, dos escenarios SCN y un LandXML.
- El caso de un solo identificador repite el mismo nudo en ambas columnas. No se ha añadido una interpretación nueva para una segunda columna vacía.
- La validación fue automatizada. Queda pendiente la inspección visual en un perfil de escritorio. Los ZIP son locales, sin publicación ni incremento de versión.

## Compatibilidad pendiente

Las entradas históricas de escenarios se convierten dentro de `processAlgorithm`, pero `processing.run` puede rechazar antes `INPUT_NODES` e `INPUT_LINES` por faltar la entrada actual. Es una limitación previa. No se ha cambiado el contrato de Processing en esta refactorización. Antes de distribuir, revisar la validación previa y probar modelos guardados en ambas plataformas. Mantener alineadas las correcciones compartidas.
