from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    PerfilUsuarioView,
    PerfilAvatarView,
    TopicoDuvidaViewSet,
    RespostaDuvidaViewSet,
    WhatsAppNotificacaoView,
    WhatsAppAvisoStatusView,
    WhatsAppAvisoEnviarView,
    WhatsAppAvisoExcluirView,
    WhatsAppConexaoView,
    WhatsAppQrView,
    WhatsAppWebhookView,
)

router = DefaultRouter()
router.register("duvidas", TopicoDuvidaViewSet, basename="topico-duvida")
router.register("respostas", RespostaDuvidaViewSet, basename="resposta-duvida")

urlpatterns = [
    # IE01 — Perfil e Avatar
    path("perfil/", PerfilUsuarioView.as_view(), name="perfil_usuario"),
    path("perfil/avatar/", PerfilAvatarView.as_view(), name="perfil_avatar"),

    # IE03 — Notificações e Auditoria WhatsApp
    path("whatsapp/", WhatsAppNotificacaoView.as_view(), name="whatsapp_notificacao"),
    path("whatsapp/<int:pk>/", WhatsAppAvisoExcluirView.as_view(), name="whatsapp_aviso_excluir"),
    path("whatsapp/excluir/", WhatsAppAvisoExcluirView.as_view(), name="whatsapp_avisos_excluir"),
    path("whatsapp/<int:pk>/status/", WhatsAppAvisoStatusView.as_view(), name="whatsapp_aviso_status"),
    path("whatsapp/<int:pk>/enviar/", WhatsAppAvisoEnviarView.as_view(), name="whatsapp_aviso_enviar"),
    # Conexão do número no WAHA (QR code) e webhook de entrega/leitura
    path("whatsapp/conexao/", WhatsAppConexaoView.as_view(), name="whatsapp_conexao"),
    path("whatsapp/conexao/qr/", WhatsAppQrView.as_view(), name="whatsapp_qr"),
    path("whatsapp/webhook/", WhatsAppWebhookView.as_view(), name="whatsapp_webhook"),

    # IE02 — Dúvidas e Respostas da Comunidade
    path("", include(router.urls)),
]
