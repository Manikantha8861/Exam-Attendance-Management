from django.http import JsonResponse
from django.urls import path
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from .api import api


@require_GET
def health(request):
    # Process liveness only. This deliberately does not query dependencies.
    return JsonResponse({"status": "alive"})


@ensure_csrf_cookie
@require_GET
def csrf(request):
    return JsonResponse({"status": "ready"})


urlpatterns = [
    path("health/", health),
    path("api/v1/auth/csrf", csrf),
    path("api/", api.urls),
]
