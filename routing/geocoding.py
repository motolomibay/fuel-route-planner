"""City-level coordinates for stations.

City table: GeoNames (https://www.geonames.org), CC BY 4.0.
Leftovers: Nominatim, data (c) OpenStreetMap contributors, ODbL.
"""

import difflib
import io
import json
import re
import time
import zipfile
from collections import defaultdict

import requests

GEONAMES_URL = "https://download.geonames.org/export/dump/US.zip"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
FUZZY_CUTOFF = 0.9
SAME_PLACE_DEGREES = 0.3
FORMER_PLACES = {"PPLH", "PPLQ", "PPLW"}  # historical, abandoned, destroyed
ABBREVIATIONS = {
    "saint": "st", "sainte": "ste", "mount": "mt", "fort": "ft",
    "north": "n", "south": "s", "east": "e", "west": "w",
}  # fmt: skip


def normalize(city):
    words = re.sub(r"[^a-z0-9 ]", "", city.lower().replace("-", " ")).split()
    return "".join(ABBREVIATIONS.get(w, w) for w in words)


def download(url, path):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        response = requests.get(url, timeout=300)
        response.raise_for_status()
        path.write_bytes(response.content)


class CityTable:
    def __init__(self, rows):
        """rows: (city, state, population, lat, lon)"""
        self.states = defaultdict(lambda: defaultdict(list))
        for city, state, population, lat, lon in rows:
            self.states[state][normalize(city)].append((population, lat, lon))

    @classmethod
    def from_geonames(cls, zip_path):
        download(GEONAMES_URL, zip_path)
        return cls(geonames_places(zip_path))

    def candidates(self, city, state):
        """Return ([(population, lat, lon), ...], method) for places with this name.

        Unpopulated places only count when no namesake has a population.
        """
        places = self.states[state]
        key, method = normalize(city), "exact"
        if key not in places:
            close = difflib.get_close_matches(key, places, n=1, cutoff=FUZZY_CUTOFF)
            if not close:
                return [], None
            key, method = close[0], "fuzzy"
        return [p for p in places[key] if p[0] > 0] or places[key], method


def distance(a, b):
    """Rough distance in degrees, good enough to compare places in one state."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_ambiguous(places):
    return any(distance(places[0][1:], p[1:]) > SAME_PLACE_DEGREES for p in places)


def geonames_places(zip_path):
    with zipfile.ZipFile(zip_path) as archive, archive.open("US.txt") as raw:
        for line in io.TextIOWrapper(raw, encoding="utf-8"):
            f = line.split("\t")
            if f[6] == "P" and f[7] not in FORMER_PLACES:
                yield f[2] or f[1], f[10], int(f[14]), float(f[4]), float(f[5])


class Nominatim:
    """One request per second, with every answer (including misses) kept on disk."""

    def __init__(self, cache_path):
        self.cache_path = cache_path
        self.cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}

    def find(self, city, state):
        key = f"{city}, {state}"
        if key not in self.cache:
            time.sleep(1)
            self.cache[key] = self._search(city, state)
            self.cache_path.write_text(json.dumps(self.cache, indent=1, sort_keys=True) + "\n")
        return self.cache[key]

    def _search(self, city, state):
        response = requests.get(
            NOMINATIM_URL,
            params={"city": city, "state": state, "country": "us",
                    "format": "jsonv2", "addressdetails": 1, "limit": 5},
            headers={"User-Agent": "fuel-route-api/1.0"},
            timeout=30,
        )  # fmt: skip
        response.raise_for_status()
        for place in response.json():
            if place["address"].get("ISO3166-2-lvl4") == f"US-{state}":
                return [round(float(place["lat"]), 5), round(float(place["lon"]), 5)]
        return None
