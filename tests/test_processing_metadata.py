"""Coverage for Processing algorithm metadata and parameter setup."""

import pytest

pytest.importorskip("qgis")

from qgis.core import QgsProcessingParameterDefinition, QgsUnitTypes
from processing.gui.AlgorithmDialog import AlgorithmDialog

from wnt.wnt_provider import WaterNetworkToolsProvider

from .utilities import get_qgis_app


QGIS_APP = get_qgis_app()


pytestmark = pytest.mark.qgis


def test_inp_dialog_layer_and_advanced_order():
    from wnt.processes.wnt_network_to_epanet import NetworkToEpanetAlgorithm
    from wnt.processes.wnt_network_from_epanet import NetworkFromEpanetAlgorithm
    categories = ('JUNCTIONS', 'RESERVOIRS', 'TANKS', 'PIPES', 'PUMPS', 'VALVES')
    exporter = NetworkToEpanetAlgorithm()
    exporter.initAlgorithm()
    parameters = exporter.parameterDefinitions()
    main = [p.name() for p in parameters if not p.flags() & QgsProcessingParameterDefinition.FlagAdvanced]
    assert main == ['INPUT_' + name for name in categories] + ['WORKFLOW', 'INPUT_EPANET', 'HEADLOSS', 'DURATION', 'OUTPUT']
    advanced = [p for p in parameters if p.flags() & QgsProcessingParameterDefinition.FlagAdvanced]
    assert [p.name() for p in advanced] == [name for _, names in exporter.OPTION_GROUPS for name in names]
    families = [p.description().split(' — ')[0] for p in advanced if ' — ' in p.description()]
    contiguous = [family for index, family in enumerate(families) if index == 0 or family != families[index - 1]]
    assert contiguous == ['Hydraulics', 'Emitters', 'Energy', 'Quality', 'Reactions',
                          'Calculation stability', 'EPANET 2.2', 'Times', 'Report']
    version22 = ['DEMAND_MODEL', 'MINIMUM_PRESSURE', 'REQUIRED_PRESSURE', 'PRESSURE_EXPONENT',
                 'MAXIMUM_HEAD_ERROR', 'MAXIMUM_FLOW_CHANGE']
    assert [p.name() for p in advanced if p.description().startswith('EPANET 2.2 —')] == version22
    for name in version22:
        assert ('EPANET_VERSION', (1,)) in exporter.parameterDefinition(name).metadata()['wnt_enabled_when']
    importer = NetworkFromEpanetAlgorithm()
    importer.initAlgorithm()
    assert [p.name() for p in importer.parameterDefinitions()] == ['INPUT', 'CRS', 'VERSION_MODE'] + [
        'OUTPUT_' + name for name in categories]
    for algorithm, prefix in ((exporter, 'INPUT_'), (importer, 'OUTPUT_')):
        dialog = AlgorithmDialog(algorithm)
        dialog.show()
        QGIS_APP.processEvents()
        wrappers = dialog.mainWidget().wrappers
        for category in categories:
            assert prefix + category in wrappers
            assert not algorithm.parameterDefinition(prefix + category).flags() & QgsProcessingParameterDefinition.FlagAdvanced
            wrapper = wrappers[prefix + category]
            widget = wrapper.wrappedWidget() if hasattr(wrapper, 'wrappedWidget') else wrapper.widget
            assert widget.isVisible()
        dialog.close()
        dialog.deleteLater()


def test_provider_metadata_icon_and_unload():
    provider = WaterNetworkToolsProvider()

    assert provider.id() == "wnt"
    assert provider.name() == "Water Network Tools"
    assert provider.longName() == "Water Network Tools"
    assert provider.icon() is not None
    assert provider.unload() is None


def test_all_algorithms_expose_metadata_and_parameters():
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()

    assert len(provider.algorithms()) == 26

    for algorithm in provider.algorithms():
        clone = algorithm.createInstance()

        assert type(clone) is type(algorithm)
        assert algorithm.name()
        assert algorithm.displayName()
        assert algorithm.group()
        assert algorithm.groupId()
        assert "<p>" in algorithm.shortHelpString()

        clone.initAlgorithm()
        parameters = clone.parameterDefinitions()
        names = [parameter.name() for parameter in parameters]

        assert parameters, clone.name()
        assert len(names) == len(set(names)), clone.name()


def test_network_from_lines_distance_uses_output_crs_units():
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()
    algorithm = next(
        algorithm for algorithm in provider.algorithms()
        if algorithm.name() == "network_from_lines"
    ).createInstance()

    algorithm.initAlgorithm()
    tolerance = algorithm.parameterDefinition(algorithm.TOLERANCE)

    assert tolerance.parentParameterName() == algorithm.CRS
    assert tolerance.defaultUnit() == QgsUnitTypes.DistanceMeters
    assert tolerance.minimum() == 0.001
    assert tolerance.maximum() == 1000.0


def test_split_lines_at_points_distance_uses_selected_crs_units():
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()
    algorithm = next(
        algorithm for algorithm in provider.algorithms()
        if algorithm.name() == "split_lines_at_points"
    ).createInstance()

    algorithm.initAlgorithm()
    tolerance = algorithm.parameterDefinition(algorithm.TOLERANCE)

    assert tolerance.description() == "Tolerance"
    assert tolerance.parentParameterName() == algorithm.CRS
    assert tolerance.defaultUnit() == QgsUnitTypes.DistanceMeters


def test_merge_networks_distance_uses_selected_crs_units():
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()
    algorithm = next(
        algorithm for algorithm in provider.algorithms()
        if algorithm.name() == "merge_networks"
    ).createInstance()

    algorithm.initAlgorithm()
    tolerance = algorithm.parameterDefinition(algorithm.TOLERANCE)

    assert tolerance.parentParameterName() == algorithm.CRS
    assert tolerance.defaultUnit() == QgsUnitTypes.DistanceMeters
    assert tolerance.minimum() == 0.0

@pytest.mark.parametrize(
    "algorithm_name",
    [
        "elevation_from_raster",
        "elevation_from_tin",
        "split_lines_at_points",
        "classify",
        "node_degrees",
        "validate",
    ],
)
def test_update_capable_algorithms_expose_output_mode(algorithm_name):
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()
    algorithm = next(
        algorithm for algorithm in provider.algorithms()
        if algorithm.name() == algorithm_name
    ).createInstance()

    algorithm.initAlgorithm()
    names = [parameter.name() for parameter in algorithm.parameterDefinitions()]

    assert "OUTPUT_MODE" in names

def test_export_group_starts_with_epanet_exports():
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()

    export_names = [
        algorithm.displayName()
        for algorithm in provider.algorithms()
        if algorithm.groupId() == "export"
    ]

    assert export_names[:3] == [
        "Export EPANET model to INP file",
        "Demand to epanet scenario file (.scn)",
        "Pipe properties to EPANET scenario file (.scn)",
    ]


def test_network_from_lines_uses_expected_form_labels():
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()
    algorithm = next(
        algorithm for algorithm in provider.algorithms()
        if algorithm.name() == "network_from_lines"
    ).createInstance()

    algorithm.initAlgorithm()

    assert algorithm.parameterDefinition(algorithm.INCREMENT_NODE).description() == (
        "Node numbering increment"
    )
    assert algorithm.parameterDefinition(algorithm.INCREMENT_LINK).description() == (
        "Link numbering increment"
    )
    assert algorithm.parameterDefinition(algorithm.OUTPUT_NODES).description() == (
        "Network node layer"
    )
    assert algorithm.parameterDefinition(algorithm.OUTPUT_LINES).description() == (
        "Network link layer"
    )


def test_help_code_fragments_are_blue_and_readable():
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()
    algorithms = {algorithm.name(): algorithm for algorithm in provider.algorithms()}

    help_text = algorithms["classify"].shortHelpString()

    assert '<code style="color:#0057b8; font-weight:600;">topology</code>' in help_text
    assert '<code>topology</code>' not in help_text


def test_network_to_epanet_exposes_workflow_controls():
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()
    algorithm = next(
        algorithm for algorithm in provider.algorithms()
        if algorithm.name() == "network_to_epanet"
    ).createInstance()

    algorithm.initAlgorithm()

    assert algorithm.parameterDefinition(algorithm.WORKFLOW).description() == "Output mode"
    assert algorithm.parameterDefinition(algorithm.INPUT_EPANET).description() == (
        "Existing EPANET model file"
    )
    assert algorithm.parameterDefinition(algorithm.EPANET_VERSION).description() == (
        "Hydraulics — EPANET version"
    )
    assert algorithm.parameterDefinition(algorithm.FLOW_UNITS).description() == "Hydraulics — Flow units"
    names = [parameter.name() for parameter in algorithm.parameterDefinitions()]
    assert names[:8] == list(algorithm.INPUTS.values()) + [algorithm.WORKFLOW, algorithm.INPUT_EPANET]
    assert algorithm.parameterDefinition(algorithm.INPUT_EPANET).metadata()[
        "epanet_existing_only"
    ] is True
    for name in (
        algorithm.EPANET_VERSION,
        algorithm.FLOW_UNITS,
        algorithm.HEADLOSS,
        algorithm.DEMAND_MODEL,
        algorithm.DEFAULT_PATTERN,
        algorithm.DEMAND_MULTIPLIER,
        algorithm.PRESSURE_EXPONENT,
    ):
        assert algorithm.parameterDefinition(name).metadata()["epanet_scratch_only"] is True
    for name in (
        algorithm.DEMAND_MODEL,
        algorithm.DEFAULT_PATTERN,
        algorithm.DEMAND_MULTIPLIER,
        algorithm.PRESSURE_EXPONENT,
    ):
        assert (
            algorithm.parameterDefinition(name).flags()
            & QgsProcessingParameterDefinition.FlagAdvanced
        )


def test_network_to_epanet_workflow_enables_only_relevant_parameters():
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()
    algorithm = next(
        algorithm for algorithm in provider.algorithms()
        if algorithm.name() == "network_to_epanet"
    ).createInstance()
    algorithm.initAlgorithm()
    dialog = AlgorithmDialog(algorithm)
    wrappers = dialog.mainWidget().wrappers
    scratch_names = (
        algorithm.EPANET_VERSION,
        algorithm.FLOW_UNITS,
        algorithm.HEADLOSS,
        algorithm.DEMAND_MODEL,
        algorithm.DEFAULT_PATTERN,
        algorithm.DEMAND_MULTIPLIER,
        algorithm.EMITTER_EXPONENT,
        algorithm.VISCOSITY,
        algorithm.DIFFUSIVITY,
        algorithm.SPECIFIC_GRAVITY,
        algorithm.TRIALS,
        algorithm.ACCURACY,
        algorithm.UNBALANCED,
        algorithm.MINIMUM_PRESSURE,
        algorithm.REQUIRED_PRESSURE,
        algorithm.PRESSURE_EXPONENT,
    )

    def is_enabled(name):
        wrapper = wrappers[name]
        widget = getattr(wrapper, "widget", None) or wrapper.wrappedWidget()
        return widget.isEnabled()

    assert is_enabled(algorithm.INPUT_EPANET)
    assert all(not is_enabled(name) for name in scratch_names)

    wrappers[algorithm.WORKFLOW].setValue(algorithm.WORKFLOW_SCRATCH)
    wrappers[algorithm.DEMAND_MODEL].setValue(1)
    wrappers['QUALITY_ANALYSIS'].setValue(1)
    from qgis.core import QgsProcessingContext
    wrappers['DURATION'].setParameterValue('24:00', QgsProcessingContext())
    QGIS_APP.processEvents()

    assert not is_enabled(algorithm.INPUT_EPANET)
    assert all(is_enabled(name) for name in scratch_names)
    dialog.close()


def test_corrected_help_strings_are_exposed():
    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()
    algorithms = {algorithm.name(): algorithm for algorithm in provider.algorithms()}

    assert "Output mode" in algorithms["network_to_epanet"].shortHelpString()
    assert "external <code" in algorithms["network_to_ppno"].shortHelpString()
    assert ".pnc</code>" in algorithms["network_to_ppno"].shortHelpString()
    assert "EPANET demand scenario file" in algorithms["network_to_epanet_demand_scenario"].shortHelpString()
    assert "<code style=\"color:#0057b8; font-weight:600;\">.scn</code>" in algorithms["network_to_epanet_pipe_propierties_scenario"].shortHelpString()
    assert "not generated" in algorithms["hydrant_pairs"].shortHelpString()
    assert algorithms["network_to_epanet"].displayName() == "Export EPANET model to INP file"
    assert algorithms["network_to_xml"].displayName() == "Network to XML"
    assert algorithms["network_from_xml"].displayName() == "Network from XML"
    assert algorithms["network_from_landxml"].displayName() == "Import sewer and drainage network from LandXML"
    assert algorithms["network_from_epanet"].displayName() == "Import EPANET model from INP"
    assert algorithms["network_to_graph"].displayName() == "Network to graph file"


@pytest.mark.parametrize('name', [
    'hydrant_pairs', 'connect_by_distance', 'config_toolkit', 'network_to_graph', 'merge_networks',
])
def test_native_forms_keep_processing_safeguards(name):
    from wnt.processes.base import WntCoreAlgorithm
    from qgis.core import QgsProcessingAlgorithm

    provider = WaterNetworkToolsProvider()
    provider.loadAlgorithms()
    algorithm = next(a for a in provider.algorithms() if a.name() == name)
    assert isinstance(algorithm, WntCoreAlgorithm)
    assert not any(p.metadata().get('widget_wrapper') for p in algorithm.parameterDefinitions())
    assert not any(p.metadata().get('wnt_enabled_when') for p in algorithm.parameterDefinitions())
    assert algorithm.flags() & QgsProcessingAlgorithm.FlagNoThreading
