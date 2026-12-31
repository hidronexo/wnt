"""Write EPANET time series as a CF/UGRID 1D mesh."""

from pathlib import Path
import math
from scipy.io import netcdf_file
from qgis.core import QgsMeshLayer, QgsProcessingException
from .utils_epanet_model import NODE_SECTIONS, PHYSICAL_SECTIONS


def _time_hours(text):
    parts = str(text).split(':')
    if len(parts) != 3:
        raise QgsProcessingException('Invalid EPANET result time: ' + str(text))
    return (int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])) / 3600


def write_result_mesh(path, sources, hydraulic=None, quality=None):
    """Persist straight node-to-node edges and temporal scalar datasets."""
    import numpy as np
    nodes, links = {}, {}
    crs = None
    for section in PHYSICAL_SECTIONS:
        source = sources[section]
        if crs is None:
            crs = source.sourceCrs()
        elif source.sourceCrs() != crs:
            raise QgsProcessingException('All mesh input layers must use the same CRS')
        required = ('id',) if section in NODE_SECTIONS else ('id', 'start', 'end')
        if any(name not in source.fields().names() for name in required):
            raise QgsProcessingException(section + ' is missing mesh identity fields')
        target = nodes if section in NODE_SECTIONS else links
        for feature in source.getFeatures():
            key = str(feature['id']).strip()
            if not key or key in target:
                raise QgsProcessingException('Missing or duplicate mesh ID: ' + key)
            if section in NODE_SECTIONS and (feature.geometry().isEmpty() or feature.geometry().isMultipart()):
                raise QgsProcessingException('Mesh node needs a point: ' + key)
            target[key] = feature
    if not nodes or not links:
        raise QgsProcessingException('Mesh needs at least one node and one link')
    node_ids, link_ids = sorted(nodes), sorted(links)
    positions = {key: i for i, key in enumerate(node_ids)}
    edges = []
    for key in link_ids:
        feature = links[key]
        start, end = str(feature['start']).strip(), str(feature['end']).strip()
        if start not in positions or end not in positions or start == end:
            raise QgsProcessingException('Mesh link has invalid endpoints: ' + key)
        edges.append((positions[start], positions[end]))
    groups = []
    for label, rows, ids, fields, location in (
        ('hydraulic_node', hydraulic.node_rows if hydraulic else [], node_ids, ('demand','head','pressure'), 'node'),
        ('hydraulic_edge', hydraulic.link_rows if hydraulic else [], link_ids, ('flow','velocity','headloss','setting','energy'), 'edge'),
        ('quality_node', quality.node_rows if quality else [], node_ids, ('quality',), 'node'),
        ('quality_edge', quality.link_rows if quality else [], link_ids, ('quality',), 'edge'),
    ):
        if not rows:
            continue
        times = sorted({_time_hours(row[0]) for row in rows})
        index = {key: i for i, key in enumerate(ids)}
        values = {field: np.full((len(times), len(ids)), np.nan, dtype='f8') for field in fields}
        time_index = {value: i for i, value in enumerate(times)}
        seen = set()
        for row in rows:
            key, hour = str(row[1]), _time_hours(row[0])
            if key not in index or (key, hour) in seen:
                raise QgsProcessingException('Missing or duplicate mesh result: ' + key)
            seen.add((key, hour))
            for field in fields:
                column = {'flow':2, 'velocity':3, 'headloss':4, 'setting':6, 'energy':7}.get(field, {'demand':2, 'head':3, 'pressure':4, 'quality':2}.get(field))
                value = row[column]
                if value is not None and value != '':
                    values[field][time_index[hour], index[key]] = float(value)
        groups.extend((label + '_' + field, location, times, values[field]) for field in fields)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with netcdf_file(str(path), 'w') as file:
        all_times = sorted({hour for _, _, times, _ in groups for hour in times})
        for name, count in (('node',len(nodes)),('edge',len(links)),('two',2),('time',len(all_times))):
            file.createDimension(name,count)
        topology = file.createVariable('mesh1d','i',())
        topology.cf_role='mesh_topology'; topology.topology_dimension=1
        topology.node_coordinates='mesh1d_node_x mesh1d_node_y'
        topology.edge_node_connectivity='mesh1d_edge_nodes'
        for axis in ('x','y'):
            variable=file.createVariable('mesh1d_node_'+axis,'d',('node',))
            variable[:]=[getattr(nodes[key].geometry().asPoint(),axis)() for key in node_ids]
            variable.axis=axis.upper(); variable.units='m' if not crs.isGeographic() else 'degrees'
        connectivity=file.createVariable('mesh1d_edge_nodes','i',('edge','two'))
        connectivity[:]=np.asarray(edges,dtype='i4'); connectivity.start_index=0
        file.crs=crs.authid()
        reference=file.createVariable('spatial_ref','i',())
        reference.spatial_ref=crs.toWkt()
        reference.crs_wkt=crs.toWkt()
        reference.epsg_code=crs.authid()
        t=file.createVariable('time','d',('time',)); t[:]=all_times
        t.units='hours since 2000-01-01 00:00:00'; t.standard_name='time'
        for name,location,times,values in groups:
            aligned=np.full((len(all_times), values.shape[1]), np.nan, dtype='f8')
            indices={hour:i for i,hour in enumerate(all_times)}
            for i,hour in enumerate(times):
                aligned[indices[hour],:]=values[i,:]
            variable=file.createVariable(name,'d',('time',location))
            variable[:]=aligned; variable.mesh='mesh1d'; variable.location=location
            variable.coordinates='time'
            variable.grid_mapping='spatial_ref'
    path.with_suffix('.prj').write_text(crs.toWkt(), encoding='utf-8')
    layer=QgsMeshLayer(str(path),'EPANET 1D results','mdal')
    if not layer.isValid() or layer.dataProvider().vertexCount()!=len(nodes) or layer.dataProvider().edgeCount()!=len(links) or layer.datasetGroupCount()<len(groups):
        raise QgsProcessingException('Could not reopen the EPANET 1D mesh')
    return str(path)
