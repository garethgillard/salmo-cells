from django.conf import settings
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [path("cells/", include("cellportal.urls"))] + staticfiles_urlpatterns()  # static only when DEBUG
if settings.CELLPORTAL_SERVE_STATIC and settings.STATIC_ROOT:  # the container (deploy/Dockerfile): collected at its build
    urlpatterns.append(re_path(rf"^{settings.STATIC_URL.strip('/')}/(?P<path>.+)$", serve,
                               {"document_root": settings.STATIC_ROOT}))
handler404 = "cellportal.views.not_found"
