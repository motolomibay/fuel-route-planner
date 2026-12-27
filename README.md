# Fuel route API

Finds the cheapest places to fuel along a US driving route.

## Setup

Python 3.12+.

    python3 -m venv venv && . venv/bin/activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py load_stations
    pytest

Settings come from the environment or a `.env` file, see `.env.example`.

## Station data

`load_stations` reads the committed `data/stations.csv`, so it works offline.
`load_stations --geocode` rebuilds that file from the raw price list. Stations are
placed at their city, not at the exact address. Those that could not be placed are
in `data/geocode_misses.csv`.

City coordinates: [GeoNames](https://www.geonames.org), CC BY 4.0. Leftovers:
Nominatim, © OpenStreetMap contributors, ODbL.

## Planner

`routing/planner.py` assumes a 50 gallon tank, 10 mpg and a full tank at the start.

- `cost_at_stops`: what is paid at the pumps. This is what the planner minimises.
- `total_trip_cost`: the above plus the fuel used from the starting tank, valued at
  the price of the first station on the route.
