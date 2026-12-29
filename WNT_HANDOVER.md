# Traspaso de WNT

## Objetivo y estado

WNT se mantiene en dos ramas: `qgis3` para QGIS 3.44 o superior (versión 1.6.0) y `master` para QGIS 4 (versión 2.0.0). La distribución es un ZIP que el desarrollador sube manualmente a QGIS Plugins. Las normas permanentes están en `AGENTS.md`.

El trabajo reciente eliminó la representación de líneas y nudos genéricos **de la exportación XML**. La importación XML conserva la capacidad de leer redes genéricas. La exportación WNT XML y LandXML toma las seis categorías EPANET. Los exportadores de escenarios de demandas y propiedades de tuberías escriben sus archivos dentro de cada proceso. Ahora también heredan directamente de `QgsProcessingAlgorithm`, sin importar `processes.base`. Se conservaron las traducciones, los identificadores de algoritmo y las entradas antiguas `INPUT_NODES` y `INPUT_LINES` para modelos guardados.

## Código y documentación

| Rama | Commit de este trabajo | Punto anterior |
|---|---|---|
| `qgis3` | `fecb72f` | `0c311ae` |
| `master` | `268d172` | `6f2200f` |

Los dos commits recientes de cada rama cubren la exportación XML y la simplificación de los escenarios. El mapa actualizado está en `docs/mapa-dependencias-wnt.md` de `master`. `typed_xml.py` y `export_files.py` siguen teniendo consumidores y no se eliminaron.

## Validación

- `compileall` de los cuatro módulos modificados: correcto.
- Catálogos de traducción de ambas ramas (`packaging/translation_catalog.py --check`): correctos.
- Empaquetado de `qgis3` con las pruebas sin QGIS: 66 correctas, 23 omitidas. Este resultado **no valida** los procesos dentro de QGIS.
- La ejecución completa con QGIS 3.44.16 no terminó: la inicialización de QGIS en el entorno de shell falló con el código de Windows `0xc0000139`. No se atribuye ese fallo al cambio sin reproducirlo en un entorno QGIS correctamente configurado. No se ha ejecutado la suite completa en QGIS 4 tras el último cambio.
- Los ZIP de `outputs/` del ordenador de origen corresponden al estado previo a quitar `base`; hay que regenerarlos después de validar ambas ramas.

## Siguientes pasos

1. Clonar `https://github.com/hidronexo/wnt.git` y comprobar los commits de `qgis3` y `master`.
2. Ejecutar `python packaging/package_wnt.py` con el Python de QGIS 3.44+ en `qgis3` y el de QGIS 4 en `master`. Revisar especialmente `tests/test_process_algorithms.py`, `tests/test_processing_metadata.py` y `tests/test_translations.py`.
3. Confirmar que los escenarios aceptan parámetros actuales y antiguos en QGIS Processing y que los archivos `.scn` conservan su contenido.
4. Si todo pasa, generar los ZIP de ambas ramas para la subida manual a QGIS Plugins. El cambio actual no requiere incrementar la versión.

No se deben recuperar ramas antiguas ni introducir un flujo de despliegue. Mantener las modificaciones compartidas alineadas y seguir los criterios de sencillez de `AGENTS.md`.
