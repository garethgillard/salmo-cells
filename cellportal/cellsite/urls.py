from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import include, path

urlpatterns = [path("cells/", include("cellportal.urls"))] + staticfiles_urlpatterns()  # static only when DEBUG
handler404 = "cellportal.views.not_found"
