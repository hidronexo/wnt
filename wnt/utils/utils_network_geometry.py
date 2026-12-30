"""Spatial checks for network nodes and link geometries."""

from collections import defaultdict

from qgis.core import QgsFeature, QgsSpatialIndex


def nearby_geometries(records, tolerance, cancelled):
    """Yield candidate pairs using expanded geometry bounding boxes."""
    index = QgsSpatialIndex()
    previous = {}
    for key, geometry in records:
        if cancelled():
            return
        if geometry.isEmpty():
            continue
        bounds = geometry.boundingBox()
        bounds.grow(tolerance)
        for fid in index.intersects(bounds):
            other_key, other = previous[fid]
            yield key, geometry, other_key, other
        fid = len(previous)
        stub = QgsFeature(fid)
        stub.setGeometry(geometry)
        index.addFeature(stub)
        previous[fid] = (key, geometry)


def anomalous_line(geometry, tolerance):
    if geometry.isEmpty() or not geometry.isSimple():
        return True
    parts = geometry.asMultiPolyline() if geometry.isMultipart() else [geometry.asPolyline()]
    return any(len(part) < 2 or any(a.distance(b) <= tolerance for a, b in zip(part, part[1:]))
               for part in parts)


def geometry_issues(nodes, lines, pipes, tolerance, cancelled):
    """Return labels by feature key, retaining distinctions between layers."""
    issues = defaultdict(list)
    for left, a, right, b in nearby_geometries(nodes, tolerance, cancelled):
        if 0 <= a.distance(b) <= tolerance:
            for key in (left, right):
                if 'Overlapping nodes' not in issues[key]:
                    issues[key].append('Overlapping nodes')
    for key, geometry in lines:
        if cancelled():
            return issues
        if anomalous_line(geometry, tolerance):
            issues[key].append('Anomalous line geometry')
    for left, a, right, b in nearby_geometries(pipes, tolerance, cancelled):
        if not a.isSimple() or not b.isSimple():
            continue
        overlap = a.intersection(b)
        separation = a.hausdorffDistance(b) if tolerance > 0 else -1
        if (not overlap.isEmpty() and overlap.length() > 0) or 0 <= separation <= tolerance:
            for key in (left, right):
                if 'Overlapping pipes' not in issues[key]:
                    issues[key].append('Overlapping pipes')
    return issues
