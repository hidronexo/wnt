"""Output fields and edits shared by both demand algorithms."""

from qgis.PyQt.QtCore import QMetaType
from .base import field_index, qfield, update_layer_fields_and_attributes


ASSIGNMENT_COUNT = 'n_assign'
RESERVED_ASSIGNMENT_FIELDS = frozenset(('source', 'target', ASSIGNMENT_COUNT))


def demand_field_definitions(names):
    return [qfield(name, QMetaType.Type.Double) for name in names] + [qfield(ASSIGNMENT_COUNT, QMetaType.Type.Int)]


def update_demand_nodes(layer, features, field_defs, node_values):
    """Update demand and connection counts in one QGIS edit command."""
    def updates(fields):
        return {
            feature.id(): {field_index(fields, name): value for name, value in node_values(feature).items()}
            for feature in features
        }

    update_layer_fields_and_attributes(layer, field_defs, updates)
    return layer.id()
