"""Cheapest fuel plan along a route. Pure Python, no Django."""

from dataclasses import dataclass

TANK_GALLONS = 50
MPG = 10
RANGE_MILES = TANK_GALLONS * MPG


class RouteGapError(ValueError):
    """A stretch of the route is longer than one tank."""


@dataclass(frozen=True)
class Station:
    mile: float  # distance from the start, along the route
    price: float
    id: int | None = None


@dataclass(frozen=True)
class Stop:
    station: Station
    gallons: float
    cost: float


@dataclass(frozen=True)
class Plan:
    stops: list[Stop]
    cost_at_stops: float
    # cost_at_stops plus the fuel burned from the starting tank, valued at the
    # price of the first station on the route. None if there is no such price.
    total_trip_cost: float | None


def plan_fuel(distance, stations):
    """Minimise what is paid at the pump, starting with a full tank.

    At each station: if a cheaper one is within range, buy just enough to
    reach it. Otherwise fill up and drive to the cheapest one in range. The
    finish counts as a free station, so we never arrive with paid-for fuel.
    """
    route = sorted((s for s in stations if 0 <= s.mile <= distance), key=lambda s: s.mile)
    points = [*route, Station(distance, float("-inf"))]
    _check_gaps(points)

    stops = []
    fuel = RANGE_MILES  # in miles, to keep the arithmetic simple
    here, i = Station(0, 0), -1  # the start: full tank, nothing to buy
    while i < len(route):
        ahead = []
        for j in range(i + 1, len(points)):
            if points[j].mile - here.mile > RANGE_MILES:
                break
            ahead.append(j)
        cheaper = next((j for j in ahead if points[j].price < here.price), None)
        if cheaper is not None:
            target = cheaper
            buy = max(0, points[target].mile - here.mile - fuel)
        else:
            # On a price tie take the farther station: fewer stops, same cost.
            target = min(ahead, key=lambda j: (points[j].price, -j))
            buy = RANGE_MILES - fuel
        if buy > 0:
            stops.append(Stop(here, buy / MPG, buy / MPG * here.price))
        fuel += buy - (points[target].mile - here.mile)
        here, i = points[target], target

    cost_at_stops = sum(s.cost for s in stops)
    from_start_tank = distance / MPG - sum(s.gallons for s in stops)
    total = cost_at_stops + from_start_tank * route[0].price if route else None
    return Plan(stops, cost_at_stops, total)


def _check_gaps(points):
    previous = 0
    for point in points:
        if point.mile - previous > RANGE_MILES:
            raise RouteGapError(
                f"No fuel station between mile {previous:.0f} and mile {point.mile:.0f}: "
                f"the gap is longer than the {RANGE_MILES}-mile range."
            )
        previous = point.mile
