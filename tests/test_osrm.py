from unittest.mock import Mock, patch

import pytest
import requests

from routing.errors import RoutingServiceError, Unroutable
from routing.locations import Location
from routing.osrm import fetch_route

A, B = Location("A", 40.0, -90.0), Location("B", 41.0, -90.0)


def test_miles_accumulate_along_the_route():
    body = {
        "code": "Ok",
        "routes": [
            {
                "duration": 5400,
                "geometry": {"coordinates": [[-90, 40], [-90, 40.5], [-90, 41]]},
                "legs": [{"annotation": {"distance": [1609.344, 3218.688]}}],
            }
        ],
    }
    with patch("routing.osrm.requests.get", return_value=Mock(json=lambda: body)) as get:
        route = fetch_route(A, B)
    assert route.miles.tolist() == [0, 1, 3]
    assert route.hours == 1.5
    assert get.call_args.args[0].endswith("/-90.0,40.0;-90.0,41.0")  # lon,lat order


@pytest.mark.parametrize(
    "osrm, error",
    [
        ({"side_effect": requests.Timeout}, RoutingServiceError),
        ({"side_effect": requests.ConnectionError}, RoutingServiceError),
        ({"return_value": Mock(json=lambda: {"code": "TooBig"})}, RoutingServiceError),
        ({"return_value": Mock(json=lambda: {"code": "NoRoute"})}, Unroutable),
    ],
)
def test_failures(osrm, error):
    with patch("routing.osrm.requests.get", **osrm), pytest.raises(error):
        fetch_route(A, B)
