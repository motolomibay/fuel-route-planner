import time
from contextlib import contextmanager
from urllib.parse import urlencode

from django.urls import reverse
from rest_framework.response import Response
from rest_framework.views import APIView

from .locations import resolve
from .serializers import RouteRequestSerializer
from .trips import get_trip


class Timer:
    """Collects milliseconds per stage: with timer("osrm"): ..."""

    def __init__(self):
        self.started = time.perf_counter()
        self.stages = {}

    @contextmanager
    def __call__(self, stage):
        began = time.perf_counter()
        try:
            yield
        finally:  # a stage can run more than once, or fail
            elapsed = self._ms_since(began)
            self.stages[stage] = round(self.stages.get(stage, 0) + elapsed, 1)

    def result(self):
        return {**self.stages, "total": self._ms_since(self.started)}

    @staticmethod
    def _ms_since(moment):
        return round((time.perf_counter() - moment) * 1000, 1)


class RouteView(APIView):
    def get(self, request):
        return self._plan(request, request.query_params)

    def post(self, request):
        return self._plan(request, request.data)

    def _plan(self, request, data):
        timer = Timer()
        serializer = RouteRequestSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        with timer("geocode"):
            start = resolve(serializer.validated_data["start"])
            finish = resolve(serializer.validated_data["finish"])
        trip, cached, external_calls = get_trip(start, finish, timer)
        query = urlencode({"start": start.label, "finish": finish.label})
        return Response(
            {
                "start": start.label,
                "finish": finish.label,
                **trip,
                "map_url": request.build_absolute_uri(f"{reverse('map')}?{query}"),
                "cached": cached,
                "meta": {"external_calls": external_calls, "timing_ms": timer.result()},
            }
        )
