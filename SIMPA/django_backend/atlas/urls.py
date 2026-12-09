from django.urls import path

from . import views

urlpatterns = [
    path("", views.inicio, name="atlas_inicio"),
    path("conversas/<int:conversa_id>/", views.conversa, name="atlas_conversa"),
    path("mensagens/", views.mensagem, name="atlas_mensagem"),
    path("parar/", views.parar, name="atlas_parar"),
]
