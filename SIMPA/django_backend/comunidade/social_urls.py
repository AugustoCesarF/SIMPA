from django.urls import path

from . import social

urlpatterns = [
    path("comunidades/", social.comunidades, name="social_comunidades"),
    path("comunidades/<int:comunidade_id>/membros/", social.membros, name="social_membros"),
    path("comunidades/<int:comunidade_id>/", social.comunidade, name="social_comunidade"),
    path("arquivos/<str:tipo>/<int:obj_id>/", social.arquivo, name="social_arquivo"),
    path("comunidades/<int:comunidade_id>/entrar/", social.entrar, name="social_entrar"),
    path("comunidades/<int:comunidade_id>/pedidos/<int:pedido_id>/", social.responder_pedido, name="social_pedido"),
    path("comunidades/<int:comunidade_id>/candidatos/", social.candidatos, name="social_candidatos"),
    path("comunidades/<int:comunidade_id>/postagens/", social.postagens, name="social_postagens"),
    path("postagens/<int:postagem_id>/", social.postagem, name="social_postagem"),
    path("postagens/<int:postagem_id>/ocultar/", social.ocultar, name="social_ocultar"),
    path("postagens/<int:postagem_id>/curtir/", social.curtir, name="social_curtir"),
    path("postagens/<int:postagem_id>/votar/", social.votar, name="social_votar"),
    path("postagens/<int:postagem_id>/comentarios/", social.comentarios, name="social_comentarios"),
]
