"""
Motor do Atlas.

``responder`` é um gerador de eventos usado pela view de streaming:

* ``("status", texto)``  — o que o Atlas está fazendo (ex.: "Fazendo análise do aluno")
* ``("texto", trecho)``  — parte da resposta
* ``("anexo", dict)``    — cartão (mapa do campus, proposta de intervenção)
* ``("ferramenta", dict)`` — registro de uma ferramenta usada (auditoria)

Com ``OPENAI_API_KEY`` definida, usa a API Responses da OpenAI com *function
calling*; sem chave (ou se a OpenAI falhar antes de responder), usa o modo simples,
que monta a resposta a partir das mesmas ferramentas.
"""
import json
import logging
import re
import time

from django.conf import settings

from . import ferramentas as F

logger = logging.getLogger("simpa.atlas")

MAX_RODADAS = 5
HISTORICO_MAX = 16

INSTRUCOES = """Você é o Atlas, o assistente do SIMPA — sistema de monitoramento acadêmico que \
acompanha o desempenho dos alunos, prevê o risco de evasão e recomenda ações pedagógicas. \
Hoje é {hoje}. Você está falando com {pessoa}.

Regras:
- Responda sempre em português do Brasil, com clareza e de forma objetiva (no máximo ~200 palavras, \
salvo se pedirem detalhes). Use listas curtas quando ajudarem.
- Use as ferramentas para qualquer dado de aluno, curso ou campus. Nunca invente números, nomes ou locais.
- Ao falar de risco de evasão, explique os motivos (notas, frequência, reprovações) e sugira ações \
concretas usando os tipos de intervenção do SIMPA.
- Para registrar uma intervenção na conversa, use propor_intervencao: ela só mostra um cartão; a pessoa confirma.
- Para mostrar um gráfico (distribuição, média × frequência, proporção por risco ou por curso, comparação \
entre cursos), use gerar_grafico: ele aparece como cartão. Comente o que o gráfico mostra, sem repetir todos os números.
- Você não mexe nas telas do SIMPA. Se pedirem para abrir uma tela, filtrar ou mover alunos entre os quadros, \
explique em uma frase onde a pessoa faz isso no painel.
- Para locais do campus, use localizar_no_campus; o mapa aparece como cartão — não repita coordenadas.
- Trate dados de alunos com discrição: nada de e-mails ou dados pessoais além do necessário.
{restricao}"""

# Modelos locais (Ollama) são pequenos e têm janela de contexto curta: instruções enxutas, com
# exemplos diretos de qual ferramenta usar.
INSTRUCOES_LOCAL = """Você é o Atlas, assistente do SIMPA (acompanha alunos e o risco de evasão). \
Hoje é {hoje}. Você fala com {pessoa}.

Regras:
1. Responda em português do Brasil, de forma curta e direta.
2. Para qualquer dado de aluno, curso ou campus, use uma ferramenta. Nunca invente nomes ou números.
3. Se já houver um resultado de ferramenta na conversa, responda com base nele.
4. Você não mexe nas telas do SIMPA; se pedirem, diga onde a pessoa faz isso no painel.

Qual ferramenta usar:
- "Como está o aluno X?" → analisar_aluno
- "Quais alunos estão críticos?" → listar_alunos
- "Indicadores do curso X" → indicadores_curso
- "Mostre um gráfico, distribuição ou proporção" / "compare os cursos" → gerar_grafico
- "Onde fica a biblioteca?" → localizar_no_campus
- "Registre uma tutoria para X" / "Sugira uma intervenção para X" → propor_intervencao
{restricao}"""
HISTORICO_LOCAL = 6  # menos histórico para caber na janela de contexto do modelo local

RESTRICAO_SEM_ALUNOS = (
    "- Esta pessoa não faz parte da equipe pedagógica: você só pode ajudar com o campus e dúvidas gerais. "
    "Se pedirem dados de alunos, explique que isso é restrito à equipe."
)


def local():
    """Modelo rodando num servidor próprio (Ollama etc.) em vez da OpenAI."""
    return bool(getattr(settings, "OPENAI_BASE_URL", ""))


def modo():
    return "openai" if settings.OPENAI_API_KEY or local() else "simples"


# ---------------------------------------------------------------------------
# Títulos das conversas
# ---------------------------------------------------------------------------
TITULOS = {
    "analisar_aluno": "Intervenção em aluno",
    "propor_intervencao": "Intervenção em aluno",
    "indicadores_curso": "Indicadores do curso",
    "listar_alunos": "Alunos em risco",
    "localizar_no_campus": "Rota no campus",
    "gerar_grafico": "Gráfico do curso",
}
NOMES_GRAFICO = {"distribuicao": "distribuição", "proporcao": "proporção", "histograma": "histograma",
                 "correlacao": "correlação", "dispersao": "dispersão", "compar": "comparação"}


def titulo_para(texto, ferramentas_usadas):
    grafico = re.search(r"\b(distribuicao|proporcao|histograma|correlacao|dispersao|compar)", F.normalizar(texto))
    if grafico:
        return f"Gráfico de {NOMES_GRAFICO[grafico.group(1)]}"
    for f in ferramentas_usadas:
        if f["nome"] in TITULOS:
            return TITULOS[f["nome"]]
    texto = re.sub(r"\s+", " ", texto).strip().rstrip("?!.")
    return (texto[:38] + "…") if len(texto) > 40 else (texto or "Nova conversa")


# ---------------------------------------------------------------------------
# Modo simples (sem chave de API)
# ---------------------------------------------------------------------------
def _fmt(valor, casas=1, sufixo=""):
    if valor is None:
        return "—"
    return f"{valor:.{casas}f}".replace(".", ",") + sufixo


def _variacao(valor, casas=1, sufixo=""):
    if valor is None:
        return ""
    sinal = "+" if valor > 0 else ""
    return f" ({sinal}{_fmt(valor, casas, sufixo)} em relação ao período anterior)"


def _texto_aluno(r):
    if not r.get("encontrado"):
        if r.get("candidatos"):
            nomes = "\n".join(f"- {c['nome']} ({c['curso']})" for c in r["candidatos"])
            return f"Encontrei mais de um aluno com esse nome. Qual deles?\n\n{nomes}"
        if r.get("parecidos"):
            nomes = "\n".join(f"- {n}" for n in r["parecidos"])
            return f"{r['mensagem']} Você quis dizer:\n\n{nomes}"
        return r.get("erro") or r.get("mensagem")
    a = r["aluno"]
    linhas = [
        f"**{a['nome']}** ({a['curso']}) está com status **{a['status']}** "
        f"e risco de evasão de **{a['risco']}%**.",
        "",
        f"Média geral {_fmt(a['media'])} · frequência {_fmt(a['frequencia'], 1, '%')}.",
    ]
    if r["alertas"]:
        linhas += ["", "**Pontos de atenção**"] + [f"- {t}" for t in r["alertas"]]
    fracas = [d for d in r["disciplinas"] if (d["nota"] or 10) < 6 or (d["frequencia"] or 100) < 75]
    if fracas:
        linhas += ["", "**Disciplinas que pedem cuidado**"] + [
            f"- {d['disciplina']}: nota {_fmt(d['nota'])}, frequência {_fmt(d['frequencia'], 1, '%')}" for d in fracas
        ]
    linhas += ["", "**Como intervir**"] + [f"- **{s['tipo']}**: {s['motivo']}" for s in r["sugestoes_de_intervencao"]]
    if r.get("intervencao_ativa"):
        i = r["intervencao_ativa"]
        linhas += ["", f"Já existe uma intervenção ativa: {i['rotulo']}"
                   + (f", com {i['responsavel']}" if i.get("responsavel") else "") + "."]
    return "\n".join(linhas)


def _texto_curso(r):
    if not r.get("encontrado"):
        return f"{r['mensagem']} Cursos disponíveis: {', '.join(r['cursos'])}."
    i, v = r["indicadores"], r["variacao_em_relacao_ao_periodo_anterior"]
    s = r["alunos_por_status"]
    linhas = [
        f"**{r['curso']}** — {r['total_alunos']} alunos"
        + (f" no período {r['periodo_atual']}" if r.get("periodo_atual") else "") + ".",
        "",
        f"- Média geral: **{_fmt(i['media_geral'], 2)}**{_variacao(v['media_geral'], 2)}",
        f"- Frequência média: **{_fmt(i['frequencia_media'], 1, '%')}**{_variacao(v['frequencia_media'], 1, ' p.p.')}",
        f"- Desvio padrão das notas: **{_fmt(i['desvio_padrao'], 2)}**",
        f"- Risco crítico: **{i['risco_critico']}** aluno(s)",
        "",
        f"Status: {s.get('Crítico', 0)} crítico(s), {s.get('Atenção', 0)} em atenção, "
        f"{s.get('Regular', 0)} regular(es) e {s.get('Sem dados', 0)} sem dados.",
    ]
    if r["alunos_que_pedem_atencao"]:
        linhas += ["", "**Quem precisa de atenção primeiro**"] + [
            f"- {a['nome']}: risco {a['risco']}%, média {_fmt(a['media'])}, frequência {_fmt(a['frequencia'], 1, '%')}"
            for a in r["alunos_que_pedem_atencao"][:5]
        ]
    if (i.get("frequencia_media") or 100) < 80:
        linhas += ["", "A frequência média está baixa: uma ação coletiva (contato da coordenação e acompanhamento "
                       "das faltas) tende a ter mais efeito que intervenções isoladas."]
    elif i.get("risco_critico"):
        linhas += ["", "Comece pelos alunos em risco crítico: registre uma intervenção para cada um na tela Alunos."]
    return "\n".join(linhas)


def _forca(r):
    a = abs(r)
    nome = "forte" if a >= 0.7 else "moderada" if a >= 0.4 else "fraca" if a >= 0.2 else "muito fraca"
    return f"{_fmt(r, 2)} ({nome}{', positiva' if r > 0 else ', negativa' if r < 0 else ''})"


def _texto_grafico(r, texto):
    """Parágrafo extra quando a pergunta vem de um gráfico do Dashboard ("Pergunte ao Atlas")."""
    g = r.get("graficos") or {}
    t = F.normalizar(texto)
    linhas = []
    if re.search(r"distribuicao|histograma", t):
        media = " · ".join(f"{k}: {v}" for k, v in g.get("alunos_por_faixa_de_media", {}).items())
        freq = " · ".join(f"{k}: {v}" for k, v in g.get("alunos_por_faixa_de_frequencia", {}).items())
        linhas += ["", "**Distribuição**", f"- Alunos por faixa de média — {media}", f"- Alunos por faixa de frequência — {freq}"]
        baixa = g.get("alunos_por_faixa_de_frequencia", {})
        risco_freq = baixa.get("abaixo de 60%", 0) + baixa.get("60% a 75%", 0)
        if risco_freq:
            linhas.append(f"- {risco_freq} aluno(s) estão abaixo de 75% de frequência, o limite de reprovação por faltas.")
    if "correlacao" in t:
        linhas += ["", "**Correlações**"]
        for chave, nome in (("correlacao_media_frequencia", "Média × frequência"),
                            ("correlacao_media_risco", "Média × risco"),
                            ("correlacao_frequencia_risco", "Frequência × risco")):
            if g.get(chave) is not None:
                linhas.append(f"- {nome}: {_forca(g[chave])}")
        if (g.get("correlacao_media_frequencia") or 0) >= 0.4:
            linhas.append("- Quem falta mais tende a ter notas menores: ações contra as faltas também ajudam no desempenho.")
    return ("\n" + "\n".join(linhas)) if linhas else ""


def _metrica_citada(t):
    """A primeira métrica citada na frase ("distribuição de nota ... risco" é de nota)."""
    achadas = [(m.start(), chave) for padrao, chave in ((r"\b(nota|notas|media|medias)\b", "media"),
               (r"\bfrequencia", "frequencia"), (r"\brisco", "risco")) for m in re.finditer(padrao, t)]
    return min(achadas)[1] if achadas else "media"


def _grafico_pedido(texto):
    """Qual gráfico a frase pede (modo simples), ou ``None``."""
    t = F.normalizar(texto)
    if re.search(r"\b(dispersao|correlacao)", t):
        return {"tipo": "dispersao"}
    if re.search(r"\bproporcao", t):
        return {"tipo": "proporcao", "agrupar": "curso" if re.search(r"\bpor curso", t) else "status"}
    if re.search(r"\bcompar", t):
        return {"tipo": "comparacao", "metrica": _metrica_citada(t)}
    if re.search(r"\b(distribuicao|histograma|grafico)", t):
        return {"tipo": "distribuicao", "metrica": _metrica_citada(t)}
    return None


def _texto_comparacao(r):
    linhas = ["", "**Comparação entre cursos**"]
    for c in r["resumo"]:
        linhas.append(f"- {c['curso']}: média {_fmt(c['media'])}, frequência {_fmt(c['frequencia'], 1, '%')}, "
                      f"risco médio {_fmt(c['risco'], 0, '%')}, {c['criticos']} crítico(s)")
    return "\n" + "\n".join(linhas)


def _texto_lista(r):
    if not r["alunos"]:
        return "Nenhum aluno corresponde a esse filtro."
    linhas = [f"{r['total']} aluno(s) encontrados. Os de maior risco:", ""]
    linhas += [
        f"- **{a['nome']}** ({a['curso']}): {a['status']}, risco {a['risco']}% — {a['principal_alerta']}"
        for a in r["alunos"]
    ]
    return "\n".join(linhas)


def _texto_local(r):
    if not r.get("encontrado"):
        return f"{r['mensagem']} Tente o nome do bloco ou do setor (por exemplo, “Bloco C” ou “Biblioteca”)."
    p = r["ponto"]
    descricao = p.get("descricao") or ""
    if r["destino"] == p["nome"]:
        linhas = [f"**{p['nome']}**" + (f" — {descricao}." if descricao else " do campus.")]
    else:
        linhas = [f"**{r['destino']}** fica no {r['endereco']}."]
        if descricao and F.normalizar(descricao) != F.normalizar(r["destino"]):
            linhas.append(f"No {p['nome']} também ficam: {descricao}.")
    outros = r.get("outros_servicos_no_local") or []
    if outros and r["destino"] == p["nome"]:
        linhas.append(f"Lá você encontra: {', '.join(outros[:5])}.")
    linhas.append("")
    linhas.append("Toque em **Como chegar** no mapa para ver a rota a partir de onde você está.")
    return "\n".join(linhas)


AJUDA_EQUIPE = (
    "Posso ajudar com:\n\n"
    "- **Análise de alunos**: “Como posso intervir no aluno Bruno Henrique Lima?”\n"
    "- **Indicadores**: “Faça uma análise dos indicadores do curso de Engenharia de Software”\n"
    "- **Alunos em risco**: “Quais alunos estão em situação crítica?”\n"
    "- **Campus**: “Onde fica o curso de Inteligência Artificial?”"
)
AJUDA_ALUNO = (
    "Posso ajudar você a encontrar blocos, setores e serviços do campus. "
    "Por exemplo: “Como posso chegar à FTT?” ou “Onde fica a Biblioteca?”"
)
AVISO_SIMPLES = "\n\n_Modo simples: configure a chave da OpenAI para conversas mais completas._"


def _decidir(ctx, texto):
    """Escolhe ``(ferramenta, argumentos)`` a partir da frase, ou ``None``."""
    t = F.normalizar(texto)
    campus = re.search(r"\b(chegar|onde fica|onde e|localiz|como (ir|vou)|rota|bloco [a-z]{1,3}\b|mapa)", t)
    if campus:
        return "localizar_no_campus", {"destino": texto}
    if ctx.pode_ver_alunos:
        citados = F.alunos_citados(ctx.alunos, texto)
        if citados:
            return "analisar_aluno", {"aluno": citados[0]["nome"]}
        if re.search(r"\b(indicador|curso|turma|desempenho geral|media geral|dashboard|distribuicao|proporcao|histograma|correlacao|dispersao|compar|grafico)", t):
            curso = F.encontrar_curso(ctx.alunos, texto)
            return "indicadores_curso", {"curso": curso or ""}
        if re.search(r"\b(risco|critic|evas|atencao|quais alunos|lista)", t):
            status = "Crítico" if "critic" in t else ("Atenção" if "atencao" in t else "")
            curso = F.encontrar_curso(ctx.alunos, texto)
            return "listar_alunos", {"status": status, "curso": curso or "", "limite": 8}
        m = re.search(r"\b(?:aluno|aluna|estudante)\s+(?:o |a )?([^?!.,;]{3,80})", texto, re.IGNORECASE)
        if m:
            return "analisar_aluno", {"aluno": m.group(1).strip()}
        if re.search(r"\b(aluno|aluna|estudante|intervir|intervencao)\b", t):
            return "pedir_nome", {}
    elif re.search(r"\b(aluno|aluna|estudante|intervir|intervencao|indicador|risco)", t):
        return "restrito", {}
    # Nome de local solto ("Biblioteca?")
    if F.encontrar_local(texto):
        return "localizar_no_campus", {"destino": texto}
    return None


def _em_trechos(texto):
    """Divide o texto em pedaços para a resposta aparecer aos poucos."""
    return re.findall(r"\S+\s*|\s+", texto)


def responder_simples(ctx, texto, aviso=True):
    decisao = _decidir(ctx, texto)
    resposta, anexos = None, []
    if decisao is None:
        resposta = AJUDA_EQUIPE if ctx.pode_ver_alunos else AJUDA_ALUNO
    elif decisao[0] == "pedir_nome":
        resposta = "De qual aluno você está falando? Me diga o nome completo ou a matrícula."
    elif decisao[0] == "restrito":
        resposta = ("Dados de alunos são restritos à equipe pedagógica. " + AJUDA_ALUNO)
    else:
        nome, argumentos = decisao
        yield "status", F.DEFINICOES[nome]["status"]
        resultado, anexo = F.executar(ctx, nome, argumentos)
        yield "ferramenta", {"nome": nome, "argumentos": argumentos, "ok": "erro" not in resultado}
        anexos.append(anexo)
        if "erro" in resultado:
            resposta = resultado["erro"]
        else:
            resposta = {
                "analisar_aluno": _texto_aluno,
                "indicadores_curso": _texto_curso,
                "listar_alunos": _texto_lista,
                "localizar_no_campus": _texto_local,
            }[nome](resultado)
            pedido = _grafico_pedido(texto)
            if nome == "indicadores_curso" and resultado.get("encontrado"):
                resposta += _texto_grafico(resultado, texto)
                if pedido:  # o gráfico pedido aparece como cartão
                    args = {"curso": argumentos.get("curso", ""), "metrica": "media", "agrupar": "status", **pedido}
                    yield "status", F.DEFINICOES["gerar_grafico"]["status"]
                    grafico, anexo_grafico = F.executar(ctx, "gerar_grafico", args)
                    yield "ferramenta", {"nome": "gerar_grafico", "argumentos": args, "ok": "erro" not in grafico}
                    anexos.insert(0, anexo_grafico)
                    if pedido["tipo"] == "comparacao" and grafico.get("encontrado"):
                        resposta += _texto_comparacao(grafico)
        for anexo in anexos:
            if anexo:
                yield "anexo", anexo
    if aviso and ctx.user.is_staff:
        resposta += AVISO_SIMPLES
    for trecho in _em_trechos(resposta):
        yield "texto", trecho
        time.sleep(0.012)


# ---------------------------------------------------------------------------
# OpenAI (API Responses com function calling e streaming)
# ---------------------------------------------------------------------------
class ErroOpenAI(Exception):
    pass


def cliente_openai():
    from openai import OpenAI

    if local():
        # O Ollama ignora a chave, mas o SDK exige uma. Modelos locais são mais lentos (e o
        # primeiro pedido ainda carrega o modelo na memória), por isso o prazo maior.
        return OpenAI(api_key=settings.OPENAI_API_KEY or "ollama", base_url=settings.OPENAI_BASE_URL,
                      timeout=300, max_retries=0)
    return OpenAI(api_key=settings.OPENAI_API_KEY, timeout=60, max_retries=1)


def chave_mascarada():
    chave = settings.OPENAI_API_KEY
    if len(chave) < 12:
        return "(muito curta)"
    return f"{chave[:7]}…{chave[-4:]}"


def detalhe_erro(erro):
    """Código e mensagem devolvidos pela OpenAI (a própria OpenAI já mascara a chave)."""
    corpo = getattr(erro, "body", None)
    if isinstance(corpo, dict) and isinstance(corpo.get("error"), dict):
        corpo = corpo["error"]
    if isinstance(corpo, dict):
        codigo, msg = corpo.get("code") or corpo.get("type") or "", corpo.get("message") or ""
    else:
        codigo, msg = "", str(erro)
    status = getattr(erro, "status_code", None)
    return status, str(codigo), str(msg)[:240]


def _mensagem_erro(erro):
    texto = _mensagem_erro_base(erro)
    if local():  # com Ollama/servidor próprio, o erro não é da OpenAI
        texto = texto.replace("A OpenAI", f"O servidor local (`{settings.OPENAI_MODEL}`)").replace("a OpenAI", "o servidor local")
    return texto


def _mensagem_erro_base(erro):
    try:
        import openai
    except ImportError:  # pragma: no cover
        return "O pacote `openai` não está instalado (`pip install -r requirements.txt`)."
    status, codigo, _ = detalhe_erro(erro)
    if local():
        endereco = settings.OPENAI_BASE_URL
        if isinstance(erro, (openai.APIConnectionError, openai.APITimeoutError)):
            if isinstance(erro, openai.APITimeoutError):
                return f"O modelo local demorou demais para responder ({endereco})."
            return (f"Não foi possível falar com o servidor local em {endereco}. "
                    "Confira se o Ollama está aberto (ícone na bandeja do Windows).")
        if isinstance(erro, openai.BadRequestError) and "think" in str(erro).lower():
            return (f"O modelo `{settings.OPENAI_MODEL}` não tem etapas de raciocínio. "
                    "Use `ATLAS_RACIOCINIO=0` no `.env` ou um modelo com raciocínio (ex.: qwen3).")
        if isinstance(erro, openai.NotFoundError):
            return (f"O modelo `{settings.OPENAI_MODEL}` não está no servidor local. "
                    f"Baixe com `ollama pull {settings.OPENAI_MODEL}` ou ajuste `OPENAI_MODEL` no `.env`.")
    if isinstance(erro, openai.AuthenticationError):
        return (f"A OpenAI recusou a chave {chave_mascarada()} ({codigo or 'erro 401'}). Confira `OPENAI_API_KEY` "
                "no `.env`, reinicie o servidor e rode `python manage.py atlas_verificar`.")
    if isinstance(erro, openai.PermissionDeniedError):
        return ("A chave da OpenAI não tem permissão para este recurso ou modelo (erro 403). "
                "Rode `python manage.py atlas_verificar` para ver o motivo.")
    if isinstance(erro, openai.RateLimitError):
        if codigo == "insufficient_quota":
            return "A conta da OpenAI está sem créditos (insufficient_quota). Adicione créditos em platform.openai.com."
        return "A conta da OpenAI atingiu o limite de uso. Tente de novo em instantes."
    if isinstance(erro, openai.NotFoundError):
        return f"O modelo `{settings.OPENAI_MODEL}` não está disponível para esta chave. Ajuste `OPENAI_MODEL` no `.env`."
    if isinstance(erro, openai.BadRequestError):
        # A explicação do servidor diz o que foi recusado (o código sozinho não diz)
        explicacao = re.sub(r"(sk-[A-Za-z0-9_\-]{4})[A-Za-z0-9_\-]+", r"\1…", detalhe_erro(erro)[2]).strip()[:200]
        return f"A OpenAI recusou o pedido ({codigo or 'erro 400'}{f': {explicacao}' if explicacao else ''})."
    if isinstance(erro, (openai.APIConnectionError, openai.APITimeoutError)):
        return "Não foi possível falar com a OpenAI (conexão)."
    if status:
        return f"A OpenAI não conseguiu responder agora (erro {status})."
    # Sem código HTTP: falha local (SDK, rede, resposta inesperada). Mostra o tipo e o motivo,
    # com qualquer chave mascarada, para dar para diagnosticar.
    motivo = re.sub(r"(sk-[A-Za-z0-9_\-]{4})[A-Za-z0-9_\-]+", r"\1…", str(erro) or "")[:180]
    return f"A OpenAI não conseguiu responder agora ({type(erro).__name__}{f': {motivo}' if motivo else ''})."


def opcoes_do_pedido():
    """Campos extras do pedido: raciocínio visível e o que cada servidor aceita."""
    extras = {} if local() else {"parallel_tool_calls": False}  # o Ollama não documenta este campo
    if getattr(settings, "ATLAS_RACIOCINIO", False):
        if local():
            extras["extra_body"] = {"think": True}  # extensão do Ollama para modelos com raciocínio
        else:
            extras["reasoning"] = {"summary": "auto"}  # a OpenAI só mostra o resumo do raciocínio
    return extras


EVENTOS_RACIOCINIO = ("response.reasoning_summary_text.delta", "response.reasoning_text.delta")


class ResumoDoRaciocinio:
    """
    Transforma o raciocínio do modelo (que não é mostrado) numa frase curta sobre o que ele está
    fazendo agora, como "Analisando notas e frequência". Usa o título da etapa quando o modelo dá
    um em português (resumos da OpenAI vêm como **Título**) e, senão, palavras-chave do trecho mais
    recente (em português ou inglês, já que modelos locais costumam pensar em inglês).
    """

    TEMAS = [
        (r"interven|tutori|monitori|mentori|reforco|intervention|tutoring", "Pensando na melhor intervenção"),
        (r"grafic|distribui|proporc|histogram|dispers|chart|plot|graph", "Preparando o gráfico"),
        (r"campus|bloco|biblioteca|predio|rota|\broute|\bmap\b|library|building", "Procurando o local no campus"),
        (r"frequenc|nota|media|attendance|grade|average|score", "Analisando notas e frequência"),
        (r"risco|evas|critic|risk|dropout", "Avaliando o risco de evasão"),
        (r"curso|turma|course|class", "Olhando os dados do curso"),
        (r"aluno|estudante|student", "Analisando os dados do aluno"),
        (r"respost|resum|answer|respond|reply|summar|final", "Organizando a resposta"),
    ]
    # Acento ou palavra que não existe em inglês ("a", "e", "o" sozinhos não servem: "a" é inglês)
    PORTUGUES = re.compile(r"[ãõçáéíóúâêô]|\b(os|as|do|da|dos|das|de|para|com|no|na|um|uma|ao|pelo|pela)\b|\w+(ando|endo|indo)\b", re.I)
    INTERVALO = 1.2  # segundos mínimos entre duas frases, para a linha não piscar

    def __init__(self, relogio=time.monotonic):
        self.texto, self.atual, self.quando, self.relogio = "", None, None, relogio

    def alimentar(self, trecho):
        """Recebe mais raciocínio; devolve a nova frase de status ou ``None`` se nada mudou."""
        self.texto += trecho or ""
        titulos = re.findall(r"\*\*([^*\n]{3,60})\*\*", self.texto)
        frase = None
        if titulos and self.PORTUGUES.search(titulos[-1]):
            frase = titulos[-1].strip().rstrip(".:")
        else:
            recente = F.normalizar(self.texto[-400:])
            frase = next((rotulo for padrao, rotulo in self.TEMAS if re.search(padrao, recente)), None)
        frase = frase or "Entendendo o pedido"
        agora = self.relogio()
        if frase == self.atual or (self.quando is not None and agora - self.quando < self.INTERVALO):
            return None
        self.atual, self.quando = frase, agora
        return frase


def contexto_ollama():
    """Janela de contexto de cada modelo carregado no Ollama (``{nome: tokens}``), ou ``{}``."""
    import urllib.request

    base = re.sub(r"/v1/?$", "", settings.OPENAI_BASE_URL.rstrip("/"))
    try:
        with urllib.request.urlopen(f"{base}/api/ps", timeout=3) as r:
            dados = json.loads(r.read().decode() or "{}")
    except Exception:  # noqa: BLE001 — servidor sem /api/ps (não é Ollama) ou fora do ar
        return {}
    return {m.get("name") or m.get("model"): m.get("context_length") for m in dados.get("models", [])
            if m.get("context_length")}


CONTEXTO_RECOMENDADO = 16384
_contexto_conferido = False


def _avisar_contexto_pequeno():
    """Uma vez por processo: avisa no terminal se a janela do modelo local for pequena demais."""
    global _contexto_conferido
    if _contexto_conferido:
        return
    janela = contexto_ollama().get(settings.OPENAI_MODEL)
    if not janela:
        return  # o modelo ainda não foi carregado (o Ollama só informa os carregados): confere no próximo pedido
    _contexto_conferido = True
    if janela < CONTEXTO_RECOMENDADO:
        logger.warning("Atlas: o Ollama está usando %s tokens de contexto para %s. Com isso o começo da conversa "
                       "(as instruções) é cortado. Aumente para %s ou mais (Settings → Context length no app do "
                       "Ollama, ou OLLAMA_CONTEXT_LENGTH).", janela, settings.OPENAI_MODEL, CONTEXTO_RECOMENDADO)


class _Repetir(Exception):
    """O servidor interrompeu a resposta antes de qualquer texto: vale tentar a rodada de novo."""


def _detalhe_da_falha(evento):
    """Motivo de um evento "error"/"response.failed" (fica em lugares diferentes conforme o servidor)."""
    candidatos = [getattr(evento, "message", None), getattr(getattr(evento, "error", None), "message", None)]
    resposta = getattr(evento, "response", None)
    erro = getattr(resposta, "error", None) if resposta is not None else None
    if isinstance(erro, dict):
        candidatos.append(erro.get("message"))
    elif erro is not None:
        candidatos.append(getattr(erro, "message", None))
    return next((str(c) for c in candidatos if c), "")[:200]


def _mensagem_falha(detalhe):
    quem = f"O servidor local (`{settings.OPENAI_MODEL}`)" if local() else "A OpenAI"
    texto = f"{quem} interrompeu a resposta{f': {detalhe}' if detalhe else ' sem dizer o motivo'}."
    if local():
        texto += (" Atualize o Ollama (`ollama --version`; o Gemma 4 só chama ferramentas direito a partir da versão "
                  "0.20.2) ou teste outro modelo, como o `qwen3:8b`.")
    return texto


def _item_para_entrada(item):
    """Item da resposta anterior que volta no pedido seguinte (depois de usar uma ferramenta)."""
    dados = item.model_dump(exclude_none=True) if hasattr(item, "model_dump") else dict(item)
    if not local():
        return dados
    # Servidor local (Ollama): só o essencial, no formato mais simples. Blocos de raciocínio,
    # ids, "status" e conteúdo "output_text" vindos do modelo fazem alguns servidores recusarem o pedido.
    tipo = dados.get("type")
    if tipo == "function_call":
        return {"type": "function_call", "call_id": dados.get("call_id") or dados.get("id"),
                "name": dados.get("name"), "arguments": dados.get("arguments") or "{}"}
    if tipo == "message":
        texto = "".join(c.get("text", "") for c in dados.get("content") or [] if isinstance(c, dict))
        return {"role": "assistant", "content": texto} if texto else None
    return None


def previas(ctx, texto):
    """
    Ferramentas a rodar antes de chamar um modelo local, quando o pedido é claro o bastante para
    as regras do modo simples (ex.: "Como está o aluno X?", "Onde fica a biblioteca?").
    O resultado entra na conversa como se o modelo tivesse chamado a ferramenta; ele só escreve
    a resposta. Assim os comandos funcionam mesmo quando o modelo pequeno não acerta a ferramenta.
    """
    decisao = _decidir(ctx, texto)
    if not decisao or decisao[0] in ("pedir_nome", "restrito"):
        return []
    nome, argumentos = decisao
    # "aluno X" sem o nome aparecer de fato na lista é palpite: deixa o modelo decidir
    if nome == "analisar_aluno" and not F.alunos_citados(ctx.alunos, texto):
        return []
    lista = [(nome, argumentos)]
    pedido = _grafico_pedido(texto)
    if nome == "indicadores_curso" and pedido:
        lista.append(("gerar_grafico", {"curso": argumentos.get("curso", ""), "metrica": "media", "agrupar": "status", **pedido}))
    return lista


def responder_openai(ctx, historico, texto, cliente=None, ja_executar=()):
    from django.utils import timezone

    cliente = cliente or cliente_openai()
    nome = ctx.user.get_full_name() or ctx.user.get_username()
    instrucoes = (INSTRUCOES_LOCAL if local() else INSTRUCOES).format(
        hoje=timezone.localdate().strftime("%d/%m/%Y"),
        pessoa=f"{nome} ({'equipe pedagógica' if ctx.user.is_staff else 'aluno(a)'})",
        restricao="" if ctx.pode_ver_alunos else RESTRICAO_SEM_ALUNOS,
    )
    limite = HISTORICO_LOCAL if local() else HISTORICO_MAX
    entrada = [
        {"role": "user" if m["papel"] == "usuario" else "assistant", "content": m["texto"]}
        for m in historico[-limite:] if m["texto"]
    ]
    entrada.append({"role": "user", "content": texto})
    ferramentas = F.ferramentas_openai(ctx)

    # Ferramentas já decididas pelas regras (modelos locais): roda e entrega o resultado ao modelo
    for n, (nome_f, argumentos) in enumerate(ja_executar):
        yield "status", F.DEFINICOES[nome_f]["status"]
        resultado, anexo = F.executar(ctx, nome_f, argumentos)
        yield "ferramenta", {"nome": nome_f, "argumentos": argumentos, "ok": "erro" not in resultado, "previa": True}
        if anexo:
            yield "anexo", anexo
        entrada += [
            {"type": "function_call", "call_id": f"previa_{n}", "name": nome_f,
             "arguments": json.dumps(argumentos, ensure_ascii=False)},
            {"type": "function_call_output", "call_id": f"previa_{n}",
             "output": json.dumps(resultado, ensure_ascii=False, default=str)},
        ]

    fonte_raciocinio, houve_raciocinio, separar_raciocinio, sem_raciocinio = None, False, False, False
    rodadas, repetiu = 0, False
    while rodadas < MAX_RODADAS:
        rodadas += 1
        separar_raciocinio = houve_raciocinio  # o raciocínio de cada rodada vira um parágrafo novo
        texto_na_rodada = False
        try:
            extras = opcoes_do_pedido()
            if sem_raciocinio:
                extras.pop("extra_body", None), extras.pop("reasoning", None)
            pedido = dict(model=settings.OPENAI_MODEL, instructions=instrucoes, input=entrada, tools=ferramentas, stream=True)
            try:
                stream = cliente.responses.create(**pedido, **extras)
            except Exception as erro:  # noqa: BLE001
                # Modelo sem raciocínio recusa a opção: responde sem ela em vez de falhar
                pediu = "extra_body" in extras or "reasoning" in extras
                if not (pediu and detalhe_erro(erro)[0] == 400 and re.search(r"think|reason", str(erro), re.I)):
                    raise
                logger.info("Atlas: %s não aceita raciocínio; seguindo sem ele", settings.OPENAI_MODEL)
                sem_raciocinio = True
                extras.pop("extra_body", None), extras.pop("reasoning", None)
                stream = cliente.responses.create(**pedido, **extras)
            saida = None
            try:
                for evento in stream:
                    tipo = getattr(evento, "type", "")
                    if tipo in EVENTOS_RACIOCINIO:
                        # Alguns servidores mandam o raciocínio e o resumo: fica só o primeiro tipo que chegar
                        fonte_raciocinio = fonte_raciocinio or tipo
                        if tipo == fonte_raciocinio and evento.delta:
                            if separar_raciocinio:
                                yield "raciocinio", "\n\n"
                                separar_raciocinio = False
                            yield "raciocinio", evento.delta
                            houve_raciocinio = True
                    elif tipo == "response.reasoning_summary_part.added" and houve_raciocinio:
                        separar_raciocinio = True  # nova etapa do resumo
                    elif tipo == "response.output_text.delta":
                        texto_na_rodada = True
                        yield "texto", evento.delta
                    elif tipo == "response.output_item.added" and getattr(evento.item, "type", "") == "function_call":
                        definicao = F.DEFINICOES.get(evento.item.name)
                        yield "status", definicao["status"] if definicao else "Consultando o SIMPA"
                    elif tipo == "response.completed":
                        saida = list(evento.response.output)
                    elif tipo in ("error", "response.failed"):
                        detalhe = _detalhe_da_falha(evento)
                        logger.warning("Atlas: o modelo interrompeu a resposta (%s): %s", tipo, detalhe)
                        if not texto_na_rodada and not repetiu:
                            raise _Repetir()  # falhas assim costumam ser pontuais (ex.: chamada de ferramenta malformada)
                        raise ErroOpenAI(_mensagem_falha(detalhe))
            finally:
                # Resposta interrompida (Parar ou aba fechada): fecha a conexão para o modelo parar de gerar
                fechar = getattr(stream, "close", None)
                if callable(fechar):
                    fechar()
        except _Repetir:
            repetiu = True
            rodadas -= 1
            continue
        except ErroOpenAI:
            raise
        except Exception as erro:  # erros do SDK (rede, chave, limite)
            status, codigo, msg = detalhe_erro(erro)
            logger.warning("Atlas: erro na OpenAI (status=%s, codigo=%s): %s", status, codigo, msg or erro)
            raise ErroOpenAI(_mensagem_erro(erro)) from erro

        chamadas = [i for i in (saida or []) if getattr(i, "type", "") == "function_call"]
        if not chamadas:
            return
        entrada += [d for d in (_item_para_entrada(i) for i in saida) if d]
        for chamada in chamadas:
            try:
                argumentos = json.loads(chamada.arguments or "{}")
            except json.JSONDecodeError:
                argumentos = {}
            resultado, anexo = F.executar(ctx, chamada.name, argumentos)
            yield "ferramenta", {"nome": chamada.name, "argumentos": argumentos, "ok": "erro" not in resultado}
            if anexo:
                yield "anexo", anexo
            entrada.append({
                "type": "function_call_output",
                "call_id": chamada.call_id,
                "output": json.dumps(resultado, ensure_ascii=False, default=str),
            })
    yield "texto", "\n\nPrecisei de consultas demais para responder. Pode reformular a pergunta?"


def responder(ctx, historico, texto, cliente=None):
    """Escolhe o motor. Devolve eventos e, por fim, ``("motor", nome)``."""
    if modo() == "simples":
        yield from responder_simples(ctx, texto)
        yield "motor", "modo simples"
        return
    produziu_texto = False
    try:
        ja_executar = previas(ctx, texto) if local() else ()
        if local():
            _avisar_contexto_pequeno()
        for evento in responder_openai(ctx, historico, texto, cliente, ja_executar):
            if evento[0] == "texto":
                produziu_texto = True
            yield evento
        if ja_executar and not produziu_texto:
            # Modelo pequeno às vezes não escreve nada depois do resultado: usa o texto do modo simples
            for evento in responder_simples(ctx, texto, aviso=False):
                if evento[0] == "texto":
                    yield evento
        yield "motor", settings.OPENAI_MODEL
    except ErroOpenAI as erro:
        if produziu_texto:
            yield "texto", f"\n\n_{erro}_"
            yield "motor", settings.OPENAI_MODEL
            return
        # Nada foi mostrado ainda: responde no modo simples e avisa o motivo.
        yield from responder_simples(ctx, texto, aviso=False)
        if ctx.user.is_staff:
            yield "texto", f"\n\n_{erro} Respondi no modo simples._"
        yield "motor", "modo simples"
