"""Load everything a request needs, so the first visitor does not wait for it."""

import logging
from importlib import import_module

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError

from . import locations, stations


def warm_up():
    import_module(settings.ROOT_URLCONF)  # pulls in the views, DRF and scipy
    locations.load()
    try:
        stations.load_stations()
    except (DatabaseError, ImproperlyConfigured):
        logging.getLogger(__name__).warning(
            "No stations yet. Run: python manage.py migrate && python manage.py load_stations"
        )
