"""Import the six EPANET categories from WNT Network XML."""

from pathlib import Path

from qgis.core import (QgsCoordinateReferenceSystem,
                       QgsFeature,
                       QgsGeometry,
                       QgsProcessingContext,
                       QgsProcessingException,
                       QgsProcessingParameterFile,
                       QgsProcessingParameterString,
                       QgsProject,
                       QgsVectorLayer,
                       QgsWkbTypes)
from .widgets import XmlChoiceWidgetWrapper
from .category_sinks import add_outputs, LINK_TYPES, NODE_TYPES
from .category_styles import _apply_category_style, style_category_output
from ..utils.utils_epanet_model import LAYER_SCHEMAS, NODE_SECTIONS, PHYSICAL_SECTIONS
from .base import WntProcessingAlgorithm, parse_name_list, set_output_layer_name
from .messages import crs as log_crs
from .messages import error, finish, info, start
from ..utils import utils_core as tools
from ..utils.safe_xml import parse as safe_xml_parse


def xml_root_name(path):
    """Return the local root element name for an XML file."""
    try:
        tag = safe_xml_parse(path).getroot().tag
    except Exception as exc:
        raise ValueError(f"Cannot read XML file: {exc}") from exc
    return tag.split("}", 1)[-1]


def output_crs(network):
    """Return the CRS stored in the XML network metadata."""
    crs = getattr(network, "xml_crs", None)
    if crs:
        return QgsCoordinateReferenceSystem(crs)
    return QgsCoordinateReferenceSystem()


def add_memory_layer(name, geometry, fields, crs, features, context=None, group=None, category=None):
    """Register an additional per-network memory layer for Processing output loading."""
    layer = QgsVectorLayer(geometry, name, "memory")
    if crs and crs.isValid():
        layer.setCrs(crs)
    provider = layer.dataProvider()
    provider.addAttributes(list(fields))
    layer.updateFields()
    provider.addFeatures(features)
    if category is not None:
        _apply_category_style(layer, category)
    if context is not None and hasattr(context, "temporaryLayerStore"):
        context.temporaryLayerStore().addMapLayer(layer)
        details = QgsProcessingContext.LayerDetails(name, context.project(), name)
        if group is not None:
            details.groupName = group
        context.addLayerToLoadOnCompletion(layer.id(), details)
    else:
        QgsProject.instance().addMapLayer(layer)
    return layer


def wnt_network_names(xml_file):
    """Return WNT network ids in file order."""
    root = safe_xml_parse(str(xml_file)).getroot()
    if root.tag != "wntNetworkStore":
        raise ValueError("Invalid WNT XML file: expected wntNetworkStore root.")
    return [network.get("id") for network in root.findall("network") if network.get("id")]


def _import_network(algorithm, network, parameters, context, feedback, first=True, group=None):
    """Load the first categorized network into sinks and additional networks into memory."""
    from .wnt_network_from_epanet import _fields, _attributes, _node_values, _link_values
    crs = output_crs(network)
    features = {category: [] for category in LAYER_SCHEMAS}
    for point, elements in ((True, network.nodes()), (False, network.links())):
        for element in elements:
            if feedback.isCanceled():
                return {}
            category = (NODE_TYPES if point else LINK_TYPES).get(element.get_type())
            if category is None:
                raise QgsProcessingException('Unsupported EPANET type: ' + element.get_type())
            values = (_node_values if point else _link_values)(element, {}, '', '2.2')
            for field, _kind in LAYER_SCHEMAS[category]:
                if field in element.epanet:
                    values[field] = element.epanet[field]
            if element.get_type() == 'CVPIPE':
                values['status'] = 'CV'
            feature = QgsFeature(_fields(LAYER_SCHEMAS[category]))
            feature.setGeometry(QgsGeometry.fromWkt(element.to_wkt()))
            feature.setAttributes(_attributes(LAYER_SCHEMAS[category], values))
            features[category].append(feature)
    result = {}
    for category in LAYER_SCHEMAS:
        fields = _fields(LAYER_SCHEMAS[category])
        name = str(network.xml_network_id) + '_' + category.lower()
        if not first:
            add_memory_layer(name, 'Point' if category in NODE_SECTIONS else 'LineString', fields, crs, features[category], context, group, category)
            continue
        key = 'OUTPUT_' + category
        destination = dict(parameters)
        destination.setdefault(key, 'TEMPORARY_OUTPUT')
        geometry = QgsWkbTypes.Point if category in NODE_SECTIONS else QgsWkbTypes.LineString
        sink, result[key] = algorithm.parameterAsSink(destination, key, context, fields, geometry, crs)
        set_output_layer_name(context, result[key], name, group)
        for feature in features[category]:
            if not sink.addFeature(feature):
                raise QgsProcessingException('Could not write ' + category)
        del sink
        style_category_output(context, result[key], category)
    return result


def add_network_selector(algorithm, *, sewer=False):
    parameter = QgsProcessingParameterString(algorithm.NETWORK_NAMES, algorithm.tr("Network names"), optional=True)
    parameter.setMetadata({
        'widget_wrapper': {'class': XmlChoiceWidgetWrapper},
        'landxml_file_parameter': algorithm.INPUT,
        'sewer_networks': sewer,
    })
    algorithm.addParameter(parameter)

class NetworkFromXmlAlgorithm(WntProcessingAlgorithm):
    """Import EPANET model layers from WNT XML."""

    INPUT = "INPUT"
    VERSION_ID = "VERSION_ID"
    NETWORK_NAMES = "NETWORK_NAMES"

    def createInstance(self):
        return NetworkFromXmlAlgorithm()

    def name(self):
        return "network_from_xml"

    def displayName(self):
        return self.tr("Network from XML")

    def group(self):
        return self.tr("Import")

    def groupId(self):
        return "import"

    def shortHelpString(self):
        return self.tr("""<p>Imports the six EPANET categories from WNT Network XML.</p>
<ul>
<li><code>WNT Network XML</code> files load the latest version of each selected network.</li>
<li>Use the dedicated LandXML importer for sewer and drainage networks.</li>
<li>Choose a network from the list or leave it blank to load all networks.</li>
</ul>
        """)

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile(self.INPUT, self.tr("XML file"), extension="xml"))
        add_network_selector(self)
        add_outputs(self, PHYSICAL_SECTIONS)

    def processAlgorithm(self, parameters, context, feedback):
        xml_file = self.parameterAsFile(parameters, self.INPUT, context)
        version_id = parameters.get(self.VERSION_ID) or None
        network_names = parse_name_list(self.parameterAsString(parameters, self.NETWORK_NAMES, context))
        try:
            root_name = xml_root_name(xml_file)
        except ValueError as exc:
            error(feedback, str(exc))
        if root_name == "wntNetworkStore":
            return self._process_wnt_xml(xml_file, version_id, network_names, parameters, context, feedback)
        error(feedback, self.tr("Select a WNT Network XML file with EPANET models."))


    def _process_wnt_xml(self, xml_file, version_id, selected_network_names, parameters, context, feedback):
        available = wnt_network_names(xml_file)
        if not available:
            error(feedback, "WNT XML file does not contain networks")
        names = selected_network_names or available
        missing = [name for name in names if name not in available]
        if missing:
            error(feedback, "WNT XML networks not found: " + ", ".join(missing))

        networks = []
        for name in names:
            if feedback.isCanceled():
                return {}
            network = tools.WntNetwork()
            try:
                network.from_xml(xml_file, version_id=version_id, network_id=name)
            except Exception as exc:
                error(feedback, str(exc))
            if network.xml_model_type != 'epanet':
                error(feedback, self.tr("Selected network is not an EPANET model: ") + name)
            networks.append(network)

        start(feedback, self.displayName())
        log_crs(feedback, output_crs(networks[0]))
        result = {}
        for index, network in enumerate(networks):
            if feedback.isCanceled():
                return {}
            result.update(_import_network(self, network, parameters, context, feedback,
                                          first=index == 0, group=Path(xml_file).stem))
        if feedback.isCanceled():
            return {}
        info(feedback, "Input file", xml_file)
        info(feedback, "Input format", "WNT Network XML")
        info(feedback, "Networks imported", len(networks))
        info(feedback, "Network names", ", ".join(names))
        if version_id:
            info(feedback, "Version id", version_id)
        info(feedback, "Nodes imported", sum(len(network.nodes()) for network in networks))
        info(feedback, "Links imported", sum(len(network.links()) for network in networks))
        feedback.setProgress(100)
        finish(feedback)
        return result
