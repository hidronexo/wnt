"""Update demand assignments after editing connection lines."""

from collections import Counter

from qgis.core import (QgsFields, QgsGeometry, QgsPointXY,
                       QgsProcessing,
                       QgsProcessingParameterEnum,
                       QgsProcessingParameterFeatureSink,
                       QgsProcessingParameterFeatureSource,
                       QgsWkbTypes)
from .base import (WntProcessingAlgorithm, missing_fields, numeric_value,
                   require_projected_crs)
from .base import OUTPUT_MODE_NEW, OUTPUT_MODE_OPTIONS, OUTPUT_MODE_UPDATE, feature_copy
from .demand_outputs import ASSIGNMENT_COUNT, RESERVED_ASSIGNMENT_FIELDS, demand_field_definitions, update_demand_nodes
from .messages import crs as log_crs
from .messages import error, finish, info, start

POS_TOLERANCE = 1e-4

class UpdateAssignmentAlgorithm(WntProcessingAlgorithm):
    """
    Update demands.
    """

    # DEFINE CONSTANTS
    INPUT_SOURCE = 'INPUT_SOURCE'
    INPUT_TARGET = 'INPUT_TARGET'
    INPUT_ASSIGNMENTS = 'INPUT_ASSIGNMENTS'
    OUTPUT_MODE = 'OUTPUT_MODE'
    OUTPUT_TARGETS = 'OUTPUT_TARGETS'
    OUTPUT_ASSIGNMENTS = 'OUTPUT_ASSIGNMENTS'


    def createInstance(self):
        """
        Create a instance and return a new copy of algorithm.
        """
        return UpdateAssignmentAlgorithm()

    def name(self):
        """
        Returns the unique algorithm name, used for identifying the algorithm.
        """
        return 'update_assignment'

    def displayName(self):
        """
        Returns the translated algorithm name.
        """
        return self.tr('Update assignment')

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
        return self.tr('''<p>Updates demand assignments after editing assignment lines.</p>
<ul>
<li>Recalculates demand values in the target node layer.</li>
<li>Move, delete or add connection lines to recalculate node demand.</li>
<li>New and moved endpoints must match a source geometry and a target node.</li>
</ul>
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
                types=[QgsProcessing.TypeVectorAnyGeometry]
                )
            )
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_TARGET,
                self.tr('Target junctions layer (JUNCTIONS)'),
                types=[QgsProcessing.TypeVectorPoint]
                )
            )
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_ASSIGNMENTS,
                self.tr('Edited assignment layer'),
                types=[QgsProcessing.TypeVectorLine]
                )
            )

        self.addParameter(QgsProcessingParameterEnum(
            self.OUTPUT_MODE, self.tr('Output mode'),
            options=[self.tr(option) for option in OUTPUT_MODE_OPTIONS], defaultValue=OUTPUT_MODE_NEW,
        ))

        # ADD FEATURE SINKS
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT_TARGETS,
                self.tr('Updated target layer'),
                optional=True, createByDefault=True
                )
            )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT_ASSIGNMENTS,
                self.tr('Updated assignment layer')
                )
            )


    def processAlgorithm(self, parameters, context, feedback):
        """
        RUN PROCESS
        """
        # INPUT
        slayer = self.parameterAsSource(parameters, self.INPUT_SOURCE, context)
        tlayer = self.parameterAsSource(parameters, self.INPUT_TARGET, context)
        alayer = self.parameterAsSource(parameters, self.INPUT_ASSIGNMENTS, context)
        update = self.OUTPUT_MODE in parameters and self.parameterAsEnum(
            parameters, self.OUTPUT_MODE, context
        ) == OUTPUT_MODE_UPDATE
        target_layer = self.parameterAsVectorLayer(parameters, self.INPUT_TARGET, context) if update else None
        if update and target_layer is None:
            error(feedback, "Select a writable input junction layer to update")

        # CHECK CRS
        crs = slayer.sourceCrs()
        if crs == tlayer.sourceCrs() == alayer.sourceCrs():
            require_projected_crs(crs, feedback)

            # SEND INFORMATION TO THE USER
            start(feedback, self.displayName())
            log_crs(feedback, crs)
        else:
            error(feedback, "Layers have different CRS")

        assignment_missing = missing_fields(alayer, ['source', 'target'])
        if assignment_missing:
            error(feedback, "Assignment layer is missing required fields: " + ", ".join(assignment_missing))
        source_missing = missing_fields(slayer, ['id'])
        if source_missing:
            error(feedback, "Source layer is missing required fields: " + ", ".join(source_missing))
        target_missing = missing_fields(tlayer, ['id'])
        if target_missing:
            error(feedback, "Target layer is missing required fields: " + ", ".join(target_missing))

        assignment_source_fields = alayer.fields()
        field_names = [name for name in assignment_source_fields.names()
                       if name.casefold() not in RESERVED_ASSIGNMENT_FIELDS]
        if not field_names:
            error(feedback, "Assignment layer must contain at least one demand field")
        source_missing = missing_fields(slayer, field_names)
        if source_missing:
            error(feedback, "Source layer is missing required fields: " + ", ".join(source_missing))

        field_defs = demand_field_definitions(field_names)
        assignment_fields = QgsFields(assignment_source_fields)
        if ASSIGNMENT_COUNT not in assignment_source_fields.names():
            assignment_fields.append(field_defs[-1])
        target_source_fields = tlayer.fields()
        target_fields = QgsFields(target_source_fields)
        for field in field_defs:
            if field.name() not in target_source_fields.names():
                target_fields.append(field)

        def assignment_endpoints(feature):
            geometry = feature.geometry()
            try:
                polyline = geometry.asPolyline()
            except (AttributeError, TypeError):
                polyline = []
            if len(polyline) < 2:
                try:
                    multi = geometry.asMultiPolyline()
                except (AttributeError, TypeError):
                    multi = []
                if len(multi) == 1 and len(multi[0]) >= 2:
                    polyline = multi[0]
            if len(polyline) < 2:
                raise ValueError("Assignment geometry must be a LineString with at least two vertices")
            return polyline[0], polyline[-1]

        sources = {}
        source_demands = {}
        for feature in slayer.getFeatures():
            source_id = str(feature["id"])
            if source_id in sources:
                error(feedback, f"Source layer contains duplicate ids: {source_id}")
            sources[source_id] = feature.geometry()
            for name in field_names:
                try:
                    source_demands[(source_id, name)] = numeric_value(feature[name], name)
                except ValueError as exc:
                    error(feedback, str(exc))

        targets = {}
        values = {}
        target_features = list(tlayer.getFeatures())
        for feature in target_features:
            target_id = str(feature["id"])
            if target_id in targets:
                error(feedback, f"Target layer contains duplicate ids: {target_id}")
            targets[target_id] = feature.geometry()
            for name in field_names:
                values[(target_id, name)] = 0.0

        def matches(geometry, endpoint):
            if isinstance(geometry, QgsGeometry):
                return not geometry.isEmpty() and geometry.distance(
                    QgsGeometry.fromPointXY(QgsPointXY(endpoint))
                ) <= POS_TOLERANCE
            return endpoint.distance(geometry.asPoint()) <= POS_TOLERANCE

        def resolve_endpoint(geometry_by_id, endpoint, preferred):
            if preferred in geometry_by_id and matches(geometry_by_id[preferred], endpoint):
                return preferred
            candidates = [key for key, geometry in geometry_by_id.items() if matches(geometry, endpoint)]
            if len(candidates) == 1:
                return candidates[0]
            return None

        assignments = []
        assigned_pairs = set()
        connections_per_source = Counter()
        updated = 0
        for feature in alayer.getFeatures():
            if feedback.isCanceled():
                return {}
            try:
                start_point, end_point = assignment_endpoints(feature)
            except ValueError as exc:
                error(feedback, str(exc))
            old_source, old_target = str(feature["source"]), str(feature["target"])
            source_id = resolve_endpoint(sources, start_point, old_source)
            if source_id is None:
                error(feedback, f"Source point misplaced: {old_source}")
            target_id = resolve_endpoint(targets, end_point, old_target)
            if target_id is None:
                error(feedback, f"Misassignment. Source: {source_id} target: {old_target}")
            pair = (source_id, target_id)
            if pair in assigned_pairs:
                error(feedback, f"Duplicate assignment: {source_id} to {target_id}")
            assigned_pairs.add(pair)
            connections_per_source[source_id] += 1
            updated += (source_id, target_id) != (old_source, old_target)
            assignments.append((feature, source_id, target_id))
        info(feedback, "Updated targets", updated)
        assign_sink, assign_id = self.parameterAsSink(
            parameters, self.OUTPUT_ASSIGNMENTS, context, assignment_fields, QgsWkbTypes.LineString, crs,
        )
        incoming = Counter()
        for feature, source_id, target_id in assignments:
            if feedback.isCanceled():
                return {}
            shares = {
                name: source_demands[(source_id, name)] / connections_per_source[source_id]
                for name in field_names
            }
            for name, amount in shares.items():
                values[(target_id, name)] += amount
            incoming[target_id] += 1
            attrs = {**shares, "source": source_id, "target": target_id,
                     ASSIGNMENT_COUNT: connections_per_source[source_id]}
            assign_sink.addFeature(feature_copy(feature, assignment_fields, attrs))

        def node_values(feature):
            target_id = str(feature['id'])
            return {**{name: values[(target_id, name)] for name in field_names},
                    ASSIGNMENT_COUNT: incoming[target_id]}

        if feedback.isCanceled():
            return {}
        if update:
            try:
                target_layer_id = update_demand_nodes(target_layer, target_features, field_defs, node_values)
            except RuntimeError as exc:
                error(feedback, str(exc))
        else:
            target_sink, target_layer_id = self.parameterAsSink(
                parameters, self.OUTPUT_TARGETS, context, target_fields, QgsWkbTypes.Point, crs,
            )
            for feature in target_features:
                if feedback.isCanceled():
                    return {}
                target_sink.addFeature(feature_copy(feature, target_fields, node_values(feature)))

        # SHOW PROGRESS
        feedback.setProgress(100)

        # SHOW PROGRESS
        info(feedback, "Source features", slayer.featureCount())
        info(feedback, "Target features", tlayer.featureCount())
        info(feedback, "Assignment features", alayer.featureCount())
        finish(feedback)

        # PROCESS CANCELED
        if feedback.isCanceled():
            return {}

        # OUTPUT
        return {self.OUTPUT_ASSIGNMENTS: assign_id, self.OUTPUT_TARGETS: target_layer_id}
