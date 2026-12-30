"""Processing regressions for connected hydrants and network geometry."""

import pytest

pytest.importorskip('qgis')
from qgis.core import (QgsFeature, QgsGeometry, QgsProcessingContext, QgsProcessingException,
                       QgsProcessingFeedback, QgsVariantUtils, QgsVectorLayer)
from .utilities import get_qgis_app

QGIS_APP = get_qgis_app()
pytestmark = pytest.mark.qgis


def make_layer(kind, fields, records):
    layer = QgsVectorLayer(kind + '?crs=EPSG:25830&' + fields, 'network', 'memory')
    features = []
    for wkt, values in records:
        feature = QgsFeature(layer.fields())
        feature.setGeometry(QgsGeometry.fromWkt(wkt))
        feature.setAttributes(values)
        features.append(feature)
    assert layer.dataProvider().addFeatures(features)[0]
    return layer


def run(algorithm, parameters, context=None):
    import processing

    algorithm.initAlgorithm()
    return processing.run(algorithm, parameters, context=context)


def test_hydrants_allow_chains_and_keep_disconnected_pairs_separate():
    from wnt.processes.wnt_hydrant_combinations import HydrantCombinationsAlgorithm

    source = make_layer('Point', 'field=id:string&field=h_type:string', [
        ('POINT (0 0)', ['A', 'fire']),
        ('POINT (1 0)', ['B', None]),
        ('POINT (2 0)', ['C', '']),
        ('POINT (20 0)', ['D', 'standard']),
        ('POINT (21 0)', ['E', None]),
        ('POINT (30 0)', ['F', None]),
        ('POINT (31.5 0)', ['G', None]),
    ])
    context = QgsProcessingContext()
    output = run(HydrantCombinationsAlgorithm(), {
        'INPUT_HYDRANTS': source, 'MAX_DISTANCE': 1.5, 'MAX_SIZE': 4,
        'OUTPUT': 'memory:',
    }, context=context)['OUTPUT']
    features = {tuple(p for p in (f['id_1'], f['id_2'], f['id_3'], f['id_4'])
                      if not QgsVariantUtils.isNull(p)): f
                for f in output.getFeatures()}
    assert set(features) == {('A', 'B'), ('B', 'C'), ('A', 'B', 'C'), ('D', 'E')}
    chain = features['A', 'B', 'C']
    assert len(chain.geometry().asMultiPoint()) == 3
    assert (chain['h_type_1'], chain['h_type_2'], chain['h_type_3']) == ('fire', 'DEFAULT', 'DEFAULT')
    assert QgsVariantUtils.isNull(chain['h_type_4'])


def test_parallel_links_group_types_and_reverse_orientation():
    from wnt.processes.wnt_parallel_links import ParallelLinksAlgorithm

    fields = 'field=id:string&field=start:string&field=end:string'
    args = {}
    for category, start, end in [('PIPES', 'A', 'B'), ('PUMPS', 'B', 'A'), ('VALVES', 'A', 'B')]:
        args['INPUT_' + category] = make_layer('LineString', fields, [
            ('LINESTRING (0 0, 1 0)', [category, start, end]),
            ('LINESTRING (0 0, 1 0)', ['loop', 'A', 'A']),
            ('LINESTRING (0 0, 1 0)', ['null', None, 'A']),
        ])
        args['OUTPUT_' + category] = 'memory:'
    output = run(ParallelLinksAlgorithm(), args)
    groups = set()
    for layer in output.values():
        members = {f['id']: f for f in layer.getFeatures()}
        for name in ('loop', 'null'):
            assert members[name]['parallel_count'] == 1
            assert QgsVariantUtils.isNull(members[name]['parallel_id'])
        link = next(f for name, f in members.items() if name not in ('loop', 'null'))
        assert link['parallel_count'] == 3
        groups.add(link['parallel_id'])
    assert len(groups) == 1


def test_validate_flags_geometry_and_topology_without_editing_sources():
    from wnt.processes.wnt_validate import ValidateAlgorithm

    nodes = make_layer('Point', 'field=id:string', [
        ('POINT (0 0)', ['A']), ('POINT (0 0.02)', ['C']), ('POINT (10 0)', ['B']),
    ])
    pipes = make_layer('LineString', 'field=id:string&field=start:string&field=end:string', [
        ('LINESTRING (0 0, 10 0)', ['P1', 'A', 'B']),
        ('LINESTRING (10 0.01, 0 0.01)', ['P2', 'B', 'A']),
        ('LINESTRING (0 0, 0.02 0, 1 1, 0 1, 1 0)', ['P3', 'A', 'C']),
        ('LINESTRING (5 -1, 5 1)', ['P4', 'B', 'C']),
    ])
    out = run(ValidateAlgorithm(), {
        'INPUT_JUNCTIONS': nodes, 'INPUT_PIPES': pipes, 'GEOMETRY_TOLERANCE': 0.03,
        'OUTPUT_JUNCTIONS': 'memory:', 'OUTPUT_PIPES': 'memory:',
    })
    node_issues = {f['id']: f['issues'] for f in out['OUTPUT_JUNCTIONS'].getFeatures()}
    pipe_issues = {f['id']: f['issues'] for f in out['OUTPUT_PIPES'].getFeatures()}
    assert 'Overlapping nodes' in node_issues['A']
    assert 'Overlapping nodes' not in node_issues['B']
    assert all('Parallel links' in pipe_issues[key] and 'Overlapping pipes' in pipe_issues[key]
               for key in ('P1', 'P2'))
    assert 'Anomalous line geometry' in pipe_issues['P3']
    assert 'Overlapping pipes' not in pipe_issues['P4']
    assert 'issues' not in nodes.fields().names()
    assert 'issues' not in pipes.fields().names()


def test_create_network_labels_parallel_links_on_request():
    from wnt.processes.wnt_network_from_lines import NetworkFromLinesAlgorithm

    source = make_layer('LineString', 'field=name:string', [
        ('LINESTRING (0 0, 5 1, 10 0)', ['one']),
        ('LINESTRING (10 0, 5 -1, 0 0)', ['two']),
    ])
    args = {'INPUT': source, 'CRS': 'EPSG:25830', 'ADD_PARALLEL_LINKS': True}
    for category in ('JUNCTIONS', 'RESERVOIRS', 'TANKS', 'PIPES', 'PUMPS', 'VALVES'):
        args['OUTPUT_' + category] = 'memory:'
    pipes = run(NetworkFromLinesAlgorithm(), args)['OUTPUT_PIPES']
    members = list(pipes.getFeatures())
    assert len(members) == 2
    assert all(f['parallel_count'] == 2 for f in members)
    assert len({f['parallel_id'] for f in members}) == 1



@pytest.mark.parametrize('kind', ['demands', 'properties'])
def test_scenario_source_alias_works_in_processing(kind, tmp_path):
    from wnt.processes.wnt_demand_to_epanet_scenario import DemandToEpanetScenarioAlgorithm
    from wnt.processes.wnt_pipe_properties_to_epanet_scenario import PipePropertiesToEpanetScenarioAlgorithm

    if kind == 'demands':
        cls = DemandToEpanetScenarioAlgorithm
        legacy, current = 'INPUT_NODES', 'INPUT_JUNCTIONS'
        source = make_layer('Point', 'field=id:string&field=demand:double', [('POINT (0 0)', ['A', 1])])
        parameters = {'FIELD_DEMAND': ['demand']}
    else:
        cls = PipePropertiesToEpanetScenarioAlgorithm
        legacy, current = 'INPUT_LINES', 'INPUT_PIPES'
        source = make_layer('LineString', 'field=id:string&field=diameter:double&field=roughness:double',
                            [('LINESTRING (0 0, 1 0)', ['P', 100, 120])])
        parameters = {'FIELD_DIAMETER': 'diameter', 'FIELD_ROUGHNESS': 'roughness'}
    old, new = tmp_path / 'old.scn', tmp_path / 'new.scn'
    run(cls(), {**parameters, legacy: source, 'OUTPUT': str(old)})
    run(cls(), {**parameters, current: source, 'OUTPUT': str(new)})
    assert old.read_bytes() == new.read_bytes()
    with pytest.raises(QgsProcessingException, match='Conflicting current and legacy'):
        run(cls(), {**parameters, legacy: source, current: 'different', 'OUTPUT': str(new)})
