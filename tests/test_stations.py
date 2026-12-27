import numpy as np
import pytest

from routing.osrm import Route
from routing.stations import stations_near

# Due north along a meridian. One degree of latitude is about 69.1 miles.
ROUTE = Route(np.array([[-90.0, 40.0], [-90.0, 42.0]]), np.array([0, 138.2]), 2.0)


def test_mile_marker_and_distance_off_route(add_station):
    add_station(41.0, -90.1, 3)  # 5.2 miles west of the halfway point
    add_station(41.0, -90.3, 3)  # 15.6 miles west
    [(station, mile, off_route)] = stations_near(ROUTE, max_miles=10)
    assert station["lon"] == -90.1
    assert mile == pytest.approx(69.1, abs=0.5)
    assert off_route == pytest.approx(5.2, abs=0.1)
    assert len(stations_near(ROUTE, max_miles=20)) == 2
