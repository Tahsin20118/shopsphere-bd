from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from core.exceptions import DomainError, InsufficientStockError, InvalidStateError


def _error(code, message, http_status, details=None):
    return Response({"error": {"code": code, "message": message, "details": details}}, status=http_status)


def api_exception_handler(exc, context):
    """One consistent error shape for every endpoint:

        {"error": {"code": "...", "message": "...", "details": {...} | null}}
    """
    if isinstance(exc, DomainError):
        conflict = isinstance(exc, (InvalidStateError, InsufficientStockError))
        return _error(exc.code, str(exc), status.HTTP_409_CONFLICT if conflict else status.HTTP_400_BAD_REQUEST)

    if isinstance(exc, DjangoValidationError):
        details = exc.message_dict if hasattr(exc, "error_dict") else exc.messages
        exc = DRFValidationError(detail=details)

    response = exception_handler(exc, context)
    if response is None:
        return None  # unexpected errors stay a 500 and are logged by Django

    if isinstance(exc, DRFValidationError):
        message, code = "Validation failed.", "validation_error"
        details = response.data
    else:
        code = getattr(exc, "default_code", "error") if isinstance(exc, APIException) else "error"
        detail = response.data.get("detail") if isinstance(response.data, dict) else None
        message, details = str(detail or "Request failed."), None
    return _error(code, message, response.status_code, details)
