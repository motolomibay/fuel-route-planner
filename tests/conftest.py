import pytest
from django.core.cache import caches

from routing.models import FuelStation
from routing.stations import load_stations


@pytest.fixture(autouse=True)
def fresh_caches(settings):
    locmem = "django.core.cache.backends.locmem.LocMemCache"
    # Leave the real cache on disk alone.
    settings.CACHES = {
        name: {"BACKEND": locmem, "LOCATION": name} for name in ("default", "routes")
    }
    for cache in caches.all():
        cache.clear()
    load_stations.cache_clear()
    yield
    load_stations.cache_clear()


@pytest.fixture
def add_station(db):
    def add(lat, lon, price):
        n = FuelStation.objects.count() + 1
        return FuelStation.objects.create(
            opis_id=n, name=f"Station {n}", address="I-1", city="Town", state="IL",
            price=price, lat=lat, lon=lon,
        )  # fmt: skip

    return add
