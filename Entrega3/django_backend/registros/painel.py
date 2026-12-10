"""
Painel do SIMPA (telas Dashboard e Alunos do protótipo do Figma).

Concentra o cálculo dos indicadores, da classificação de risco por aluno e da
listagem paginada usada pela interface. Funciona com o banco real e, quando ainda
não há estudantes cadastrados, com os dados de demonstração de ``views.py``.
"""
import statistics
import unicodedata

from django.db.models import Prefetch

from estudantes.models import Estudante
from .models import RegistroAcademico


# ---------------------------------------------------------------------------
# Classificação de risco (rótulos usados na interface)
# ---------------------------------------------------------------------------
STATUS_POR_NIVEL = {
    "BAIXO": "Regular",
    "MÉDIO": "Atenção",
    "ALTO": "Crítico",
    "SEM DADOS": "Sem dados",
}
ORDEM_STATUS = ["Crítico", "Atenção", "Regular", "Sem dados"]

# Frequência estimada para os dados de demonstração: cada falta equivale a uma
# aula de um semestre com 40 encontros (2,5% da frequência).
PERCENTUAL_POR_FALTA_DEMO = 2.5


def _num(valor):
    """Converte Decimal/str/float em float, preservando valores ausentes."""
    if valor is None or valor == "":
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def calcular_risco(nome, ra, registros):
    """
    RF09 — Motor heurístico de risco a partir de uma lista de registros
    ``{"nota": float|None, "frequencia": float|None}``.

    Valores ausentes (nota ou frequência ainda não lançadas) são ignorados, em vez
    de interromper o cálculo.
    """
    notas = [r["nota"] for r in registros if r["nota"] is not None]
    frequencias = [r["frequencia"] for r in registros if r["frequencia"] is not None]

    if not notas and not frequencias:
        return {
            "aluno": nome,
            "ra": ra,
            "score": 0,
            "nivel": "SEM DADOS",
            "motivos": ["Sem notas ou frequência lançadas até o momento."],
            "alertas": [{"texto": "Sem notas ou frequência lançadas", "gravidade": "neutro"}],
            "recomendacoes": ["Cadastrar avaliações e frequência para calcular o risco."],
        }

    reprovacoes = sum(
        1 for r in registros
        if (r["nota"] is not None and r["nota"] < 4.0)
        or (r["frequencia"] is not None and r["frequencia"] < 75.0)
    )
    recuperacoes = sum(
        1 for r in registros
        if r["nota"] is not None and 4.0 <= r["nota"] < 6.0
        and (r["frequencia"] is None or r["frequencia"] >= 75.0)
    )

    score = 0
    alertas = []  # {"texto", "gravidade": "critico"|"atencao"} — ordem de relevância
    recomendacoes = []

    def alerta(texto, gravidade):
        alertas.append({"texto": texto, "gravidade": gravidade})

    if notas:
        media_geral = statistics.mean(notas)
        if media_geral < 5.0:
            score += 40
            alerta(f"Média geral crítica: {media_geral:.1f}", "critico")
            recomendacoes.append("Agendar reforço acadêmico com tutoria individual")
        elif media_geral < 6.5:
            score += 20
            alerta(f"Média geral abaixo: {media_geral:.1f}", "atencao")
            recomendacoes.append("Participar de grupos de estudo e monitorias")

    if frequencias:
        media_freq = statistics.mean(frequencias)
        if media_freq < 75.0:
            score += 35
            alerta(f"Frequência abaixo: {media_freq:.1f}%", "critico" if media_freq < 60.0 else "atencao")
            recomendacoes.append("Entrar em contato com a coordenação para justificar faltas")
        elif media_freq < 85.0:
            score += 15
            alerta(f"Frequência abaixo: {media_freq:.1f}%", "atencao")

    if reprovacoes > 0:
        score += 25 * reprovacoes
        alerta(f"Reprovação em {reprovacoes:02d} disciplina{'s' if reprovacoes > 1 else ''}", "critico")
        recomendacoes.append("Considerar reoferta com acompanhamento pedagógico")

    if recuperacoes > 0:
        score += 10 * recuperacoes
        alerta(f"Recuperação em {recuperacoes:02d} disciplina{'s' if recuperacoes > 1 else ''}", "atencao")
        recomendacoes.append("Focar nas avaliações de recuperação com revisão dirigida")

    score = min(score, 100)
    if score <= 25:
        nivel = "BAIXO"
    elif score <= 55:
        nivel = "MÉDIO"
    else:
        nivel = "ALTO"

    if not recomendacoes:
        recomendacoes.append("Manter o bom desempenho e buscar atividades extracurriculares")

    return {
        "aluno": nome,
        "ra": ra,
        "score": score,
        "nivel": nivel,
        "motivos": [a["texto"] for a in alertas],
        "alertas": alertas,
        "recomendacoes": recomendacoes,
    }


# ---------------------------------------------------------------------------
# Coleta de dados (banco ou demonstração)
# ---------------------------------------------------------------------------
def _alunos_do_banco():
    registros = RegistroAcademico.objects.select_related("turma").order_by()
    estudantes = (
        Estudante.objects.filter(ativo=True)
        .prefetch_related(Prefetch("registros_academicos", queryset=registros))
        .order_by("nome")
    )
    alunos = []
    for est in estudantes:
        alunos.append({
            "id": est.id,
            "nome": est.nome,
            "matricula": est.matricula,
            "email": est.email,
            "telefone": getattr(est, "telefone", "") or "",
            "curso": est.curso or "Sem curso",
            "registros": [
                {
                    "periodo": r.periodo or "",
                    "disciplina": r.turma.nome,
                    "nota": _num(r.nota),
                    "frequencia": _num(r.frequencia),
                }
                for r in est.registros_academicos.all()
            ],
        })
    return alunos


def _alunos_demo():
    from .views import DEMO_ALUNOS, DEMO_MATRICULAS

    alunos = []
    for a in DEMO_ALUNOS:
        registros = [
            {
                "periodo": "2026/2",
                "disciplina": m["disciplina"],
                "nota": float(m["media"]),
                "frequencia": max(0.0, 100.0 - m["faltas"] * PERCENTUAL_POR_FALTA_DEMO),
            }
            for m in DEMO_MATRICULAS
            if m["aluno_id"] == a["id"]
        ]
        alunos.append({
            "id": a["id"],
            "nome": a["nome"],
            "matricula": a["ra"],
            "email": a["email"],
            "telefone": a.get("telefone", ""),
            "curso": a.get("curso", "Sem curso"),
            "registros": registros,
        })
    return alunos


def coletar_alunos():
    """Retorna ``(alunos, fonte)``; usa a demonstração enquanto o banco estiver vazio."""
    if Estudante.objects.filter(ativo=True).exists():
        return _alunos_do_banco(), "banco"
    return _alunos_demo(), "demo"


def risco_demo(aluno_id):
    """Análise de risco de um aluno da demonstração, com o mesmo motor da interface."""
    aluno = next((a for a in _alunos_demo() if a["id"] == aluno_id), None)
    if not aluno:
        return None
    return calcular_risco(aluno["nome"], aluno["matricula"], aluno["registros"])


# ---------------------------------------------------------------------------
# Resumos por aluno e indicadores
# ---------------------------------------------------------------------------
def _media(valores):
    return statistics.mean(valores) if valores else None


def resumir_aluno(aluno, registros=None):
    registros = aluno["registros"] if registros is None else registros
    notas = [r["nota"] for r in registros if r["nota"] is not None]
    freqs = [r["frequencia"] for r in registros if r["frequencia"] is not None]
    risco = calcular_risco(aluno["nome"], aluno["matricula"], registros)
    media = _media(notas)
    frequencia = _media(freqs)
    return {
        "id": aluno["id"],
        "nome": aluno["nome"],
        "matricula": aluno["matricula"],
        "email": aluno["email"],
        "telefone": aluno.get("telefone", ""),
        "curso": aluno["curso"],
        "media": round(media, 1) if media is not None else None,
        "frequencia": round(frequencia, 1) if frequencia is not None else None,
        "risco": risco["score"],
        "nivel": risco["nivel"],
        "status": STATUS_POR_NIVEL[risco["nivel"]],
        "disciplinas": len(registros),
        # Alerta mais relevante, exibido na coluna ANÁLISE (tela Intervenções)
        "analise": risco["alertas"][0] if risco["alertas"] else {"texto": "Sem alertas", "gravidade": "neutro"},
    }


def _indicadores(alunos, registros_por_aluno):
    notas, freqs = [], []
    criticos = 0
    for aluno in alunos:
        regs = registros_por_aluno(aluno)
        notas += [r["nota"] for r in regs if r["nota"] is not None]
        freqs += [r["frequencia"] for r in regs if r["frequencia"] is not None]
        if regs and calcular_risco(aluno["nome"], aluno["matricula"], regs)["nivel"] == "ALTO":
            criticos += 1
    return {
        "media_geral": round(statistics.mean(notas), 2) if notas else None,
        "frequencia_media": round(statistics.mean(freqs), 1) if freqs else None,
        "desvio_padrao": round(statistics.stdev(notas), 2) if len(notas) > 1 else None,
        "risco_critico": criticos,
    }


def _delta(atual, anterior, casas):
    if atual is None or anterior is None:
        return None
    return round(atual - anterior, casas)


def montar_resumo(alunos):
    """
    Indicadores do Dashboard. A variação de cada indicador compara o valor atual
    com o valor calculado sem o período letivo mais recente (``periodo_atual``).
    """
    periodos = sorted({r["periodo"] for a in alunos for r in a["registros"] if r["periodo"]})
    atual = _indicadores(alunos, lambda a: a["registros"])

    variacao = {chave: None for chave in atual}
    periodo_atual = periodos[-1] if periodos else None
    periodo_anterior = periodos[-2] if len(periodos) > 1 else None
    if periodo_anterior:
        anterior = _indicadores(
            alunos, lambda a: [r for r in a["registros"] if r["periodo"] != periodo_atual]
        )
        variacao = {
            "media_geral": _delta(atual["media_geral"], anterior["media_geral"], 2),
            "frequencia_media": _delta(atual["frequencia_media"], anterior["frequencia_media"], 1),
            "desvio_padrao": _delta(atual["desvio_padrao"], anterior["desvio_padrao"], 2),
            "risco_critico": atual["risco_critico"] - anterior["risco_critico"],
        }

    resumos = [resumir_aluno(a) for a in alunos]
    contagem_status = {s: 0 for s in ORDEM_STATUS}
    for r in resumos:
        contagem_status[r["status"]] += 1

    return {
        "indicadores": atual,
        "variacao": variacao,
        "periodo_atual": periodo_atual,
        "periodo_anterior": periodo_anterior,
        "total_alunos": len(resumos),
        "status": contagem_status,
        "alunos": [
            {k: r[k] for k in ("id", "nome", "matricula", "curso", "media", "frequencia", "risco", "status")}
            for r in resumos
        ],
    }


# ---------------------------------------------------------------------------
# Listagem (tela Alunos)
# ---------------------------------------------------------------------------
def _normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


STATUS_POR_FILTRO = {
    "critico": "Crítico",
    "atencao": "Atenção",
    "regular": "Regular",
    "sem_dados": "Sem dados",
}

CAMPOS_ORDENACAO = {"nome", "curso", "media", "frequencia", "risco", "status"}


def listar_alunos(resumos, busca="", status="", ordenar="-risco", pagina=1, por_pagina=10):
    if busca:
        termo = _normalizar(busca)
        resumos = [
            r for r in resumos
            if termo in _normalizar(r["nome"]) or termo in _normalizar(r["matricula"])
            or termo in _normalizar(r["curso"])
        ]

    contagens = {"todos": len(resumos)}
    for chave, rotulo in STATUS_POR_FILTRO.items():
        contagens[chave] = sum(1 for r in resumos if r["status"] == rotulo)

    if status in STATUS_POR_FILTRO:
        resumos = [r for r in resumos if r["status"] == STATUS_POR_FILTRO[status]]

    decrescente = ordenar.startswith("-")
    campo = ordenar.lstrip("-")
    if campo not in CAMPOS_ORDENACAO:
        campo, decrescente = "risco", True

    def chave(r):
        valor = r[campo]
        if campo == "status":
            valor = ORDEM_STATUS.index(valor)
        elif campo in ("nome", "curso"):
            valor = _normalizar(valor)
        # Valores ausentes sempre no fim da lista
        ausente = valor is None
        return (ausente if not decrescente else not ausente, valor if valor is not None else 0)

    resumos = sorted(resumos, key=lambda r: _normalizar(r["nome"]))
    resumos = sorted(resumos, key=chave, reverse=decrescente)

    total = len(resumos)
    if por_pagina and por_pagina > 0:
        total_paginas = max(1, -(-total // por_pagina))
        pagina = min(max(1, pagina), total_paginas)
        inicio = (pagina - 1) * por_pagina
        pagina_resultados = resumos[inicio:inicio + por_pagina]
    else:
        total_paginas, pagina, inicio = 1, 1, 0
        pagina_resultados = resumos

    return {
        "total": total,
        "contagens": contagens,
        "pagina": pagina,
        "por_pagina": por_pagina,
        "total_paginas": total_paginas,
        "inicio": inicio + 1 if total else 0,
        "fim": inicio + len(pagina_resultados),
        "ordenar": ("-" if decrescente else "") + campo,
        "resultados": pagina_resultados,
    }
