# Mapa de dependencias de WNT

El complemento tiene **52 módulos, 163 dependencias directas y ningún ciclo**. El proveedor registra 26 algoritmos. Las dos versiones comparten el mismo grafo interno. La comparación incluye importaciones dentro de funciones y el registro dinámico del proveedor.

| Plataforma | Base publicada antes de estos cambios | Versión de WNT |
|---|---|---|
| QGIS 4 | `b3fbb66` | 2.0.0 |
| QGIS 3.44+ | `0abba9e` | 1.6.0 |

Una flecha va del módulo que importa al módulo que utiliza. Los diagramas muestran rutas seleccionadas. El inventario incluye todas las conexiones y permite estimar el alcance de un cambio.

## Arranque y formularios

El complemento carga el catálogo QM al iniciarse y retira el traductor al descargarse. Los procesos traducen sus textos y dan formato a las ayudas mediante `messages`. La interfaz usa Qt5 en QGIS 3 y Qt6 en QGIS 4. En QGIS 4, `base` configura el panel nativo cuando está disponible.

`WntCoreAlgorithm` conserva la traducción, los alias, los destinos y las restricciones de ejecución. Lo usan directamente pares de hidrantes, conexión por distancia, configuración del toolkit, exportación a grafo y fusión. `WntProcessingAlgorithm` añade el tratamiento de controles condicionales. Ambas clases viven en `base.py`. Las flechas del módulo incluyen importaciones que solo se ejecutan al utilizar un control específico.

```mermaid
flowchart LR
    __init__ --> wnt
    wnt --> wnt_provider
    base --> messages
    base --> widgets
    base --> parameter_rules
    widgets --> parameter_rules
    widgets --> safe_xml
    widgets --> utils_tin
    wnt_provider --> wnt_network_to_pipesizing
    wnt_network_to_pipesizing --> base
```

## Exportadores y validación de entradas

```mermaid
flowchart LR
    wnt_network_to_ppno --> base
    wnt_network_to_ppno --> messages
    wnt_network_to_ppno --> export_files
    wnt_network_to_ppno --> utils_epanet_model
    wnt_network_to_pipesizing --> base
    wnt_network_to_pipesizing --> messages
    wnt_network_to_pipesizing --> export_files
    wnt_network_to_pipesizing --> utils_epanet_model
    wnt_demand_to_epanet_scenario --> messages
    wnt_pipe_properties_to_epanet_scenario --> messages
    parameter_rules --> utils_epanet_model
    parameter_rules --> utils_epanet_options
    utils_epanet_model --> utils_epanet_options
    utils_epanet_model --> utils_parser
    base --> parameter_rules
    wnt_network_to_xml --> export_files
```

Los controles de incendio de Pipe Sizer consultan la duración del INP mediante `parameter_rules`. La caché distingue ruta, fecha de modificación y tamaño. La consulta también valida los identificadores del modelo. Los dos exportadores comparten la detección de encabezados y mantienen las diferencias de catálogo. Pipe Sizer usa tres columnas y UTF-8 con BOM opcional. PPNO usa cuatro columnas y Latin-1.

## Hidrantes, enlaces y validación

- Combinaciones de hidrantes usa `utils_graph` para recorrer grupos conectados a partir de un índice de proximidad.
- Detectar enlaces en paralelo usa `typed_graph`. La creación de red y la validación reutilizan el agrupamiento por extremos de `utils_graph`.
- La validación geométrica usa `utils_network_geometry` para consultar candidatos con un índice espacial de QGIS.

## Flujos principales

- **Construir red a partir de líneas** usa `utils_core` para reunir extremos por tolerancia y calcular longitudes. `utils_graph` calcula grados y clasifica la topología. `utils_tin` interpola cotas LandXML. `category_sinks` crea las capas tipadas y aplica estilos.
- **Asignar demanda** busca nudos cercanos con `QgsSpatialIndex`. Comparte `demand_outputs` con **Recomponer demanda** para definir campos y actualizar nudos.
- **Importar y exportar INP** usa `utils_epanet_model` para esquemas y secciones. El exportador usa además `utils_epanet_options` y `model_validation`. `utils_epanet_api` carga la biblioteca externa para configurar el toolkit y obtener resultados de simulación.
- **Exportar XML** usa las seis categorías EPANET. El exportador LandXML construye una red water a partir del modelo de `utils_core`. El importador LandXML es un proceso independiente y usa `utils_landxml` para leer estructuras y conducciones. El importador WNT XML genera las seis categorías EPANET.
- **Muestrear MDE** usa `utils_raster` tanto al crear la red desde líneas como al actualizar elevaciones.
- **Exportar escenarios EPANET** de demandas y propiedades de tuberías escribe cada archivo desde su proceso. Ambos heredan directamente de `QgsProcessingAlgorithm` y solo importan `messages` del complemento.
- **Pipe Sizer y PPNO** validan los identificadores mediante `ModelReferences` en `utils_epanet_model`. Las reglas del formulario usan el mismo modelo. `export_files` valida presiones y catálogos y publica los archivos de forma segura.

## Clasificación, XML y fusión

La clasificación genérica y la clasificación por categorías usan `topology_value` de `utils_graph`. Cada proceso XML contiene su propia conversión. El exportador usa `NODE_TYPES` de `category_sinks` para mantener una única correspondencia entre tipos y categorías. La fusión genérica y la fusión por categorías comparten el ajuste de geometrías en el mismo módulo.

```mermaid
flowchart LR
    wnt_classify --> typed_graph
    typed_graph --> utils_graph
    wnt_classify --> utils_graph
    wnt_merge_networks --> utils_graph
    wnt_merge_networks --> category_sinks
    wnt_network_from_xml --> category_sinks
    wnt_network_to_xml --> category_sinks
```

La prueba `test_internal_imports_are_acyclic` comprueba las importaciones internas y las cargas del proveedor. Una dependencia circular impide completar la ordenación topológica.

## Inventario por módulo

Cada par dirigido se cuenta una vez, aunque aparezca en varias funciones. El recuento incluye los inicializadores de paquete, las importaciones locales y las 26 cargas dinámicas de `ALGORITHM_SPECS`. Excluye dependencias externas, pruebas y empaquetado. Los enlaces de la tabla siguen la rama del documento.

**Entradas** cuenta los módulos que utilizan el archivo. **Salidas** cuenta los módulos internos que utiliza. Una entrada igual a cero no demuestra que un archivo se pueda eliminar. QGIS carga el inicializador del complemento desde fuera del paquete.

Los módulos con más consumidores directos son `processes.base` (28), `processes.messages` (25), `utils.utils_epanet_model` (14), `utils.utils_graph` (9), `utils.utils_core` (6).

### Arranque y paquetes (5)

| Módulo | Entradas | Salidas | Dependencias directas |
|---|---:|---:|---|
| [`__init__`](../wnt/__init__.py) | 0 | 1 | `wnt` |
| [`processes.__init__`](../wnt/processes/__init__.py) | 0 | 0 | — |
| [`utils.__init__`](../wnt/utils/__init__.py) | 0 | 0 | — |
| [`wnt`](../wnt/wnt.py) | 1 | 1 | `wnt_provider` |
| [`wnt_provider`](../wnt/wnt_provider.py) | 1 | 26 | Todos los módulos de [Algoritmos registrados](#algoritmos-registrados-26). `connect_by_distance` e `hydrant_pairs` quedan ocultos por compatibilidad. |

### Algoritmos registrados (26)

| Módulo | Entradas | Salidas | Dependencias directas |
|---|---:|---:|---|
| [`processes.wnt_assign_demand`](../wnt/processes/wnt_assign_demand.py) | 1 | 3 | `processes.base`, `processes.demand_outputs`, `processes.messages` |
| [`processes.wnt_classify`](../wnt/processes/wnt_classify.py) | 1 | 4 | `processes.base`, `processes.messages`, `processes.typed_graph`, `utils.utils_graph` |
| [`processes.wnt_config_toolkit`](../wnt/processes/wnt_config_toolkit.py) | 1 | 3 | `processes.base`, `processes.messages`, `utils.utils_epanet_api` |
| [`processes.wnt_connect_by_distance`](../wnt/processes/wnt_connect_by_distance.py) | 1 | 2 | `processes.base`, `processes.messages` |
| [`processes.wnt_demand_to_epanet_scenario`](../wnt/processes/wnt_demand_to_epanet_scenario.py) | 1 | 1 | `processes.messages` |
| [`processes.wnt_elevation_from_raster`](../wnt/processes/wnt_elevation_from_raster.py) | 1 | 3 | `processes.base`, `processes.messages`, `utils.utils_raster` |
| [`processes.wnt_elevation_from_tin`](../wnt/processes/wnt_elevation_from_tin.py) | 1 | 4 | `processes.base`, `processes.messages`, `processes.widgets`, `utils.utils_tin` |
| [`processes.wnt_hydrant_combinations`](../wnt/processes/wnt_hydrant_combinations.py) | 1 | 2 | `processes.base`, `utils.utils_graph` |
| [`processes.wnt_hydrant_pairs`](../wnt/processes/wnt_hydrant_pairs.py) | 1 | 2 | `processes.base`, `processes.messages` |
| [`processes.wnt_merge_networks`](../wnt/processes/wnt_merge_networks.py) | 1 | 5 | `processes.base`, `processes.category_sinks`, `processes.messages`, `utils.utils_epanet_model`, `utils.utils_graph` |
| [`processes.wnt_network_from_epanet`](../wnt/processes/wnt_network_from_epanet.py) | 5 | 5 | `processes.base`, `processes.messages`, `utils.utils_core`, `utils.utils_epanet_model`, `utils.utils_parser` |
| [`processes.wnt_network_from_landxml`](../wnt/processes/wnt_network_from_landxml.py) | 1 | 4 | `processes.base`, `processes.messages`, `processes.wnt_network_from_xml`, `utils.utils_landxml` |
| [`processes.wnt_network_from_lines`](../wnt/processes/wnt_network_from_lines.py) | 1 | 10 | `processes.base`, `processes.category_sinks`, `processes.messages`, `processes.widgets`, `processes.wnt_network_from_epanet`, `utils.utils_core`, `utils.utils_epanet_model`, `utils.utils_graph`, `utils.utils_raster`, `utils.utils_tin` |
| [`processes.wnt_network_from_xml`](../wnt/processes/wnt_network_from_xml.py) | 2 | 8 | `processes.base`, `processes.category_sinks`, `processes.messages`, `processes.widgets`, `processes.wnt_network_from_epanet`, `utils.safe_xml`, `utils.utils_core`, `utils.utils_epanet_model` |
| [`processes.wnt_network_to_epanet`](../wnt/processes/wnt_network_to_epanet.py) | 2 | 9 | `processes.base`, `processes.legacy_layers`, `processes.messages`, `utils.model_validation`, `utils.utils_core`, `utils.utils_epanet_model`, `utils.utils_epanet_options`, `utils.utils_graph`, `utils.utils_parser` |
| [`processes.wnt_network_to_graph`](../wnt/processes/wnt_network_to_graph.py) | 1 | 4 | `processes.base`, `processes.messages`, `processes.typed_graph`, `utils.utils_graph` |
| [`processes.wnt_network_to_pipesizing`](../wnt/processes/wnt_network_to_pipesizing.py) | 1 | 4 | `processes.base`, `processes.messages`, `utils.export_files`, `utils.utils_epanet_model` |
| [`processes.wnt_network_to_ppno`](../wnt/processes/wnt_network_to_ppno.py) | 1 | 4 | `processes.base`, `processes.messages`, `utils.export_files`, `utils.utils_epanet_model` |
| [`processes.wnt_network_to_xml`](../wnt/processes/wnt_network_to_xml.py) | 1 | 7 | `processes.base`, `processes.category_sinks`, `processes.messages`, `processes.wnt_network_to_epanet`, `utils.export_files`, `utils.utils_core`, `utils.utils_epanet_model` |
| [`processes.wnt_node_degrees`](../wnt/processes/wnt_node_degrees.py) | 1 | 4 | `processes.base`, `processes.messages`, `processes.typed_graph`, `utils.utils_graph` |
| [`processes.wnt_parallel_links`](../wnt/processes/wnt_parallel_links.py) | 1 | 2 | `processes.base`, `processes.typed_graph` |
| [`processes.wnt_pipe_properties_to_epanet_scenario`](../wnt/processes/wnt_pipe_properties_to_epanet_scenario.py) | 1 | 1 | `processes.messages` |
| [`processes.wnt_results_from_epanet`](../wnt/processes/wnt_results_from_epanet.py) | 1 | 5 | `processes.base`, `processes.messages`, `utils.utils_epanet_api`, `utils.utils_epanet_model`, `utils.utils_parser` |
| [`processes.wnt_split_lines_at_points`](../wnt/processes/wnt_split_lines_at_points.py) | 1 | 2 | `processes.base`, `processes.messages` |
| [`processes.wnt_update_assignment`](../wnt/processes/wnt_update_assignment.py) | 1 | 3 | `processes.base`, `processes.demand_outputs`, `processes.messages` |
| [`processes.wnt_validate`](../wnt/processes/wnt_validate.py) | 1 | 4 | `processes.base`, `processes.messages`, `processes.typed_graph`, `utils.utils_graph` |

### Auxiliares de Procesos (7)

| Módulo | Entradas | Salidas | Dependencias directas |
|---|---:|---:|---|
| [`processes.base`](../wnt/processes/base.py) | 28 | 3 | `processes.messages`, `processes.widgets`, `utils.parameter_rules` |
| [`processes.category_sinks`](../wnt/processes/category_sinks.py) | 5 | 3 | `processes.base`, `processes.wnt_network_from_epanet`, `utils.utils_epanet_model` |
| [`processes.demand_outputs`](../wnt/processes/demand_outputs.py) | 2 | 1 | `processes.base` |
| [`processes.legacy_layers`](../wnt/processes/legacy_layers.py) | 1 | 5 | `processes.base`, `processes.category_sinks`, `processes.wnt_network_from_epanet`, `utils.utils_core`, `utils.utils_epanet_model` |
| [`processes.messages`](../wnt/processes/messages.py) | 25 | 0 | — |
| [`processes.typed_graph`](../wnt/processes/typed_graph.py) | 5 | 4 | `processes.base`, `utils.utils_epanet_model`, `utils.utils_graph`, `utils.utils_network_geometry` |
| [`processes.widgets`](../wnt/processes/widgets.py) | 4 | 4 | `utils.parameter_rules`, `utils.safe_xml`, `utils.utils_landxml`, `utils.utils_tin` |

### Utilidades (14)

| Módulo | Entradas | Salidas | Dependencias directas |
|---|---:|---:|---|
| [`utils.export_files`](../wnt/utils/export_files.py) | 3 | 0 | — |
| [`utils.model_validation`](../wnt/utils/model_validation.py) | 1 | 2 | `utils.utils_epanet_model`, `utils.utils_parser` |
| [`utils.parameter_rules`](../wnt/utils/parameter_rules.py) | 2 | 2 | `utils.utils_epanet_model`, `utils.utils_epanet_options` |
| [`utils.safe_xml`](../wnt/utils/safe_xml.py) | 5 | 0 | — |
| [`utils.utils_core`](../wnt/utils/utils_core.py) | 6 | 2 | `utils.safe_xml`, `utils.utils_parser` |
| [`utils.utils_epanet_api`](../wnt/utils/utils_epanet_api.py) | 2 | 0 | — |
| [`utils.utils_epanet_model`](../wnt/utils/utils_epanet_model.py) | 14 | 2 | `utils.utils_epanet_options`, `utils.utils_parser` |
| [`utils.utils_epanet_options`](../wnt/utils/utils_epanet_options.py) | 3 | 0 | — |
| [`utils.utils_graph`](../wnt/utils/utils_graph.py) | 9 | 0 | — |
| [`utils.utils_landxml`](../wnt/utils/utils_landxml.py) | 2 | 1 | `utils.safe_xml` |
| [`utils.utils_network_geometry`](../wnt/utils/utils_network_geometry.py) | 1 | 0 | — |
| [`utils.utils_parser`](../wnt/utils/utils_parser.py) | 6 | 0 | — |
| [`utils.utils_raster`](../wnt/utils/utils_raster.py) | 2 | 0 | — |
| [`utils.utils_tin`](../wnt/utils/utils_tin.py) | 3 | 1 | `utils.safe_xml` |
