"""Combine EPANET categories into two temporal spatial result layers."""

import json
from qgis.PyQt.QtCore import QDateTime, QMetaType, Qt
from qgis.core import (Qgis, QgsFeature, QgsField, QgsFields, QgsProcessingException,
                       QgsProcessingUtils)
from ..utils.utils_epanet_model import NODE_SECTIONS, PHYSICAL_SECTIONS


def result_seconds(value):
    parts = str(value).split(':')
    if len(parts) != 3:
        raise QgsProcessingException('Invalid EPANET result time: ' + str(value))
    try:
        hours, minutes, seconds = (int(part) for part in parts)
    except ValueError as exc:
        raise QgsProcessingException('Invalid EPANET result time: ' + str(value)) from exc
    if hours < 0 or not 0 <= minutes < 60 or not 0 <= seconds < 60:
        raise QgsProcessingException('Invalid EPANET result time: ' + str(value))
    return hours * 3600 + minutes * 60 + seconds


def _source_index(sources):
    indexed = {}
    crs = None
    for section in PHYSICAL_SECTIONS:
        source = sources[section]
        if source is None or 'id' not in source.fields().names():
            raise QgsProcessingException('Missing network ID field in ' + section)
        if crs is None:
            crs = source.sourceCrs()
        elif crs != source.sourceCrs():
            raise QgsProcessingException('Network layers must use the same CRS')
        point = section in NODE_SECTIONS
        for feature in source.getFeatures():
            key = str(feature['id']).strip()
            identity = (point, key)
            if not key or identity in indexed:
                raise QgsProcessingException('Missing or duplicate network ID: ' + key)
            indexed[identity] = (section, feature, source.fields())
    return indexed, crs


def _fields(sources, point):
    fields = QgsFields()
    for name in ('id', 'category', 'time'):
        fields.append(QgsField(name, QMetaType.Type.QString))
    fields.append(QgsField('result_time', QMetaType.Type.QDateTime))
    for name in ('demand', 'head', 'pressure', 'flow', 'velocity', 'headloss',
                 'setting', 'energy', 'quality'):
        fields.append(QgsField(name, QMetaType.Type.Double))
    fields.append(QgsField('status', QMetaType.Type.QString))
    fields.append(QgsField('model_attributes', QMetaType.Type.QString))
    return fields


def write_two_result_layers(algorithm, parameters, context, sources, lookup,
                            hydraulic, quality):
    """Produce one point and one line feature per ID and simulation instant."""
    indexed, crs = _source_index(sources)
    records = {}
    for result, is_quality in ((hydraulic, False), (quality, True)):
        if result is None:
            continue
        for point, rows in ((True, result.node_rows), (False, result.link_rows)):
            for row in rows:
                key = str(row[1])
                section = lookup.get((point, key))
                source = indexed.get((point, key))
                if section is None or source is None or source[0] != section:
                    raise QgsProcessingException('Result ID is missing from the matching network layer: ' + key)
                seconds = result_seconds(row[0])
                identity = (point, key, seconds)
                values = records.setdefault(identity, {'category': section, 'time': str(row[0])})
                names = ('quality',) if is_quality else (
                    ('demand', 'head', 'pressure') if point else
                    ('flow', 'velocity', 'headloss', 'status', 'setting', 'energy'))
                if any(name in values for name in names):
                    raise QgsProcessingException('Duplicate EPANET result: ' + key + ' at ' + str(row[0]))
                values.update(zip(names, row[2:]))
    fields = _fields(sources, True)
    outputs = {}
    for point, name in ((True, 'OUTPUT_RESULT_NODES'), (False, 'OUTPUT_RESULT_LINKS')):
        args = dict(parameters)
        args.setdefault(name, 'TEMPORARY_OUTPUT')
        sink, destination = algorithm.parameterAsSink(
            args, name, context, fields, Qgis.WkbType.Point if point else Qgis.WkbType.LineString, crs)
        outputs[name] = destination
        for identity in sorted(records):
            is_node, key, seconds = identity
            if is_node != point:
                continue
            values = records[identity]
            section, original, source_fields = indexed[(point, key)]
            feature = QgsFeature(fields)
            feature.setGeometry(original.geometry())
            attributes = {field.name(): original[field.name()] for field in source_fields}
            feature.setAttributes([
                key, section, values['time'],
                QDateTime.fromString('2000-01-01T00:00:00', Qt.DateFormat.ISODate).addSecs(seconds),
                *[values.get(field) for field in ('demand', 'head', 'pressure', 'flow',
                   'velocity', 'headloss', 'setting', 'energy', 'quality', 'status')],
                json.dumps(attributes, ensure_ascii=False, default=str),
            ])
            if not sink.addFeature(feature):
                raise QgsProcessingException('Could not write result: ' + key)
        del sink
        if context is not None:
            layer = QgsProcessingUtils.mapLayerFromString(destination, context)
            if layer is not None:
                temporal = layer.temporalProperties()
                temporal.setIsActive(True)
                temporal.setMode(Qgis.VectorTemporalMode.FeatureDateTimeInstantFromField)
                temporal.setStartField('result_time')
    return outputs
