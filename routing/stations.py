"""Find fuel stations near a route."""

from functools import lru_cache

import numpy as np
from django.core.exceptions import ImproperlyConfigured
from scipy.spatial import cKDTree

from .models import FuelStation

EARTH_RADIUS_MILES = 3958.8
SAMPLE_MILES = 0.5


@lru_cache(maxsize=1)
def load_stations():
    """Every station plus its 3D position, read from the database once per process."""
    stations = list(FuelStation.objects.values())
    if not stations:
        raise ImproperlyConfigured("No fuel stations. Run: python manage.py load_stations")
    return stations, _xyz([s["lat"] for s in stations], [s["lon"] for s in stations])


def stations_near(route, max_miles):
    """Return [(station, mile, miles_off_route), ...] within max_miles of the route.

    The route is resampled evenly because OSRM leaves long gaps between points
    on straight roads. The tree holds the route, so one query gives each
    station its closest sample, and with it the mile marker.
    """
    stations, positions = load_stations()
    total = route.miles[-1]
    marks = np.linspace(0, total, int(total / SAMPLE_MILES) + 2)
    lons = np.interp(marks, route.miles, route.points[:, 0])
    lats = np.interp(marks, route.miles, route.points[:, 1])
    off_route, nearest = cKDTree(_xyz(lats, lons)).query(positions, distance_upper_bound=max_miles)
    return [
        (stations[i], float(marks[nearest[i]]), float(off_route[i]))
        for i in np.flatnonzero(np.isfinite(off_route))
    ]


def _xyz(lats, lons):
    """Points on a sphere in miles, so straight-line distance works everywhere."""
    lat, lon = np.radians(lats), np.radians(lons)
    unit = [np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)]
    return EARTH_RADIUS_MILES * np.column_stack(unit)
