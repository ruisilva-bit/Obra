from django.urls import path

from contractors import views

urlpatterns = [
    path("", views.board, name="board"),
    path("comparar/", views.compare, name="compare"),
    path("healthz", views.health, name="health"),
    path("empreiteiros/novo/", views.create, name="create"),
    path("empreiteiros/novo/racius/", views.import_racius, name="import_racius"),
    path("empreiteiros/<int:pk>/", views.detail, name="detail"),
    path("empreiteiros/<int:pk>/estado/", views.move, name="move"),
    path("empreiteiros/<int:pk>/comentarios/", views.comment, name="comment"),
]
