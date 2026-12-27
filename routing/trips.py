"""Plan a trip: route, nearby stations, cheapest fuel stops."""

from .errors import BadLocation, Unroutable
from .osrm import fetch_route
from .planner import MPG, TANK_GALLONS, RouteGapError, Station, plan_fuel
from .stations import stations_near

SEARCH_MILES = (10, 25, 50)  # widen only if the route cannot be driven otherwise
MAX_GEOMETRY_POINTS = 5000

ASSUMPTIONS = [
    f"{TANK_GALLONS} gallon tank, {MPG} mpg, full tank at the start. "
    "No reserve is kept, so the tank may reach empty at a stop.",
    "Stations are placed at their city, not their exact address.",
    "detour_miles is a straight-line round trip and is not included in the cost.",
    "cost_at_stops is what is paid at the pumps, and is what gets minimised.",
    "total_trip_cost adds the fuel used from the starting tank, "
    "valued at the price of the first station on the route.",
]


def build_trip(start, finish, timer):
    if (start.lat, start.lon) == (finish.lat, finish.lon):
        raise BadLocation("Start and finish are the same place.")
    with timer("osrm"):
        route = fetch_route(start, finish)
    with timer("plan"):
        plan, nearby, search_miles = _cheapest_plan(route)
    stops = [_stop(stop, *nearby[stop.station.id]) for stop in plan.stops]
    return {
        "distance_miles": round(float(route.miles[-1]), 1),
        "duration_hours": round(route.hours, 2),
        "stops": stops,
        "cost_at_stops": round(plan.cost_at_stops, 2),
        "total_trip_cost": None if plan.total_trip_cost is None else round(plan.total_trip_cost, 2),
        "geojson": _geojson(route, stops),
        "assumptions": [f"Stations within {search_miles} miles of the route.", *ASSUMPTIONS],
    }


def _cheapest_plan(route):
    for search_miles in SEARCH_MILES:
        found = stations_near(route, search_miles)
        nearby = {s["id"]: (s, off_route) for s, _, off_route in found}
        candidates = [Station(mile, float(s["price"]), s["id"]) for s, mile, _ in found]
        try:
            return plan_fuel(float(route.miles[-1]), candidates), nearby, search_miles
        except RouteGapError as error:
            gap = error
    raise Unroutable(f"{gap} Searched up to {search_miles} miles from the route.")


def _stop(stop, station, miles_off_route):
    return {
        "opis_id": station["opis_id"],
        "name": station["name"],
        "address": station["address"],
        "city": station["city"],
        "state": station["state"],
        "lat": station["lat"],
        "lon": station["lon"],
        "mile": round(stop.station.mile, 1),
        "detour_miles": round(2 * miles_off_route, 1),
        "price_per_gallon": round(stop.station.price, 3),
        "gallons": round(stop.gallons, 2),
        "cost": round(stop.cost, 2),
    }


def _geojson(route, stops):
    # Thin very long routes: the full NY to LA line is over 1 MB of JSON.
    step = len(route.points) // MAX_GEOMETRY_POINTS + 1
    line = [*route.points[:-1:step].tolist(), route.points[-1].tolist()]
    features = [_feature("LineString", line, {"kind": "route"})]
    for number, stop in enumerate(stops, 1):
        features.append(
            _feature("Point", [stop["lon"], stop["lat"]], {"kind": "stop", "number": number})
        )
    return {"type": "FeatureCollection", "features": features}


def _feature(kind, coordinates, properties):
    geometry = {"type": kind, "coordinates": coordinates}
    return {"type": "Feature", "geometry": geometry, "properties": properties}
