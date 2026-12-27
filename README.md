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

## Planner

Assumes a 50 gallon tank, 10 mpg and a full tank at the start.

- `cost_at_stops`: what is paid at the pumps. This is what the planner minimises.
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
