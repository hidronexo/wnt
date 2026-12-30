<p align="center"><img src=".github/assets/wnt.png" width="345" height="293" title="WNT Logo"></p>

# Water Network Tools (WNT)

Water Network Tools is a QGIS Processing plugin for creating, editing, validating, importing and exporting pressurized water network data. It works with six EPANET layer categories and generic WNT node/link layers, EPANET `.inp` model files, EPANET scenario files, WNT XML, LandXML 1.2 pipe networks, LandXML TIN surfaces and pipe-sizing inputs.

Requires QGIS 3.44 or later (QGIS 3 only; QGIS 4 requires WNT 2.0).

## Recipes

Each bullet below is a WNT Processing algorithm. The text after the algorithm name summarizes the workflow it covers.

### Build

Available process:

- `Network from lines` - Creates six EPANET layers from GIS lines, with default styles and recalculated pipe lengths. Reservoir and tank layers start empty.

### Demand

Available processes:

- `Assign demand` - Assigns one or more demand fields from source features to the nearest network nodes and creates assignment lines.
- `Update assignment` - Recalculates demand assignments after manually editing assignment lines.

### Export

Available processes:

- `Export EPANET model to INP file` - Writes an EPANET model from six typed junction, reservoir, tank, pipe, pump and valve layers. It can update an existing `.inp` while preserving its other sections, or create a new EPANET 2.0/2.2 model with editable hydraulic options.
- `Demand to epanet scenario file (.scn)` - Writes an EPANET demand scenario from a selected node demand field.
- `Pipe properties to EPANET scenario file (.scn)` - Writes an EPANET pipe scenario with diameter and roughness values for pipe links.
- `Network to XML` - Exports six EPANET layer categories to WNT Network XML or a LandXML 1.2 pipe-network file.
- `Network to Pipe Sizer data file (.pro)` - Writes Pipe Sizer input data with `[SETTINGS]`, `[PRESSURES]`, `[FIRE_SCENARIOS]` and `[PIPES]` sections, including peak/fire factors, required pressures and optional hydrant-pair fire scenarios.
- `Network to pressure pipe optimization data file (.ext)` - Writes PPNO (`Pressurized Pipe Network Optimizer`) input data from network layers, an EPANET `.inp` model and a pipe catalog `.cat` file. See https://github.com/hidronexo/ppno.

### Fire

Available process:

- `Hydrant pairs` - Generates hydrant pairs/calculation scenarios from a hydrant layer, excluding pairs farther apart than the maximum separation. The output can be used by the Pipe Sizer `.pro` exporter as fire scenarios.

### Graph

Available processes:

- `Classify` - Classifies links as branched or meshed and assigns a globally unique `zone`.
- `Node degrees` - Calculates the graph degree of each network node.
- `Network to graph file` - Exports the network topology to Trivial Graph Format (TGF).
- `Validate` - Reports orphan nodes, duplicate nodes, duplicate links, links with undefined endpoints and loops.

### Import

Available processes:

- `Configure EPANET lib` - Sets the EPANET toolkit library path used by EPANET result imports.
  Configure only a trusted EPANET 2 toolkit library installed on your system.
- `Import EPANET model from INP` - Imports EPANET `.inp` files as six typed layers grouped under the model name. Every layer records the source INP and EPANET version; no generic JSON property field is used.
- **Import sewer and drainage network from LandXML** imports structures and conduits for networks declared sanitary, storm or other.
- `Results from EPANET` - Imports hydraulic results, quality results or both from EPANET simulations.
- **Network from XML** imports the six EPANET categories from WNT Network XML.

### Modify

Available processes:

- `Node elevation from DEM` - Adds or updates node elevations from a DEM raster.
- `Node elevation from TIN (LandXML)` - Adds or updates node elevations from one selected LandXML TIN surface.
- `Split lines at points` - Splits line features at point positions.
- `Merge networks` - Merges two networks and validates the final graph before creating output layers.

## Packaging

Use the Python bundled with the matching QGIS version and put Qt’s `lrelease` on PATH. The plugin loads compiled QM catalogs only. TS files are sources for the build. From the repository root:

```bash
python -m pip install -r packaging/requirements.txt
python packaging/package_wnt.py
```

The command writes `wnt/wnt.zip` for manual upload to QGIS Plugins.

`Network from lines` loads its six editable QML styles from `wnt/styles/` in the installed plugin folder. Edit those files to change the appearance of layers created afterward. The Processing log displays the full folder path.

### Translation review

The English source strings and Spanish Qt catalog use the shared
`WaterNetworkTools` context. Keep algorithm IDs unchanged. Use infinitives for
actions, `Importar`/`Exportar` for file transfers, `cota` for node elevation,
and retain EPANET, PPNO, Pipe Sizer, XML and file extensions.

Use nudos (JUNCTIONS), embalses (RESERVOIRS), depósitos
(TANKS), tuberías (PIPES), bombas (PUMPS) and válvulas (VALVES). Use the same nudos/aristas terminology for generic graphs; generic geometry links are elementos lineales.
Distinguish cota, altura piezométrica and presión. The option inventory in
utils_epanet_options.py is included in catalog validation, despite dynamic labels.

1. Run `python packaging/translation_catalog.py --update` after changing UI text. It adds
   missing literal `tr()` strings as unfinished, preserving existing translations.
   Dynamic strings (option lists and exception messages) require explicit review;
   existing entries are retained for that reason. Never automatically translate them.
2. Review all changed names, groups, parameters and help in `wnt/i18n/wnt_es.ts`.
   Complete new translations and remove their `unfinished` attribute. Review obsolete
   strings manually, including dynamically translated strings, before removing them.
3. Run `python packaging/translation_catalog.py --check`.
4. Compile with Qt `lrelease wnt/i18n/wnt_es.ts -qm wnt/i18n/wnt_es.qm`.
5. In the QGIS Python environment, run `python -m pytest -q`. The revision tests
   require the compiled catalog to match every active source catalog entry and
   exercise all registered process names and groups.
6. Run `python packaging/package_wnt.py`. Packaging validates and recompiles
   translations before testing. Commit both TS and QM with the plugin changes.
7. Install the resulting ZIP in a test QGIS profile, restart QGIS and review the
   Spanish Processing panel and hydrant distance selector using metre and foot CRSs.

## Model workflow details

EPANET inputs and outputs use JUNCTIONS, RESERVOIRS, TANKS, PIPES, PUMPS and
VALVES. A pipe check valve is `PIPES.status = CV`; its start/end order is its
allowed flow direction. CVPIPE is internal/legacy vocabulary, not a seventh layer.

- INP export keeps the six selectors outside advanced options. Hydraulics, emitters,
  energy, quality, reactions, calculation stability, EPANET 2.2, times and reports use family-labelled
  advanced options. Disabled controls retain their values. Existing-model mode
  preserves global settings, untouched objects and omitted optional properties.
- Scratch models can load PATTERNS and CURVES from an INP definitions file.
  References are validated; a pattern reference never invents a pattern.
  JUNCTIONS.demand_categories holds one `demand [pattern] ; category` line per
  additional demand definition. When populated, these are the authoritative
  [DEMANDS] entries, as in EPANET; the junction base demand is not added again.
- Graph processes evaluate all selected categories together. Results retain ID
  and time in separate category tables. Merge remaps both global ID namespaces
  and endpoints; coincident reservoirs/tanks are not automatically coalesced.
  Only junctions with matching attributes may merge by proximity.
- Multi-layer update operations remain in QGIS edit buffers for review/save.
  No sequential commit across unrelated providers is presented as atomic.
- WNT XML import and export use the six EPANET categories. Saved XML import models that use generic node and link destinations must be reconnected to category outputs. Move LandXML imports to the dedicated sewer and drainage tool.
- Pipe Sizer writes .pro/.psr (three catalog columns); PPNO writes .ext/.cat
  (four columns including price). Both validate actual INP category membership
  and preserve zero pressure. Extended-period Pipe Sizer exports omit fire
  scenarios and use the peak-pressure constraint; steady-state exports support
  fire_flow_1/fire_flow_2 aliases and optional fire-pressure fallback.
- Saved two-layer INP callers have an explicit type/property adapter. Canonical
  and contradictory legacy inputs are rejected. New category outputs use
  OUTPUT_JUNCTIONS, OUTPUT_PIPES, etc.; saved models must reconnect output names.

The EPANET 2.2 group contains DDA/PDA, minimum and required pressure, pressure
exponent, HEADERROR and FLOWCHANGE together; these controls are disabled for 2.0.
Hydraulic result reuse/save, additional convergence trials, report element IDs,
and a report-variable table (YES/NO, precision, BELOW/ABOVE limits) are available.
Blank table cells retain engine defaults. External file references are written
to the INP; the exporter does not execute them or create hydraulic result files.
Emitter coefficients, initial quality, sources, tank mixing and individual pump
energy settings are layer attributes, not fictitious global options.
New rule/control editing is not a form parameter. Existing INP sections are retained; this exporter is not a reversible
text editor and does not promise byte-identical comments or whitespace.
EPANET 2.2 directives follow the [official EPA INP reference](https://usepa.github.io/EPANET2.2/input_keywords.html)
and [analysis options](https://usepa.github.io/EPANET2.2/8_analyzing_network.html).
In QGIS, expand Advanced parameters and select Create EPANET model from scratch
to edit these options. An installed plugin showing only NODES/LINKS is an older
copy, even if its metadata reports a current version; install the new ZIP and restart QGIS.

Release checks: run `python -m pytest -q` with QGIS Python. Set
`WNT_EPANET_LIBRARY` to an external toolkit to enable the four native
engine acceptance cases. Build with `python packaging/package_wnt.py`.
No EPANET library or private project is bundled.

HIDRONEXO (opensource@hidronexo.com)

===

# Water Network Tools (WNT)

Water Network Tools es un plugin de QGIS Processing para crear, editar, validar, importar y exportar datos de redes de agua a presión. Trabaja con capas WNT de nudos y elementos lineales, archivos de modelo EPANET `.inp`, archivos de escenario EPANET, XML de WNT, redes de tuberías LandXML 1.2, superficies TIN LandXML y datos para dimensionamiento de tuberías.

Requiere QGIS 3.44 o posterior (solo QGIS 3; QGIS 4 requiere WNT 2.0).

## Recetas

Cada viñeta siguiente es un algoritmo de WNT en Processing. El texto posterior al nombre del algoritmo resume el flujo de trabajo que cubre.

### Construir

Proceso disponible:

- `Red desde líneas` - Crea seis capas EPANET con simbología por defecto y recalcula la longitud de las tuberías. Los embalses y depósitos se generan vacíos.

### Demanda

Procesos disponibles:

- `Asignar demanda` - Asigna uno o varios campos de demanda desde entidades de origen a los nudos de red más cercanos y crea líneas de asignación.
- `Recomponer demanda` - Recalcula la demanda y el número de asignaciones al mover, añadir o eliminar conexiones.

### Exportar

Procesos disponibles:

- `Exportar modelo EPANET a archivo INP` - Escribe un modelo EPANET desde seis capas tipadas de nudos (JUNCTIONS), embalses (RESERVOIRS), depósitos (TANKS), tuberías (PIPES), bombas (PUMPS) y válvulas (VALVES). Puede actualizar un `.inp` existente conservando sus demás secciones o crear un modelo EPANET 2.0/2.2 nuevo con opciones hidráulicas editables.
- `Demanda a archivo de escenario de EPANET (.scn)` - Escribe un escenario EPANET de demandas desde un campo de demanda de nudos seleccionado.
- `Propiedades de tuberías a archivo de escenario de EPANET (.scn)` - Escribe un escenario EPANET de tuberías con valores de diámetro y rugosidad para elementos lineales de tipo tubería.
- `Red a XML` - Exporta las seis categorías de capas EPANET a WNT Network XML o a un archivo de red de tuberías LandXML 1.2.
- `Red a archivo de datos Pipe Sizer (.pro)` - Escribe datos de entrada para Pipe Sizer con secciones `[SETTINGS]`, `[PRESSURES]`, `[FIRE_SCENARIOS]` y `[PIPES]`, incluyendo factores punta/incendio, presiones requeridas y escenarios opcionales de incendio a partir de pares de hidrantes.
- `Red a archivo de datos para optimización de tuberías a presión (.ext)` - Escribe datos de entrada para PPNO (`Pressurized Pipe Network Optimizer`) desde capas de red, un modelo EPANET `.inp` y un catálogo de tuberías `.cat`. Consulta https://github.com/hidronexo/ppno.

### Incendio

Proceso disponible:

- `Pares de hidrantes` - Genera pares de hidrantes/escenarios de cálculo desde una capa de hidrantes, excluyendo pares separados por una distancia mayor que la separación máxima. La salida puede usarse como escenarios de incendio en el exportador Pipe Sizer `.pro`.

### Grafo

Procesos disponibles:

- `Clasificar` - Clasifica elementos lineales como ramificados o mallados y asigna un `zone` globalmente único.
- `Grados de nudo` - Calcula el grado de grafo de cada nudo de la red.
- `Red a archivo de grafo` - Exporta la topología de la red a Trivial Graph Format (TGF).
- `Validar` - Informa nudos huérfanos, nudos duplicados, elementos lineales duplicados, elementos lineales con extremos no definidos y bucles.

### Importar

Procesos disponibles:

- `Configurar biblioteca EPANET` - Define la ruta de la biblioteca del toolkit de EPANET usada para importar resultados EPANET.
  Configura únicamente una biblioteca de confianza del toolkit EPANET 2 instalada en el sistema.
- `Modelo EPANET desde archivo INP` - Importa archivos EPANET `.inp` como seis capas tipadas agrupadas bajo el nombre del modelo. Cada capa registra el INP de origen y la versión de EPANET; no se utiliza un campo JSON genérico.
- **Importar red de saneamiento y drenaje desde LandXML** admite los tipos sanitary, storm y other y genera capas de estructuras y conducciones para una futura conexión con SWMM.
- `Resultados de EPANET` - Importa resultados hidráulicos, resultados de calidad o ambos desde simulaciones EPANET.
- **Importar red desde XML** importa las seis categorías EPANET de WNT Network XML.

### Modificar

Procesos disponibles:

- `Elevación de nudos desde MDE` - Añade o actualiza elevaciones de nudos desde un ráster MDE.
- `Elevación de nudos desde TIN (LandXML)` - Añade o actualiza elevaciones de nudos desde una superficie TIN LandXML seleccionada.
- `Dividir líneas en puntos` - Divide entidades de línea en posiciones de puntos.
- `Fusionar redes` - Fusiona dos redes y valida el grafo final antes de crear las capas de salida.

## Empaquetado

Desde la raíz del repositorio, usa el Python de la versión correspondiente de QGIS con `lrelease` de Qt en PATH. El complemento solo carga catálogos QM compilados. Los archivos TS son fuentes de compilación.

```bash
python -m pip install -r packaging/requirements.txt
python packaging/package_wnt.py
```

El comando genera `wnt/wnt.zip` para subirlo manualmente a QGIS Plugins.

`Red desde líneas` carga sus seis estilos QML editables desde `wnt/styles/` dentro de la carpeta del plugin instalado. Modifica esos archivos para cambiar el aspecto de las capas creadas después. El registro del proceso muestra la ruta completa de la carpeta.

HIDRONEXO (opensource@hidronexo.com)


## Hydrant combinations and network checks

**Hydrant combinations** writes multipoint groups. Set the maximum size and separation. Two hydrants are neighbors when their distance is strictly below the threshold. A group can connect through intermediate hydrants. Missing types use `DEFAULT`. The legacy line output remains available to models through `wnt:hydrant_pairs`.

**Detect parallel links** groups pipes, pumps and valves by the same two node IDs regardless of orientation. `parallel_count` includes the link itself and `parallel_id` is shared by the members of each group. Single links, loops and links with missing endpoints have count 1 and a null group ID. **Network from lines** can add these fields to its usual outputs.

**Validate** reports topological parallel links. Set **Geometry tolerance (CRS units)** and use new output layers to enable geometry checks. All selected layers must use the same projected CRS. The checks include overlapping nodes, pipe geometries that share a segment or are wholly coincident within tolerance, and lines with self-intersections, overlapping segments or consecutive vertices separated by at most the tolerance. A point crossing between different pipe features does not count as an overlap.

## Combinaciones de hidrantes y comprobaciones de red

**Combinaciones de hidrantes** genera grupos multipunto. Indica el tamaño máximo y la separación. Dos hidrantes son vecinos cuando su distancia es estrictamente inferior al umbral. El grupo puede conectarse a través de hidrantes intermedios. El valor `DEFAULT` indica un tipo ausente. Los modelos guardados pueden seguir usando la salida lineal de `wnt:hydrant_pairs`.

**Detectar enlaces en paralelo** agrupa tuberías, bombas y válvulas por los mismos dos nudos, con independencia del sentido. `parallel_count` incluye el propio enlace y `parallel_id` identifica al grupo. Los elementos aislados, los bucles y los enlaces sin extremos reciben 1 y un identificador nulo. **Crear red a partir de líneas** puede añadir estos campos a sus salidas habituales.

**Validar** informa de los enlaces paralelos por topología. Para activar las comprobaciones espaciales indica **Tolerancia geométrica (unidades del SRC)** y elige capas de salida nuevas. Las capas seleccionadas deben compartir un SRC proyectado. Se comprueban nudos coincidentes, tuberías que comparten un segmento o son coincidentes en toda su longitud dentro de la tolerancia, y líneas con autointersecciones, segmentos solapados o vértices consecutivos separados por una distancia igual o inferior a la tolerancia. Un cruce puntual entre tuberías no cuenta como solape.


## Intercambio de redes XML y LandXML

**Importar red desde XML** admite modelos EPANET de WNT XML y devuelve las seis capas de categorías. Si un modelo de Processing guardado usa `OUTPUT_NODES` y `OUTPUT_LINES`, vuelve a conectar sus pasos a las salidas por categoría. Para archivos LandXML de saneamiento, usa **Importar red de saneamiento y drenaje desde LandXML**.

El importador LandXML conserva el SRC declarado, las estructuras, las conducciones y sus cotas de solera. Con la selección vacía carga las redes de tipo `sanitary`, `storm` y `other` y avisa cuando omite otras. Indica en el registro las referencias de tubería que no puede resolver. Representa las conducciones por su eje entre estructuras. Esta importación prepara una futura conexión con SWMM.

La exportación LandXML genera redes `water` en el SRC proyectado de las capas. Para cada enlace se requieren dimensiones de sección y cotas explícitas de solera `inv_start` e `inv_end`. Las estructuras aisladas no se pueden representar con el esquema de red. Las coordenadas se escriben en orden norte, este. Por defecto, las longitudes y cotas de entrada se expresan en metros y los diámetros en milímetros. Selecciona pies y pulgadas en la opción avanzada para entradas estadounidenses. Los modelos guardados pueden seguir enviando el selector antiguo de tipo de red y la salida se mantiene en `water`.

LandXML conserva la conectividad y la información de conducciones disponible. Las categorías de EPANET y los vértices intermedios se anotan mediante `Feature`. Otras aplicaciones pueden ignorar esas anotaciones. Las demandas, patrones, curvas y reglas hidráulicas no forman parte de esta exportación. Usa WNT XML para intercambiar las categorías y propiedades de red de WNT.

Los dos procesos de elevación muestrean la banda 1 del MDE sin redondear. Elevación desde MDE conserva el valor de los nudos sin muestra válida. Crear red desde líneas exige muestras válidas para todos los nudos y que el MDE comparta el SRC de salida.
