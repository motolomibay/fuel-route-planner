# Fuel route planner

A Django API that takes a start and a finish in the USA and returns the driving route, the
cheapest places to fuel along it, the cost, and a map. It makes one call to a routing
service per new trip and none for a repeated one. A new trip usually takes about 0.3
seconds, nearly all of it waiting for that call.

## Quick start

Needs Python 3.12 or newer. No API keys.

    git clone https://github.com/motolomibay/fuel-route-planner.git
    cd fuel-route-planner
    python3 -m venv venv && . venv/bin/activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py load_stations
    python manage.py runserver

Then, in another terminal:

    curl "http://localhost:8000/api/route/?start=Chicago,+IL&finish=Miami,+FL"

Or open <http://localhost:8000/map/?start=Chicago,+IL&finish=Miami,+FL>. There is a
Postman collection in `postman/`. `pytest` runs the tests, which need no network. Settings
are optional and listed in `.env.example`.

## Requirements and where they are met

| Requirement | Where |
| --- | --- |
| Start and finish within the USA | `routing/locations.py`, `tests/test_locations.py` |
| Route and map | `geojson` and `map_url` in the response, `/map/` |
| Cost-effective fuel stops, using the given prices | `stops`, `routing/planner.py`, `tests/test_planner.py` |
| 500 mile range, more than one stop if needed | `RANGE_MILES` in `routing/planner.py` |
| Total spent on fuel at 10 mpg | `cost_at_stops` and `total_trip_cost` |
| Free routing API, called as little as possible | OSRM in `routing/osrm.py`, `meta.external_calls` |
| Fast responses | [Performance](#performance), `meta.timing_ms` |
| Latest stable Django | Django 6.1 in `requirements.txt` |

## The API

`GET /api/route/` with query parameters, or `POST` with JSON. `start` and `finish` take
`City, ST`, a ZIP code or `lat,lon`. Shortened response:

    {
      "start": "Chicago, IL",
      "finish": "Miami, FL",
      "distance_miles": 1343.7,
      "duration_hours": 25.31,
      "stops": [
        {
          "name": "Thorntons #155", "city": "Louisville", "state": "KY",
          "mile": 293.9, "detour_miles": 1.1,
          "price_per_gallon": 2.906, "gallons": 6.59, "cost": 19.14
        },
        ...
      ],
      "cost_at_stops": 240.91,
      "total_trip_cost": 419.37,
      "geojson": {"type": "FeatureCollection", "features": [...]},
      "assumptions": [...],
      "map_url": "http://localhost:8000/map/?start=Chicago%2C+IL&finish=Miami%2C+FL",
      "cached": false,
      "meta": {"external_calls": 1, "timing_ms": {...}}
    }

| Status | Meaning |
| --- | --- |
| 400 | A field is missing or the place is not recognised |
| 422 | Outside the USA, no road between the two, or a gap no tank can cover |
| 502 | OSRM failed or timed out |

## Design decisions

**One external call.** OSRM returns the route shape and the distance between its points
together, so mile markers need no second request. Start and finish are looked up in local
files, which also makes bad input fail in milliseconds.

**Finding stations.** The route is sampled every half mile into a k-d tree, and one query
gives every station its distance from the road and its mile marker. The search goes 10
miles out, and up to 50 only if there would otherwise be a gap longer than one tank.

**Choosing stops.** Buying just enough to reach the next station is not always cheapest.
Take a 700 mile trip with fuel at $1 at mile 100 and $5 at mile 550. Buying just enough at
the first costs $80 in total, filling up there costs $60. The planner is a small dynamic
program that finds the cheapest plan, and the tests compare it with brute force on 400
random routes.

**A stop has to be worth it.** The cheapest New York to Los Angeles plan has 16 stops,
some for under 2 gallons. The planner therefore counts $5 per stop when it compares plans,
which gives 6 stops for $7 more in fuel. The $5 is never part of the reported costs. Set
`FUEL_STOP_COST=0` for the pure minimum.

**Caching.** Planned trips are cached on disk for an hour, so they survive a restart. OSRM
routes are kept in memory for a day.

## Assumptions

- 50 gallon tank, 10 mpg, full at the start. No reserve is kept.
- `cost_at_stops` is what is paid at the pumps. `total_trip_cost` adds the fuel used from
  the starting tank, valued at the price of the first station on the route.
- A truck stop listed more than once counts at its lowest price. Canadian ones are left out.
- Stations are placed at their city, not at the exact address, because the price list has
  no coordinates. Detours are straight-line and are not included in the cost.

## Performance

Median (p95) in milliseconds over five trips of 300 to 3,300 miles, measured with
`python scripts/bench.py 6`.

| Request | geocode | OSRM | station search | planner | render + gzip | total |
| --- | --- | --- | --- | --- | --- | --- |
| First after a start | 0.5 | 245 | 6 | 5 | 19 | 288 (850) |
| New trip | 0.1 | 262 | 6 | 5 | 17 | 316 (509) |
| Cached trip | 0.1 | - | - | - | 16 | 20 (42) |

OSRM is about 80% of a new trip. It is a shared public server, and single calls took
anywhere from 0.1 to 2 seconds. What made a difference on this side:

- Loading data at server start: first request from 1,556 to 268 ms.
- Reusing the OSRM connection: 203 to 111 ms per call.
- Gzip: responses from 105 to 36 KB, for 9 ms of CPU.

Tried and dropped: simplifying the route line (up to 300 ms on the longest trip, for little
gain after gzip) and caching OSRM routes on disk (25 to 60 ms per new trip).

## Station data

`load_stations` reads the committed `data/stations.csv`, so it works offline. It covers
6,623 of the 6,626 US truck stops in the price list; the others are in
`data/geocode_misses.csv`. `load_stations --geocode` rebuilds the file from the price list,
and `build_places` rebuilds the lookup files for start and finish.

Many states have several cities with the same name. The highway and exit number in the
address decide which one is meant, with the Rack ID as a second hint.

## Limitations and next steps

- The price list has no usable stations in Alaska or Hawaii. A trip within Alaska under 500
  miles works but has no `total_trip_cost`, and Alaska to the lower 48 returns 422.
- A few truck stops in cities that share a name are probably still placed at the wrong one,
  such as those in Peru, NY and Hawthorne, FL.
- The station list is held in memory, so restart the server after reloading it.
- For real traffic I would run OSRM myself, which removes the largest and least predictable
  part of the response time.
- Then real station coordinates in PostGIS, and a daily price refresh.

## Credits

Routes from [OSRM](https://project-osrm.org) on
[OpenStreetMap](https://www.openstreetmap.org/copyright) data, © OpenStreetMap
contributors, ODbL. Cities and ZIP codes from [GeoNames](https://www.geonames.org), CC BY
4.0. A few station cities from Nominatim. US outline from Natural Earth, public domain.
