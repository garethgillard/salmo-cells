from django.urls import path, re_path

from . import views

app_name = "cellportal"
urlpatterns = [
    path("", views.home, name="home"),
    path("datasets/<slug:id>/", views.dataset_page, name="dataset_latest"),
    path("datasets/<slug:id>/<str:version>/", views.dataset_page, name="dataset"),
    path("datasets/<slug:id>/<str:version>/markers/", views.dataset_markers, name="dataset_markers"),
    path("datasets/<slug:id>/<str:version>/thumb.svg", views.thumb, name="thumb"),
    path("projects/<slug:id>/", views.project_page, name="project"),
    path("explore/<slug:id>/", views.explorer, name="explorer_latest"),
    path("explore/<slug:id>/<str:version>/", views.explorer, name="explorer"),
    path("edit/<slug:id>/<str:version>/", views.edit, name="edit"),
    path("celltypes/", views.celltypes, name="celltypes"),
    path("celltypes/<slug:term>/", views.celltype, name="celltype"),
    path("markers/", views.markers_page, name="markers"),
    path("genes/", views.gene_search, name="genes"),
    path("genes/<str:key>/", views.gene_page, name="gene"),
    path("genes/<str:key>/in/<slug:id>/<str:version>/", views.gene_dataset, name="gene_dataset"),
    path("api/genes/", views.api_genes, name="api_genes"),
    path("api/datasets/<slug:id>/<str:version>/features/", views.api_dataset_genes, name="api_dataset_genes"),
    path("api/datasets/<slug:id>/<str:version>/markers/", views.api_label_markers, name="api_label_markers"),
    re_path(r"^data/(?P<path>.+)$", views.data_file, name="data"),
    path("help/", views.help_page, name="help"),
    path("help/<slug:page>/", views.help_page, name="help_page"),
    path("about/", views.about, name="about"),
    path("share/", views.share, name="share"),
    path("health/", views.health, name="health"),
]
