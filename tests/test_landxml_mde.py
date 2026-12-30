"""Regression tests for the LandXML contracts and shared DEM sampling."""

import xml.etree.ElementTree as ET

import pytest

pytest.importorskip("qgis")

from qgis.core import (QgsFeature, QgsGeometry, QgsProcessingContext, QgsProcessingException,
                       QgsProcessingFeedback, QgsRasterLayer, QgsVectorLayer)
from .utilities import get_qgis_app

QGIS_APP = get_qgis_app()
pytestmark = pytest.mark.qgis
NS = {"lx": "http://www.landxml.org/schema/LandXML-1.2"}


def _run(algorithm, parameters, context=None, feedback=None):
    import processing

    algorithm.initAlgorithm()
    return processing.run(algorithm, parameters, context=context, feedback=feedback)


def _layer(kind, crs, fields, records):
    layer = QgsVectorLayer(f"{kind}?crs={crs}&{fields}", "test", "memory")
    features = []
    for wkt, attributes in records:
        feature = QgsFeature(layer.fields())
        feature.setGeometry(QgsGeometry.fromWkt(wkt))
        feature.setAttributes(attributes)
        features.append(feature)
    assert layer.dataProvider().addFeatures(features)[0]
    return layer


def _write_sewer_sample(path):
    def network(name, kind):
        return f'''
        <PipeNetwork name="{name}" {f'pipeNetType="{kind}"' if kind else ""}>
          <Structs>
            <Struct name="{name}A" elevSump="1">
              <Center>10 20</Center><Connection/>
              <Invert refPipe="{name}P" elev="1.5" flowDir="out"/>
            </Struct>
            <Struct name="{name}B" elevSump="2">
              <Center>11 21</Center><OutletStruct/>
              <Invert refPipe="{name}P" elev="2.5" flowDir="in"/>
            </Struct>
          </Structs>
          <Pipes>
            <Pipe name="{name}P" refStart="{name}A" refEnd="{name}B" length="12">
              <CircPipe diameter="5" material="PVC" mannings="0.015"/>
            </Pipe>
          </Pipes>
        </PipeNetwork>'''

    units = 'areaUnit="squareMeter" linearUnit="meter" volumeUnit="cubicMeter" temperatureUnit="celsius" pressureUnit="HPA" diameterUnit="millimeter"'
    path.write_text(f'''<LandXML xmlns="{NS["lx"]}" version="1.2" date="2026-12-30" time="12:00:00Z">
    <Units><Metric {units}/></Units><CoordinateSystem epsgCode="25830"/>
    <PipeNetworks>{network("Storm", "storm")}{network("Sewer", "sanitary")}{network("Other", "other")}{network("Water", "water")}</PipeNetworks></LandXML>''', encoding="utf8")


def test_landxml_import_filters_declared_types_and_preserves_values(tmp_path):
    from wnt.processes.wnt_network_from_landxml import NetworkFromLandXMLAlgorithm

    source = tmp_path / "sewer-mixed.xml"
    _write_sewer_sample(source)
    from wnt.processes.widgets import _network_names

    assert _network_names(source, sewer=True) == ["Storm", "Sewer", "Other"]
    assert _network_names(source) == []
    context = QgsProcessingContext()
    feedback = QgsProcessingFeedback()
    args = {"INPUT": str(source), "OUTPUT_NODES": "memory:", "OUTPUT_LINES": "memory:"}
    result = _run(NetworkFromLandXMLAlgorithm(), args, context, feedback)
    nodes = result["OUTPUT_NODES"]
    pipes = result["OUTPUT_LINES"]
    assert nodes.crs().authid() == "EPSG:25830"
    assert {f["struct_type"] for f in nodes.getFeatures()} == {"Connection", "OutletStruct"}
    assert {(f.geometry().asPoint().x(), f.geometry().asPoint().y()) for f in nodes.getFeatures()} == {(20, 10), (21, 11)}
    pipe = next(pipes.getFeatures())
    assert (pipe["start"], pipe["end"], pipe["inv_start"], pipe["inv_end"]) == ("StormA", "StormB", 1.5, 2.5)
    assert pipe["geom_dim1"] == pytest.approx(0.005)
    assert pipe["roughness"] == pytest.approx(0.015)
    assert pipe["material"] == "pvc"
    extra_names = {layer.name() for layer in context.temporaryLayerStore().mapLayers().values()}
    assert {"Sewer_nodes", "Sewer_links", "Other_nodes", "Other_links"} <= extra_names
    assert "Water_nodes" not in extra_names
    assert "Water (water)" in feedback.textLog()

    for excluded in ("water", "undefined", ""):
        source.write_text(source.read_text(encoding="utf8").replace(
            'name="Water" pipeNetType="water"', f'name="Water" pipeNetType="{excluded}"'), encoding="utf8")
        with pytest.raises(QgsProcessingException, match="Unsupported LandXML network type"):
            _run(NetworkFromLandXMLAlgorithm(), {**args, "NETWORK_NAMES": "Water"})
        _write_sewer_sample(source)


def test_landxml_import_reports_broken_references(tmp_path):
    from wnt.processes.wnt_network_from_landxml import NetworkFromLandXMLAlgorithm

    source = tmp_path / "broken.xml"
    _write_sewer_sample(source)
    source.write_text(source.read_text(encoding="utf8").replace('refEnd="StormB"', 'refEnd="missing"'), encoding="utf8")
    feedback = QgsProcessingFeedback()
    out = _run(NetworkFromLandXMLAlgorithm(), {
        "INPUT": str(source), "NETWORK_NAMES": "Storm", "OUTPUT_NODES": "memory:", "OUTPUT_LINES": "memory:",
    }, feedback=feedback)
    assert out["OUTPUT_LINES"].featureCount() == 0
    assert "unresolved endpoints (StormA, missing)" in feedback.textLog()


@pytest.mark.parametrize(("crs", "units", "expected_unit", "diameter"), [
    ("EPSG:25830", 0, "millimeter", 300),
    ("EPSG:2227", 0, "inch", 300 / 25.4),
    ("EPSG:25830", 1, "millimeter", 300 * 25.4),
])
def test_export_water_landxml_uses_declared_units(crs, units, expected_unit, diameter, tmp_path):
    from wnt.processes.wnt_network_to_xml import NetworkToXmlAlgorithm

    nodes = _layer("Point", crs, "field=id:string", [
        ("POINT (20 10)", ["J"]), ("POINT (21 11)", ["K"]),
    ])
    fields = ("field=id:string&field=start:string&field=end:string&field=diameter:double&"
              "field=length:double&field=inv_start:double&field=inv_end:double")
    pipes = _layer("LineString", crs, fields, [
        ("LINESTRING (20 10, 20.25 10.5, 21 11)", ["P", "J", "K", 300, 10, 1, 0.5]),
    ])
    path = tmp_path / f"export-{crs.split(':')[1]}-{units}.xml"
    args = {"INPUT_JUNCTIONS": nodes, "INPUT_PIPES": pipes, "OUTPUT_FORMAT": 1,
            "LANDXML_NETWORK_TYPE": 0, "LANDXML_INPUT_UNITS": units, "OUTPUT": str(path)}
    _run(NetworkToXmlAlgorithm(), args)
    tree = ET.parse(path)
    assert tree.find(".//lx:PipeNetwork", NS).get("pipeNetType") == "water"
    assert tree.find(".//lx:CoordinateSystem", NS).get("epsgCode") == crs.split(":")[1]
    declared_units = list(tree.find("lx:Units", NS))[0]
    assert declared_units.get("diameterUnit") == expected_unit
    pipe = tree.find(".//lx:Pipe", NS)
    assert (pipe.get("refStart"), pipe.get("refEnd")) == ("J", "K")
    expected_length = {("EPSG:25830", 0): 10, ("EPSG:2227", 0): 10 * 3937 / 1200,
                       ("EPSG:25830", 1): 3.048}[crs, units]
    assert float(pipe.get("length")) == pytest.approx(expected_length)
    assert float(pipe.find("lx:CircPipe", NS).get("diameter")) == pytest.approx(diameter)
    assert tree.find(".//lx:Struct/lx:Center", NS).text == "10.0 20.0"
    assert [element.get("flowDir") for element in tree.findall(".//lx:Invert", NS)] == ["out", "in"]
    assert "20.25" in pipe.find("lx:Feature[@code='WNT']/lx:Property", NS).get("value")
    feature = next(pipes.getFeatures())
    assert pipes.dataProvider().changeAttributeValues({feature.id(): {pipes.fields().indexFromName("inv_end"): None}})
    expected = path.read_bytes()
    with pytest.raises(QgsProcessingException, match="supply a valid inv_end"):
        _run(NetworkToXmlAlgorithm(), args)
    assert path.read_bytes() == expected


def _synthetic_dem(path):
    from osgeo import gdal, osr

    crs = osr.SpatialReference()
    crs.ImportFromEPSG(25830)
    ds = gdal.GetDriverByName("GTiff").Create(str(path), 3, 1, 1, gdal.GDT_Float32)
    ds.SetProjection(crs.ExportToWkt())
    ds.SetGeoTransform((0, 1, 0, 1, 0, -1))
    band = ds.GetRasterBand(1)
    import struct

    band.SetNoDataValue(-9999)
    band.WriteRaster(0, 0, 3, 1, struct.pack("=fff", 1.25, 0, -9999), buf_type=gdal.GDT_Float32)
    ds.FlushCache()
    band = ds = None
    layer = QgsRasterLayer(str(path), "DEM", "gdal")
    assert layer.isValid()
    return layer


def test_dem_sampling_preserves_workflow_policies(tmp_path):
    from wnt.processes.wnt_elevation_from_raster import ElevationFromRasterAlgorithm
    from wnt.processes.wnt_network_from_lines import NetworkFromLinesAlgorithm

    dem = _synthetic_dem(tmp_path / "dem.tif")
    points = _layer("Point", "EPSG:25830", "field=id:string&field=elevation:double", [
        ("POINT (0.5 0.5)", ["A", 9]), ("POINT (1.5 0.5)", ["B", 9]),
        ("POINT (2.5 0.5)", ["C", 9]), ("POINT (5 0.5)", ["D", 9]),
    ])
    result = _run(ElevationFromRasterAlgorithm(), {
        "INPUT_NODES": points, "INPUT_DEM": dem, "FIELD_ELEVATION": "elevation", "OUTPUT": "memory:",
    })["OUTPUT"]
    assert {f["id"]: f["elevation"] for f in result.getFeatures()} == {"A": 1.25, "B": 0, "C": 9, "D": 9}

    args = {"CRS": "EPSG:25830", "INPUT_DEM": dem, "ELEVATION_SOURCE": 2}
    for category in ("JUNCTIONS", "RESERVOIRS", "TANKS", "PIPES", "PUMPS", "VALVES"):
        args["OUTPUT_" + category] = "memory:"
    lines = _layer("LineString", "EPSG:25830", "field=id:string", [("LINESTRING (0.5 0.5, 1.5 0.5)", ["P"])])
    out = _run(NetworkFromLinesAlgorithm(), {**args, "INPUT": lines})["OUTPUT_JUNCTIONS"]
    assert sorted(f["elevation"] for f in out.getFeatures()) == [0, 1.25]
    bad = _layer("LineString", "EPSG:25830", "field=id:string", [("LINESTRING (0.5 0.5, 2.5 0.5)", ["P"])])
    with pytest.raises(QgsProcessingException, match="does not provide a valid elevation"):
        _run(NetworkFromLinesAlgorithm(), {**args, "INPUT": bad})
    with pytest.raises(QgsProcessingException, match="DEM must use the output network CRS"):
        _run(NetworkFromLinesAlgorithm(), {**args, "INPUT": lines, "CRS": "EPSG:3857"})



def test_wnt_xml_import_rejects_non_epanet_models(tmp_path):
    from wnt.processes.wnt_network_from_xml import NetworkFromXmlAlgorithm
    from wnt.utils.utils_core import WntNetwork, WntNode

    algorithm = NetworkFromXmlAlgorithm()
    algorithm.initAlgorithm()
    assert algorithm.parameterDefinition("OUTPUT_NODES") is None
    assert algorithm.parameterDefinition("OUTPUT_LINES") is None
    network = WntNetwork()
    node = WntNode("J")
    node.set_type("JUNCTION")
    node.set_geometry((0, 0))
    network.add_node(node)
    path = tmp_path / "non-epanet.xml"
    network.to_xml(path, "v1", network_id="Storm", model_type="swmm")
    with pytest.raises(QgsProcessingException, match="not an EPANET model: Storm"):
        algorithm.processAlgorithm({"INPUT": str(path)}, QgsProcessingContext(), QgsProcessingFeedback())
