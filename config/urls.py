from django.urls import path
from django.views.generic import TemplateView

from routing.views import RouteView

urlpatterns = [
    path("api/route/", RouteView.as_view(), name="route"),
    path("map/", TemplateView.as_view(template_name="routing/map.html"), name="map"),
]
