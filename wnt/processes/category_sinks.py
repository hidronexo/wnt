"""Route generated model features into category-specific Processing outputs."""

from qgis.core import (
    Qgis, QgsFeature, QgsFields, QgsLineSymbol, QgsMarkerLineSymbolLayer, QgsMarkerSymbol,
    QgsProcessingException, QgsProcessingParameterFeatureSink, QgsProcessingUtils,
    QgsSingleSymbolRenderer,
)
from .base import field_index, qfield
from ..utils.utils_epanet_model import LAYER_SCHEMAS, NODE_SECTIONS


NODE_TYPES = {'JUNCTION': 'JUNCTIONS', 'RESERVOIR': 'RESERVOIRS', 'TANK': 'TANKS'}
LINK_TYPES = {'PIPE': 'PIPES', 'CVPIPE': 'PIPES', 'PUMP': 'PUMPS',
              'PRV': 'VALVES', 'PSV': 'VALVES', 'PBV': 'VALVES',
              'FCV': 'VALVES', 'TCV': 'VALVES', 'GPV': 'VALVES', 'VALVE': 'VALVES'}


def add_outputs(algorithm, categories):
    for category in categories:
        algorithm.addParameter(QgsProcessingParameterFeatureSink('OUTPUT_' + category, category, optional=True))


class CategorySink:
    """Preserve common fields and expose check-valve state as status=CV."""

    def __init__(self, sinks, fields, point, epanet_schema=False):
        self.sinks = sinks
        self.fields = fields
        self.point = point
        self.epanet_schema = epanet_schema

    def addFeature(self, feature, *_args):
        index = field_index(self.fields, 'type')
        attributes = list(feature.attributes())
        kind = str(attributes[index]).upper() if index >= 0 else ('JUNCTION' if self.point else 'PIPE')
        if kind == 'GVP':
            kind = 'GPV'
            attributes[index] = kind
        category = (NODE_TYPES if self.point else LINK_TYPES).get(kind)
        if category not in self.sinks:
            raise QgsProcessingException('Unsupported model element type: ' + kind)
        sink, target_fields = self.sinks[category]
        result = QgsFeature(target_fields)
        result.setGeometry(feature.geometry())
        if self.epanet_schema:
            source_values = dict(zip((name.casefold() for name in self.fields.names()), attributes))
            attributes = [source_values.get(name.casefold()) for name in target_fields.names()]
            index = field_index(target_fields, 'type')
        else:
            attributes.extend([None] * (len(target_fields) - len(attributes)))
        if kind == 'CVPIPE':
            status_index = field_index(target_fields, 'status')
            if attributes[status_index] not in (None, '', 'CV'):
                raise QgsProcessingException('Conflicting check-valve type and status')
            attributes[index] = 'PIPE'
            attributes[status_index] = 'CV'
        elif category == 'PIPES' and attributes[field_index(target_fields, 'status')] in (None, ''):
            attributes[field_index(target_fields, 'status')] = 'OPEN'
        elif category == 'VALVES':
            attributes[field_index(target_fields, 'valve_type')] = kind
        result.setAttributes(attributes)
        return sink.addFeature(result)

    def addFeatures(self, features, *_args):
        return all(self.addFeature(feature) for feature in features)


def create_sinks(algorithm, parameters, context, fields, geometry, crs, point, categories, factory, epanet_schema=False):
    sinks = {}
    outputs = {}
    for category in categories:
        if epanet_schema:
            from .wnt_network_from_epanet import _fields

            target_fields = _fields(LAYER_SCHEMAS[category])
            known = {name.casefold() for name in target_fields.names()}
            if category in ('RESERVOIRS', 'TANKS'):
                degree = field_index(fields, 'node_degree')
                if degree >= 0:
                    target_fields.append(fields[degree])
            else:
                for field in fields:
                    if field.name().casefold() not in known:
                        target_fields.append(field)
                        known.add(field.name().casefold())
        else:
            target_fields = QgsFields(fields)
            if category == 'PIPES' and field_index(target_fields, 'status') < 0:
                target_fields.append(qfield('status'))
            if category == 'VALVES' and field_index(target_fields, 'valve_type') < 0:
                target_fields.append(qfield('valve_type'))
        key = 'OUTPUT_' + category
        destinations = dict(parameters)
        destinations.setdefault(key, 'TEMPORARY_OUTPUT')
        sink, outputs[key] = factory(destinations, key, context, target_fields, geometry, crs)
        sinks[category] = sink, target_fields
    return CategorySink(sinks, fields, point, epanet_schema), outputs


_CATEGORY_COLORS = {
    'JUNCTIONS': '#254D78', 'RESERVOIRS': '#168B9D', 'TANKS': '#297649',
    'PIPES': '#3677B9', 'PUMPS': '#CC671B', 'VALVES': '#764E9C',
}

_CATEGORY_MARKERS = {
    'JUNCTIONS': 'circle', 'RESERVOIRS': 'square', 'TANKS': 'hexagon',
    'PUMPS': 'triangle', 'VALVES': 'diamond',
}


def _apply_category_style(layer, category):
    color = _CATEGORY_COLORS[category]
    if category in NODE_SECTIONS:
        symbol = QgsMarkerSymbol.createSimple({
            'name': _CATEGORY_MARKERS[category], 'color': color,
            'outline_color': '#FFFFFF', 'outline_width': '0.25',
            'size': '2.5' if category == 'JUNCTIONS' else '3.8',
        })
    else:
        symbol = QgsLineSymbol.createSimple({'line_color': color, 'line_width': '0.45'})
        if category in _CATEGORY_MARKERS:
            marker_line = QgsMarkerLineSymbolLayer()
            marker_line.setPlacements(Qgis.MarkerLinePlacement.CentralPoint)
            marker_line.setSubSymbol(QgsMarkerSymbol.createSimple({
                'name': _CATEGORY_MARKERS[category], 'color': color,
                'outline_color': '#FFFFFF', 'outline_width': '0.25', 'size': '3.8',
            }))
            symbol.appendSymbolLayer(marker_line)
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    layer.triggerRepaint()


def style_category_output(context, destination, category):
    """Style an output while it is still in the Processing layer store."""
    if context is None:
        return
    layer = context.temporaryLayerStore().mapLayer(destination)
    if layer is None and context.willLoadLayerOnCompletion(destination):
        details = context.layerToLoadOnCompletionDetails(destination)
        details.forceName = True
        layer = QgsProcessingUtils.mapLayerFromString(destination, context, typeHint=details.layerTypeHint)
    if layer is not None:
        _apply_category_style(layer, category)
