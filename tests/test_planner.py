import random

import pytest

from routing.planner import RouteGapError, Station, plan_fuel


def test_short_trip_needs_no_stops():
    plan = plan_fuel(499, [Station(100, 3.0)])
    assert plan.stops == []
    assert plan.cost_at_stops == 0
    assert plan.total_trip_cost == pytest.approx(49.9 * 3.0)


def test_fills_up_before_an_expensive_station():
    # Filling at A leaves only 10 gallons to buy at B.
    plan = plan_fuel(700, [Station(100, 1.0), Station(550, 5.0)])
    assert [(s.station.mile, s.gallons) for s in plan.stops] == [(100, 10), (550, 10)]
    assert plan.cost_at_stops == pytest.approx(60.00)


def test_gap_longer_than_range_is_an_error():
    with pytest.raises(RouteGapError, match="mile 100 and mile 700"):
        plan_fuel(900, [Station(100, 3.0), Station(700, 3.0)])


def brute_force(distance, stations):
    """Try every purchase in 0.1 gal steps. Miles are integers, so 1 step = 1 mile."""
    inf = float("inf")
    cost = [inf] * 500 + [0.0]  # cost[f] = cheapest way to be here with f miles of fuel
    here = 0
    for mile, price in sorted((s.mile, s.price) for s in stations) + [(distance, None)]:
        driven = mile - here
        cost = (cost[driven:] + [inf] * driven)[:501] if driven <= 500 else [inf] * 501
        if price is not None:
            for f in range(1, 501):
                cost[f] = min(cost[f], cost[f - 1] + price / 10)
        here = mile
    return min(cost)


def test_matches_brute_force_on_random_routes():
    rng = random.Random(42)
    solved = 0
    while solved < 200:
        distance = rng.randint(300, 2500)
        stations = [
            Station(rng.randint(0, distance), round(rng.uniform(2.5, 6.5), 2))
            for _ in range(rng.randint(1, 20))
        ]
        expected = brute_force(distance, stations)
        if expected == float("inf"):
            with pytest.raises(RouteGapError):
                plan_fuel(distance, stations)
            continue
        assert plan_fuel(distance, stations).cost_at_stops == pytest.approx(expected, abs=0.01)
        solved += 1
