from rest_framework.exceptions import APIException


class BadLocation(APIException):
    status_code = 400
    default_code = "bad_location"


class Unroutable(APIException):
    """The request is well formed but no trip can be planned for it."""

    status_code = 422
    default_code = "unroutable"


class RoutingServiceError(APIException):
    status_code = 502
    default_code = "routing_service_error"
