"""Import hydraulic results from EPANET toolkit runs."""

from qgis.PyQt.QtCore import QMetaType
from qgis.core import (Qgis,
                       QgsFeature,
                       QgsField,
                       QgsFields,
                       QgsProcessingParameterEnum,
                       QgsProcessingParameterFeatureSink,
                       QgsProcessingParameterFeatureSource,
                       QgsProcessingParameterFileDestination,
                       QgsProcessingUtils,
                       QgsProcessingException,
                       QgsMeshLayer,
                       QgsProcessingContext,
                       QgsProcessingOutputMapLayer,
                       QgsProcessingParameterFile)
from .base import WntProcessingAlgorithm
from .messages import error, finish, info, message, start
from ..utils.utils_epanet_api import (
    EpanetConfigurationError,
    EpanetError,
    EpanetToolkit,
)
from ..utils.utils_epanet_model import PHYSICAL_SECTIONS, NODE_SECTIONS, read_sections
from ..utils.utils_parser import parse_tokens


class ResultsFromEpanetAlgorithm(WntProcessingAlgorithm):
    """
    Import EPANET result from EPANET toolkit.
    """

    # DEFINE CONSTANTS
    INPUT = 'INPUT'
    RESULT_TYPE = 'RESULT_TYPE'
    OUTPUT_FORMAT = 'OUTPUT_FORMAT'
    FORMAT_TWO_LAYERS = 0
    FORMAT_MESH = 1
    OUTPUT_NODES = 'OUTPUT_NODES'
    OUTPUT_LINES = 'OUTPUT_LINES'
    OUTPUT_NODE_QUALITY = 'OUTPUT_NODE_QUALITY'
    OUTPUT_LINK_QUALITY = 'OUTPUT_LINK_QUALITY'
    RESULT_HYDRAULIC = 0
    RESULT_QUALITY = 1
    RESULT_BOTH = 2
    RESULT_OPTIONS = (
        'Hydraulic results',
        'Quality results',
        'Hydraulic and quality results',
    )

    def createInstance(self):
        """
        createInstance must return a new copy of algorithm.
        """
        return ResultsFromEpanetAlgorithm()

    def name(self):
        """
        Returns the unique algorithm name, used for identifying the algorithm.
        """
        return 'results_from_epanet'

    def displayName(self):
        """
        Returns the translated algorithm name.
        """
        return self.tr('Results from EPANET')

    def group(self):
        """
        Returns the name of the group this algorithm belongs to.
        """
        return self.tr('Import')

    def groupId(self):
        """
        Returns the unique ID of the group this algorithm belongs to.
        """
        return 'import'

    def shortHelpString(self):
        """
        Returns a localised short helper string for the algorithm.
        """
        return self.tr('''<p>Imports hydraulic and quality results from an EPANET simulation.</p>
<ul>
<li>Node results: <code>time</code>, <code>demand</code>, <code>head</code>, <code>pressure</code>.</li>
<li>Link results: <code>time</code>, <code>flow</code>, <code>velocity</code>, <code>headloss</code>, <code>status</code>, <code>setting</code>, <code>energy</code>.</li>
<li>Quality results: <code>time</code>, <code>id</code>, <code>quality</code>.</li>
</ul>
<p>Configure the EPANET toolkit library before running this algorithm.</p>
        ''')

    def initAlgorithm(self, config=None):
        """
         Define the inputs and outputs of the algorithm.
        """

        # ADD INPUT FILE
        self.addParameter(
            QgsProcessingParameterFile(
                self.INPUT,
                self.tr('EPANET file'),
                extension='inp'
            )
        )
        self.addParameter(
            QgsProcessingParameterEnum(
                self.RESULT_TYPE,
                self.tr('Result type'),
                options=[self.tr(option) for option in self.RESULT_OPTIONS],
                defaultValue=self.RESULT_HYDRAULIC,
                optional=False
            )
        )

        self.addParameter(QgsProcessingParameterEnum(
            self.OUTPUT_FORMAT, self.tr('Import mode'),
            options=[self.tr('Data table'), self.tr('1D mesh')], defaultValue=self.FORMAT_TWO_LAYERS))
        for key, label in (('OUTPUT_RESULT_NODES', self.tr('Node results')),
                           ('OUTPUT_RESULT_LINKS', self.tr('Link results'))):
            parameter = QgsProcessingParameterFeatureSink(key, label, optional=True)
            parameter.setMetadata({'wnt_visible_when': [(self.OUTPUT_FORMAT, (self.FORMAT_TWO_LAYERS,))]})
            self.addParameter(parameter)

        # ADD NODE AND LINK SINKS
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT_NODES,
                self.tr('Node results')
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT_LINES,
                self.tr('Link results'),
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT_NODE_QUALITY,
                self.tr('Node quality results'),
                optional=True
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT_LINK_QUALITY,
                self.tr('Link quality results'),
                optional=True
            )
        )
        for section in PHYSICAL_SECTIONS:
            self.addParameter(QgsProcessingParameterFeatureSource(
                'INPUT_' + section, section + ' network layer', optional=True))
            for suffix in ('', '_QUALITY'):
                legacy = QgsProcessingParameterFeatureSink(
                    'OUTPUT_' + section + '_SPATIAL' + suffix,
                    section + ' spatial ' + ('quality' if suffix else 'hydraulic') + ' results',
                    optional=True)
                legacy.setFlags(legacy.flags() | Qgis.ProcessingParameterFlag.Hidden)
                self.addParameter(legacy)
        mesh_output = QgsProcessingParameterFileDestination(
            'OUTPUT_MESH', self.tr('1D mesh'),
            fileFilter='NetCDF (*.nc)', optional=True)
        mesh_output.setMetadata({'wnt_visible_when': [(self.OUTPUT_FORMAT, (self.FORMAT_MESH,))]})
        self.addParameter(mesh_output)
        self.addOutput(QgsProcessingOutputMapLayer('OUTPUT_MESH_LAYER', '1D mesh layer'))
        for name in (self.OUTPUT_NODES, self.OUTPUT_LINES, self.OUTPUT_NODE_QUALITY, self.OUTPUT_LINK_QUALITY):
            definition = self.parameterDefinition(name)
            definition.setFlags(definition.flags() | Qgis.ProcessingParameterFlag.Hidden | Qgis.ProcessingParameterFlag.Optional)
        for section in PHYSICAL_SECTIONS:
            for quality in (False, True):
                suffix = '_QUALITY' if quality else ''
                parameter = QgsProcessingParameterFeatureSink(
                    'OUTPUT_' + section + suffix,
                    section + ' — ' + self.tr('Quality results' if quality else 'Hydraulic results'), optional=True)
                parameter.setMetadata({'wnt_enabled_when': [('RESULT_TYPE', (1, 2) if quality else (0, 2))]})
                parameter.setFlags(parameter.flags() | Qgis.ProcessingParameterFlag.Hidden)
                self.addParameter(parameter)

    def processAlgorithm(self, parameters, context, feedback):
        """
        RUN PROCESS
        """

        legacy_outputs = (self.OUTPUT_NODES, self.OUTPUT_LINES, self.OUTPUT_NODE_QUALITY, self.OUTPUT_LINK_QUALITY)
        old_categories = tuple('OUTPUT_' + section + suffix
                               for section in PHYSICAL_SECTIONS for suffix in ('', '_QUALITY', '_SPATIAL', '_SPATIAL_QUALITY'))
        if any(name in parameters for name in legacy_outputs):
            return self._process_legacy_tables(parameters, context, feedback)
        if any(name in parameters for name in old_categories) and self.OUTPUT_FORMAT not in parameters:
            return self._process_categories(parameters, context, feedback)
        if not any('INPUT_' + section in parameters for section in PHYSICAL_SECTIONS) and self.OUTPUT_FORMAT not in parameters:
            return self._process_legacy_tables(parameters, context, feedback)
        return self._process_selected(parameters, context, feedback)

    def _process_legacy_tables(self, parameters, context, feedback):

        # INPUT
        epanet_file = self.parameterAsFile(parameters, self.INPUT, context)
        result_type = self.parameterAsEnum(parameters, self.RESULT_TYPE, context)
        include_hydraulic = result_type in (self.RESULT_HYDRAULIC, self.RESULT_BOTH)
        include_quality = result_type in (self.RESULT_QUALITY, self.RESULT_BOTH)

        start(feedback, self.displayName())

        # LOAD EPANET TOOLKIT
        try:
            toolkit = EpanetToolkit.from_config()
            toolkit_info = toolkit.info()
            max_label_len = toolkit.constants.max_label_len
        except EpanetConfigurationError as exc:
            error(feedback, str(exc))
        except EpanetError as exc:
            error(feedback, exc.message)

        node_sink = link_sink = None
        nodes_id = links_id = None
        if include_hydraulic:
            node_sink, nodes_id = self.parameterAsSink(
                parameters, self.OUTPUT_NODES, context,
                self._hydraulic_node_fields(max_label_len)
            )
            link_sink, links_id = self.parameterAsSink(
                parameters, self.OUTPUT_LINES, context,
                self._hydraulic_link_fields(max_label_len)
            )

        node_quality_sink = link_quality_sink = None
        node_quality_id = link_quality_id = None
        if include_quality:
            quality_fields = self._quality_fields(max_label_len)
            node_quality_sink, node_quality_id = self.parameterAsSink(
                parameters, self.OUTPUT_NODE_QUALITY, context, quality_fields
            )
            link_quality_sink, link_quality_id = self.parameterAsSink(
                parameters, self.OUTPUT_LINK_QUALITY, context, quality_fields
            )

        # SHOW TOOLKIT INFORMATION
        info(feedback, "EPANET toolkit library", toolkit_info.library_path)
        info(feedback, "Platform", f"{toolkit_info.platform} {toolkit_info.architecture}")
        info(feedback, "EPANET toolkit version", toolkit_info.version)
        info(feedback, "EPANET toolkit API", toolkit_info.api)
        info(feedback, "Input file", epanet_file)

        result_map = {}
        if include_hydraulic:
            try:
                results = toolkit.read_hydraulic_results(epanet_file)
            except EpanetError as exc:
                error(feedback, exc.message)

            for node_result in results.node_rows:
                f = QgsFeature()
                f.setAttributes(node_result)
                node_sink.addFeature(f)

            for link_result in results.link_rows:
                f = QgsFeature()
                f.setAttributes(link_result)
                link_sink.addFeature(f)
            result_map[self.OUTPUT_NODES] = nodes_id
            result_map[self.OUTPUT_LINES] = links_id
            info(feedback, "Hydraulic time steps", results.step_count)
            info(feedback, "Nodes", results.node_count)
            info(feedback, "Links", results.link_count)

        if include_quality:
            try:
                quality_results = toolkit.read_quality_results(epanet_file)
            except EpanetConfigurationError as exc:
                error(feedback, str(exc))
            except EpanetError as exc:
                error(feedback, exc.message)

            for node_result in quality_results.node_rows:
                f = QgsFeature()
                f.setAttributes(node_result)
                node_quality_sink.addFeature(f)

            for link_result in quality_results.link_rows:
                f = QgsFeature()
                f.setAttributes(link_result)
                link_quality_sink.addFeature(f)
            result_map[self.OUTPUT_NODE_QUALITY] = node_quality_id
            result_map[self.OUTPUT_LINK_QUALITY] = link_quality_id
            info(feedback, "Quality time steps", quality_results.step_count)
            info(feedback, "Quality nodes", quality_results.node_count)
            info(feedback, "Quality links", quality_results.link_count)

        # SHOW NODES AND LINKS PROCESSED
        message(feedback, "Results loaded successfully")
        info(feedback, "Result type", self.RESULT_OPTIONS[result_type])
        finish(feedback)

        # PROCESS CANCELED
        if feedback.isCanceled():
            return {}

        # OUTPUT
        return result_map

    def _process_selected(self, parameters, context, feedback):
        """Return either two temporal vector layers or one 1D mesh."""
        path = self.parameterAsFile(parameters, self.INPUT, context)
        selection = self.parameterAsEnum(parameters, self.RESULT_TYPE, context)
        output_format = self.parameterAsEnum(parameters, self.OUTPUT_FORMAT, context)
        sources = {section: self.parameterAsSource(parameters, 'INPUT_' + section, context)
                   for section in PHYSICAL_SECTIONS}
        if any(source is None for source in sources.values()):
            raise QgsProcessingException('Select all six EPANET network layers')
        lookup = {}
        for section in PHYSICAL_SECTIONS:
            for row in read_sections(path).get(section, []):
                tokens = parse_tokens(row)
                if tokens:
                    key = (section in NODE_SECTIONS, tokens[0])
                    if key in lookup:
                        raise QgsProcessingException('Duplicate EPANET ID: ' + tokens[0])
                    lookup[key] = section
        try:
            toolkit = EpanetToolkit.from_config()
            hydraulic = (toolkit.read_hydraulic_results(path) if selection in
                         (self.RESULT_HYDRAULIC, self.RESULT_BOTH) else None)
            quality = (toolkit.read_quality_results(path) if selection in
                       (self.RESULT_QUALITY, self.RESULT_BOTH) else None)
        except (EpanetConfigurationError, EpanetError) as exc:
            raise QgsProcessingException(str(exc)) from exc
        if feedback.isCanceled():
            return {}
        if output_format == self.FORMAT_TWO_LAYERS:
            from .epanet_result_outputs import write_two_result_layers
            return write_two_result_layers(self, parameters, context, sources, lookup,
                                           hydraulic, quality)
        if output_format != self.FORMAT_MESH:
            raise QgsProcessingException('Unknown EPANET result output format')
        from ..utils.utils_epanet_mesh import write_result_mesh
        mesh_path = (self.parameterAsFileOutput(parameters, 'OUTPUT_MESH', context)
                     if parameters.get('OUTPUT_MESH') else
                     QgsProcessingUtils.generateTempFilename('epanet_results.nc', context))
        result = {'OUTPUT_MESH': write_result_mesh(mesh_path, sources, hydraulic, quality)}
        mesh_layer = QgsMeshLayer(mesh_path, 'EPANET 1D results', 'mdal')
        mesh_layer.setCrs(sources[PHYSICAL_SECTIONS[0]].sourceCrs())
        if context is not None:
            context.temporaryLayerStore().addMapLayer(mesh_layer)
            details = QgsProcessingContext.LayerDetails(mesh_layer.name(), context.project(), 'EPANET results')
            context.addLayerToLoadOnCompletion(mesh_layer.id(), details)
            result['OUTPUT_MESH_LAYER'] = mesh_layer.id()
        return result

    def _process_categories(self, parameters, context, feedback):
        path = self.parameterAsFile(parameters, self.INPUT, context)
        selection = self.parameterAsEnum(parameters, self.RESULT_TYPE, context)
        sections = read_sections(path)
        lookup = {}
        for section in PHYSICAL_SECTIONS:
            for row in sections.get(section, []):
                tokens = parse_tokens(row)
                if tokens:
                    lookup[(section in NODE_SECTIONS, tokens[0])] = section
        try:
            toolkit = EpanetToolkit.from_config()
            size = toolkit.constants.max_label_len
            result = {}
            source_layers = {section: self.parameterAsSource(parameters, 'INPUT_' + section, context)
                             for section in PHYSICAL_SECTIONS if 'INPUT_' + section in parameters}
            hydraulic_results = quality_results = None
            for quality in (False, True):
                if selection != self.RESULT_BOTH and quality != (selection == self.RESULT_QUALITY):
                    continue
                if feedback.isCanceled():
                    return {}
                rows = toolkit.read_quality_results(path) if quality else toolkit.read_hydraulic_results(path)
                if quality:
                    quality_results = rows
                else:
                    hydraulic_results = rows
                sinks = {}
                for section in PHYSICAL_SECTIONS:
                    fields = self._quality_fields(size) if quality else (
                        self._hydraulic_node_fields(size) if section in NODE_SECTIONS else self._hydraulic_link_fields(size))
                    name = 'OUTPUT_' + section + ('_QUALITY' if quality else '')
                    destination_parameters = dict(parameters)
                    destination_parameters.setdefault(name, 'TEMPORARY_OUTPUT')
                    sinks[section], result[name] = self.parameterAsSink(destination_parameters, name, context, fields)
                for point, records in ((True, rows.node_rows), (False, rows.link_rows)):
                    for row in records:
                        if feedback.isCanceled():
                            return {}
                        section = lookup.get((point, str(row[1])))
                        if section is None:
                            error(feedback, 'Result ID is missing from the model: ' + str(row[1]))
                        feature = QgsFeature()
                        feature.setAttributes(row)
                        if not sinks[section].addFeature(feature):
                            error(feedback, 'Could not write result: ' + str(row[1]))
                sinks.clear()
                result.update(self._spatial_results(parameters, context, source_layers, lookup, rows, quality, size))
            if parameters.get('OUTPUT_MESH'):
                if set(source_layers) != set(PHYSICAL_SECTIONS) or any(source is None for source in source_layers.values()):
                    raise QgsProcessingException('The 1D mesh requires all six network layers')
                from ..utils.utils_epanet_mesh import write_result_mesh
                mesh_path = self.parameterAsFileOutput(parameters, 'OUTPUT_MESH', context)
                result['OUTPUT_MESH'] = write_result_mesh(mesh_path, source_layers, hydraulic_results, quality_results)
                mesh_layer = QgsMeshLayer(mesh_path, 'EPANET 1D results', 'mdal')
                mesh_layer.setCrs(source_layers[PHYSICAL_SECTIONS[0]].sourceCrs())
                if context is not None:
                    context.temporaryLayerStore().addMapLayer(mesh_layer)
                    details = QgsProcessingContext.LayerDetails(mesh_layer.name(), context.project(), 'EPANET results')
                    context.addLayerToLoadOnCompletion(mesh_layer.id(), details)
                    result['OUTPUT_MESH_LAYER'] = mesh_layer.id()
            return result
        except (EpanetConfigurationError, EpanetError, OSError, ValueError) as exc:
            error(feedback, str(exc))

    def _spatial_results(self, parameters, context, sources, lookup, results, quality, size):
        """Copy source geometry and attributes for every result time step."""
        output = {}
        node_fields = self._quality_fields(size) if quality else self._hydraulic_node_fields(size)
        link_fields = self._quality_fields(size) if quality else self._hydraulic_link_fields(size)
        for section, source in sources.items():
            if source is None:
                raise QgsProcessingException('Invalid network layer: ' + section)
            if 'id' not in source.fields().names():
                raise QgsProcessingException('Missing id field in ' + section)
            original = {}
            for feature in source.getFeatures():
                key = str(feature['id']).strip()
                if not key or key in original:
                    raise QgsProcessingException('Missing or duplicate network ID in ' + section + ': ' + key)
                original[key] = feature
            result_fields = node_fields if section in NODE_SECTIONS else link_fields
            fields = QgsFields(source.fields())
            existing = set(fields.names())
            names = []
            for field in result_fields:
                if field.name() == 'id':
                    continue
                name = field.name() if field.name() not in existing else 'result_' + field.name()
                while name in existing:
                    name = 'result_' + name
                copy = QgsField(field)
                copy.setName(name)
                fields.append(copy)
                existing.add(name)
                names.append(field.name())
            key = 'OUTPUT_' + section + '_SPATIAL' + ('_QUALITY' if quality else '')
            args = dict(parameters)
            args.setdefault(key, 'TEMPORARY_OUTPUT')
            sink, output[key] = self.parameterAsSink(args, key, context, fields, source.wkbType(), source.sourceCrs())
            for row in (results.node_rows if section in NODE_SECTIONS else results.link_rows):
                if lookup.get((section in NODE_SECTIONS, str(row[1]))) != section:
                    continue
                feature = original.get(str(row[1]))
                if feature is None:
                    raise QgsProcessingException('Result ID is missing from ' + section + ': ' + str(row[1]))
                spatial = QgsFeature(fields)
                spatial.setGeometry(feature.geometry())
                spatial.setAttributes(feature.attributes() + [row[result_fields.indexFromName(name)] for name in names])
                if not sink.addFeature(spatial):
                    raise QgsProcessingException('Could not write spatial results: ' + section)
        return output

    @staticmethod
    def _hydraulic_node_fields(max_label_len):
        fields = QgsFields()
        fields.append(QgsField("time", QMetaType.Type.QString))
        fields.append(QgsField("id", QMetaType.Type.QString, len=max_label_len))
        fields.append(QgsField("demand", QMetaType.Type.Double))
        fields.append(QgsField("head", QMetaType.Type.Double))
        fields.append(QgsField("pressure", QMetaType.Type.Double))
        return fields

    @staticmethod
    def _hydraulic_link_fields(max_label_len):
        fields = QgsFields()
        fields.append(QgsField("time", QMetaType.Type.QString))
        fields.append(QgsField("id", QMetaType.Type.QString, len=max_label_len))
        fields.append(QgsField("flow", QMetaType.Type.Double))
        fields.append(QgsField("velocity", QMetaType.Type.Double))
        fields.append(QgsField("headloss", QMetaType.Type.Double))
        fields.append(QgsField("status", QMetaType.Type.QString, len=6))
        fields.append(QgsField("setting", QMetaType.Type.Double))
        fields.append(QgsField("energy", QMetaType.Type.Double))
        return fields

    @staticmethod
    def _quality_fields(max_label_len):
        fields = QgsFields()
        fields.append(QgsField("time", QMetaType.Type.QString))
        fields.append(QgsField("id", QMetaType.Type.QString, len=max_label_len))
        fields.append(QgsField("quality", QMetaType.Type.Double))
        return fields
