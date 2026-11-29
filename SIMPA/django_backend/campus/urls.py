from django.urls import path

from . import views

urlpatterns = [
    path("", views.api_campus, name="api_campus"),
    path("pontos/<int:ponto_id>/", views.api_campus_ponto, name="api_campus_ponto"),
]
