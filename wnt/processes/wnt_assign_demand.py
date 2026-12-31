"""Assign demand sources to target network nodes."""

from collections import Counter

from qgis.PyQt.QtCore import QMetaType
from qgis.core import (Qgis,
                       QgsFeature,
                       QgsField,
                       QgsFields,
                       QgsGeometry,
                       QgsLineString,
                       QgsPoint,
                       QgsProcessingParameterDistance,
                       QgsProcessingParameterEnum,
                       QgsProcessingParameterFeatureSink,
                       QgsProcessingParameterFeatureSource,
                       QgsProcessingParameterField,
                       QgsProcessingParameterNumber,
                       QgsSpatialIndex)
from .base import (WntProcessingAlgorithm, missing_fields, numeric_value,
                   require_projected_crs, set_progress)
from .base import OUTPUT_MODE_NEW, OUTPUT_MODE_OPTIONS, OUTPUT_MODE_UPDATE
from .demand_outputs import ASSIGNMENT_COUNT, RESERVED_ASSIGNMENT_FIELDS, demand_field_definitions, update_demand_nodes
from .category_styles import style_category_output
from .messages import crs as log_crs
from .messages import error, finish, info, start, warning

class AssignDemandAlgorithm(WntProcessingAlgorithm):
    """
    Assignate demands.
    """

    # DEFINE CONSTANTS
    INPUT_SOURCE = 'INPUT_SOURCE'
    FIELDS_SOURCE = 'FIELDS_SOURCE'
    INPUT_TARGET = 'INPUT_TARGET'
    MAX_ASSIGNMENTS = 'MAX_ASSIGNMENTS'
    MAX_DISTANCE = 'MAX_DISTANCE'
    OUTPUT_ASSIGNMENTS = 'OUTPUT_ASSIGNMENTS'
    OUTPUT_MODE = 'OUTPUT_MODE'
    OUTPUT_NODES = 'OUTPUT_NODES'


    def createInstance(self):
        """
        Create a instance and return a new copy of algorithm.
        """
        return AssignDemandAlgorithm()

    def name(self):
        """
        Returns the unique algorithm name, used for identifying the algorithm.
        """
        return 'assign_demand'

    def displayName(self):
        """
        Returns the translated algorithm name.
        """
        return self.tr('Assign demand')

    def group(self):
        """
        Returns the name of the group this algorithm belongs to.
        """
        return self.tr('Demand')

    def groupId(self):
        """
        Returns the unique ID of the group this algorithm belongs to.
        """
        return 'demand'

    def shortHelpString(self):
        """
        Returns a localised short help string for the algorithm.
        """
        return self.tr('''<p>Assigns demand from a <b>source layer</b> to a <b>target node layer</b> using the nearest target feature.</p>
<ul>
<li>Sources may be points, lines or polygons. Both layers must contain a unique <code>id</code> field.</li>
<li>Demand is split equally across selected destinations and accumulated in the target layer.</li>
<li>The output assignment layer stores the connection lines between source and target features.</li>
</ul>
<p>Use <b>Update assignment</b> after editing assignment lines.</p>
        ''')

    def initAlgorithm(self, config=None):
        """
        Define the inputs and outputs of the algorithm.
        """

        # INPUT
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_SOURCE,
                self.tr('Source layer'),
                types=[Qgis.ProcessingSourceType.VectorAnyGeometry]
                )
            )
        self.addParameter(
            QgsProcessingParameterField(
                self.FIELDS_SOURCE,
                self.tr('Source demand fields'),
                None,
                self.INPUT_SOURCE,
                type=Qgis.ProcessingFieldParameterDataType.Numeric,
                allowMultiple=True
                )
            )
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_TARGET,
                self.tr('Target junctions layer (JUNCTIONS)'),
                types=[Qgis.ProcessingSourceType.VectorPoint]
                )
            )

        self.addParameter(QgsProcessingParameterNumber(
            self.MAX_ASSIGNMENTS, self.tr('Maximum assignments per source'),
            type=Qgis.ProcessingNumberParameterType.Integer, defaultValue=1, minValue=1,
        ))
        self.addParameter(QgsProcessingParameterDistance(
            self.MAX_DISTANCE, self.tr('Maximum connection distance (0 = unlimited)'),
            defaultValue=0.0, parentParameterName=self.INPUT_SOURCE, minValue=0.0,
        ))

        self.addParameter(QgsProcessingParameterEnum(
            self.OUTPUT_MODE, self.tr('Output mode'),
            options=[self.tr(option) for option in OUTPUT_MODE_OPTIONS], defaultValue=OUTPUT_MODE_NEW,
        ))

        # ADD PAIRS FEATURE SINK
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT_ASSIGNMENTS,
                self.tr('Assignment layer')
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT_NODES,
                self.tr('Network junction layer where demands connect'),
                optional=True, createByDefault=True
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        """
        RUN PROCESS
        """
        # INPUT
        slayer = self.parameterAsSource(parameters, self.INPUT_SOURCE, context)
        sfields = list(self.parameterAsFields(parameters, self.FIELDS_SOURCE, context) or [])
        tlayer = self.parameterAsSource(parameters, self.INPUT_TARGET, context)
        update = self.OUTPUT_MODE in parameters and self.parameterAsEnum(
            parameters, self.OUTPUT_MODE, context
        ) == OUTPUT_MODE_UPDATE
        target_layer = self.parameterAsVectorLayer(parameters, self.INPUT_TARGET, context) if update else None
        if update and target_layer is None:
            error(feedback, "Select a writable input junction layer to update")

        max_distance = self.parameterAsDouble(parameters, self.MAX_DISTANCE, context) if self.MAX_DISTANCE in parameters else 0
        if max_distance < 0:
            error(feedback, "Maximum connection distance must be zero or greater")

        max_assignments = self.parameterAsInt(parameters, self.MAX_ASSIGNMENTS, context) if self.MAX_ASSIGNMENTS in parameters else 1
        if max_assignments < 1:
            error(feedback, "Maximum assignments per source must be at least one")

        # CHECK CRS
        crs = slayer.sourceCrs()
        if crs != tlayer.sourceCrs():
            error(feedback, "Layers have different CRS")
        require_projected_crs(crs, feedback)

        if not sfields:
            error(feedback, "At least one source demand field is required")

        if any(name.casefold() in RESERVED_ASSIGNMENT_FIELDS for name in sfields):
            error(feedback, "Demand field names cannot be source, target or n_assign")
        source_missing = missing_fields(slayer, ['id', *sfields])
        if source_missing:
            error(feedback, "Source layer is missing required fields: " + ", ".join(source_missing))
        target_missing = missing_fields(tlayer, ['id'])
        if target_missing:
            error(feedback, "Target layer is missing required fields: " + ", ".join(target_missing))

        # SEND INFORMATION TO THE USER
        start(feedback, self.displayName())
        log_crs(feedback, crs)

        # OUTPUT LAYERS DEFINITION
        fields = QgsFields()
        fields.append(QgsField('source', QMetaType.Type.QString))
        fields.append(QgsField('target', QMetaType.Type.QString))
        field_defs = demand_field_definitions(sfields)
        for field in field_defs:
            fields.append(field)

        (assignment_sink, assignment_id) = self.parameterAsSink(
            parameters,
            self.OUTPUT_ASSIGNMENTS,
            context,
            fields,
            Qgis.WkbType.LineString,
            crs
        )

        tfields = tlayer.fields()
        node_fields = QgsFields(tfields)
        existing_node_fields = set(tfields.names())
        for field in field_defs:
            if field.name() not in existing_node_fields:
                node_fields.append(field)

        # FETCH FIELD INDICES
        t_id_idx = tlayer.fields().lookupField('id')
        s_id_idx = slayer.fields().lookupField('id')
        s_field_indices = {field: slayer.fields().lookupField(field) for field in sfields}

        def source_value(feature, field):
            value = feature.attributes()[s_field_indices[field]]
            try:
                return numeric_value(value, field)
            except ValueError as exc:
                error(feedback, str(exc))
                return None

        # SPATIAL INDEX FOR TARGET LAYER
        feedback.pushInfo("Building spatial index for target layer...")
        t_index = QgsSpatialIndex(tlayer.getFeatures(), flags=QgsSpatialIndex.Flag.FlagStoreFeatureGeometries)

        # MAP FOR TARGET FEATURES (to avoid re-fetching)
        t_features = {f.id(): f for f in tlayer.getFeatures()}
        target_ids = [feature.attributes()[t_id_idx] for feature in t_features.values()]
        seen_ids = set()
        duplicate_ids = set()
        for target_id in target_ids:
            if target_id in seen_ids:
                duplicate_ids.add(target_id)
            seen_ids.add(target_id)
        duplicate_ids = sorted(duplicate_ids, key=str)
        if duplicate_ids:
            error(feedback, "Target layer contains duplicate ids: " + ", ".join(map(str, duplicate_ids)))

        # ASSIGN, ACCUMULATE AND WRITE ASSIGNMENT LAYER
        values = {} # key: (target_id, field_name)
        for tfeature in t_features.values():
            t_id = tfeature.attributes()[t_id_idx]
            for field in sfields:
                values[(t_id, field)] = 0.0

        assignment_features = []
        unconnected = []
        seen_sources = set()
        incoming = Counter()
        total_s = slayer.featureCount()
        for cnt, sfeature in enumerate(slayer.getFeatures(), start=1):
            if feedback.isCanceled():
                return {}

            s_geom = sfeature.geometry()
            s_id = sfeature.attributes()[s_id_idx]
            if s_id in seen_sources:
                error(feedback, f"Source layer contains duplicate ids: {s_id}")
            seen_sources.add(s_id)

            if isinstance(s_geom, QgsGeometry):
                nearest_ids = [] if s_geom.isEmpty() else t_index.nearestNeighbor(s_geom, max_assignments, max_distance)
            else:
                nearest_ids = t_index.nearestNeighbor(s_geom.asPoint(), max_assignments)
            if not nearest_ids:
                unconnected.append(str(s_id))
                set_progress(feedback, 0, 50, cnt, total_s)
                continue

            candidates = [t_features[fid] for fid in nearest_ids]
            if isinstance(s_geom, QgsGeometry):
                candidates.sort(key=lambda feature: (
                    s_geom.distance(feature.geometry()), str(feature.attributes()[t_id_idx]),
                ))
            selected = candidates[:max_assignments]
            demand = [source_value(sfeature, field) / len(selected) for field in sfields]
            for target in selected:
                target_id = target.attributes()[t_id_idx]
                target_geometry = target.geometry()
                if not isinstance(s_geom, QgsGeometry):
                    source_point = s_geom.asPoint()
                elif s_geom.intersects(target_geometry):
                    source_point = target_geometry.asPoint()
                else:
                    source_point = s_geom.nearestPoint(target_geometry).asPoint()
                feature = QgsFeature(fields)
                feature.setGeometry(QgsLineString([QgsPoint(source_point), QgsPoint(target_geometry.asPoint())]))
                feature.setAttributes([s_id, target_id, *demand, len(selected)])
                incoming[target_id] += 1
                assignment_features.append(feature)
                for field, amount in zip(sfields, demand):
                    values[(target_id, field)] += amount

            if len(assignment_features) >= 200:
                assignment_sink.addFeatures(assignment_features)
                assignment_features = []

            # SHOW PROGRESS
            if cnt % 100 == 0 or cnt == total_s:
                set_progress(feedback, 0, 50, cnt, total_s)

        if assignment_features:
            assignment_sink.addFeatures(assignment_features)

        def node_values(feature):
            target_id = feature.attributes()[t_id_idx]
            return {**{field: values[(target_id, field)] for field in sfields},
                    ASSIGNMENT_COUNT: incoming[target_id]}

        if feedback.isCanceled():
            return {}
        total_t = tlayer.featureCount()
        if update:
            try:
                node_id = update_demand_nodes(target_layer, t_features.values(), field_defs, node_values)
            except RuntimeError as exc:
                error(feedback, str(exc))
        else:
            node_sink, node_id = self.parameterAsSink(
                parameters, self.OUTPUT_NODES, context, node_fields, Qgis.WkbType.Point, crs,
            )
            node_features = []
            for cnt, tfeature in enumerate(t_features.values(), start=1):
                if feedback.isCanceled():
                    return {}
                attr = list(tfeature.attributes())
                attr.extend([None] * (len(node_fields) - len(attr)))
                for name, value in node_values(tfeature).items():
                    attr[node_fields.lookupField(name)] = value
                feature = QgsFeature(node_fields)
                feature.setGeometry(tfeature.geometry())
                feature.setAttributes(attr)
                node_features.append(feature)
                if len(node_features) >= 200:
                    node_sink.addFeatures(node_features)
                    node_features = []
                if cnt % 100 == 0 or cnt == total_t:
                    set_progress(feedback, 50, 100, cnt, total_t)
            if node_features:
                node_sink.addFeatures(node_features)

        # SHOW PROGRESS
        info(feedback, "Source features", total_s)
        info(feedback, "Target features", total_t)
        if unconnected:
            warning(feedback, "Unconnected sources: " + ", ".join(unconnected))
        nncnt = sum(1 for value in values.values() if abs(value) > 0)
        info(feedback, "Non-zero assignments", nncnt)
        finish(feedback)

        # OUTPUT
        del assignment_sink
        style_category_output(context, assignment_id, 'ASSIGNMENTS')
        return {self.OUTPUT_ASSIGNMENTS: assignment_id, self.OUTPUT_NODES: node_id}
