from pathlib import Path


from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.urls import path
from django.shortcuts import render
from . import views
from .models import Intervencao


def login_original(request):
    return render(request, "login.html")  # tela antiga (FastAPI), mantida só como referência


def _usuario_contexto(request):
    """Nome, iniciais, foto e papel (Administrador / Professor / Aluno) para o painel."""
    user = request.user
    if not user.is_authenticated:
        return {
            "nome": "Visitante",
            "iniciais": "V",
            "avatar_url": "",
            "autenticado": False,
            "eh_admin": False,
            "eh_professor": False,
            "eh_equipe": False,
            "eh_aluno": False,
            "papel": "Visitante",
            "username": "",
            "ra": "",
            "curso": "",
        }
    nome = user.get_full_name() or user.username
    partes = [p for p in nome.split() if p]
    iniciais = "".join(p[0] for p in partes[:2]).upper() or "U"
    avatar_url = ""
    ra = ""
    curso = ""
    perfil = getattr(user, "perfil", None)  # comunidade.PerfilUsuario (IE01), se existir
    if perfil is not None:
        avatar_url = getattr(perfil, "avatar_url", "") or ""
        ra = getattr(perfil, "matricula_ra", "") or ""
        curso = getattr(perfil, "curso", "") or ""
    eh_admin = bool(user.is_superuser)
    eh_professor = bool(user.is_staff and not user.is_superuser)
    eh_equipe = bool(user.is_staff or user.is_superuser)
    eh_aluno = not eh_equipe
    papel = "Administrador" if eh_admin else "Professor" if eh_professor else "Aluno"
    return {
        "nome": nome,
        "iniciais": iniciais,
        "avatar_url": avatar_url,
        "autenticado": True,
        "eh_admin": eh_admin,
        "eh_professor": eh_professor,
        "eh_equipe": eh_equipe,
        "eh_aluno": eh_aluno,
        "papel": papel,
        "username": user.username,
        "ra": ra,
        "curso": curso,
    }


QUADROS_INTERVENCAO = [
    {"id": "livres", "titulo": "Seus alunos", "coluna": "Análise",
     "soltar": "Arraste até aqui para encerrar a intervenção do aluno"},
    {"id": "ativos", "titulo": "Em intervenção", "coluna": "Intervenção",
     "soltar": "Arraste até aqui para colocar o aluno sob intervenção"},
]


from config.contexto import versao_estaticos as _versao


def _versao_estaticos():
    return _versao()


@login_required  # sem sessão, o usuário é direcionado para a tela de Login (LOGIN_URL)
def dashboard_original(request):
    return render(request, "dashboard.html", {
        "usuario": _usuario_contexto(request),
        "quadros_intervencao": QUADROS_INTERVENCAO,
        "tipos_intervencao": Intervencao.TIPOS,
        "mapbox": {"token": settings.MAPBOX_TOKEN, "versao": settings.MAPBOX_GL_VERSAO},
        "versao_estaticos": _versao_estaticos(),
    })


def dashboard_legado(request):
    return render(request, "dashboard_legado.html")


def painel_aluno_original(request):
    return render(request, "painel_aluno.html")


urlpatterns = [
    # HUD Principal do SIMPA (Interface Moderna / Dark UI)
    path("", dashboard_original, name="home"),
    path("dashboard/", dashboard_original, name="dashboard"),
    path("dashboard-original/", dashboard_legado, name="dashboard_original"),
    path("login-original/", login_original, name="login_original"),
    path("painel-aluno/", painel_aluno_original, name="painel_aluno"),

    # Tabela administrativa resumo (legado)
    path("admin-resumo/", views.dashboard, name="dashboard_resumo"),

    # Endpoints dinâmicos consumidos pela HUD
    path("api/demo/alunos", views.demo_alunos, name="demo_alunos"),
    path("api/demo/disciplinas", views.demo_disciplinas, name="demo_disciplinas"),
    path("api/demo/matriculas", views.demo_matriculas, name="demo_matriculas"),
    path("api/demo/kpis", views.demo_kpis, name="demo_kpis"),
    path("api/demo/risco/<int:aluno_id>", views.demo_risco, name="demo_risco"),
]

