import csv
import gzip
import io
import json
import zipfile
from collections import defaultdict
from statistics import median

from django.conf import settings
from django.core.management.base import BaseCommand

from routing.geocoding import GEONAMES_URL, download, geonames_places, normalize

ZIP_URL = "https://download.geonames.org/export/zip/US.zip"
OUTLINE_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/"
    "geojson/ne_10m_admin_0_countries.geojson"
)


def zip_codes(path):
    """Yield (zip, city, state, lat, lon), skipping military addresses."""
    with zipfile.ZipFile(path) as archive, archive.open("US.txt") as raw:
        for line in io.TextIOWrapper(raw, encoding="utf-8"):
            f = line.split("\t")
            if f[4]:
                yield f[1], f[2], f[4], float(f[9]), float(f[10])


def build_places(cities, zips):
    """{key: (label, lat, lon)} for every ZIP and every populated city.

    ZIP place names fill in what the city list lacks, e.g. it only knows
    New York as "New York City".
    """
    biggest = {}
    for city, state, population, lat, lon in cities:
        key = f"{normalize(city)},{state}"
        if population > biggest.get(key, (0,))[0]:
            biggest[key] = (population, f"{city}, {state}", lat, lon)
    places = {key: place[1:] for key, place in biggest.items()}

    by_city = defaultdict(list)
    for code, city, state, lat, lon in zips:
        places[code] = (code, lat, lon)
        by_city[city, state].append((lat, lon))
    for (city, state), points in by_city.items():
        lat, lon = (round(median(axis), 5) for axis in zip(*points))
        places.setdefault(f"{normalize(city)},{state}", (f"{city}, {state}", lat, lon))
    return places


class Command(BaseCommand):
    help = "Rebuild data/places.csv.gz and data/us_outline.json.gz (needs network)."

    def handle(self, *args, **options):
        cache, data = settings.BASE_DIR / ".cache", settings.DATA_DIR
        download(GEONAMES_URL, cache / "US.zip")
        download(ZIP_URL, cache / "US_postal.zip")
        download(OUTLINE_URL, cache / "countries.geojson")

        places = build_places(geonames_places(cache / "US.zip"), zip_codes(cache / "US_postal.zip"))
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerows((key, *place) for key, place in sorted(places.items()))
        (data / "places.csv.gz").write_bytes(gzip.compress(out.getvalue().encode(), mtime=0))

        countries = json.loads((cache / "countries.geojson").read_text())["features"]
        usa = next(c for c in countries if c["properties"]["ADM0_A3"] == "USA")
        rings = [
            [[round(lon, 3), round(lat, 3)] for lon, lat in polygon[0]]
            for polygon in usa["geometry"]["coordinates"]
        ]
        outline = json.dumps(rings, separators=(",", ":")).encode()
        (data / "us_outline.json.gz").write_bytes(gzip.compress(outline, mtime=0))
        self.stdout.write(self.style.SUCCESS(f"Wrote {len(places)} places"))
