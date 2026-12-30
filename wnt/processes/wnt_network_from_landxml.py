"""Import sewer and drainage structures and conduits from LandXML."""

from pathlib import Path

from qgis.PyQt.QtCore import QMetaType
from qgis.core import (
    Qgis, QgsCoordinateReferenceSystem, QgsFeature, QgsField, QgsFields,
    QgsGeometry, QgsLineString, QgsPoint, QgsPointXY, QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFile,
)

from .base import WntProcessingAlgorithm, parse_name_list, set_output_layer_name
from .messages import crs as log_crs
from .messages import error, finish, info, start, warning
from .wnt_network_from_xml import add_memory_layer, add_network_selector, xml_root_name
from ..utils import utils_landxml as landxml


NODE_FIELD_TYPES = {
    "elevation": QMetaType.Type.Double,
    "demand": QMetaType.Type.Double,
    "init_lvl": QMetaType.Type.Double,
    "min_lvl": QMetaType.Type.Double,
    "max_lvl": QMetaType.Type.Double,
    "invert_elv": QMetaType.Type.Double,
    "rim_elv": QMetaType.Type.Double,
    "max_depth": QMetaType.Type.Double,
}
LINK_FIELD_TYPES = {
    "length": QMetaType.Type.Double,
    "diameter": QMetaType.Type.Double,
    "roughness": QMetaType.Type.Double,
    "loss_coeff": QMetaType.Type.Double,
    "geom_dim1": QMetaType.Type.Double,
    "geom_width_top": QMetaType.Type.Double,
    "geom_dim2": QMetaType.Type.Double,
    "inv_start": QMetaType.Type.Double,
    "inv_end": QMetaType.Type.Double,
    "slope": QMetaType.Type.Double,
    "start_os": QMetaType.Type.Double,
    "end_os": QMetaType.Type.Double,
}


def qfield(name, field_types):
    """Build a field with the unified LandXML schema type."""
    return QgsField(name, field_types.get(name, QMetaType.Type.QString))


def qfields(field_names, field_types):
    """Build a QgsFields collection from field names."""
    fields = QgsFields()
    for field in field_names:
        fields.append(qfield(field, field_types))
    return fields


def layer_name(network, suffix):
    """Return the QGIS layer name for one imported network."""
    return f"{network['layer_base']}_{suffix}"


def node_feature(node, fields):
    """Build one node feature from a parsed LandXML node record."""
    feature = QgsFeature()
    point = QgsPointXY(node['x'], node['y'])
    feature.setGeometry(QgsGeometry.fromPointXY(point))
    feature.setAttributes([node.get(field) for field in fields])
    return feature


def link_feature(network, link, fields):
    """Build one link feature from a parsed LandXML link record."""
    feature = QgsFeature()
    start_node = network['nodes'][link['start']]
    end_node = network['nodes'][link['end']]
    spoint = QgsPoint(start_node['x'], start_node['y'])
    epoint = QgsPoint(end_node['x'], end_node['y'])
    feature.setGeometry(QgsGeometry(QgsLineString([spoint, epoint])))
    feature.setAttributes([link.get(field) for field in fields])
    return feature


class NetworkFromLandXMLAlgorithm(WntProcessingAlgorithm):
    """Import node and link layers from LandXML 1.2."""

    INPUT = 'INPUT'
    NETWORK_NAMES = 'NETWORK_NAMES'
    OUTPUT_NODES = 'OUTPUT_NODES'
    OUTPUT_LINES = 'OUTPUT_LINES'

    def group(self):
        return self.tr("Import")

    def groupId(self):
        return "import"

    def createInstance(self):
        return NetworkFromLandXMLAlgorithm()

    def name(self):
        return "network_from_landxml"

    def displayName(self):
        return self.tr("Import sewer and drainage network from LandXML")

    def shortHelpString(self):
        return self.tr("""<p>Imports pipe networks from a LandXML 1.2 file.</p>
<ul>
<li>Creates structure and pipe layers from sanitary, storm and other networks for future integration with SWMM.</li>
<li>Choose a network from the list or leave it blank to load all supported networks.</li>
<li>Uses the coordinate reference system stored in the LandXML file when available.</li>
</ul>
        """)

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile(self.INPUT, self.tr("LandXML file"), extension="xml"))
        add_network_selector(self, sewer=True)
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT_NODES, self.tr("Structures")))
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT_LINES, self.tr("Conduits")))

    def processAlgorithm(self, parameters, context, feedback):
        xml_file = self.parameterAsFile(parameters, self.INPUT, context)
        try:
            root_name = xml_root_name(xml_file)
        except ValueError as exc:
            error(feedback, str(exc))
        if root_name != "LandXML":
            error(feedback, "Invalid LandXML file: expected LandXML root")
        network_names = parse_name_list(self.parameterAsString(parameters, self.NETWORK_NAMES, context))
        return self._process_landxml(xml_file, network_names, parameters, context, feedback)

    def _process_landxml(self, xml_file, selected_network_names, parameters, context, feedback):
        try:
            imp_net = landxml.network_from_xml(xml_file, sewer_only=True)
        except Exception as exc:
            error(feedback, str(exc))
        networks = imp_net['networks']
        if 'epsg_code' in imp_net:
            epsg_code = imp_net['epsg_code']
            if not epsg_code.upper().startswith('EPSG:'):
                epsg_code = 'EPSG:' + epsg_code
            crs = QgsCoordinateReferenceSystem(epsg_code)
        elif 'wkt_crs' in imp_net:
            crs = QgsCoordinateReferenceSystem.fromWkt(imp_net['wkt_crs'])
        else:
            crs = QgsCoordinateReferenceSystem()

        start(feedback, self.displayName())
        log_crs(feedback, crs)
        if not networks:
            error(feedback, "No LandXML PipeNetwork definitions found")

        lookup = dict(networks)
        for network in networks.values():
            lookup.setdefault(network['layer_base'], network)
        if selected_network_names:
            missing = [name for name in selected_network_names if name not in lookup]
            if missing:
                error(feedback, "LandXML networks not found: " + ", ".join(missing))
            selected = [(name, lookup[name]) for name in selected_network_names]
            excluded = [(name, net) for name, net in selected
                        if net['net_type'] not in landxml.SEWER_TYPES]
            if excluded:
                error(feedback, self.tr("Unsupported LandXML network type. Expected sanitary, storm or other: ")
                      + ", ".join(f"{name} ({net['net_type']})" for name, net in excluded))
        else:
            selected = [(name, net) for name, net in networks.items()
                        if net['net_type'] in landxml.SEWER_TYPES]
            for name, net in networks.items():
                if net['net_type'] not in landxml.SEWER_TYPES:
                    warning(feedback, self.tr("Skipped unsupported LandXML network: ") + f"{name} ({net['net_type']})")
            if not selected:
                error(feedback, self.tr("No sanitary, storm or other LandXML networks found."))
        selected_names, selected_networks = zip(*selected)

        first_network = selected_networks[0]
        node_fields = first_network["node_fields"]
        link_fields = first_network["link_fields"]
        node_sink, node_id = self.parameterAsSink(parameters, self.OUTPUT_NODES, context, qfields(node_fields, NODE_FIELD_TYPES), Qgis.WkbType.Point, crs)
        set_output_layer_name(context, node_id, layer_name(first_network, "nodes"), Path(xml_file).stem)
        link_sink, link_id = self.parameterAsSink(parameters, self.OUTPUT_LINES, context, qfields(link_fields, LINK_FIELD_TYPES), Qgis.WkbType.LineString, crs)
        set_output_layer_name(context, link_id, layer_name(first_network, "links"), Path(xml_file).stem)

        netcnt = nodcnt = lnkcnt = 0
        for index, network in enumerate(selected_networks):
            if feedback.isCanceled():
                return {}
            for issue in network['warnings']:
                warning(feedback, issue)
            netcnt += 1
            node_fields = network["node_fields"]
            link_fields = network["link_fields"]
            node_features = [node_feature(node, node_fields) for node in network['nodes'].values()]
            link_features = [link_feature(network, link, link_fields) for link in network['links'].values()]
            nodcnt += len(node_features)
            lnkcnt += len(link_features)
            if index > 0:
                add_memory_layer(layer_name(network, "nodes"), "Point", qfields(node_fields, NODE_FIELD_TYPES), crs, node_features, context, Path(xml_file).stem)
                add_memory_layer(layer_name(network, "links"), "LineString", qfields(link_fields, LINK_FIELD_TYPES), crs, link_features, context, Path(xml_file).stem)
                continue
            for feature in node_features:
                if not node_sink.addFeature(feature):
                    error(feedback, "Could not write LandXML structure")
            for feature in link_features:
                if not link_sink.addFeature(feature):
                    error(feedback, "Could not write LandXML conduit")

        feedback.setProgress(100)
        info(feedback, "Input file", xml_file)
        info(feedback, "Input format", "LandXML 1.2")
        info(feedback, "Networks imported", netcnt)
        info(feedback, "Network names", ", ".join(selected_names))
        info(feedback, "Nodes imported", nodcnt)
        info(feedback, "Links imported", lnkcnt)
        finish(feedback)
        if feedback.isCanceled():
            return {}
        return {self.OUTPUT_NODES: node_id, self.OUTPUT_LINES: link_id}
