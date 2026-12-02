from ipaddress import IPv4Address

from django.conf import settings
from django.core.exceptions import DisallowedHost
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden


def trust_boundary(get_response):
    def middleware(request):
        try:
            host = request.get_host()
        except DisallowedHost:
            return HttpResponseBadRequest("Host inválido.")
        if not settings.DEBUG and f"http://{host}" != settings.ORIGIN:
            return HttpResponseBadRequest("Host inválido.")
        try:
            peer = IPv4Address(request.META.get("REMOTE_ADDR", ""))
        except ValueError:
            return HttpResponseForbidden("Endereço de cliente inválido.")
        if peer not in settings.CLIENT_NET:
            return HttpResponseForbidden("Cliente fora da rede autorizada.")
        if request.method not in {"GET", "HEAD", "OPTIONS", "TRACE"}:
            origin = request.headers.get("Origin")
            if origin is not None and origin != settings.ORIGIN:
                return HttpResponseForbidden("Origem não autorizada.")
            if settings.MAINTENANCE_FILE.exists():
                return HttpResponse(
                    "Manutenção em curso. Tente mais tarde.", status=503
                )
        return get_response(request)

    return middleware
