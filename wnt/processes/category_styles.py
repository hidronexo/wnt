"""Apply editable WNT QML styles to category output layers."""

from pathlib import Path
from qgis.core import QgsProcessingException, QgsProcessingUtils

STYLE_DIRECTORY = Path(__file__).resolve().parents[1] / 'styles'
STYLE_FILES = {
    'JUNCTIONS': 'Junction.qml', 'RESERVOIRS': 'Reservoir.qml',
    'TANKS': 'Tank.qml', 'PIPES': 'Pipe.qml',
    'PUMPS': 'Pump.qml', 'VALVES': 'Valve.qml',
}


def _apply_category_style(layer, category):
    style_path = STYLE_DIRECTORY / ('DemandAssignment.qml' if category == 'ASSIGNMENTS' else STYLE_FILES[category])
    if not style_path.is_file():
        raise QgsProcessingException(f'Missing WNT style: {style_path}')
    message, loaded = layer.loadNamedStyle(str(style_path))
    if not loaded:
        raise QgsProcessingException(f'Cannot load WNT style {style_path}: {message}')
    layer.triggerRepaint()


def style_category_output(context, destination, category):
    """Style an output while it is still in the Processing layer store."""
    if context is None:
        return
    layer = context.temporaryLayerStore().mapLayer(destination)
    if layer is None and getattr(context, 'willLoadLayerOnCompletion', lambda _destination: False)(destination):
        details = context.layerToLoadOnCompletionDetails(destination)
        details.forceName = True
        layer = QgsProcessingUtils.mapLayerFromString(destination, context, typeHint=details.layerTypeHint)
    if layer is not None:
        _apply_category_style(layer, category)
