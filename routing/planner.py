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


def plan_fuel(distance, stations, stop_cost=0.0):
    """Minimise fuel cost plus stop_cost per stop, starting with a full tank.

    stop_cost only steers the choice, so that a tiny top-up has to be worth the
    time it takes. It is not part of the reported costs.
    """
    stations = sorted((s for s in stations if 0 <= s.mile <= distance), key=lambda s: s.mile)
    _check_gaps([s.mile for s in stations] + [distance])
    stops = [] if distance <= RANGE_MILES else _choose_stops(distance, stations, stop_cost)

    cost_at_stops = sum(s.cost for s in stops)
    from_start_tank = distance / MPG - sum(s.gallons for s in stops)
    total = cost_at_stops + from_start_tank * stations[0].price if stations else None
    return Plan(stops, cost_at_stops, total)


def _choose_stops(distance, stations, stop_cost):
    """Dynamic programming over two states per station.

    Between two stops of a cheapest plan, the driver either leaves the first
    one with a full tank (the next is dearer) or reaches the second one empty
    (the next is cheaper). Anything in between could shift fuel to the cheaper
    of the two. So it is enough to know, for each station, the cheapest way to
    leave it full and the cheapest way to reach it empty.

    A state is (cost, stops), with stops a linked list: (earlier, station, miles bought).
    """
    cheapest = {}
    for s in stations:  # of several stations at one mile only the cheapest matters
        if s.mile not in cheapest or s.price < cheapest[s.mile].price:
            cheapest[s.mile] = s
    points = [Station(0, 0), *cheapest.values(), Station(distance, 0)]
    miles = [p.mile for p in points]
    full = [(0.0, None)] + [None] * (len(points) - 1)
    empty = [(float("inf"), None)] * len(points)

    first = 0
    for j in range(1, len(points) - 1):
        station, here, per_mile = points[j], miles[j], points[j].price / MPG
        while here - miles[first] > RANGE_MILES:
            first += 1

        # Fill up here: after arriving empty, or on what is left of an earlier full tank.
        cost, stops = empty[j]
        best = (cost + stop_cost + RANGE_MILES * per_mile, stops, RANGE_MILES)
        refills = []
        for i in range(first, j):
            used = here - miles[i]
            refills.append((full[i][0] + stop_cost + used * per_mile, full[i][1], used))
            if refills[-1][0] < best[0]:
                best = refills[-1]
        full[j] = (best[0], (best[1], station, best[2]))

        # Or buy just enough to reach a later point empty. Coming from a full tank
        # at i, that only takes a purchase if the point is over one tank from i.
        cheapest_refill, i = (float("inf"), None, 0), first
        for k in range(j + 1, len(points)):
            ahead = miles[k] - here
            if ahead > RANGE_MILES:
                break
            while i < j and miles[k] - miles[i] >= RANGE_MILES:
                cheapest_refill = min(cheapest_refill, refills[i - first], key=lambda r: r[0])
                i += 1
            unused = RANGE_MILES - ahead  # the part of a fill-up that is not needed
            from_refill = cheapest_refill[0] - unused * per_mile
            from_empty = cost + stop_cost + ahead * per_mile
            if min(from_refill, from_empty) < empty[k][0]:
                if from_refill < from_empty:
                    bought = (cheapest_refill[1], station, cheapest_refill[2] - unused)
                    empty[k] = (from_refill, bought)
                else:
                    empty[k] = (from_empty, (stops, station, ahead))

    chosen, stops = [], empty[-1][1]
    while stops:
        stops, station, bought = stops
        if bought > 0:  # a tie can leave a stop that buys nothing
            chosen.append(Stop(station, bought / MPG, bought / MPG * station.price))
    return chosen[::-1]


def _check_gaps(miles):
    previous = 0
    for mile in miles:
        if mile - previous > RANGE_MILES:
            raise RouteGapError(
                f"No fuel station between mile {previous:.0f} and mile {mile:.0f}: "
                f"the gap is longer than the {RANGE_MILES}-mile range."
            )
        previous = mile
