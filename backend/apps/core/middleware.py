import uuid


class CorrelationIdMiddleware:
    """Ajoute un identifiant de corrélation à chaque requête (traçabilité des logs)."""

    header = "HTTP_X_REQUEST_ID"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.correlation_id = request.META.get(self.header) or uuid.uuid4().hex
        response = self.get_response(request)
        response["X-Request-ID"] = request.correlation_id
        return response
