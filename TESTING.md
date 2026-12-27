# Live test

Run on 27 December 2026 against the development server and the public OSRM server, on top
of the automated tests. Uncached requests were spaced a second apart.

## Trips

Every planned trip was checked by a separate script: mile markers increase, no leg is over
500 miles, the tank never runs dry or holds more than 50 gallons, prices match the data
file, the costs add up, and each stop is as far from the route as the response says. All
of them passed.

| Trip | Miles | Stops | At the pumps | Time (ms) |
| --- | --- | --- | --- | --- |
| Chicago, IL to St. Louis, MO | 294.6 | 0 | $0.00 | 303 |
| New York, NY to Los Angeles, CA | 2,796.0 | 6 | $701.00 | 1,921 |
| Chicago, IL to Miami, FL | 1,343.7 | 3 | $240.91 | 507 |
| Seattle, WA to Miami, FL | 3,324.2 | 7 | $846.36 | 1,082 |
| 60601 to 77002 | 1,086.7 | 2 | $169.77 | 327 |
| 40.7143,-74.006 to 39.7392,-104.9903 | 1,781.0 | 3 | $375.92 | 797 |
| Detroit, MI to Buffalo, NY | 255.6 | 0 | $0.00 | 516 |
| San Diego, CA to Bangor, ME | 3,192.8 | 8 | $849.21 | 696 |
| Glasgow, MT to El Paso, TX | 1,363.5 | 3 | $271.71 | 279 |
| Las Vegas, NV to Reno, NV | 431.3 | 0 | $0.00 | 684 |
| Key West, FL to Bellingham, WA | 3,544.4 | 9 | $928.54 | 613 |
| Anchorage, AK to Fairbanks, AK | 359.7 | 0 | $0.00 | 149 |

The time is mostly OSRM, which was slower than usual during this run.

## Input and errors

| Case | Result |
| --- | --- |
| Extra spaces, lower case, no comma, `Chicago, Illinois`, `Chicago, IL, USA`, ZIP+4 | 200 |
| GET and POST with the same trip | Same answer |
| Same trip again | From cache, no external call |
| Missing, blank or null field, broken JSON, over 100 characters | 400 |
| `Nowhereville, TX`, `Paris, France`, `95,200`, `nan,nan` | 400 |
| Same start and finish | 400 |
| `Toronto, ON`, a point in Canada, the Atlantic or the Gulf | 422 |
| Honolulu to Los Angeles, Honolulu to Hilo | 422, no driving route |
| Anchorage to Seattle | 422, names the gap without stations |
| PUT, DELETE | 405 |
| 40 cached requests from 10 threads | All 200 |

## Map

Checked in Chrome on six trips: every popup and the summary line match the API, zooming
works, there is no sideways scrolling on a 375 pixel wide screen, errors are shown as text,
and a script tag typed as a city name is not run.

## Found and fixed

| Finding | Fix |
| --- | --- |
| POST to `/api/route` without the final slash gave a 500 in debug mode | Both forms work |
| `Chicago, Illinois` and `Chicago, IL, USA` were refused | Accepted |
| New York to Los Angeles had 16 stops, five of them under 5 gallons | A stop must be worth $5; now 6 stops for $7 more |
| Up to five map pins were hidden under others | Small numbered pins, none hidden |
| Listed stop costs could be 2 cents off the total | The total is the sum of the listed costs |

## Left as is

- Several identical requests at the same moment each call OSRM, because the first has not
  been cached yet. Each request still makes only one call.
- San Diego to Bangor keeps one half-gallon stop. It lets the driver fill up at a cheaper
  station six miles earlier and still reach the next stop, which saves more than $5.
