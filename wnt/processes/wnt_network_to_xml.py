"""Export six EPANET layer categories to WNT Network XML or LandXML."""

import json
# ElementTree is used only to construct trusted XML output.
import xml.etree.ElementTree as ET  # nosec B405

from qgis.core import (Qgis,
                       QgsProcessingParameterEnum,
                       QgsProcessingParameterFeatureSource,
                       QgsProcessingParameterFileDestination,
                       QgsProcessingParameterString)
from .base import WntProcessingAlgorithm
from .category_sinks import NODE_TYPES
from .messages import error
from ..utils import utils_core as tools
from ..utils.utils_epanet_model import LAYER_SCHEMAS, NODE_SECTIONS, PHYSICAL_SECTIONS


DOMAIN_FIELDS = ("epanet", "swmm", "landxml", "custom")
LANDXML_NETWORK_TYPES = ("sanitary", "storm", "water", "other")
OUTPUT_FORMATS = ("WNT Network XML", "LandXML 1.2")


PROPERTY_ALIASES = {
    'base_demand': 'demand', 'demand_pattern': 'pattern', 'total_head': 'head',
    'head_pattern': 'pattern', 'initial_level': 'init_level',
    'head_curve': 'pump_head', 'valve_setting': 'setting',
}


def _to_network(sources):
    """Convert EPANET categories to a network, preserving custom properties."""
    from .wnt_network_to_epanet import _value
    network = tools.WntNetwork()
    crs = next(iter(sources.values())).sourceCrs()
    for category, source in sources.items():
        if source.sourceCrs() != crs:
            raise ValueError('Layers have different CRS')
        for feature in source.getFeatures():
            identifier = str(_value(feature, 'id', ''))
            if not identifier:
                raise ValueError('Missing element identifier')
            if category in NODE_SECTIONS:
                element = tools.WntNode(identifier)
                kind = next(kind for kind, section in NODE_TYPES.items() if section == category)
                element.set_elevation(_value(feature, 'total_head' if category == 'RESERVOIRS' else 'elevation', 0))
            else:
                element = tools.WntLink(identifier, str(_value(feature, 'start', '')), str(_value(feature, 'end', '')))
                kind = 'PUMP' if category == 'PUMPS' else str(_value(feature, 'valve_type', 'PRV')) if category == 'VALVES' else 'PIPE'
                if category == 'PIPES' and str(_value(feature, 'status', '')).upper() == 'CV':
                    kind = 'CVPIPE'
                if _value(feature, 'length') is not None:
                    element.set_length(_value(feature, 'length'))
            element.set_type(kind)
            element.from_wkt(feature.geometry().asWkt())
            for field, _field_type in LAYER_SCHEMAS[category]:
                if field in ('id', 'start', 'end', 'inp_source', 'epanet_version'):
                    continue
                value = _value(feature, field)
                if value is not None:
                    element.epanet[PROPERTY_ALIASES.get(field, field)] = value
            known = {field for field, _kind in LAYER_SCHEMAS[category]}
            for field in feature.fields().names():
                if field not in known and field != 'type':
                    value = _value(feature, field)
                    if value is not None:
                        element.get_properties('custom')[field] = value
            (network.add_node if category in NODE_SECTIONS else network.add_link)(element)
    node_ids = {node.name() for node in network.nodes()}
    for link in network.links():
        if link.start() not in node_ids or link.end() not in node_ids:
            raise ValueError('Link references undefined nodes: ' + link.name())
    return network, crs


def crs_label(crs):
    """Return a stable CRS label for XML metadata."""
    if crs and hasattr(crs, "authid"):
        return crs.authid()
    return ""


def json_properties(value, field_name, feature_id):
    """Parse a JSON properties field into a dictionary."""
    if value in (None, ""):
        return {}
    if isinstance(value, dict):
        return dict(value)
    try:
        data = json.loads(str(value))
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid JSON in {} for {}".format(field_name, feature_id)) from exc
    if not isinstance(data, dict):
        raise ValueError("JSON field {} for {} must contain an object".format(field_name, feature_id))
    return data


def element_properties(feature, fields):
    """Return merged JSON domain properties from a feature."""
    properties = {}
    for domain in DOMAIN_FIELDS:
        if domain in fields:
            properties[domain] = json_properties(feature[domain], domain, feature["id"])
    return properties


def field_value(feature, fields, properties, name, default=None):
    """Read a value from feature fields or domain properties."""
    if name in fields and feature[name] not in (None, ""):
        return feature[name]
    for domain in ("landxml", "swmm", "epanet", "custom"):
        value = properties.get(domain, {}).get(name)
        if value not in (None, ""):
            return value
    return default


def text_or_none(value):
    if value in (None, ""):
        return None
    return str(value)


def add_if_set(attributes, name, value):
    value = text_or_none(value)
    if value is not None:
        attributes[name] = value


def section_element(pipe_element, link, fields, properties):
    """Add a LandXML pipe section element when dimensions are available."""
    shape = str(field_value(link, fields, properties, "geom_shape", "") or "").lower()
    diameter = field_value(link, fields, properties, "diameter")
    dim1 = field_value(link, fields, properties, "geom_dim1")
    dim2 = field_value(link, fields, properties, "geom_dim2")
    if diameter not in (None, ""):
        ET.SubElement(pipe_element, "CircPipe", {"diameter": str(diameter)})
    elif shape in ("box", "rect", "rectangular") and dim1 not in (None, ""):
        attrs = {"height": str(dim1)}
        add_if_set(attrs, "width", dim2)
        ET.SubElement(pipe_element, "RectPipe", attrs)
    elif shape == "egg" and dim1 not in (None, ""):
        attrs = {"height": str(dim1)}
        add_if_set(attrs, "width", dim2)
        ET.SubElement(pipe_element, "EggPipe", attrs)


def write_landxml(path, nodes, links, node_fields, link_fields, network_name, network_type, crs):
    """Write network layers as a LandXML 1.2 pipe network."""
    node_features = list(nodes)
    link_features = list(links)
    net_type = network_type
    root = ET.Element("LandXML", {"xmlns": "http://www.landxml.org/schema/LandXML-1.2"})
    authid = crs_label(crs)
    if authid.upper().startswith("EPSG:"):
        ET.SubElement(root, "CoordinateSystem", {"epsgCode": authid})
    pipe_networks = ET.SubElement(root, "PipeNetworks")
    pipe_network = ET.SubElement(
        pipe_networks,
        "PipeNetwork",
        {"name": str(network_name), "pipeNetworkType": net_type},
    )
    structures = ET.SubElement(pipe_network, "Structs")
    pipes = ET.SubElement(pipe_network, "Pipes")

    node_elements = {}
    node_ids = set()
    for feature in node_features:
        node_id = str(feature["id"])
        if node_id in node_ids:
            raise ValueError("Duplicated node id: {}".format(node_id))
        node_ids.add(node_id)
        properties = element_properties(feature, node_fields)
        attrs = {"name": node_id}
        add_if_set(attrs, "type", feature["type"] if "type" in node_fields else None)
        elevation = field_value(feature, node_fields, properties, "elevation")
        add_if_set(attrs, "elevSump", field_value(feature, node_fields, properties, "invert_elv", elevation))
        add_if_set(attrs, "elevRim", field_value(feature, node_fields, properties, "rim_elv"))
        struct = ET.SubElement(structures, "Struct", attrs)
        point = feature.geometry().asPoint()
        ET.SubElement(struct, "Center").text = "{} {}".format(point.x(), point.y())
        node_elements[node_id] = struct

    for feature in link_features:
        link_id = str(feature["id"])
        start_id = str(feature["start"])
        end_id = str(feature["end"])
        if start_id not in node_ids or end_id not in node_ids:
            raise ValueError("Link references undefined nodes: {}".format(link_id))
        properties = element_properties(feature, link_fields)
        attrs = {"name": link_id, "refStart": start_id, "refEnd": end_id}
        add_if_set(attrs, "length", field_value(feature, link_fields, properties, "length"))
        add_if_set(attrs, "desc", feature["type"] if "type" in link_fields else None)
        add_if_set(attrs, "roughness", field_value(feature, link_fields, properties, "roughness"))
        add_if_set(attrs, "material", field_value(feature, link_fields, properties, "material"))
        add_if_set(attrs, "status", field_value(feature, link_fields, properties, "status"))
        add_if_set(attrs, "lossCoeff", field_value(feature, link_fields, properties, "loss_coeff"))
        pipe = ET.SubElement(pipes, "Pipe", attrs)
        section_element(pipe, feature, link_fields, properties)
        inv_start = field_value(feature, link_fields, properties, "inv_start")
        inv_end = field_value(feature, link_fields, properties, "inv_end")
        if inv_start not in (None, ""):
            ET.SubElement(node_elements[start_id], "Invert", {"refPipe": link_id, "elev": str(inv_start)})
        if inv_end not in (None, ""):
            ET.SubElement(node_elements[end_id], "Invert", {"refPipe": link_id, "elev": str(inv_end)})

    tree = ET.ElementTree(root)
    if hasattr(ET, "indent"):
        ET.indent(tree, space="  ")
    tree.write(str(path), encoding="utf-8", xml_declaration=True)


class NetworkToXmlAlgorithm(WntProcessingAlgorithm):
    """Export six EPANET category layers to XML."""

    NETWORK_NAME = "NETWORK_NAME"
    LANDXML_NETWORK_TYPE = "LANDXML_NETWORK_TYPE"
    OUTPUT_FORMAT = "OUTPUT_FORMAT"
    OUTPUT = "OUTPUT"
    LANDXML_NETWORK_TYPES = LANDXML_NETWORK_TYPES
    OUTPUT_FORMATS = OUTPUT_FORMATS
    FORMAT_WNT = 0
    FORMAT_LANDXML = 1

    def createInstance(self):
        return NetworkToXmlAlgorithm()

    def name(self):
        return "network_to_xml"

    def displayName(self):
        return self.tr("Network to XML")

    def group(self):
        return self.tr("Export")

    def groupId(self):
        return "export"

    def shortHelpString(self):
        return self.tr("""<p>Exports six EPANET category layers to XML.</p>
<ul>
<li><code>WNT Network XML</code> stores topology and domain property bags using the network name as both network and version name.</li>
<li><code>LandXML 1.2</code> writes a pipe network with the selected standard network type: sanitary, storm, water or other.</li>
</ul>
        """)

    def initAlgorithm(self, config=None):
        for category in PHYSICAL_SECTIONS:
            geometry = Qgis.ProcessingSourceType.VectorPoint if category in NODE_SECTIONS else Qgis.ProcessingSourceType.VectorLine
            self.addParameter(QgsProcessingParameterFeatureSource('INPUT_' + category, category, [geometry], optional=True))
        self.addParameter(QgsProcessingParameterString(self.NETWORK_NAME, self.tr("Network name"), defaultValue="network"))
        self.addParameter(QgsProcessingParameterEnum(self.OUTPUT_FORMAT, self.tr("Output format"), options=list(self.OUTPUT_FORMATS), defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum(self.LANDXML_NETWORK_TYPE, self.tr("LandXML network type"), options=list(self.LANDXML_NETWORK_TYPES), defaultValue=self.LANDXML_NETWORK_TYPES.index("water")))
        self.addParameter(QgsProcessingParameterFileDestination(self.OUTPUT, self.tr("XML file"), fileFilter="*.xml"))

    def processAlgorithm(self, parameters, context, feedback):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ..utils.export_files import publish_files

        sources = {category: self.parameterAsSource(parameters, 'INPUT_' + category, context)
                   for category in PHYSICAL_SECTIONS if parameters.get('INPUT_' + category)}
        if not sources:
            error(feedback, self.tr('Select at least one EPANET model layer'))
        network, crs = _to_network(sources)
        name = self.parameterAsString(parameters, self.NETWORK_NAME, context) or 'network'
        output = self.parameterAsFileOutput(parameters, self.OUTPUT, context)
        with TemporaryDirectory(prefix='wnt-xml-') as folder:
            temporary = Path(folder) / 'network.xml'
            if self.parameterAsEnum(parameters, self.OUTPUT_FORMAT, context) == self.FORMAT_WNT:
                network.to_xml(temporary, name, network_id=name, model_type='epanet',
                               crs=crs_label(crs), replace=True)
            else:
                from .wnt_network_from_xml import wnt_layer_data
                node_fields, link_fields, node_features, link_features, _crs = wnt_layer_data(network)
                write_landxml(temporary, node_features, link_features,
                              set(node_fields.names()), set(link_fields.names()), name,
                              self.LANDXML_NETWORK_TYPES[self.parameterAsEnum(
                                  parameters, self.LANDXML_NETWORK_TYPE, context)], crs)
            if feedback.isCanceled():
                return {}
            publish_files({output: temporary.read_bytes()})
        return {self.OUTPUT: output}
