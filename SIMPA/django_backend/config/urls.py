from django.contrib import admin
from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from config import acesso
from config.auth_views import LoginTokenView, LogoutTokenView, MeView
from registros.views import (
    api_health,
    api_indicadores,
    api_meu_desempenho,
    api_painel_alunos,
    api_painel_intervencoes,
    api_painel_intervencao_encerrar,
    api_painel_intervencoes_encerrar,
    api_painel_resumo,
    api_relatorios,
    api_risco_aluno,
)
from django.conf import settings
from django.conf.urls.static import static
from comunidade.views import PerfilAvatarView, PerfilUsuarioView

urlpatterns = [
    path("admin/", admin.site.urls),

    # Telas de acesso (protótipo "Login")
    path("login/", acesso.entrar, name="login"),
    path("sair/", acesso.sair, name="sair"),
    path("senha/esqueci/", acesso.senha_esqueci, name="senha_esqueci"),
    path("senha/enviada/", acesso.senha_enviada, name="senha_enviada"),
    path("senha/nova/<uidb64>/<token>/", acesso.senha_nova, name="senha_nova"),
    path("senha/alterada/", acesso.senha_alterada, name="senha_alterada"),

    # RF08 — Autenticação por token e monitoramento
    path("api/health/", api_health, name="api_health"),
    path("api/auth/token/", LoginTokenView.as_view(), name="auth_token_login"),
    path("api/auth/login/", LoginTokenView.as_view(), name="auth_login"),
    path("api/auth/logout/", LogoutTokenView.as_view(), name="auth_logout"),
    path("api/auth/me/", MeView.as_view(), name="auth_me"),
    path("api-token-auth/", obtain_auth_token, name="api_token_auth"),

    # RF07 — Recursos da API REST
    path("api/estudantes/", include("estudantes.urls")),
    path("api/alunos/", include("estudantes.urls")),
    path("api/turmas/", include("turmas.urls")),
    path("api/registros/", include("registros.api_urls")),

    # IE01 — Avatar e Perfil
    path("api/perfil/", PerfilUsuarioView.as_view(), name="api_perfil"),
    path("api/perfil/avatar/", PerfilAvatarView.as_view(), name="api_perfil_avatar"),

    # IE02 e IE03 — Comunidade e Integração WhatsApp
    path("api/comunidade/", include("comunidade.urls")),

    # Social → Comunidades (canais, publicações, enquetes)
    path("api/social/", include("comunidade.social_urls")),

    # Seção GPS (campus)
    path("api/campus/", include("campus.urls")),

    # Atlas (agente do SIMPA)
    path("api/atlas/", include("atlas.urls")),

    # Indicadores, Relatórios e Predição de Risco
    path("api/indicadores/", api_indicadores, name="api_indicadores"),
    path("api/relatorios/", api_relatorios, name="api_relatorios"),
    path("api/risco/<int:aluno_id>/", api_risco_aluno, name="api_risco_aluno"),

    # Painel — telas Dashboard e Alunos (protótipo do Figma)
    path("api/painel/resumo/", api_painel_resumo, name="api_painel_resumo"),
    path("api/painel/alunos/", api_painel_alunos, name="api_painel_alunos"),
    path("api/meu-desempenho/", api_meu_desempenho, name="api_meu_desempenho"),
    path("api/painel/intervencoes/", api_painel_intervencoes, name="api_painel_intervencoes"),
    path("api/painel/intervencoes/encerrar/", api_painel_intervencoes_encerrar, name="api_painel_intervencoes_encerrar"),
    path("api/painel/intervencoes/<int:aluno_id>/", api_painel_intervencao_encerrar, name="api_painel_intervencao_encerrar"),

    # Interface Web e Rotas de Compatibilidade
    path("", include("registros.urls")),
]

# Fotos de perfil enviadas pelos usuários (MEDIA_ROOT/avatares). O runserver só serve /media/ com
# DEBUG ligado; em produção quem serve essa pasta é o servidor web.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
