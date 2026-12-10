"""
Middleware de monitoramento de requisições e cabeçalhos básicos de segurança do SIMPA.
"""
import logging
import time

request_logger = logging.getLogger("simpa.requests")
security_logger = logging.getLogger("simpa.seguranca")


class RequestLogMiddleware:
    """Registra método, rota, status HTTP, tempo de resposta, usuário e IP."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        inicio = time.monotonic()
        response = self.get_response(request)
        duracao_ms = round((time.monotonic() - inicio) * 1000, 1)

        user = getattr(request, "user", None)
        if user and getattr(user, "is_authenticated", False):
            identidade = user.username
            papel = "admin" if user.is_superuser else "professor" if user.is_staff else "aluno"
        else:
            identidade = "anonimo"
            papel = "publico"

        ip = request.META.get("REMOTE_ADDR", "-")
        status_code = getattr(response, "status_code", 200)

        if not request.path.startswith("/static/"):
            msg = (
                f"{request.method} {request.path} status={status_code} "
                f"duracao_ms={duracao_ms} user={identidade} papel={papel} ip={ip}"
            )
            if status_code in (401, 403, 429) or status_code >= 500:
                security_logger.warning(msg)
            else:
                request_logger.info(msg)

        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "same-origin")
        return response
