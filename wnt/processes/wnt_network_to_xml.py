"""Export six EPANET layer categories to WNT Network XML or LandXML."""

from datetime import datetime, timezone
from math import isfinite
# ElementTree is used only to construct trusted XML output.
import xml.etree.ElementTree as ET  # nosec B405

from qgis.core import (Qgis,
                       QgsProcessing,
                       QgsProcessingParameterDefinition,
                       QgsProcessingParameterEnum,
                       QgsProcessingParameterFeatureSource,
                       QgsProcessingParameterFileDestination,
                       QgsProcessingParameterString)
from .base import WntProcessingAlgorithm
from .category_sinks import NODE_TYPES
from .messages import error
from ..utils import utils_core as tools
from ..utils.utils_epanet_model import LAYER_SCHEMAS, NODE_SECTIONS, PHYSICAL_SECTIONS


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


def _landxml_units(crs, us_input):
    """Describe coordinates in CRS units and convert supplied hydraulic dimensions."""
    unit = crs.mapUnits()
    metric = {
        "areaUnit": "squareMeter", "linearUnit": "meter", "volumeUnit": "cubicMeter",
        "temperatureUnit": "celsius", "pressureUnit": "HPA", "diameterUnit": "millimeter",
        "heightUnit": "meter", "widthUnit": "meter", "elevationUnit": "meter",
    }
    input_length_m = 0.3048 if us_input else 1.0
    input_diameter_mm = 25.4 if us_input else 1.0
    if crs.isValid() and not crs.isGeographic() and unit == Qgis.DistanceUnit.Meters:
        return "Metric", metric, input_length_m, input_length_m, input_diameter_mm
    if crs.isValid() and not crs.isGeographic() and unit in (Qgis.DistanceUnit.Feet, Qgis.DistanceUnit.FeetUSSurvey):
        survey = unit == Qgis.DistanceUnit.FeetUSSurvey
        imperial = {
            "areaUnit": "squareFoot", "linearUnit": "USSurveyFoot" if survey else "foot",
            "volumeUnit": "cubicFeet", "temperatureUnit": "fahrenheit", "pressureUnit": "inHG",
            "diameterUnit": "inch", "heightUnit": "foot", "widthUnit": "foot", "elevationUnit": "feet",
        }
        meters_per_unit = 1200 / 3937 if survey else 0.3048
        return "Imperial", imperial, input_length_m / meters_per_unit, input_length_m / 0.3048, input_diameter_mm / 25.4
    raise ValueError("LandXML export requires a projected CRS in metres or feet.")


def _property(element, name):
    """Read an explicit value, without filling missing engineering data."""
    for domain in ("landxml", "epanet", "custom"):
        value = element.get_properties(domain).get(name)
        if value not in (None, ""):
            return value
    return None


def _number(element, name, scale, required=False, positive=False):
    value = _property(element, name)
    if value is None and not required:
        return None
    try:
        number = float(value) * scale
    except (TypeError, ValueError):
        number = float("nan")
    if not isfinite(number) or (positive and number <= 0):
        raise ValueError(f"{element.name()}: supply a valid {name} for LandXML export.")
    return str(number)


def _landxml_section(link, diameter_scale, linear_scale):
    """Build the required LandXML section from explicitly declared dimensions."""
    shape = str(_property(link, "geom_shape") or "").lower()
    if shape in ("box", "rect", "rectangular", "egg", "ellipse", "elliptical"):
        kind = {"egg": "EggPipe", "ellipse": "ElliPipe", "elliptical": "ElliPipe"}.get(shape, "RectPipe")
        width = "width" if kind == "RectPipe" else "span"
        attrs = {
            "height": _number(link, "geom_dim1", linear_scale, required=True, positive=True),
            width: _number(link, "geom_dim2", linear_scale, required=True, positive=True),
        }
    elif shape == "channel":
        kind = "Channel"
        attrs = {
            key: _number(link, field, linear_scale, required=True, positive=True)
            for key, field in (("height", "geom_dim1"), ("widthTop", "width_top"), ("widthBottom", "width_bottom"))
        }
    else:
        if shape not in ("", "circle", "circular"):
            raise ValueError(f"{link.name()}: unsupported LandXML section {shape}.")
        kind = "CircPipe"
        attrs = {"diameter": _number(link, "diameter", diameter_scale, required=True, positive=True)}
    material = _property(link, "material")
    if material:
        attrs["material"] = str(material)
    for name in ("mannings", "hazenWilliams"):
        value = _number(link, name, 1)
        if value is not None:
            attrs[name] = value
    return kind, attrs


def _feature(parent, code, properties):
    values = {key: value for key, value in properties.items() if value is not None}
    if values:
        feature = ET.SubElement(parent, "Feature", {"code": code})
        for key, value in values.items():
            ET.SubElement(feature, "Property", {"label": key, "value": str(value)})


def write_landxml(path, network, network_name, crs, *, us_input=False):
    """Write a water pipe network with the mandatory LandXML 1.2 elements."""
    unit, units, length_scale, elevation_scale, diameter_scale = _landxml_units(crs, us_input)
    section_scale = (0.3048 if us_input else 1.0) / (0.3048 if unit == "Imperial" else 1.0)
    nodes, links = list(network.nodes()), list(network.links())
    if len(nodes) < 2 or not links:
        raise ValueError("LandXML requires at least two structures and one link.")
    if len({node.name() for node in nodes}) != len(nodes) or len({link.name() for link in links}) != len(links):
        raise ValueError("LandXML requires unique structure and link identifiers.")

    now = datetime.now(timezone.utc)
    root = ET.Element("LandXML", {"xmlns": "http://www.landxml.org/schema/LandXML-1.2",
                                "version": "1.2", "date": now.date().isoformat(),
                                "time": now.strftime("%H:%M:%SZ")})
    ET.SubElement(ET.SubElement(root, "Units"), unit, units)
    authid = crs_label(crs)
    if authid.upper().startswith("EPSG:"):
        ET.SubElement(root, "CoordinateSystem", {"epsgCode": authid.split(":", 1)[1]})
    else:
        ET.SubElement(root, "CoordinateSystem", {"ogcWktCode": crs.toWkt()})
    pipe_network = ET.SubElement(ET.SubElement(root, "PipeNetworks"), "PipeNetwork",
                                 {"name": str(network_name), "pipeNetType": "water"})
    structures = ET.SubElement(pipe_network, "Structs")
    pipes = ET.SubElement(pipe_network, "Pipes")
    node_elements = {}
    for node in nodes:
        attrs = {"name": node.name()}
        for name, field in (("elevSump", "invert_elv"), ("elevRim", "rim_elv")):
            value = _number(node, field, elevation_scale)
            if value is not None:
                attrs[name] = value
        struct = ET.SubElement(structures, "Struct", attrs)
        x, y = node.get_geometry()
        if not (isfinite(x) and isfinite(y)):
            raise ValueError(f"{node.name()}: invalid structure coordinates.")
        ET.SubElement(struct, "Center").text = f"{y} {x}"
        ET.SubElement(struct, "Connection")
        node_elements[node.name()] = struct

    connected = set()
    for link in links:
        link_id, start, end = link.name(), link.start(), link.end()
        if start not in node_elements or end not in node_elements:
            raise ValueError(f"{link_id}: link references undefined structures.")
        attrs = {"name": link_id, "refStart": start, "refEnd": end}
        length = link.get_length()
        if length is not None:
            if not isfinite(length) or length <= 0:
                raise ValueError(f"{link_id}: invalid link length.")
            attrs["length"] = str(length * length_scale)
        pipe = ET.SubElement(pipes, "Pipe", attrs)
        kind, section = _landxml_section(link, diameter_scale, section_scale)
        ET.SubElement(pipe, kind, section)
        for node_id, field, direction in ((start, "inv_start", "out"), (end, "inv_end", "in")):
            elevation = _number(link, field, elevation_scale, required=True)
            ET.SubElement(node_elements[node_id], "Invert",
                          {"refPipe": link_id, "elev": elevation, "flowDir": direction})
            connected.add(node_id)
        _feature(pipe, "EPANET", {
            "type": link.get_type(), "roughness": _property(link, "roughness"),
            "status": _property(link, "status"), "loss_coeff": _property(link, "loss_coeff"),
        })
        if link.get_vertices():
            _feature(pipe, "WNT", {"geometry_wkt": link.to_wkt()})

    isolated = node_elements.keys() - connected
    if isolated:
        raise ValueError("LandXML structures without pipe inverts: " + ", ".join(sorted(isolated)))
    for node in nodes:
        _feature(node_elements[node.name()], "EPANET", {"type": node.get_type()})

    ET.indent(root, space="  ")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)





class NetworkToXmlAlgorithm(WntProcessingAlgorithm):
    """Export six EPANET category layers to XML."""

    NETWORK_NAME = "NETWORK_NAME"
    LANDXML_NETWORK_TYPE = "LANDXML_NETWORK_TYPE"  # Legacy model parameter, ignored.
    LANDXML_INPUT_UNITS = "LANDXML_INPUT_UNITS"
    OUTPUT_FORMAT = "OUTPUT_FORMAT"
    OUTPUT = "OUTPUT"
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
<li><code>LandXML 1.2</code> writes a water pipe network. Each link must have section dimensions and both invert elevations. Input engineering units default to metres and millimetres. Use the advanced option for feet and inches.</li>
</ul>
        """)

    def initAlgorithm(self, config=None):
        for category in PHYSICAL_SECTIONS:
            geometry = QgsProcessing.TypeVectorPoint if category in NODE_SECTIONS else QgsProcessing.TypeVectorLine
            self.addParameter(QgsProcessingParameterFeatureSource('INPUT_' + category, category, [geometry], optional=True))
        self.addParameter(QgsProcessingParameterString(self.NETWORK_NAME, self.tr("Network name"), defaultValue="network"))
        self.addParameter(QgsProcessingParameterEnum(self.OUTPUT_FORMAT, self.tr("Output format"), options=list(self.OUTPUT_FORMATS), defaultValue=0))
        units = QgsProcessingParameterEnum(
            self.LANDXML_INPUT_UNITS, self.tr("LandXML input engineering units"),
            options=[self.tr("Metric (m, mm)"), self.tr("US customary (ft, in)")], defaultValue=0)
        units.setFlags(units.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(units)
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
                try:
                    write_landxml(temporary, network, name, crs, us_input=(
                        self.parameterAsEnum(parameters, self.LANDXML_INPUT_UNITS, context) == 1))
                except ValueError as exc:
                    error(feedback, str(exc))
            if feedback.isCanceled():
                return {}
            publish_files({output: temporary.read_bytes()})
        return {self.OUTPUT: output}
