from django.contrib import admin
from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from config.auth_views import LoginTokenView, LogoutTokenView, MeView
from registros.views import (
    api_indicadores,
    api_painel_alunos,
    api_painel_intervencoes,
    api_painel_intervencao_encerrar,
    api_painel_intervencoes_encerrar,
    api_painel_resumo,
    api_relatorios,
    api_risco_aluno,
)
from comunidade.views import PerfilUsuarioView

urlpatterns = [
    path("admin/", admin.site.urls),

    # RF08 — Autenticação por token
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

    # IE02 e IE03 — Comunidade e Integração WhatsApp
    path("api/comunidade/", include("comunidade.urls")),

    # Seção GPS (campus)
    path("api/campus/", include("campus.urls")),

    # Indicadores, Relatórios e Predição de Risco
    path("api/indicadores/", api_indicadores, name="api_indicadores"),
    path("api/relatorios/", api_relatorios, name="api_relatorios"),
    path("api/risco/<int:aluno_id>/", api_risco_aluno, name="api_risco_aluno"),

    # Painel — telas Dashboard e Alunos (protótipo do Figma)
    path("api/painel/resumo/", api_painel_resumo, name="api_painel_resumo"),
    path("api/painel/alunos/", api_painel_alunos, name="api_painel_alunos"),
    path("api/painel/intervencoes/", api_painel_intervencoes, name="api_painel_intervencoes"),
    path("api/painel/intervencoes/encerrar/", api_painel_intervencoes_encerrar, name="api_painel_intervencoes_encerrar"),
    path("api/painel/intervencoes/<int:aluno_id>/", api_painel_intervencao_encerrar, name="api_painel_intervencao_encerrar"),

    # Interface Web e Rotas de Compatibilidade
    path("", include("registros.urls")),
]
