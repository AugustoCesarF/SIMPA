import datetime
import statistics
from decimal import Decimal
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.utils import timezone
from django.http import JsonResponse
from django.shortcuts import render
from rest_framework import viewsets, filters, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from config.permissions import IsEquipe, IsEquipeOuLeitura, usuario_eh_equipe
from estudantes.models import Estudante
from turmas.models import Turma
from .models import Intervencao, RegistroAcademico
from .serializers import RegistroAcademicoSerializer
from . import painel


@api_view(["GET"])
@permission_classes([AllowAny])
def api_health(request):
    """Endpoint de monitoramento de saúde da aplicação e banco de dados."""
    from django.db import connection
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        db_ok = True
    except Exception:
        db_ok = False
    user = getattr(request, "user", None)
    autenticado = bool(user and user.is_authenticated)
    return Response(
        {
            "status": "ok" if db_ok else "degraded",
            "database": "ok" if db_ok else "erro",
            "autenticado": autenticado,
            "papel": (
                "Administrador" if autenticado and user.is_superuser
                else "Professor" if autenticado and user.is_staff
                else "Aluno" if autenticado
                else "Publico"
            ),
            "timestamp": timezone.now().isoformat(),
        },
        status=status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
    )


# ---------------------------------------------------------------------------
# ViewSet Principal da API REST (RF07)
# ---------------------------------------------------------------------------
class RegistroAcademicoViewSet(viewsets.ModelViewSet):
    """
    CRUD de Registros Acadêmicos (Notas e Frequência) — RF03 e RF07.
    """
    queryset = RegistroAcademico.objects.select_related("estudante", "turma").all().order_by("-atualizado_em")
    serializer_class = RegistroAcademicoSerializer
    permission_classes = [IsEquipeOuLeitura]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["estudante__nome", "estudante__matricula", "turma__nome", "turma__codigo", "periodo"]
    ordering_fields = ["nota", "frequencia", "atualizado_em", "periodo"]

    def get_queryset(self):
        qs = super().get_queryset()
        estudante_id = self.request.query_params.get("estudante_id")
        turma_id = self.request.query_params.get("turma_id")
        periodo = self.request.query_params.get("periodo")

        if estudante_id:
            qs = qs.filter(estudante_id=estudante_id)
        if turma_id:
            qs = qs.filter(turma_id=turma_id)
        if periodo:
            qs = qs.filter(periodo=periodo)
        return qs


# ---------------------------------------------------------------------------
# RF04 / RF05 / RF07 — Endpoint de Indicadores e Estatística Descritiva
# ---------------------------------------------------------------------------
@api_view(["GET"])
@permission_classes([IsEquipe])
def api_indicadores(request):
    """
    RF04/RF05/RF07 — Estatística descritiva e indicadores acadêmicos.
    Calcula média, mediana, desvio-padrão, mínimos, máximos e taxas de aprovação.
    Pode filtrar por ?turma_id=<id> e ?periodo=<periodo>.
    """
    turma_id = request.query_params.get("turma_id")
    periodo = request.query_params.get("periodo")

    qs = RegistroAcademico.objects.all()
    if turma_id:
        qs = qs.filter(turma_id=turma_id)
    if periodo:
        qs = qs.filter(periodo=periodo)

    total_registros = qs.count()
    # Notas/frequências ainda não lançadas (NULL) não entram nas estatísticas
    qs = qs.filter(nota__isnull=False, frequencia__isnull=False)

    if qs.exists():
        notas = [float(r.nota) for r in qs]
        frequencias = [float(r.frequencia) for r in qs]

        media_notas = round(statistics.mean(notas), 2)
        mediana_notas = round(statistics.median(notas), 2)
        desvio_padrao_notas = round(statistics.stdev(notas), 2) if len(notas) > 1 else 0.0
        nota_minima = min(notas)
        nota_maxima = max(notas)

        media_freq = round(statistics.mean(frequencias), 1)

        aprovados = sum(1 for r in qs if float(r.nota) >= 6.0 and float(r.frequencia) >= 75.0)
        recuperacao = sum(1 for r in qs if 4.0 <= float(r.nota) < 6.0 and float(r.frequencia) >= 75.0)
        reprovados_falta = sum(1 for r in qs if float(r.frequencia) < 75.0)
        reprovados_nota = sum(1 for r in qs if float(r.nota) < 4.0 and float(r.frequencia) >= 75.0)
        total_reprovados = reprovados_falta + reprovados_nota

        taxa_aprovacao = round((aprovados / len(notas)) * 100, 1)

        total_estudantes = Estudante.objects.filter(ativo=True).count()
        total_turmas = Turma.objects.filter(ativa=True).count()

        return Response({
            "total_alunos": total_estudantes,
            "total_turmas": total_turmas,
            "total_registros": total_registros,
            "estatisticas_notas": {
                "media": media_notas,
                "mediana": mediana_notas,
                "desvio_padrao": desvio_padrao_notas,
                "minimo": nota_minima,
                "maximo": nota_maxima,
            },
            "estatisticas_frequencia": {
                "media_percentual": media_freq,
            },
            "situacao": {
                "aprovados": aprovados,
                "recuperacao": recuperacao,
                "reprovados": total_reprovados,
                "reprovados_por_falta": reprovados_falta,
                "reprovados_por_nota": reprovados_nota,
                "taxa_aprovacao_percentual": taxa_aprovacao,
            },
        }, status=status.HTTP_200_OK)

    # Fallback para dados de demonstração se banco estiver vazio
    medias_demo = [m["media"] for m in DEMO_MATRICULAS]
    aprov_demo = sum(1 for m in DEMO_MATRICULAS if m["situacao"] == "Aprovado")
    rep_demo = sum(1 for m in DEMO_MATRICULAS if m["situacao"] in ("Reprovado", "Recuperação"))
    media_geral = round(statistics.mean(medias_demo), 2) if medias_demo else 0.0
    mediana_demo = round(statistics.median(medias_demo), 2) if medias_demo else 0.0
    stdev_demo = round(statistics.stdev(medias_demo), 2) if len(medias_demo) > 1 else 0.0

    return Response({
        "total_alunos": len(DEMO_ALUNOS),
        "total_turmas": len(DEMO_DISCIPLINAS),
        "total_registros": len(DEMO_MATRICULAS),
        "estatisticas_notas": {
            "media": media_geral,
            "mediana": mediana_demo,
            "desvio_padrao": stdev_demo,
            "minimo": min(medias_demo) if medias_demo else 0.0,
            "maximo": max(medias_demo) if medias_demo else 0.0,
        },
        "estatisticas_frequencia": {
            "media_percentual": 88.5,
        },
        "situacao": {
            "aprovados": aprov_demo,
            "recuperacao": sum(1 for m in DEMO_MATRICULAS if m["situacao"] == "Recuperação"),
            "reprovados": rep_demo,
            "taxa_aprovacao_percentual": round((aprov_demo / len(DEMO_MATRICULAS)) * 100, 1) if DEMO_MATRICULAS else 0.0,
        },
    }, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# RF06 / RF07 — Endpoint de Relatórios Consolidados
# ---------------------------------------------------------------------------
@api_view(["GET"])
@permission_classes([IsEquipe])
def api_relatorios(request):
    """
    RF06/RF07 — Relatórios consolidados de turmas, alunos e desempenho.
    """
    turmas_qs = Turma.objects.filter(ativa=True).prefetch_related("registros_academicos")
    relatorio_turmas = []

    for t in turmas_qs:
        regs = [r for r in t.registros_academicos.all() if r.nota is not None and r.frequencia is not None]
        if regs:
            notas = [float(r.nota) for r in regs]
            relatorio_turmas.append({
                "turma_id": t.id,
                "codigo": t.codigo,
                "nome": t.nome,
                "professor": t.professor,
                "total_alunos": t.estudantes.count(),
                "media_notas": round(statistics.mean(notas), 2),
                "aprovados": sum(1 for r in regs if float(r.nota) >= 6.0 and float(r.frequencia) >= 75.0),
                "reprovados": sum(1 for r in regs if float(r.nota) < 6.0 or float(r.frequencia) < 75.0),
            })

    # Ranking de estudantes por média
    estudantes_qs = Estudante.objects.filter(ativo=True).prefetch_related("registros_academicos")
    ranking = []
    for est in estudantes_qs:
        regs = [r for r in est.registros_academicos.all() if r.nota is not None and r.frequencia is not None]
        if regs:
            media = round(statistics.mean([float(r.nota) for r in regs]), 2)
            faltas = sum(1 for r in regs if float(r.frequencia) < 75.0)
            ranking.append({
                "aluno_id": est.id,
                "nome": est.nome,
                "matricula": est.matricula,
                "curso": est.curso,
                "media_geral": media,
                "situacao_geral": "Aprovado" if media >= 6.0 and faltas == 0 else "Alerta",
            })
    ranking.sort(key=lambda x: x["media_geral"], reverse=True)

    return Response({
        "turmas": relatorio_turmas,
        "ranking_alunos": ranking[:10],
        "total_turmas_avaliadas": len(relatorio_turmas),
    }, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# RF09 — Predição de Risco Acadêmico
# ---------------------------------------------------------------------------
def _calcular_risco_estudante(estudante):
    """RF09 — Risco de um estudante do banco (motor único em ``painel.calcular_risco``)."""
    registros = [
        {"nota": painel._num(r.nota), "frequencia": painel._num(r.frequencia)}
        for r in estudante.registros_academicos.all()
    ]
    return painel.calcular_risco(estudante.nome, estudante.matricula, registros)


@api_view(["GET"])
@permission_classes([IsEquipe])
def api_risco_aluno(request, aluno_id):
    """
    RF09 — Análise de Risco de Desempenho Acadêmico de um estudante específico.
    """
    estudante = Estudante.objects.filter(id=aluno_id).prefetch_related("registros_academicos").first()
    if estudante:
        return Response(_calcular_risco_estudante(estudante), status=status.HTTP_200_OK)

    # Fallback para DEMO se não encontrado no DB
    risco = painel.risco_demo(aluno_id)
    if risco:
        return Response(risco, status=status.HTTP_200_OK)

    return Response({"error": "Estudante não encontrado."}, status=status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# Dashboard Django e Rotas de Compatibilidade
# ---------------------------------------------------------------------------
def dashboard(request):
    resumo = RegistroAcademico.objects.aggregate(
        total=Count("id"),
        media_notas=Avg("nota"),
        media_frequencia=Avg("frequencia"),
    )

    total_estudantes = Estudante.objects.filter(ativo=True).count()
    total_turmas = Turma.objects.filter(ativa=True).count()

    registros_atencao = RegistroAcademico.objects.filter(
        Q(nota__lt=6) | Q(frequencia__lt=75)
    ).select_related("estudante", "turma")

    ultimos_registros = RegistroAcademico.objects.select_related(
        "estudante", "turma"
    ).order_by("-atualizado_em")[:10]

    contexto = {
        "total_estudantes": total_estudantes,
        "total_turmas": total_turmas,
        "total_registros": resumo["total"] or 0,
        "media_notas": resumo["media_notas"],
        "media_frequencia": resumo["media_frequencia"],
        "registros_atencao": registros_atencao[:10],
        "total_atencao": registros_atencao.count(),
        "ultimos_registros": ultimos_registros,
    }

    return render(request, "registros/dashboard.html", contexto)


# ---------------------------------------------------------------------------
# Dados DEMO mantidos para retrocompatibilidade com UI original
# ---------------------------------------------------------------------------
DEMO_ALUNOS = [
    {"id": 1, "nome": "Ana Clara Souza", "ra": "2026001", "email": "ana.souza@aluno.edu.br", "turma": "IA 2º Período - Turma A", "curso": "Inteligência Artificial"},
    {"id": 2, "nome": "Bruno Henrique Lima", "ra": "2026002", "email": "bruno.lima@aluno.edu.br", "turma": "IA 2º Período - Turma A", "curso": "Inteligência Artificial"},
    {"id": 3, "nome": "Carla Rodrigues", "ra": "2026003", "email": "carla.rod@aluno.edu.br", "turma": "IA 2º Período - Turma A", "curso": "Inteligência Artificial"},
    {"id": 4, "nome": "Daniel Ferreira Costa", "ra": "2026004", "email": "daniel.costa@aluno.edu.br", "turma": "ES 2º Período - Turma B", "curso": "Engenharia de Software"},
    {"id": 5, "nome": "Elena Martins", "ra": "2026005", "email": "elena.mart@aluno.edu.br", "turma": "IA 2º Período - Turma B", "curso": "Inteligência Artificial"},
    {"id": 6, "nome": "Felipe Augusto Ramos", "ra": "2026006", "email": "felipe.ramos@aluno.edu.br", "turma": "ES 2º Período - Turma B", "curso": "Engenharia de Software"},
    {"id": 7, "nome": "Gabriela Nunes", "ra": "2026007", "email": "gabriela.nunes@aluno.edu.br", "turma": "ES 2º Período - Turma A", "curso": "Engenharia de Software"},
    {"id": 8, "nome": "Henrique Alves", "ra": "2026008", "email": "henrique.alves@aluno.edu.br", "turma": "IA 2º Período - Turma B", "curso": "Inteligência Artificial"},
    {"id": 9, "nome": "Isabela Moraes", "ra": "2026009", "email": "isabela.moraes@aluno.edu.br", "turma": "ES 2º Período - Turma A", "curso": "Engenharia de Software"},
    {"id": 10, "nome": "João Pedro Santos", "ra": "2026010", "email": "joao.santos@aluno.edu.br", "turma": "IA 2º Período - Turma A", "curso": "Inteligência Artificial"},
    {"id": 11, "nome": "Júlia Reis", "ra": "2026011", "email": "julia.reis@aluno.edu.br", "turma": "IA 2º Período - Turma B", "curso": "Inteligência Artificial"},
    {"id": 12, "nome": "Lucas Vieira Campos", "ra": "2026012", "email": "lucas.campos@aluno.edu.br", "turma": "EC 2º Período - Turma A", "curso": "Engenharia Civil"},
    {"id": 13, "nome": "Marina Toledo Prado", "ra": "2026013", "email": "marina.prado@aluno.edu.br", "turma": "EC 2º Período - Turma A", "curso": "Engenharia Civil"},
    {"id": 14, "nome": "Otávio Brandão Leite", "ra": "2026014", "email": "otavio.leite@aluno.edu.br", "turma": "EC 2º Período - Turma A", "curso": "Engenharia Civil"},
]

DEMO_DISCIPLINAS = [
    {"id": 1, "nome": "Engenharia de Software", "codigo": "ES201", "carga_horaria": 80, "professor": "Prof. Ricardo Alves"},
    {"id": 2, "nome": "Banco de Dados", "codigo": "BD201", "carga_horaria": 80, "professor": "Prof. Márcia Tavares"},
    {"id": 3, "nome": "Inteligência Artificial", "codigo": "IA201", "carga_horaria": 60, "professor": "Prof. Carlos Mendes"},
    {"id": 4, "nome": "Matemática Discreta", "codigo": "MD201", "carga_horaria": 60, "professor": "Prof. Juliana Rocha"},
    {"id": 5, "nome": "Projeto Integrador", "codigo": "PI201", "carga_horaria": 40, "professor": "Prof. Eduardo Santos"},
]

DEMO_MATRICULAS = [
    {"aluno_id": 1, "aluno": "Ana Clara Souza", "disciplina": "Engenharia de Software", "n1": 8.5, "n2": 7.0, "n3": 9.0, "faltas": 2, "media": 8.2, "situacao": "Aprovado"},
    {"aluno_id": 1, "aluno": "Ana Clara Souza", "disciplina": "Banco de Dados", "n1": 6.0, "n2": 5.5, "n3": 7.0, "faltas": 5, "media": 6.2, "situacao": "Aprovado"},
    {"aluno_id": 2, "aluno": "Bruno Henrique Lima", "disciplina": "Engenharia de Software", "n1": 4.0, "n2": 3.5, "n3": 5.0, "faltas": 12, "media": 4.2, "situacao": "Reprovado"},
    {"aluno_id": 2, "aluno": "Bruno Henrique Lima", "disciplina": "Inteligência Artificial", "n1": 5.0, "n2": 4.5, "n3": 6.0, "faltas": 8, "media": 5.2, "situacao": "Recuperação"},
    {"aluno_id": 3, "aluno": "Carla Rodrigues", "disciplina": "Matemática Discreta", "n1": 9.0, "n2": 8.5, "n3": 9.5, "faltas": 1, "media": 9.0, "situacao": "Aprovado"},
    {"aluno_id": 3, "aluno": "Carla Rodrigues", "disciplina": "Projeto Integrador", "n1": 7.5, "n2": 8.0, "n3": 8.5, "faltas": 0, "media": 8.0, "situacao": "Aprovado"},
    {"aluno_id": 4, "aluno": "Daniel Ferreira Costa", "disciplina": "Banco de Dados", "n1": 3.0, "n2": 2.5, "n3": 4.0, "faltas": 15, "media": 3.2, "situacao": "Reprovado"},
    {"aluno_id": 4, "aluno": "Daniel Ferreira Costa", "disciplina": "Engenharia de Software", "n1": 5.5, "n2": 6.0, "n3": 4.5, "faltas": 10, "media": 5.3, "situacao": "Recuperação"},
    {"aluno_id": 5, "aluno": "Elena Martins", "disciplina": "Inteligência Artificial", "n1": 7.0, "n2": 7.5, "n3": 8.0, "faltas": 3, "media": 7.5, "situacao": "Aprovado"},
    {"aluno_id": 5, "aluno": "Elena Martins", "disciplina": "Matemática Discreta", "n1": 6.5, "n2": 7.0, "n3": 6.0, "faltas": 4, "media": 6.5, "situacao": "Aprovado"},
    {"aluno_id": 6, "aluno": "Felipe Augusto Ramos", "disciplina": "Projeto Integrador", "n1": 8.0, "n2": 9.0, "n3": 8.5, "faltas": 1, "media": 8.5, "situacao": "Aprovado"},
    {"aluno_id": 6, "aluno": "Felipe Augusto Ramos", "disciplina": "Banco de Dados", "n1": 7.0, "n2": 6.5, "n3": 7.5, "faltas": 3, "media": 7.0, "situacao": "Aprovado"},
    {"aluno_id": 7, "aluno": "Gabriela Nunes", "disciplina": "Engenharia de Software", "n1": 6.0, "n2": 5.5, "n3": 6.5, "faltas": 6, "media": 6.0, "situacao": "Aprovado"},
    {"aluno_id": 7, "aluno": "Gabriela Nunes", "disciplina": "Banco de Dados", "n1": 5.0, "n2": 6.0, "n3": 5.5, "faltas": 8, "media": 5.5, "situacao": "Recuperação"},
    {"aluno_id": 8, "aluno": "Henrique Alves", "disciplina": "Inteligência Artificial", "n1": 6.5, "n2": 6.0, "n3": 7.0, "faltas": 7, "media": 6.5, "situacao": "Aprovado"},
    {"aluno_id": 8, "aluno": "Henrique Alves", "disciplina": "Matemática Discreta", "n1": 6.0, "n2": 6.5, "n3": 6.5, "faltas": 8, "media": 6.3, "situacao": "Aprovado"},
    {"aluno_id": 9, "aluno": "Isabela Moraes", "disciplina": "Engenharia de Software", "n1": 8.0, "n2": 7.5, "n3": 8.0, "faltas": 4, "media": 7.8, "situacao": "Aprovado"},
    {"aluno_id": 9, "aluno": "Isabela Moraes", "disciplina": "Projeto Integrador", "n1": 7.5, "n2": 8.0, "n3": 8.5, "faltas": 3, "media": 8.0, "situacao": "Aprovado"},
    {"aluno_id": 10, "aluno": "João Pedro Santos", "disciplina": "Inteligência Artificial", "n1": 5.0, "n2": 4.5, "n3": 6.0, "faltas": 6, "media": 5.2, "situacao": "Recuperação"},
    {"aluno_id": 10, "aluno": "João Pedro Santos", "disciplina": "Banco de Dados", "n1": 5.5, "n2": 5.0, "n3": 4.5, "faltas": 7, "media": 5.0, "situacao": "Recuperação"},
    {"aluno_id": 11, "aluno": "Júlia Reis", "disciplina": "Inteligência Artificial", "n1": 9.0, "n2": 8.5, "n3": 9.5, "faltas": 2, "media": 9.0, "situacao": "Aprovado"},
    {"aluno_id": 11, "aluno": "Júlia Reis", "disciplina": "Matemática Discreta", "n1": 9.5, "n2": 8.5, "n3": 9.0, "faltas": 2, "media": 9.0, "situacao": "Aprovado"},
    {"aluno_id": 12, "aluno": "Lucas Vieira Campos", "disciplina": "Matemática Discreta", "n1": 7.0, "n2": 6.5, "n3": 7.5, "faltas": 4, "media": 7.0, "situacao": "Aprovado"},
    {"aluno_id": 12, "aluno": "Lucas Vieira Campos", "disciplina": "Projeto Integrador", "n1": 8.0, "n2": 7.5, "n3": 8.0, "faltas": 2, "media": 7.8, "situacao": "Aprovado"},
    {"aluno_id": 13, "aluno": "Marina Toledo Prado", "disciplina": "Matemática Discreta", "n1": 4.5, "n2": 5.0, "n3": 4.0, "faltas": 11, "media": 4.5, "situacao": "Reprovado"},
    {"aluno_id": 13, "aluno": "Marina Toledo Prado", "disciplina": "Projeto Integrador", "n1": 6.0, "n2": 5.0, "n3": 5.5, "faltas": 8, "media": 5.5, "situacao": "Recuperação"},
    {"aluno_id": 14, "aluno": "Otávio Brandão Leite", "disciplina": "Matemática Discreta", "n1": 6.0, "n2": 6.5, "n3": 6.0, "faltas": 6, "media": 6.2, "situacao": "Aprovado"},
    {"aluno_id": 14, "aluno": "Otávio Brandão Leite", "disciplina": "Banco de Dados", "n1": 5.5, "n2": 6.0, "n3": 6.5, "faltas": 7, "media": 6.0, "situacao": "Aprovado"},
]

def _exige_equipe_demo(request):
    """Impede vazamento de dados reais nas rotas legadas /api/demo/* para anônimos ou alunos."""
    if Estudante.objects.exists() or RegistroAcademico.objects.exists():
        if not request.user.is_authenticated:
            return Response({"detail": "Autenticação obrigatória."}, status=status.HTTP_401_UNAUTHORIZED)
        if not usuario_eh_equipe(request.user):
            return Response({"detail": "Acesso restrito a professores e administradores."}, status=status.HTTP_403_FORBIDDEN)
    return None


@api_view(["GET"])
@permission_classes([AllowAny])
def demo_alunos(request):
    negado = _exige_equipe_demo(request)
    if negado:
        return negado
    estudantes = Estudante.objects.filter(ativo=True).order_by("nome")
    if estudantes.exists():
        data = [
            {
                "id": e.id,
                "nome": e.nome,
                "ra": e.matricula,
                "email": e.email,
                "turma": e.curso or "Engenharia de Software / IA",
            }
            for e in estudantes
        ]
        return Response(data, status=status.HTTP_200_OK)
    return Response(DEMO_ALUNOS, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([AllowAny])
def demo_disciplinas(request):
    turmas = Turma.objects.filter(ativa=True).order_by("codigo")
    if turmas.exists():
        data = [
            {
                "id": t.id,
                "nome": t.nome,
                "codigo": t.codigo,
                "carga_horaria": t.carga_horaria or 60,
                "professor": t.professor or "Prof. Titular",
            }
            for t in turmas
        ]
        return Response(data, status=status.HTTP_200_OK)
    return Response(DEMO_DISCIPLINAS, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([AllowAny])
def demo_matriculas(request):
    negado = _exige_equipe_demo(request)
    if negado:
        return negado
    registros = RegistroAcademico.objects.select_related("estudante", "turma").order_by("-atualizado_em")[:200]
    if registros.exists():
        data = []
        for reg in registros:
            nota_val = float(reg.nota) if reg.nota is not None else 0.0
            freq_val = float(reg.frequencia) if reg.frequencia is not None else 100.0
            if reg.situacao_original:
                sit = reg.situacao_original.upper()
                if "APROVADO" in sit:
                    situacao = "Aprovado"
                elif "REPROVADO" in sit:
                    situacao = "Reprovado"
                elif "RECUPERA" in sit:
                    situacao = "Recuperação"
                else:
                    situacao = "Em Curso"
            else:
                if nota_val >= 6.0 and freq_val >= 75.0:
                    situacao = "Aprovado"
                elif nota_val >= 4.0:
                    situacao = "Recuperação"
                else:
                    situacao = "Reprovado"

            faltas = max(0, int(round((100.0 - freq_val) * 0.2)))
            data.append({
                "aluno_id": reg.estudante_id,
                "aluno": reg.estudante.nome,
                "disciplina": reg.turma.nome,
                "n1": round(nota_val * 0.95, 1),
                "n2": round(nota_val * 1.05, 1),
                "n3": round(nota_val, 1),
                "faltas": faltas,
                "media": round(nota_val, 1),
                "situacao": situacao,
            })
        return Response(data, status=status.HTTP_200_OK)
    return Response(DEMO_MATRICULAS, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([AllowAny])
def demo_kpis(request):
    negado = _exige_equipe_demo(request)
    if negado:
        return negado
    if RegistroAcademico.objects.exists():
        total_alunos = Estudante.objects.filter(ativo=True).count()
        avg_nota = RegistroAcademico.objects.filter(nota__isnull=False).aggregate(Avg("nota"))["nota__avg"]
        media_geral = round(float(avg_nota), 1) if avg_nota is not None else 0.0
        aprovados = RegistroAcademico.objects.filter(nota__gte=6.0, frequencia__gte=75.0).count()
        reprovados = RegistroAcademico.objects.filter(Q(nota__lt=6.0) | Q(frequencia__lt=75.0)).count()
        return Response({
            "total_alunos": total_alunos,
            "media_geral": media_geral,
            "aprovados": aprovados,
            "reprovados_recuperacao": reprovados,
        }, status=status.HTTP_200_OK)
    medias = [m["media"] for m in DEMO_MATRICULAS]
    aprovados = sum(1 for m in DEMO_MATRICULAS if m["situacao"] == "Aprovado")
    reprovados = sum(1 for m in DEMO_MATRICULAS if m["situacao"] in ("Reprovado", "Recuperação"))
    return Response({
        "total_alunos": len(DEMO_ALUNOS),
        "media_geral": round(sum(medias) / len(medias), 1) if medias else 0,
        "aprovados": aprovados,
        "reprovados_recuperacao": reprovados,
    }, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([AllowAny])
def demo_risco(request, aluno_id):
    negado = _exige_equipe_demo(request)
    if negado:
        return negado
    estudante = Estudante.objects.filter(id=aluno_id).prefetch_related("registros_academicos").first()
    if estudante:
        return Response(_calcular_risco_estudante(estudante), status=status.HTTP_200_OK)
    risco = painel.risco_demo(aluno_id)
    if not risco:
        return Response({"error": "Aluno não encontrado"}, status=status.HTTP_404_NOT_FOUND)
    return Response(risco, status=status.HTTP_200_OK)



# ---------------------------------------------------------------------------
# Painel (telas Dashboard e Alunos do protótipo do Figma)
# ---------------------------------------------------------------------------
def _alunos_filtrados(request):
    alunos, fonte = painel.coletar_alunos()
    cursos = sorted({a["curso"] for a in alunos})
    curso = (request.query_params.get("curso") or "").strip()
    if curso:
        alunos = [a for a in alunos if a["curso"] == curso]
    return alunos, fonte, cursos


def _exige_equipe_painel(request, fonte):
    if fonte == "banco":
        if not request.user.is_authenticated:
            return Response(
                {"detail": "Autenticação obrigatória para consultar dados acadêmicos."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if not usuario_eh_equipe(request.user):
            return Response(
                {"detail": "Alunos devem consultar seu desempenho em /api/meu-desempenho/."},
                status=status.HTTP_403_FORBIDDEN,
            )
    return None


@api_view(["GET"])
@permission_classes([AllowAny])
def api_painel_resumo(request):
    """
    Indicadores, variação em relação ao período letivo anterior e dados por aluno
    para os gráficos do Dashboard. Aceita ``?curso=<nome>``.
    """
    alunos, fonte, cursos = _alunos_filtrados(request)
    negado = _exige_equipe_painel(request, fonte)
    if negado:
        return negado
    dados = painel.montar_resumo(alunos)
    dados.update({"fonte": fonte, "cursos": cursos})
    return Response(dados, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([AllowAny])
def api_painel_alunos(request):
    """
    Listagem da tela Alunos: média, frequência, risco e status de cada aluno.
    Parâmetros: ``busca``, ``status`` (critico|atencao|regular|sem_dados), ``curso``,
    ``ordenar`` (nome|curso|media|frequencia|risco|status, prefixo ``-`` = decrescente),
    ``intervencao`` (com|sem), ``pagina`` e ``por_pagina`` (0 = todos).
    """
    alunos, fonte, cursos = _alunos_filtrados(request)
    negado = _exige_equipe_painel(request, fonte)
    if negado:
        return negado

    def inteiro(nome, padrao):
        try:
            return int(request.query_params.get(nome, padrao))
        except (TypeError, ValueError):
            return padrao

    ativas = _intervencoes_ativas(request, fonte)
    resumos = []
    for a in alunos:
        r = painel.resumir_aluno(a)
        r["intervencao"] = ativas.get(a["id"])
        resumos.append(r)
    filtro = request.query_params.get("intervencao") or ""
    if filtro == "com":
        resumos = [r for r in resumos if r["intervencao"]]
    elif filtro == "sem":
        resumos = [r for r in resumos if not r["intervencao"]]

    dados = painel.listar_alunos(
        resumos,
        busca=(request.query_params.get("busca") or "").strip(),
        status=request.query_params.get("status") or "",
        ordenar=request.query_params.get("ordenar") or "-risco",
        pagina=inteiro("pagina", 1),
        por_pagina=max(0, min(inteiro("por_pagina", 10), 1000)),
    )
    dados.update({"fonte": fonte, "cursos": cursos})
    return Response(dados, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Intervenções (tela Intervenções do protótipo do Figma)
# ---------------------------------------------------------------------------
CHAVE_SESSAO_DEMO = "simpa_intervencoes_demo"


def _intervencao_dict(tipo, responsavel, prazo, criada_em):
    return {
        "tipo": tipo or "",
        "rotulo": tipo or "Não registrada",
        "responsavel": responsavel or "",
        "prazo": prazo or None,
        "criada_em": criada_em,
    }


def _intervencoes_ativas(request, fonte):
    """``{aluno_id: intervenção}``. Na demonstração, ficam guardadas na sessão do navegador."""
    if fonte == "demo":
        return {
            int(k): _intervencao_dict(v.get("tipo"), v.get("responsavel"), v.get("prazo"), v.get("criada_em"))
            for k, v in request.session.get(CHAVE_SESSAO_DEMO, {}).items()
        }
    return {
        i.estudante_id: _intervencao_dict(
            i.tipo, i.responsavel, i.prazo.isoformat() if i.prazo else None, i.criada_em.isoformat()
        )
        for i in Intervencao.objects.filter(ativa=True)
    }


def _exige_login(request, fonte):
    if fonte == "banco" and not request.user.is_authenticated:
        return Response(
            {"detail": "Entre com uma conta autorizada para registrar intervenções."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    if fonte == "banco" and request.user.is_authenticated and not usuario_eh_equipe(request.user):
        return Response(
            {"detail": "Somente professores e administradores podem registrar ou encerrar intervenções."},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


@api_view(["POST"])
@permission_classes([AllowAny])
def api_painel_intervencoes(request):
    """
    Coloca alunos sob intervenção (ou atualiza a intervenção ativa deles).
    Corpo: ``{"alunos": [ids], "tipo": str, "responsavel": str, "prazo": "AAAA-MM-DD"}``.
    Sem ``tipo`` (arrastar e soltar), a intervenção fica como "Não registrada".
    Campos omitidos preservam o valor atual da intervenção já existente.
    """
    alunos, fonte = painel.coletar_alunos()
    negado = _exige_login(request, fonte)
    if negado:
        return negado

    dados = request.data if isinstance(request.data, dict) else {}
    try:
        ids = sorted({int(i) for i in dados.get("alunos") or []})
    except (TypeError, ValueError):
        return Response({"alunos": ["Informe os alunos pelos seus ids."]}, status=status.HTTP_400_BAD_REQUEST)
    validos = {a["id"] for a in alunos}
    if not ids:
        return Response({"alunos": ["Selecione ao menos um aluno."]}, status=status.HTTP_400_BAD_REQUEST)
    desconhecidos = [i for i in ids if i not in validos]
    if desconhecidos:
        return Response({"alunos": [f"Aluno(s) não encontrado(s): {desconhecidos}"]}, status=status.HTTP_400_BAD_REQUEST)

    campos, erros = {}, {}
    if "tipo" in dados:
        campos["tipo"] = str(dados.get("tipo") or "").strip()[:80]
    if "responsavel" in dados:
        campos["responsavel"] = str(dados.get("responsavel") or "").strip()[:150]
    if "prazo" in dados:
        prazo = dados.get("prazo") or None
        if prazo:
            try:
                prazo = datetime.date.fromisoformat(str(prazo))
            except ValueError:
                erros["prazo"] = ["Informe uma data válida."]
        campos["prazo"] = prazo
    if erros:
        return Response(erros, status=status.HTTP_400_BAD_REQUEST)

    if fonte == "demo":
        guardadas = dict(request.session.get(CHAVE_SESSAO_DEMO, {}))
        agora = timezone.now().isoformat()
        for i in ids:
            atual = dict(guardadas.get(str(i)) or {"tipo": "", "responsavel": "", "prazo": None, "criada_em": agora})
            for k, v in campos.items():
                atual[k] = v.isoformat() if isinstance(v, datetime.date) else v
            guardadas[str(i)] = atual
        request.session[CHAVE_SESSAO_DEMO] = guardadas
    else:
        with transaction.atomic():
            for i in ids:
                intervencao = Intervencao.objects.select_for_update().filter(estudante_id=i, ativa=True).first()
                if not intervencao:
                    intervencao = Intervencao(estudante_id=i, criada_por=request.user)
                for k, v in campos.items():
                    setattr(intervencao, k, v)
                intervencao.save()

    return Response({"alunos": ids, "total": len(ids)}, status=status.HTTP_200_OK)


def _encerrar(request, fonte, ids):
    """Encerra as intervenções ativas dos alunos; devolve quantas foram encerradas."""
    if fonte == "demo":
        guardadas = dict(request.session.get(CHAVE_SESSAO_DEMO, {}))
        encerradas = sum(1 for i in ids if guardadas.pop(str(i), None) is not None)
        request.session[CHAVE_SESSAO_DEMO] = guardadas
        return encerradas
    return Intervencao.objects.filter(estudante_id__in=ids, ativa=True).update(
        ativa=False, encerrada_em=timezone.now()
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def api_painel_intervencoes_encerrar(request):
    """
    Encerra a intervenção de vários alunos de uma vez (arrastar de EM INTERVENÇÃO
    para SEUS ALUNOS). Corpo: ``{"alunos": [ids]}``.
    """
    _, fonte = painel.coletar_alunos()
    negado = _exige_login(request, fonte)
    if negado:
        return negado
    dados = request.data if isinstance(request.data, dict) else {}
    try:
        ids = sorted({int(i) for i in dados.get("alunos") or []})
    except (TypeError, ValueError):
        ids = []
    if not ids:
        return Response({"alunos": ["Selecione ao menos um aluno."]}, status=status.HTTP_400_BAD_REQUEST)
    return Response({"encerradas": _encerrar(request, fonte, ids)}, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def api_meu_desempenho(request):
    """
    Visão individual do aluno autenticado: notas, frequência, risco pessoal,
    recomendações, turmas e avisos de WhatsApp recebidos.
    """
    user = request.user
    perfil = getattr(user, "perfil", None)
    ra = (getattr(perfil, "matricula_ra", "") or "").strip()

    estudante = None
    if ra:
        estudante = Estudante.objects.filter(matricula=ra, ativo=True).prefetch_related("registros_academicos__turma").first()
    if not estudante and user.email:
        estudante = Estudante.objects.filter(email__iexact=user.email, ativo=True).prefetch_related("registros_academicos__turma").first()

    if not estudante:
        return Response(
            {
                "vinculado": False,
                "estudante": {
                    "nome": user.get_full_name() or user.username,
                    "matricula": ra or "—",
                    "curso": getattr(perfil, "curso", "") or "Não vinculado",
                    "email": user.email or "",
                    "telefone": getattr(perfil, "telefone", "") or "",
                },
                "resumo": {"media": None, "frequencia": None, "risco": 0, "nivel": "SEM DADOS", "status": "Sem dados"},
                "motivos": ["Nenhuma matrícula acadêmica (RA) vinculada a esta conta ainda."],
                "recomendacoes": ["Preencha seu RA em 'Meu perfil' ou peça à coordenação para vincular sua matrícula."],
                "notas": [],
                "turmas": [],
                "avisos": [],
            },
            status=status.HTTP_200_OK,
        )

    registros = list(estudante.registros_academicos.select_related("turma", "turma__local_aula").order_by("-periodo", "turma__nome"))
    regs_calc = [
        {"periodo": r.periodo or "", "disciplina": r.turma.nome, "nota": painel._num(r.nota), "frequencia": painel._num(r.frequencia)}
        for r in registros
    ]
    risco = painel.calcular_risco(estudante.nome, estudante.matricula, regs_calc)
    notas_validas = [r["nota"] for r in regs_calc if r["nota"] is not None]
    freqs_validas = [r["frequencia"] for r in regs_calc if r["frequencia"] is not None]
    media_geral = round(statistics.mean(notas_validas), 2) if notas_validas else None
    freq_media = round(statistics.mean(freqs_validas), 1) if freqs_validas else None

    notas_detalhes = []
    for r in registros:
        n_val = painel._num(r.nota)
        f_val = painel._num(r.frequencia)
        if r.situacao_original:
            sit = r.situacao_original
        elif n_val is None or f_val is None:
            sit = "Em curso"
        elif n_val >= 6.0 and f_val >= 75.0:
            sit = "Aprovado"
        elif n_val >= 4.0 and f_val >= 75.0:
            sit = "Recuperação"
        else:
            sit = "Alerta"
        notas_detalhes.append({
            "disciplina": r.turma.nome,
            "codigo": r.turma.codigo,
            "periodo": r.periodo or "2026/2",
            "nota": round(n_val, 1) if n_val is not None else None,
            "frequencia": round(f_val, 1) if f_val is not None else None,
            "situacao": sit,
        })

    turmas_qs = estudante.turmas.filter(ativa=True).select_related("local_aula").order_by("nome")
    if not turmas_qs.exists():
        # Turmas cursadas via registros acadêmicos
        turmas_ids = [r.turma_id for r in registros if r.turma_id]
        turmas_qs = Turma.objects.filter(id__in=turmas_ids, ativa=True).select_related("local_aula").order_by("nome")

    turmas_detalhes = [
        {
            "id": t.id,
            "codigo": t.codigo,
            "nome": t.nome,
            "professor": t.professor or "A definir",
            "dia_semana": t.dia_semana or "",
            "horario": t.horario or "",
            "link_grupo_whatsapp": t.link_grupo_whatsapp or "",
            "local": (
                f"{t.local_aula.sala} · {t.local_aula.bloco}"
                if t.local_aula else "Local não alocado"
            ),
            "bloco": t.local_aula.bloco if t.local_aula else "",
        }
        for t in turmas_qs
    ]

    from comunidade.models import LogNotificacaoWhatsApp
    avisos = [
        {
            "id": log.id,
            "tipo": log.tipo_notificacao,
            "mensagem": log.mensagem,
            "status": log.status_envio,
            "criado_em": log.criado_em.isoformat(),
        }
        for log in LogNotificacaoWhatsApp.objects.filter(estudante=estudante)[:10]
    ]

    return Response(
        {
            "vinculado": True,
            "estudante": {
                "id": estudante.id,
                "nome": estudante.nome,
                "matricula": estudante.matricula,
                "curso": estudante.curso,
                "email": estudante.email,
                "telefone": estudante.telefone,
            },
            "resumo": {
                "media": media_geral,
                "frequencia": freq_media,
                "risco": risco["score"],
                "nivel": risco["nivel"],
                "status": painel.STATUS_POR_NIVEL[risco["nivel"]],
            },
            "motivos": risco["motivos"],
            "recomendacoes": risco["recomendacoes"],
            "notas": notas_detalhes,
            "turmas": turmas_detalhes,
            "avisos": avisos,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["DELETE"])
@permission_classes([AllowAny])
def api_painel_intervencao_encerrar(request, aluno_id):
    """Encerra a intervenção ativa de um aluno (ele volta para SEUS ALUNOS)."""
    _, fonte = painel.coletar_alunos()
    negado = _exige_login(request, fonte)
    if negado:
        return negado
    if not _encerrar(request, fonte, [aluno_id]):
        return Response({"detail": "Aluno sem intervenção ativa."}, status=status.HTTP_404_NOT_FOUND)
    return Response(status=status.HTTP_204_NO_CONTENT)
