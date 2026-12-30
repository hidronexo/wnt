"""Generate multipoint scenarios from connected hydrants."""

from qgis.core import (
    QgsProcessing, QgsWkbTypes,
    QgsFeature, QgsFields, QgsGeometry, QgsPointXY, QgsProcessingException,
    QgsProcessingParameterDistance, QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource, QgsProcessingParameterField,
    QgsProcessingParameterNumber, QgsRectangle, QgsSpatialIndex, QgsVariantUtils,
)

from .base import WntCoreAlgorithm, qfield, require_projected_crs
from ..utils.utils_graph import connected_combinations


class HydrantCombinationsAlgorithm(WntCoreAlgorithm):
    def name(self):
        return 'hydrant_combinations'

    def displayName(self):
        return self.tr('Hydrant combinations')

    def group(self):
        return self.tr('Fire')

    def groupId(self):
        return 'fire'

    def createInstance(self):
        return HydrantCombinationsAlgorithm()

    def shortHelpString(self):
        return self.tr('''<p>Creates multipoint combinations of two or more hydrants.</p>
<p>Every hydrant must be reachable within the group by a chain of separations strictly below the maximum. All connected subsets up to the selected size are included.</p>
<p>Missing hydrant types are written as DEFAULT. Unused fields in smaller groups are left empty.</p>''')

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            'INPUT_HYDRANTS', self.tr('Hydrant layer input'), [QgsProcessing.TypeVectorPoint]))
        self.addParameter(QgsProcessingParameterField(
            'FIELD_ID', self.tr('Hydrant ID field'), 'id', 'INPUT_HYDRANTS'))
        self.addParameter(QgsProcessingParameterField(
            'FIELD_TYPE', self.tr('Hydrant type field'), 'h_type', 'INPUT_HYDRANTS',
            optional=True))
        self.addParameter(QgsProcessingParameterDistance(
            'MAX_DISTANCE', self.tr('Maximum hydrant separation'), defaultValue=200,
            parentParameterName='INPUT_HYDRANTS', minValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            'MAX_SIZE', self.tr('Maximum hydrants per combination'), QgsProcessingParameterNumber.Integer,
            defaultValue=2, minValue=2))
        self.addParameter(QgsProcessingParameterFeatureSink(
            'OUTPUT', self.tr('Hydrant combinations layer')))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, 'INPUT_HYDRANTS', context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, 'INPUT_HYDRANTS'))
        crs = source.sourceCrs()
        require_projected_crs(crs, feedback)
        id_field = self.parameterAsString(parameters, 'FIELD_ID', context)
        type_field = self.parameterAsString(parameters, 'FIELD_TYPE', context)
        maximum = self.parameterAsInt(parameters, 'MAX_SIZE', context)
        distance = self.parameterAsDouble(parameters, 'MAX_DISTANCE', context)
        features = {}
        identifiers = set()
        index = QgsSpatialIndex()
        for feature in source.getFeatures():
            if feedback.isCanceled():
                return {}
            raw_id = feature[id_field] if id_field in source.fields().names() else None
            identifier = '' if QgsVariantUtils.isNull(raw_id) else str(raw_id).strip()
            if not identifier or identifier in identifiers:
                raise QgsProcessingException('Missing or duplicate hydrant ID: ' + identifier)
            geometry = feature.geometry()
            if geometry.isEmpty() or geometry.isMultipart():
                raise QgsProcessingException('Expected a single point for hydrant ' + identifier)
            identifiers.add(identifier)
            value = feature[type_field] if type_field in source.fields().names() else None
            hydrant_type = '' if QgsVariantUtils.isNull(value) else str(value).strip()
            features[feature.id()] = (identifier, hydrant_type or 'DEFAULT', geometry.asPoint())
            index.addFeature(feature)

        ordered = sorted(features, key=lambda fid: features[fid][0])
        positions = {fid: position for position, fid in enumerate(ordered)}
        adjacency = [set() for _ in ordered]
        for position, fid in enumerate(ordered):
            if feedback.isCanceled():
                return {}
            point = features[fid][2]
            rectangle = QgsRectangle(point.x() - distance, point.y() - distance,
                                     point.x() + distance, point.y() + distance)
            for candidate in index.intersects(rectangle):
                other = positions[candidate]
                if other > position and point.distance(features[candidate][2]) < distance:
                    adjacency[position].add(other)
                    adjacency[other].add(position)

        fields = QgsFields()
        for slot in range(1, maximum + 1):
            fields.append(qfield(f'id_{slot}'))
            fields.append(qfield(f'h_type_{slot}'))
        sink, output = self.parameterAsSink(
            parameters, 'OUTPUT', context, fields, QgsWkbTypes.MultiPoint, crs)
        for group in connected_combinations(adjacency, maximum, feedback.isCanceled):
            feature = QgsFeature(fields)
            points = []
            values = []
            for position in group:
                identifier, hydrant_type, point = features[ordered[position]]
                points.append(QgsPointXY(point))
                values.extend((identifier, hydrant_type))
            feature.setGeometry(QgsGeometry.fromMultiPointXY(points))
            feature.setAttributes(values + [None] * (len(fields) - len(values)))
            if not sink.addFeature(feature):
                raise QgsProcessingException(self.writeFeatureError(sink, parameters, 'OUTPUT'))
        return {} if feedback.isCanceled() else {'OUTPUT': output}
