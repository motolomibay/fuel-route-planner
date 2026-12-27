"""Driving route from OSRM, in a single request."""

from dataclasses import dataclass

import numpy as np
import requests
from django.conf import settings

from .errors import RoutingServiceError, Unroutable

METERS_PER_MILE = 1609.344
TIMEOUT_SECONDS = (3, 15)  # connect, read
session = requests.Session()  # reused, so only the first call pays for the TLS handshake
session.headers["User-Agent"] = "fuel-route-api/1.0"


@dataclass(frozen=True)
class Route:
    points: np.ndarray  # [[lon, lat], ...]
    miles: np.ndarray  # miles driven from the start to each point
    hours: float


def fetch_route(start, finish):
    url = (
        f"{settings.OSRM_URL}/route/v1/driving/"
        f"{start.lon},{start.lat};{finish.lon},{finish.lat}"
    )
    params = {"overview": "full", "geometries": "geojson", "annotations": "distance"}
    try:
        response = session.get(url, params=params, timeout=TIMEOUT_SECONDS)
        body = response.json()
    except requests.Timeout as error:
        raise RoutingServiceError("The routing service (OSRM) timed out. Try again.") from error
    except requests.RequestException as error:  # includes a body that is not JSON
        raise RoutingServiceError("The routing service (OSRM) is unavailable.") from error

    code = body.get("code")
    if code in ("NoRoute", "NoSegment"):
        raise Unroutable(f"There is no driving route from {start.label} to {finish.label}.")
    if code != "Ok":
        raise RoutingServiceError(
            f"The routing service (OSRM) returned an error: {code or response.status_code}."
        )

    route = body["routes"][0]
    segments = route["legs"][0]["annotation"]["distance"]  # meters between points
    return Route(
        points=np.array(route["geometry"]["coordinates"]),
        miles=np.concatenate([[0], np.cumsum(segments)]) / METERS_PER_MILE,
        hours=route["duration"] / 3600,
    )
