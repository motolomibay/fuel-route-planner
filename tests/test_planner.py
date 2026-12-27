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


def test_stop_cost_avoids_a_stop_that_saves_too_little():
    # Buying 2 gallons at A just to reach B saves 38 gallons x $0.05 = $1.90.
    stations = [Station(480, 3.00), Station(520, 2.95)]
    assert [s.station.mile for s in plan_fuel(900, stations, stop_cost=0).stops] == [480, 520]
    plan = plan_fuel(900, stations, stop_cost=5)
    assert [s.station.mile for s in plan.stops] == [480]
    assert plan.cost_at_stops == pytest.approx(120.00)  # the $5 is not reported


def brute_force(distance, stations, stop_cost):
    """Try every purchase in 0.1 gal steps. Miles are integers, so 1 step = 1 mile."""
    inf = float("inf")
    cost = [inf] * 500 + [0.0]  # cost[f] = cheapest way to be here with f miles of fuel
    here = 0
    for mile, price in sorted((s.mile, s.price) for s in stations) + [(distance, None)]:
        driven = mile - here
        cost = (cost[driven:] + [inf] * driven)[:501] if driven <= 500 else [inf] * 501
        if price is not None:
            stopped = [inf] * 501  # the same, having bought something at this station
            for f in range(1, 501):
                stopped[f] = min(stopped[f - 1], cost[f - 1] + stop_cost) + price / 10
            cost = [min(pair) for pair in zip(cost, stopped)]
        here = mile
    return min(cost)


@pytest.mark.parametrize("stop_cost", [0, 5])
def test_matches_brute_force_on_random_routes(stop_cost):
    rng = random.Random(42)
    solved = 0
    while solved < 200:
        distance = rng.randint(300, 2500)
        stations = [
            Station(rng.randint(0, distance), round(rng.uniform(2.5, 6.5), 2))
            for _ in range(rng.randint(1, 20))
        ]
        expected = brute_force(distance, stations, stop_cost)
        if expected == float("inf"):
            with pytest.raises(RouteGapError):
                plan_fuel(distance, stations, stop_cost)
            continue
        plan = plan_fuel(distance, stations, stop_cost)
        assert plan.cost_at_stops + stop_cost * len(plan.stops) == pytest.approx(expected, abs=0.01)
        solved += 1
