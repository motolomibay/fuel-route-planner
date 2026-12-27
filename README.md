# Fuel route API

Finds the cheapest places to fuel along a US driving route.

## Setup

Python 3.12+.

    python3 -m venv venv && . venv/bin/activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py load_stations
    pytest
    python manage.py runserver

Settings come from the environment or a `.env` file, see `.env.example`.

## Usage

    curl "http://localhost:8000/api/route/?start=Chicago,+IL&finish=Miami,+FL"

    curl http://localhost:8000/api/route/ -H "Content-Type: application/json" \
         -d '{"start": "60601", "finish": "25.77,-80.19"}'

`start` and `finish` take `City, ST`, a ZIP code or `lat,lon`. The response has the
fuel stops in order, the costs, the route as GeoJSON and a `map_url` that shows it all
on a map.

| Status | Meaning |
| --- | --- |
| 400 | A field is missing or the place is not recognised |
| 422 | Outside the USA, no road between the two, or a gap no tank can cover |
| 502 | OSRM failed or timed out |

## How it works

1. `locations.py` resolves both ends from local files, without a network call.
2. `osrm.py` gets the route from OSRM. This is the only external call.
3. `stations.py` finds the stations within 10 miles of the route, or up to 50 if there
   would be a gap longer than one tank.
4. `planner.py` picks the stops with the lowest cost.

Trips are cached on disk for an hour, OSRM routes in memory for a day. The station list
is also held in memory, so restart the server after reloading stations.

## Performance

Median (p95) in milliseconds over five trips of 300 to 3,300 miles, measured with
`python scripts/bench.py 6`.

| Request | geocode | OSRM | station search | planner | render + gzip | total |
| --- | --- | --- | --- | --- | --- | --- |
| First after a start | 0.6 | 233 | 5 | 0.5 | 18 | 264 (400) |
| New trip | 0.1 | 145 | 5 | 0.4 | 17 | 179 (354) |
| Cached trip | 0.1 | - | - | - | 16 | 19 (36) |

OSRM is about 80% of a new trip and varies with its load, so a slow response there is a
slow response here. What made a difference:

- Loading data at server start: first request from 1,556 to 268 ms.
- Reusing the OSRM connection: 203 to 111 ms per call.
- Gzip: responses from 105 to 36 KB, for 9 ms of CPU.

Tried and dropped: simplifying the route line (up to 300 ms on the longest trip, for little
gain after gzip) and caching OSRM routes on disk (25 to 60 ms per new trip).

## Planner

Assumes a 50 gallon tank, 10 mpg and a full tank at the start.

Each stop must save at least $5 (`FUEL_STOP_COST`) to be worth making. Without that the
cheapest New York to Los Angeles plan has 16 stops, some for under 2 gallons. With it
there are 6, for $7 more in fuel. The $5 only guides the choice and is never billed.

- `cost_at_stops`: what is paid at the pumps.
- `total_trip_cost`: the above plus the fuel used from the starting tank, valued at
  the price of the first station on the route.

## Station data

`load_stations` reads the committed `data/stations.csv`, so it works offline.
`load_stations --geocode` rebuilds that file from the raw price list, and `build_places`
rebuilds the lookup files for start and finish. Stations are placed at their city, not
at the exact address. Those that could not be placed are in `data/geocode_misses.csv`.

Cities and ZIP codes: [GeoNames](https://www.geonames.org), CC BY 4.0. Leftovers:
Nominatim, © OpenStreetMap contributors, ODbL. US outline: Natural Earth, public domain.
Routes: [OSRM](https://project-osrm.org) on OpenStreetMap data.
