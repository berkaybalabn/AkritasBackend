from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class GameError(APIException):
    """Oyun kuralı ihlali. Yanıt: {"error": {"code": ..., "message": ...}}"""

    status_code = 400

    def __init__(self, code, message, status=400):
        super().__init__(detail=message, code=code)
        self.status_code = status
        self.error_code = code


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, GameError):
        body = {"code": exc.error_code, "message": str(exc.detail)}
    elif response.status_code == 400 and isinstance(response.data, (dict, list)):
        body = {"code": "validation_error", "message": "Geçersiz istek.", "fields": response.data}
    else:
        detail = response.data.get("detail") if isinstance(response.data, dict) else response.data
        body = {"code": getattr(exc, "default_code", "error"), "message": str(detail)}
    response.data = {"error": body}
    return response
