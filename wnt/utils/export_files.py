"""Validation and staged publication for solver project exports."""

import math
import os
from pathlib import Path
import tempfile


def catalog_has_section_header(data, encoding):
    """Check all rows before validating values, preserving header error precedence."""
    for raw in data.decode(encoding).splitlines():
        line = raw.partition(';')[0].strip()
        if line.startswith('[') and line.endswith(']'):
            return True
    return False


def pressure_value(value):
    """Accept zero constraints, but reject nonfinite or negative pressure."""
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError('Minimum pressure must be finite and nonnegative')
    return value


def catalog_groups(data, columns, encoding='utf-8-sig'):
    """Read a headerless catalog with an exact consumer-specific column count."""
    groups = {}
    for number, raw in enumerate(data.decode(encoding).splitlines(), 1):
        line = raw.partition(';')[0].strip()
        if not line:
            continue
        parts = line.split()
        if '#' in line or len(parts) != columns:
            raise ValueError(f'Catalog line {number}: expected {columns} columns and semicolon comments')
        values = [float(value) for value in parts[1:]]
        if any(not math.isfinite(value) or value <= 0 for value in values):
            raise ValueError(f'Catalog line {number}: values must be finite and positive')
        diameters = groups.setdefault(parts[0], set())
        if values[0] in diameters:
            raise ValueError(f'Catalog line {number}: duplicate diameter')
        diameters.add(values[0])
    if not groups:
        raise ValueError('Catalog is empty')
    return set(groups)


def publish_files(contents, inputs=()):
    """Stage all files and restore replaced destinations if publication fails."""
    paths = [Path(path).resolve() for path in contents]
    protected = [Path(path).resolve() for path in inputs]
    for index, path in enumerate(paths):
        for other in protected + paths[:index]:
            if path == other or path.exists() and other.exists() and path.samefile(other):
                raise ValueError('Input/output paths must be distinct: ' + str(path))
    staged = {}
    backups = {}
    published = []
    try:
        for path, data in zip(paths, contents.values()):
            backups[path] = path.read_bytes() if path.exists() else None
            descriptor, name = tempfile.mkstemp(prefix='.wnt-', dir=path.parent)
            staged[path] = Path(name)
            with os.fdopen(descriptor, 'wb') as handle:
                handle.write(data)
        for path, temporary in staged.items():
            os.replace(temporary, path)
            published.append(path)
    except Exception:
        for path in reversed(published):
            if backups[path] is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(backups[path])
        raise
    finally:
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)
