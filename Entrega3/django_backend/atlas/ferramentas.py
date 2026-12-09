"""
Ferramentas do Atlas: funções que consultam os dados do SIMPA.

São usadas tanto pelo modelo da OpenAI (via *function calling*) quanto pelo modo
simples, que responde sem chave de API. Cada ferramenta devolve um dicionário
pequeno, só com o necessário para a resposta (o e-mail dos alunos, por exemplo,
não é enviado ao modelo).
"""
import difflib
import re
import statistics
import unicodedata
from collections import Counter

from campus.models import PontoCampus
from registros import painel
from registros.models import Intervencao
from registros.views import _intervencoes_ativas


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def normalizar(texto):
    texto = unicodedata.normalize("NFD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", texto.lower())).strip()


PALAVRAS_VAZIAS = {"de", "da", "do", "das", "dos", "e", "a", "o", "ao", "em", "no", "na", "para", "com"}


def _tokens(texto):
    return [t for t in normalizar(texto).split() if t not in PALAVRAS_VAZIAS]


class SemPermissao(Exception):
    """A pessoa não pode ver dados de alunos."""


class Contexto:
    """Quem está perguntando e de onde vêm os dados (banco ou demonstração)."""

    def __init__(self, request):
        self.request = request
        self.user = request.user
        self._alunos = None

    @property
    def alunos(self):
        if self._alunos is None:
            self._alunos, self.fonte = painel.coletar_alunos()
        return self._alunos

    @property
    def pode_ver_alunos(self):
        # Na demonstração os alunos são fictícios; no banco real, só a equipe vê.
        if self.user.is_staff:
            return True
        self.alunos  # carrega a fonte
        return self.fonte == "demo"

    def exigir_alunos(self):
        if not self.pode_ver_alunos:
            raise SemPermissao("Somente a equipe pedagógica pode consultar dados de alunos.")


# ---------------------------------------------------------------------------
# Busca de alunos, cursos e locais
# ---------------------------------------------------------------------------
def encontrar_alunos(alunos, consulta):
    """Alunos cujo nome ou matrícula correspondem à consulta (melhores primeiro)."""
    alvo = normalizar(consulta)
    if not alvo:
        return []
    digitos = re.sub(r"\D", "", consulta or "")
    exatos, parciais = [], []
    termos = _tokens(consulta)
    for a in alunos:
        nome = normalizar(a["nome"])
        if digitos and len(digitos) >= 4 and digitos == re.sub(r"\D", "", str(a["matricula"])):
            exatos.append(a)
        elif nome == alvo or nome in alvo:
            exatos.append(a)
        elif termos:
            partes = nome.split()
            achados = sum(1 for t in termos if t in partes)
            if achados == len(termos) or achados >= 2:
                parciais.append((achados, a))
    if exatos:
        return exatos
    parciais.sort(key=lambda x: -x[0])
    return [a for _, a in parciais]


def alunos_parecidos(alunos, consulta, n=3):
    """Nomes próximos (erros de digitação ou nome incompleto)."""
    por_nome = {normalizar(a["nome"]): a["nome"] for a in alunos}
    alvo = normalizar(consulta)
    achados = difflib.get_close_matches(alvo, list(por_nome), n=n, cutoff=0.6)
    if len(achados) < n:
        primeiro = alvo.split()[0] if alvo else ""
        achados += [k for k in por_nome if primeiro and k.split()[:1] == [primeiro] and k not in achados][: n - len(achados)]
    return [por_nome[k] for k in achados]


def sugestoes(ctx):
    """Sugestões da tela inicial, com nomes que existem nos dados desta instalação."""
    campus = "Onde fica o curso de Inteligência Artificial?"
    if not ctx.pode_ver_alunos or not ctx.alunos:
        return [campus, "Como posso chegar à FTT?", "Onde fica a Biblioteca?"]
    resumos = [painel.resumir_aluno(a) for a in ctx.alunos]
    em_risco = max(resumos, key=lambda r: (r["risco"], r["nome"] == "Bruno Henrique Lima"))
    cursos = Counter(a["curso"] for a in ctx.alunos)
    curso = "Engenharia de Software" if "Engenharia de Software" in cursos else cursos.most_common(1)[0][0]
    return [
        f"Como posso intervir no aluno {em_risco['nome']}?",
        f"Faça uma análise dos indicadores do curso de {curso}",
        campus,
    ]


def alunos_citados(alunos, texto):
    """Alunos cujo nome aparece em uma frase livre (modo simples)."""
    frase = f" {normalizar(texto)} "
    achados = [a for a in alunos if f" {normalizar(a['nome'])} " in frase]
    if achados:
        return achados
    # Nome e sobrenome (ex.: "Bruno Lima")
    palavras = set(frase.split())
    candidatos = []
    for a in alunos:
        partes = [p for p in normalizar(a["nome"]).split() if p not in PALAVRAS_VAZIAS]
        if len(partes) >= 2 and partes[0] in palavras and any(p in palavras for p in partes[1:]):
            candidatos.append(a)
    return candidatos


def encontrar_curso(alunos, consulta):
    cursos = sorted({a["curso"] for a in alunos})
    alvo = normalizar(consulta)
    if not alvo:
        return None
    for c in cursos:
        if normalizar(c) == alvo or normalizar(c) in alvo:
            return c
    termos = set(_tokens(consulta))
    melhor = max(cursos, key=lambda c: len(termos & set(_tokens(c))), default=None)
    if melhor and termos & set(_tokens(melhor)):
        return melhor
    # Siglas usuais (ES, IA, ADS...)
    for c in cursos:
        sigla = "".join(p[0] for p in _tokens(c))
        if sigla and re.search(rf"\b{sigla}\b", alvo):
            return c
    return None


def _ponto_dict(p):
    return {
        "codigo": p.codigo, "nome": p.nome, "descricao": p.descricao,
        "latitude": float(p.latitude), "longitude": float(p.longitude),
    }


def encontrar_local(consulta):
    """Ponto do campus (e o local dentro dele, se houver) que melhor corresponde à consulta."""
    alvo = normalizar(consulta)
    if not alvo:
        return None
    pontos = list(PontoCampus.objects.filter(ativo=True).prefetch_related("locais"))
    frase = f" {alvo} "

    # "Bloco C", "bloco ct"
    m = re.search(r"\bbloco ([a-z]{1,3})\b", alvo)
    if m:
        for p in pontos:
            if normalizar(p.codigo) == m.group(1):
                return {"ponto": p, "local": None}

    melhor, pontos_melhor = None, 0
    for p in pontos:
        candidatos = [(normalizar(p.nome), None)] + [(normalizar(l.nome), l) for l in p.locais.all()]
        for nome, local in candidatos:
            if not nome:
                continue
            if f" {nome} " in frase or alvo == nome:
                nota = 100 + len(nome)  # nome inteiro citado: o mais longo vence
            else:
                termos = set(_tokens(consulta))
                comuns = termos & set(_tokens(nome))
                if not comuns:
                    continue
                nota = 50 * len(comuns) / max(len(set(_tokens(nome))), 1)
                if nota < 25:
                    continue
            if nota > pontos_melhor:
                melhor, pontos_melhor = {"ponto": p, "local": local}, nota
    return melhor


# ---------------------------------------------------------------------------
# Ferramentas
# ---------------------------------------------------------------------------
SUGESTOES_POR_ALERTA = [
    (r"frequencia", "Reunião com a coordenação", "A frequência está abaixo do esperado; vale entender o motivo das faltas."),
    (r"media geral critica", "Tutoria individual", "Média geral crítica pede acompanhamento próximo e plano de estudos."),
    (r"media geral abaixo", "Monitoria", "Média abaixo do ideal; monitorias e grupos de estudo ajudam a recuperar o ritmo."),
    (r"reprovacao", "Reforço acadêmico", "Há reprovação em disciplina; reforço direcionado evita nova retenção."),
    (r"recuperacao", "Reforço acadêmico", "Há disciplina em recuperação; revisão dirigida antes da prova."),
]


def _sugestoes(risco, disciplinas_fracas):
    vistos, sugestoes = set(), []
    for alerta in risco["alertas"]:
        texto = normalizar(alerta["texto"])
        for padrao, tipo, motivo in SUGESTOES_POR_ALERTA:
            if re.search(padrao, texto) and tipo not in vistos:
                vistos.add(tipo)
                if tipo == "Reforço acadêmico" and disciplinas_fracas:
                    motivo += f" Foco em: {', '.join(disciplinas_fracas)}."
                sugestoes.append({"tipo": tipo, "motivo": motivo})
    if risco["nivel"] == "ALTO" and "Acompanhamento psicopedagógico" not in vistos:
        sugestoes.append({
            "tipo": "Acompanhamento psicopedagógico",
            "motivo": "Risco alto de evasão; uma escuta inicial ajuda a identificar causas fora da sala de aula.",
        })
    if not sugestoes:
        sugestoes.append({"tipo": "Mentoria acadêmica", "motivo": "Sem alertas: manter o acompanhamento regular."})
    return sugestoes[:3]


def analisar_aluno(ctx, aluno):
    ctx.exigir_alunos()
    achados = encontrar_alunos(ctx.alunos, aluno)
    if not achados:
        return {
            "encontrado": False,
            "mensagem": f"Nenhum aluno corresponde a “{aluno}”.",
            "parecidos": alunos_parecidos(ctx.alunos, aluno),
        }
    if len(achados) > 1:
        return {
            "encontrado": False,
            "mensagem": "Mais de um aluno corresponde à busca. Pergunte qual deles.",
            "candidatos": [{"nome": a["nome"], "matricula": a["matricula"], "curso": a["curso"]} for a in achados[:6]],
        }
    a = achados[0]
    resumo = painel.resumir_aluno(a)
    risco = painel.calcular_risco(a["nome"], a["matricula"], a["registros"])
    disciplinas = [
        {
            "disciplina": r["disciplina"], "periodo": r["periodo"],
            "nota": r["nota"], "frequencia": round(r["frequencia"], 1) if r["frequencia"] is not None else None,
        }
        for r in a["registros"]
    ]
    fracas = [
        d["disciplina"] for d in disciplinas
        if (d["nota"] is not None and d["nota"] < 6) or (d["frequencia"] is not None and d["frequencia"] < 75)
    ]
    intervencao = _intervencoes_ativas(ctx.request, ctx.fonte).get(a["id"])
    return {
        "encontrado": True,
        "aluno": {
            "id": a["id"], "nome": a["nome"], "matricula": a["matricula"], "curso": a["curso"],
            "media": resumo["media"], "frequencia": resumo["frequencia"],
            "risco": risco["score"], "status": resumo["status"],
        },
        "alertas": [al["texto"] for al in risco["alertas"]],
        "disciplinas": disciplinas,
        "recomendacoes_do_motor": risco["recomendacoes"],
        "sugestoes_de_intervencao": _sugestoes(risco, fracas),
        "intervencao_ativa": intervencao,
        "tipos_de_intervencao": Intervencao.TIPOS,
    }


def indicadores_curso(ctx, curso=""):
    ctx.exigir_alunos()
    alunos = ctx.alunos
    nome_curso = None
    if curso:
        nome_curso = encontrar_curso(alunos, curso)
        if not nome_curso:
            return {
                "encontrado": False,
                "mensagem": f"Não encontrei o curso “{curso}”.",
                "cursos": sorted({a["curso"] for a in alunos}),
            }
        alunos = [a for a in alunos if a["curso"] == nome_curso]
    resumo = painel.montar_resumo(alunos)
    criticos = sorted(
        (r for r in resumo["alunos"] if r["status"] in ("Crítico", "Atenção")),
        key=lambda r: -r["risco"],
    )
    return {
        "encontrado": True,
        "curso": nome_curso or "Todos os cursos",
        "graficos": _graficos(resumo["alunos"]),
        "total_alunos": resumo["total_alunos"],
        "indicadores": resumo["indicadores"],
        "variacao_em_relacao_ao_periodo_anterior": resumo["variacao"],
        "periodo_atual": resumo["periodo_atual"],
        "alunos_por_status": resumo["status"],
        "alunos_que_pedem_atencao": [
            {k: r[k] for k in ("nome", "media", "frequencia", "risco", "status")} for r in criticos[:6]
        ],
    }


FAIXAS_MEDIA = [(0, 4, "0 a 4"), (4, 6, "4 a 6"), (6, 8, "6 a 8"), (8, 10.01, "8 a 10")]
FAIXAS_FREQUENCIA = [(0, 60, "abaixo de 60%"), (60, 75, "60% a 75%"), (75, 90, "75% a 90%"), (90, 100.01, "90% ou mais")]


def _faixas(valores, faixas):
    return {rotulo: sum(1 for v in valores if ini <= v < fim) for ini, fim, rotulo in faixas}


def _correlacao(pares):
    pares = [(x, y) for x, y in pares if x is not None and y is not None]
    if len(pares) < 3:
        return None
    try:
        return round(statistics.correlation([x for x, _ in pares], [y for _, y in pares]), 2)
    except statistics.StatisticsError:  # valores constantes
        return None


def _graficos(alunos):
    """Os mesmos dados dos gráficos do Dashboard (distribuição, histograma e correlação)."""
    medias = [a["media"] for a in alunos if a["media"] is not None]
    freqs = [a["frequencia"] for a in alunos if a["frequencia"] is not None]
    return {
        "alunos_por_faixa_de_media": _faixas(medias, FAIXAS_MEDIA),
        "alunos_por_faixa_de_frequencia": _faixas(freqs, FAIXAS_FREQUENCIA),
        "correlacao_media_frequencia": _correlacao([(a["media"], a["frequencia"]) for a in alunos]),
        "correlacao_media_risco": _correlacao([(a["media"], a["risco"]) for a in alunos]),
        "correlacao_frequencia_risco": _correlacao([(a["frequencia"], a["risco"]) for a in alunos]),
    }


def listar_alunos(ctx, status="", curso="", limite=10):
    ctx.exigir_alunos()
    alunos = ctx.alunos
    if curso:
        nome_curso = encontrar_curso(alunos, curso)
        alunos = [a for a in alunos if a["curso"] == nome_curso] if nome_curso else []
    resumos = [painel.resumir_aluno(a) for a in alunos]
    if status:
        alvo = normalizar(status)
        resumos = [r for r in resumos if normalizar(r["status"]) == alvo]
    resumos.sort(key=lambda r: -r["risco"])
    limite = max(1, min(int(limite or 10), 25))
    return {
        "total": len(resumos),
        "alunos": [
            {k: r[k] for k in ("nome", "matricula", "curso", "media", "frequencia", "risco", "status")}
            | {"principal_alerta": r["analise"]["texto"]}
            for r in resumos[:limite]
        ],
    }


def localizar_no_campus(ctx, destino):
    achado = encontrar_local(destino)
    if not achado:
        blocos = list(PontoCampus.objects.filter(ativo=True, tipo="bloco").values_list("nome", "descricao"))
        return {
            "encontrado": False,
            "mensagem": f"Não encontrei “{destino}” no Guia Acadêmico.",
            "blocos": [f"{n} — {d}" if d else n for n, d in blocos],
        }
    p, l = achado["ponto"], achado["local"]
    return {
        "encontrado": True,
        "destino": l.nome if l else p.nome,
        "ponto": _ponto_dict(p),
        "endereco": l.endereco if l else p.nome,
        "outros_servicos_no_local": [x.nome for x in p.locais.all() if not l or x.id != l.id][:8],
        "dica": "No cartão do mapa, “Como chegar” abre a tela Mapa com a rota a partir da sua localização.",
    }


def propor_intervencao(ctx, aluno, tipo, responsavel="", prazo=""):
    """Não grava nada: devolve uma proposta que a pessoa confirma na interface."""
    ctx.exigir_alunos()
    achados = encontrar_alunos(ctx.alunos, aluno)
    if len(achados) != 1:
        return {"proposta": False, "mensagem": "Identifique um único aluno antes de propor a intervenção."}
    if tipo not in Intervencao.TIPOS:
        return {"proposta": False, "mensagem": "Tipo inválido.", "tipos": Intervencao.TIPOS}
    if prazo and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", prazo):
        prazo = ""
    a = achados[0]
    return {
        "proposta": True,
        "aluno": {"id": a["id"], "nome": a["nome"]},
        "tipo": tipo,
        "responsavel": (responsavel or "")[:150],
        "prazo": prazo or None,
        "mensagem": "A proposta aparece como um cartão; a intervenção só é registrada se a pessoa confirmar.",
    }


# ---------------------------------------------------------------------------
# Gráficos na conversa (os mesmos do Dashboard)
# ---------------------------------------------------------------------------
TIPOS_GRAFICO = ["distribuicao", "dispersao", "proporcao", "comparacao"]
METRICAS_GRAFICO = {"media": "média", "frequencia": "frequência", "risco": "risco de evasão"}
FAIXAS_RISCO = [(0, 30, "até 30%"), (30, 60, "30% a 60%"), (60, 100.01, "60% ou mais")]
FAIXAS_POR_METRICA = {"media": FAIXAS_MEDIA, "frequencia": FAIXAS_FREQUENCIA, "risco": FAIXAS_RISCO}


def _media_de(valores, casas=1):
    valores = [v for v in valores if v is not None]
    return round(statistics.mean(valores), casas) if valores else None


def gerar_grafico(ctx, tipo, curso="", metrica="media", agrupar="status"):
    """
    Monta um gráfico para a conversa. O modelo recebe só o resumo (contagens, médias e
    correlação); os dados de cada aluno vão no ``_anexo``, que vira o cartão do gráfico.
    """
    ctx.exigir_alunos()
    if tipo not in TIPOS_GRAFICO:
        return {"encontrado": False, "mensagem": "Tipo de gráfico inválido.", "tipos": TIPOS_GRAFICO}
    metrica = metrica if metrica in METRICAS_GRAFICO else "media"
    agrupar = agrupar if agrupar in ("status", "curso") else "status"
    todos = ctx.alunos
    cursos = sorted({a["curso"] for a in todos})
    alunos, nome_curso = todos, None
    if curso and tipo != "comparacao":
        nome_curso = encontrar_curso(todos, curso)
        if not nome_curso:
            return {"encontrado": False, "mensagem": f"Não encontrei o curso “{curso}”.", "cursos": cursos}
        alunos = [a for a in todos if a["curso"] == nome_curso]
    resumos = [
        {k: r[k] for k in ("id", "nome", "matricula", "curso", "media", "frequencia", "risco", "status")}
        for r in (painel.resumir_aluno(a) for a in alunos)
    ]
    escopo = nome_curso or "Todos os cursos"
    anexo = {"grafico": tipo, "cursos": cursos, "curso": nome_curso, "subtitulo": f"{escopo} · {len(resumos)} alunos"}

    if tipo == "distribuicao":
        series = {}
        for r in resumos:
            if r[metrica] is not None:
                series.setdefault(r["curso"], []).append(r[metrica])
        resumo = {
            c: {"alunos": len(v), "media": _media_de(v), "por_faixa": _faixas(v, FAIXAS_POR_METRICA[metrica])}
            for c, v in series.items()
        }
        titulo = f"Distribuição de {METRICAS_GRAFICO[metrica]}"
        anexo |= {"metrica": metrica, "series": series}
    elif tipo == "dispersao":
        pontos = [r for r in resumos if r["media"] is not None and r["frequencia"] is not None]
        baixos = sorted((r for r in pontos if r["media"] < 6 and r["frequencia"] < 75), key=lambda r: -r["risco"])
        resumo = {
            "alunos_no_grafico": len(pontos),
            "correlacao_media_frequencia": _correlacao([(r["media"], r["frequencia"]) for r in pontos]),
            "media_abaixo_de_6_e_frequencia_abaixo_de_75": len(baixos),
            "nesse_grupo": [r["nome"] for r in baixos[:5]],
        }
        titulo = "Média × frequência"
        anexo |= {"pontos": pontos}
    elif tipo == "proporcao":
        if agrupar == "status":
            contagem = Counter(r["status"] for r in resumos)
            fatias = [{"nome": s, "valor": contagem.get(s, 0)} for s in painel.ORDEM_STATUS
                      if contagem.get(s, 0) or s != "Sem dados"]
            titulo = "Proporção por nível de risco"
        else:
            contagem = Counter(r["curso"] for r in resumos)
            fatias = [{"nome": c, "valor": n} for c, n in sorted(contagem.items())]
            titulo = "Proporção por curso"
        total = sum(f["valor"] for f in fatias) or 1
        resumo = {f["nome"]: f"{f['valor']} ({round(f['valor'] / total * 100, 1)}%)" for f in fatias}
        anexo |= {"agrupar": agrupar, "fatias": fatias}
    else:  # comparacao: sempre entre todos os cursos
        por_curso = []
        for c in cursos:
            grupo = [r for r in resumos if r["curso"] == c]
            por_curso.append({
                "curso": c, "alunos": len(grupo),
                "media": _media_de(r["media"] for r in grupo),
                "frequencia": _media_de(r["frequencia"] for r in grupo),
                "risco": _media_de((r["risco"] for r in grupo), 0),
                "criticos": sum(1 for r in grupo if r["status"] == "Crítico"),
            })
        resumo = por_curso
        titulo = f"Comparação entre cursos · {METRICAS_GRAFICO[metrica].capitalize()}"
        anexo |= {"metrica": metrica, "por_curso": por_curso, "subtitulo": f"{len(cursos)} cursos · {len(resumos)} alunos"}

    anexo["titulo"] = titulo
    return {
        "encontrado": True, "grafico": tipo, "titulo": titulo, "curso": escopo,
        "total_alunos": len(resumos), "resumo": resumo,
        "mensagem": "O gráfico aparece como cartão na conversa; comente o que ele mostra sem repetir todos os números.",
        "_anexo": anexo,
    }


# Esquemas para a OpenAI (strict: todos os campos obrigatórios, sem extras)
def _esquema(propriedades):
    return {
        "type": "object",
        "properties": propriedades,
        "required": list(propriedades),
        "additionalProperties": False,
    }


DEFINICOES = {
    "analisar_aluno": {
        "funcao": analisar_aluno,
        "alunos": True,
        "status": "Fazendo análise do aluno",
        "descricao": "Analisa o desempenho e o risco de evasão de um aluno (notas, frequência, alertas, "
                     "intervenção ativa) e traz sugestões de intervenção.",
        "parametros": {"aluno": {"type": "string", "description": "Nome ou matrícula do aluno."}},
    },
    "indicadores_curso": {
        "funcao": indicadores_curso,
        "alunos": True,
        "status": "Analisando os indicadores",
        "descricao": "Indicadores de um curso (ou de todos): média geral, frequência média, desvio padrão, "
                     "alunos em risco crítico, variação em relação ao período anterior, distribuição por status e "
                     "os dados dos gráficos do Dashboard (alunos por faixa de média e de frequência e correlações).",
        "parametros": {"curso": {"type": "string", "description": "Nome do curso; vazio para todos os cursos."}},
    },
    "listar_alunos": {
        "funcao": listar_alunos,
        "alunos": True,
        "status": "Consultando os alunos",
        "descricao": "Lista alunos ordenados pelo risco de evasão, com filtros opcionais.",
        "parametros": {
            "status": {"type": "string", "description": "Crítico, Atenção, Regular, Sem dados ou vazio."},
            "curso": {"type": "string", "description": "Nome do curso ou vazio."},
            "limite": {"type": "integer", "description": "Quantidade máxima (1 a 25)."},
        },
    },
    "localizar_no_campus": {
        "funcao": localizar_no_campus,
        "alunos": False,
        "status": "Procurando no mapa do campus",
        "descricao": "Encontra um bloco, setor, curso ou serviço do campus Anápolis da UniEVANGÉLICA e "
                     "mostra um cartão com o mapa.",
        "parametros": {"destino": {"type": "string", "description": "Ex.: Bloco C, Biblioteca, FTT, curso de Inteligência Artificial."}},
    },
    "propor_intervencao": {
        "funcao": propor_intervencao,
        "alunos": True,
        "status": "Preparando a intervenção",
        "descricao": "Propõe registrar uma intervenção para um aluno. Não grava: mostra um cartão para a "
                     "pessoa confirmar. Use só quando ela pedir para registrar ou aceitar a sugestão.",
        "parametros": {
            "aluno": {"type": "string", "description": "Nome ou matrícula do aluno."},
            "tipo": {"type": "string", "enum": Intervencao.TIPOS},
            "responsavel": {"type": "string", "description": "Responsável, ou vazio."},
            "prazo": {"type": "string", "description": "Prazo no formato AAAA-MM-DD, ou vazio."},
        },
    },
    "gerar_grafico": {
        "funcao": gerar_grafico,
        "alunos": True,
        "status": "Montando o gráfico",
        "descricao": "Mostra um gráfico na conversa, no estilo do Dashboard: distribuicao (densidade de uma métrica "
                     "por curso), dispersao (média × frequência, um ponto por aluno), proporcao (alunos por nível "
                     "de risco ou por curso) ou comparacao (uma métrica lado a lado entre os cursos).",
        "parametros": {
            "tipo": {"type": "string", "enum": TIPOS_GRAFICO},
            "curso": {"type": "string", "description": "Nome do curso; vazio para todos (ignorado em comparacao)."},
            "metrica": {"type": "string", "enum": list(METRICAS_GRAFICO),
                        "description": "Usada em distribuicao e comparacao."},
            "agrupar": {"type": "string", "enum": ["status", "curso"], "description": "Usado em proporcao."},
        },
    },
}


def ferramentas_openai(ctx):
    """Ferramentas para o modelo (as que mexem com alunos só para quem pode vê-los)."""
    return [
        {
            "type": "function",
            "name": nome,
            "description": d["descricao"],
            "parameters": _esquema(d["parametros"]),
            "strict": True,
        }
        for nome, d in DEFINICOES.items()
        if not d["alunos"] or ctx.pode_ver_alunos
    ]


def executar(ctx, nome, argumentos):
    """Executa uma ferramenta e devolve ``(resultado, anexo|None)``."""
    definicao = DEFINICOES.get(nome)
    if not definicao:
        return {"erro": f"Ferramenta desconhecida: {nome}"}, None
    try:
        resultado = definicao["funcao"](ctx, **(argumentos or {}))
    except SemPermissao as e:
        return {"erro": str(e)}, None
    except TypeError:
        return {"erro": "Argumentos inválidos."}, None
    # Dados só do cartão (ex.: um ponto por aluno no gráfico) não vão para o modelo
    dados_cartao = resultado.pop("_anexo", None) if isinstance(resultado, dict) else None
    return resultado, anexo_de(nome, resultado, dados_cartao)


def anexo_de(nome, resultado, dados_cartao=None):
    """Cartão exibido junto da resposta."""
    if nome == "gerar_grafico" and resultado.get("encontrado") and dados_cartao:
        return {"tipo": "grafico", **dados_cartao}
    if nome == "localizar_no_campus" and resultado.get("encontrado"):
        return {
            "tipo": "mapa",
            "destino": resultado["destino"],
            "endereco": resultado["endereco"],
            "ponto": resultado["ponto"],
        }
    if nome == "propor_intervencao" and resultado.get("proposta"):
        return {
            "tipo": "intervencao",
            "aluno": resultado["aluno"],
            "tipo_intervencao": resultado["tipo"],
            "responsavel": resultado["responsavel"],
            "prazo": resultado["prazo"],
        }
    return None
