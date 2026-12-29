# Mapa de dependencias de WNT

El mapa refleja las ramas `qgis3` y `master`. La flecha apunta hacia el módulo importado directamente. Los procesos de escenarios escriben sus archivos en el propio módulo y no importan `base` ni `export_files`.

```mermaid
flowchart LR
    subgraph Procesos
        DEM["Demanda → escenario"]
        PIPE["Tuberías → escenario"]
        XML["Red → XML / LandXML"]
        IMP["XML / LandXML → red"]
        LIN["Líneas → red"]
        INP["Red → INP"]
        SIZ["Red → Pipe Sizer"]
        PPNO["Red → PPNO"]
    end
    subgraph Auxiliares_de_procesos["Auxiliares de procesos"]
        BASE["base"]
        RULES["parameter_rules"]
        MSG["messages"]
        TYPED["typed_xml"]
        SINKS["category_sinks"]
    end
    subgraph Utilidades
        FILES["export_files"]
        MODEL["utils_epanet_model"]
        CORE["utils_core"]
        GRAPH["utils_graph"]
        LAND["utils_landxml"]
        TIN["utils_tin"]
        PARSER["utils_parser"]
        VALID["model_validation"]
        OPT["utils_epanet_options"]
    end
    DEM --> MSG
    PIPE --> MSG
    XML --> BASE & TYPED & IMP & FILES & MODEL
    IMP --> TYPED & CORE & LAND & MODEL & SINKS
    LIN --> CORE & GRAPH & TIN & MODEL & SINKS
    INP --> CORE & GRAPH & MODEL & PARSER & VALID & OPT
    BASE --> MSG & RULES
    SIZ --> BASE & MSG & FILES & MODEL
    PPNO --> BASE & MSG & FILES & MODEL
    RULES --> MODEL & OPT
    MODEL --> PARSER & OPT
    TYPED --> CORE & MODEL
    SINKS --> MODEL
```

## Flujos principales

- **Construir red a partir de líneas** usa `utils_core` para reunir extremos por tolerancia y calcular longitudes. `utils_graph` calcula grados y clasifica la topología. `utils_tin` interpola cotas LandXML. `category_sinks` crea las capas tipadas y aplica estilos.
- **Asignar demanda** busca nudos cercanos con `QgsSpatialIndex`. Comparte `demand_outputs` con **Recomponer demanda** para definir campos y actualizar nudos.
- **Importar y exportar INP** usa `utils_epanet_model` para esquemas y secciones. El exportador usa además `utils_epanet_options` y `model_validation`. `utils_epanet_api` carga la biblioteca externa para configurar el toolkit y obtener resultados de simulación.
- **Exportar XML y LandXML** recibe las seis categorías EPANET. Usa `typed_xml`, `wnt_network_from_xml`, `utils_epanet_model` y `export_files`. Ya no acepta una pareja genérica de líneas y nudos. **Importar XML y LandXML** sigue admitiendo redes genéricas y usa `utils_core`, `utils_landxml` y `safe_xml`.
- **Exportar escenarios EPANET** de demandas y propiedades de tuberías escribe cada archivo desde su proceso. Ambos heredan directamente de `QgsProcessingAlgorithm` y solo importan `messages` del complemento.
- **Pipe Sizer y PPNO** validan los identificadores mediante `ModelReferences` en `utils_epanet_model`. Las reglas del formulario usan el mismo modelo. `export_files` valida presiones y catálogos y publica los archivos de forma segura.

## Inventario por módulo

La tabla recoge importaciones internas directas, incluidas las importaciones dentro de funciones. El registro del proveedor añade sus cargas dinámicas. Las dependencias entre paquetes externos de QGIS o Python quedan fuera de la tabla. El mapa representa dependencias de código y agrupaciones funcionales.


**Cobertura:** 50 módulos Python y 24 algoritmos registrados en cada versión.

### Entrada y publicación

| Módulo | Dependencias internas |
|---|---|
| [`__init__.py`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/__init__.py) | `wnt` |
| [`processes/__init__.py`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/__init__.py) | — |
| [`utils/__init__.py`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/__init__.py) | — |
| [`wnt`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/wnt.py) | `wnt_provider` |
| [`wnt_provider`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/wnt_provider.py) | Carga los 24 módulos de la sección Algoritmos de Procesos. |

### Algoritmos de Procesos

| Módulo | Dependencias internas |
|---|---|
| [`processes.wnt_assign_demand`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_assign_demand.py) | `processes.base`, `processes.demand_outputs`, `processes.messages` |
| [`processes.wnt_classify`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_classify.py) | `processes.base`, `processes.messages`, `processes.typed_graph`, `utils.utils_graph` |
| [`processes.wnt_config_toolkit`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_config_toolkit.py) | `processes.base`, `processes.messages`, `utils.utils_epanet_api` |
| [`processes.wnt_connect_by_distance`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_connect_by_distance.py) | `processes.base`, `processes.messages` |
| [`processes.wnt_demand_to_epanet_scenario`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_demand_to_epanet_scenario.py) | `processes.messages` |
| [`processes.wnt_elevation_from_raster`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_elevation_from_raster.py) | `processes.base`, `processes.messages` |
| [`processes.wnt_elevation_from_tin`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_elevation_from_tin.py) | `processes.base`, `processes.messages`, `processes.widgets`, `utils.utils_tin` |
| [`processes.wnt_hydrant_pairs`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_hydrant_pairs.py) | `processes.base`, `processes.messages` |
| [`processes.wnt_merge_networks`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_merge_networks.py) | `processes.base`, `processes.messages`, `processes.typed_merge`, `utils.utils_graph` |
| [`processes.wnt_network_from_epanet`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_network_from_epanet.py) | `processes.base`, `processes.messages`, `utils.utils_core`, `utils.utils_epanet_model`, `utils.utils_parser` |
| [`processes.wnt_network_from_landxml`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_network_from_landxml.py) | `processes.base`, `processes.messages`, `processes.wnt_network_from_xml` |
| [`processes.wnt_network_from_lines`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_network_from_lines.py) | `processes.base`, `processes.category_sinks`, `processes.messages`, `processes.widgets`, `processes.wnt_network_from_epanet`, `utils.utils_core`, `utils.utils_epanet_model`, `utils.utils_graph`, `utils.utils_tin` |
| [`processes.wnt_network_from_xml`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_network_from_xml.py) | `processes.base`, `processes.category_sinks`, `processes.messages`, `processes.typed_xml`, `processes.widgets`, `utils.safe_xml`, `utils.utils_core`, `utils.utils_epanet_model`, `utils.utils_landxml` |
| [`processes.wnt_network_to_epanet`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_network_to_epanet.py) | `processes.base`, `processes.legacy_layers`, `processes.messages`, `utils.model_validation`, `utils.utils_core`, `utils.utils_epanet_model`, `utils.utils_epanet_options`, `utils.utils_graph`, `utils.utils_parser` |
| [`processes.wnt_network_to_graph`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_network_to_graph.py) | `processes.base`, `processes.messages`, `processes.typed_graph`, `utils.utils_graph` |
| [`processes.wnt_network_to_pipesizing`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_network_to_pipesizing.py) | `processes.base`, `processes.messages`, `utils.export_files`, `utils.utils_epanet_model` |
| [`processes.wnt_network_to_ppno`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_network_to_ppno.py) | `processes.base`, `processes.messages`, `utils.export_files`, `utils.utils_epanet_model` |
| [`processes.wnt_network_to_xml`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_network_to_xml.py) | `processes.base`, `processes.messages`, `processes.typed_xml`, `processes.wnt_network_from_xml`, `utils.export_files`, `utils.utils_epanet_model` |
| [`processes.wnt_node_degrees`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_node_degrees.py) | `processes.base`, `processes.messages`, `processes.typed_graph`, `utils.utils_graph` |
| [`processes.wnt_pipe_properties_to_epanet_scenario`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_pipe_properties_to_epanet_scenario.py) | `processes.messages` |
| [`processes.wnt_results_from_epanet`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_results_from_epanet.py) | `processes.base`, `processes.messages`, `utils.utils_epanet_api`, `utils.utils_epanet_model`, `utils.utils_parser` |
| [`processes.wnt_split_lines_at_points`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_split_lines_at_points.py) | `processes.base`, `processes.messages` |
| [`processes.wnt_update_assignment`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_update_assignment.py) | `processes.base`, `processes.demand_outputs`, `processes.messages` |
| [`processes.wnt_validate`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/wnt_validate.py) | `processes.base`, `processes.messages`, `processes.typed_graph`, `utils.utils_graph` |

### Auxiliares de Procesos

| Módulo | Dependencias internas |
|---|---|
| [`processes.base`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/base.py) | `processes.messages`, `processes.widgets`, `utils.parameter_rules` |
| [`processes.category_sinks`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/category_sinks.py) | `processes.base`, `processes.wnt_network_from_epanet`, `utils.utils_epanet_model` |
| [`processes.demand_outputs`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/demand_outputs.py) | `processes.base` |
| [`processes.legacy_layers`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/legacy_layers.py) | `processes.base`, `processes.category_sinks`, `processes.wnt_network_from_epanet`, `utils.utils_core`, `utils.utils_epanet_model` |
| [`processes.messages`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/messages.py) | — |
| [`processes.typed_graph`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/typed_graph.py) | `processes.base`, `processes.wnt_classify`, `utils.utils_epanet_model`, `utils.utils_graph` |
| [`processes.typed_merge`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/typed_merge.py) | `processes.base`, `processes.category_sinks`, `processes.wnt_merge_networks`, `utils.utils_epanet_model`, `utils.utils_graph` |
| [`processes.typed_xml`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/typed_xml.py) | `processes.base`, `processes.category_sinks`, `processes.wnt_network_from_epanet`, `processes.wnt_network_from_xml`, `processes.wnt_network_to_epanet`, `utils.utils_core`, `utils.utils_epanet_model` |
| [`processes.widgets`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/processes/widgets.py) | `utils.parameter_rules`, `utils.safe_xml`, `utils.utils_tin` |

### Utilidades

| Módulo | Dependencias internas |
|---|---|
| [`utils.export_files`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/export_files.py) | — |
| [`utils.model_validation`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/model_validation.py) | `utils.utils_epanet_model`, `utils.utils_parser` |
| [`utils.parameter_rules`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/parameter_rules.py) | `utils.utils_epanet_model`, `utils.utils_epanet_options` |
| [`utils.safe_xml`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/safe_xml.py) | — |
| [`utils.utils_core`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/utils_core.py) | `utils.safe_xml`, `utils.utils_parser` |
| [`utils.utils_epanet_api`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/utils_epanet_api.py) | — |
| [`utils.utils_epanet_model`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/utils_epanet_model.py) | `utils.utils_epanet_options`, `utils.utils_parser` |
| [`utils.utils_epanet_options`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/utils_epanet_options.py) | — |
| [`utils.utils_graph`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/utils_graph.py) | — |
| [`utils.utils_landxml`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/utils_landxml.py) | `utils.safe_xml` |
| [`utils.utils_parser`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/utils_parser.py) | — |
| [`utils.utils_tin`](https://github.com/hidronexo/wnt/blob/qgis3/wnt/utils/utils_tin.py) | `utils.safe_xml` |

## Diferencias de plataforma

- Las versiones registran los mismos algoritmos, incluido `connect_by_distance` para compatibilidad con modelos guardados. El algoritmo está oculto en la caja de herramientas.
- QGIS 3 usa los tipos de Qt5 y sus controles de Procesos. QGIS 4 usa los tipos de Qt6 y configura el panel nativo con `configure_native_panel` cuando está disponible.
- El ZIP instalable se genera con `packaging/package_wnt.py` y la lista de archivos de `packaging/plugin_files.cfg`.

## Comparación de la refactorización

Cada par dirigido de módulos cuenta una vez, incluidas las importaciones locales y las 24 cargas del proveedor. Se incluyen los inicializadores y se excluyen pruebas, empaquetado y bibliotecas externas. Ambos árboles presentan el mismo grafo. Los diagramas comparan todas las salidas de los módulos cuyas dependencias cambiaron.

| Indicador por plataforma | Antes | Después |
|---|---:|---:|
| Módulos | 51 | 50 |
| Dependencias | 169 | 164 |
| Ciclos | 3 | 3 |
| Pipe Sizer | 3 | 4 |
| PPNO | 4 | 4 |
| export_files | 3 | 0 |

### Antes

```mermaid
flowchart LR
    i18n --> safe_xml
    base --> i18n
    base --> widgets
    base --> parameter_rules
    wnt_demand_to_epanet_scenario --> i18n
    wnt_demand_to_epanet_scenario --> messages
    wnt_network_to_pipesizing --> base
    wnt_network_to_pipesizing --> messages
    wnt_network_to_pipesizing --> export_files
    wnt_network_to_ppno --> base
    wnt_network_to_ppno --> messages
    wnt_network_to_ppno --> export_files
    wnt_network_to_ppno --> utils_parser
    wnt_pipe_properties_to_epanet_scenario --> i18n
    wnt_pipe_properties_to_epanet_scenario --> messages
    export_files --> utils_epanet_model
    export_files --> utils_epanet_options
    export_files --> utils_parser
    parameter_rules --> export_files
    parameter_rules --> utils_epanet_options
    utils_epanet_model --> utils_parser
    wnt --> i18n
    wnt --> wnt_provider
```

### Después

```mermaid
flowchart LR
    base --> messages
    base --> widgets
    base --> parameter_rules
    wnt_demand_to_epanet_scenario --> messages
    wnt_network_to_pipesizing --> base
    wnt_network_to_pipesizing --> messages
    wnt_network_to_pipesizing --> export_files
    wnt_network_to_pipesizing --> utils_epanet_model
    wnt_network_to_ppno --> base
    wnt_network_to_ppno --> messages
    wnt_network_to_ppno --> export_files
    wnt_network_to_ppno --> utils_epanet_model
    wnt_pipe_properties_to_epanet_scenario --> messages
    parameter_rules --> utils_epanet_model
    parameter_rules --> utils_epanet_options
    utils_epanet_model --> utils_epanet_options
    utils_epanet_model --> utils_parser
    wnt --> wnt_provider
```

Los tres ciclos previos son `typed_xml ↔ wnt_network_from_xml`, `typed_graph ↔ wnt_classify` y `typed_merge ↔ wnt_merge_networks`. Incluyen importaciones locales. Ninguno afecta a los módulos refactorizados.

Pipe Sizer ahora importa el modelo de forma explícita. PPNO sustituye el acceso directo al analizador de texto por el modelo y usa un diccionario ordenado por inserción con cuatro espacios entre opciones. Ambos mantienen la base para los selectores, los alias de parámetros, la validación de campos y la ejecución en el hilo principal. La consulta de duración conserva la validación de identificadores y la caché por ruta, fecha y tamaño.
