"""Turn "City, ST", a ZIP or "lat,lon" into a point in the USA, without network calls."""

import csv
import gzip
import json
import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from django.conf import settings

from .errors import BadLocation, Unroutable
from .geocoding import normalize

# The outline is simplified, so some waterfront addresses fall just outside it.
COAST_TOLERANCE_MILES = 0.6
MILES_PER_DEGREE = 69.17


@dataclass(frozen=True)
class Location:
    label: str
    lat: float
    lon: float


@lru_cache(maxsize=1)
def _places():
    with gzip.open(settings.DATA_DIR / "places.csv.gz", "rt", encoding="utf-8", newline="") as f:
        return {key: (label, float(lat), float(lon)) for key, label, lat, lon in csv.reader(f)}


@lru_cache(maxsize=1)
def _states():
    return {key.split(",")[1] for key in _places() if "," in key}


@lru_cache(maxsize=1)
def _outline():
    with gzip.open(settings.DATA_DIR / "us_outline.json.gz") as f:
        return [np.array(ring) for ring in json.load(f)]


def load():
    _states()
    _outline()


def resolve(text):
    text = " ".join(text.split())
    if match := re.fullmatch(r"(-?\d+(?:\.\d+)?) ?, ?(-?\d+(?:\.\d+)?)", text):
        return _from_coordinates(float(match[1]), float(match[2]))
    if match := re.fullmatch(r"(\d{5})(?:-\d{4})?", text):
        key = match[1]
    elif match := re.fullmatch(r"(.+?)(?: ?, ?| )([A-Za-z]{2})", text):
        state = match[2].upper()
        if "," in text and state not in _states():
            raise Unroutable(f"'{text}' is outside the USA: '{state}' is not a US state.")
        key = f"{normalize(match[1])},{state}"
    else:
        raise BadLocation(f"Cannot read '{text}'. Use 'City, ST', a ZIP code or 'lat,lon'.")
    if key not in _places():
        raise BadLocation(f"Unknown place '{text}'. Try a ZIP code or 'lat,lon'.")
    return Location(*_places()[key])


def _from_coordinates(lat, lon):
    if abs(lat) > 90 or abs(lon) > 180:
        raise BadLocation(f"'{lat},{lon}' is not a valid lat,lon pair.")
    if not in_usa(lat, lon):
        raise Unroutable(f"'{lat},{lon}' is outside the USA.")
    return Location(f"{lat},{lon}", lat, lon)


def in_usa(lat, lon):
    """Ray casting, with a small tolerance around the border."""
    crossings = 0
    for ring in _outline():
        # Miles east and north of the point, which becomes the origin.
        a = (ring - [lon, lat]) * [MILES_PER_DEGREE * np.cos(np.radians(lat)), MILES_PER_DEGREE]
        b = np.roll(a, -1, axis=0)
        edge = b - a
        length_sq = np.maximum((edge**2).sum(axis=1), 1e-12)
        t = np.clip(-(a * edge).sum(axis=1) / length_sq, 0, 1)
        if np.hypot(*(a + edge * t[:, None]).T).min() <= COAST_TOLERANCE_MILES:
            return True
        spans = (a[:, 1] > 0) != (b[:, 1] > 0)
        x_at_origin = a[spans, 0] - a[spans, 1] * edge[spans, 0] / edge[spans, 1]
        crossings += np.count_nonzero(x_at_origin > 0)
    return crossings % 2 == 1
