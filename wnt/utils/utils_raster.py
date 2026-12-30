"""DEM sampling shared by the two node elevation workflows."""

from math import isfinite


def sample_elevation(provider, point, *, check_source_nodata=False):
    """Return a finite sample from band 1 or None for an unavailable value."""
    value, ok = provider.sample(point, 1)
    if not ok:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not isfinite(numeric):
        return None
    if check_source_nodata:
        try:
            nodata = provider.sourceNoDataValue(1)
        except (AttributeError, TypeError):
            nodata = None
        if nodata is not None and numeric == nodata:
            return None
    return numeric
