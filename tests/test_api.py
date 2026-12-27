from unittest.mock import Mock, patch

import pytest
import requests
from django.core.cache import cache

pytestmark = pytest.mark.django_db

CHICAGO_MIAMI = {"start": "Chicago, IL", "finish": "Miami, FL"}


@pytest.fixture
def osrm():
    """A straight 700 mile road north from 30N, 90W, with a point every mile."""
    body = {
        "code": "Ok",
        "routes": [
            {
                "duration": 36000,
                "geometry": {"coordinates": [[-90, 30 + mile / 69.1] for mile in range(701)]},
                "legs": [{"annotation": {"distance": [1609.344] * 700}}],
            }
        ],
    }
    with patch("routing.osrm.session.get", return_value=Mock(json=lambda: body)) as get:
        yield get


@pytest.fixture
def two_stations(add_station):
    add_station(30 + 100 / 69.1, -90, 1)
    add_station(30 + 550 / 69.1, -90, 5)


def test_plans_a_trip(client, osrm, two_stations):
    response = client.post("/api/route/", CHICAGO_MIAMI, content_type="application/json")
    assert response.status_code == 200
    trip = response.json()
    assert trip["distance_miles"] == 700
    assert trip["duration_hours"] == 10
    assert [s["mile"] for s in trip["stops"]] == pytest.approx([100, 550], abs=0.5)
    assert trip["cost_at_stops"] == pytest.approx(60, abs=0.5)
    assert trip["total_trip_cost"] == pytest.approx(110, abs=0.5)  # plus 50 gal at $1
    kinds = [f["geometry"]["type"] for f in trip["geojson"]["features"]]
    assert kinds == ["LineString", "Point", "Point"]
    assert client.get(trip["map_url"]).status_code == 200
    assert trip["meta"]["external_calls"] == osrm.call_count == 1
    assert trip["meta"]["timing_ms"].keys() == {
        "geocode", "osrm", "corridor", "planner", "total",
    }  # fmt: skip


def test_get_works_like_post(client, osrm, two_stations):
    assert client.get("/api/route/", CHICAGO_MIAMI).status_code == 200


def test_post_without_trailing_slash(client, osrm, two_stations):
    response = client.post("/api/route", CHICAGO_MIAMI, content_type="application/json")
    assert response.status_code == 200


@pytest.mark.parametrize(
    "params, status",
    [
        ({"start": "Chicago, IL"}, 400),
        ({"start": "Chicago, IL", "finish": "nowhere"}, 400),
        ({"start": "Chicago, IL", "finish": "chicago il"}, 400),
        ({"start": "Chicago, IL", "finish": "Toronto, ON"}, 422),
    ],
)
def test_bad_requests_never_reach_osrm(client, osrm, params, status):
    assert client.get("/api/route/", params).status_code == status
    assert osrm.call_count == 0


def test_widens_the_search_to_bridge_a_gap(client, osrm, add_station):
    add_station(30 + 350 / 69.1, -90.3, 3)  # 18 miles off the route
    trip = client.get("/api/route/", CHICAGO_MIAMI).json()
    assert len(trip["stops"]) == 1
    assert "within 25 miles" in trip["assumptions"][0]


def test_unfuelable_route_names_the_gap(client, osrm, add_station):
    add_station(30 + 100 / 69.1, -90, 3)
    response = client.get("/api/route/", CHICAGO_MIAMI)
    assert response.status_code == 422
    assert "between mile 100 and mile 700" in response.json()["detail"]


def test_osrm_failure_is_a_502(client, osrm):
    osrm.side_effect = requests.ConnectionError
    response = client.get("/api/route/", CHICAGO_MIAMI)
    assert response.status_code == 502
    assert "routing service" in response.json()["detail"]


def test_repeat_is_served_from_cache(client, osrm, two_stations):
    first = client.get("/api/route/", CHICAGO_MIAMI).json()
    again = client.get("/api/route/", {"start": "chicago il", "finish": "Miami FL"}).json()
    assert (first["cached"], again["cached"]) == (False, True)
    assert again["meta"]["external_calls"] == 0
    assert again["stops"] == first["stops"]
    assert osrm.call_count == 1


def test_expired_trip_reuses_the_osrm_route(client, osrm, two_stations):
    client.get("/api/route/", CHICAGO_MIAMI)
    cache.delete("trip:5:41.85003,-87.65005;25.77427,-80.19366")
    trip = client.get("/api/route/", CHICAGO_MIAMI).json()
    assert (trip["cached"], trip["meta"]["external_calls"]) == (False, 0)
    assert osrm.call_count == 1
