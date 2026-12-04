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
- Para registrar uma intervenção, use propor_intervencao: ela só mostra um cartão; a pessoa confirma.
- Para locais do campus, use localizar_no_campus; o mapa aparece como cartão — não repita coordenadas.
- Trate dados de alunos com discrição: nada de e-mails ou dados pessoais além do necessário.
{restricao}"""

RESTRICAO_SEM_ALUNOS = (
    "- Esta pessoa não faz parte da equipe pedagógica: você só pode ajudar com o campus e dúvidas gerais. "
    "Se pedirem dados de alunos, explique que isso é restrito à equipe."
)


def modo():
    return "openai" if settings.OPENAI_API_KEY else "simples"


# ---------------------------------------------------------------------------
# Títulos das conversas
# ---------------------------------------------------------------------------
TITULOS = {
    "analisar_aluno": "Intervenção em aluno",
    "propor_intervencao": "Intervenção em aluno",
    "indicadores_curso": "Indicadores do curso",
    "listar_alunos": "Alunos em risco",
    "localizar_no_campus": "Rota no campus",
}


def titulo_para(texto, ferramentas_usadas):
    grafico = re.search(r"\b(distribuicao|proporcao|histograma|correlacao)\b", F.normalizar(texto))
    if grafico:
        return f"Gráfico de {grafico.group(1).replace('distribuicao', 'distribuição').replace('proporcao', 'proporção').replace('correlacao', 'correlação')}"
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
        if re.search(r"\b(indicador|curso|turma|desempenho geral|media geral|dashboard|distribuicao|proporcao|histograma|correlacao|grafico)", t):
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
    resposta, anexo = None, None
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
        if "erro" in resultado:
            resposta = resultado["erro"]
        else:
            resposta = {
                "analisar_aluno": _texto_aluno,
                "indicadores_curso": _texto_curso,
                "listar_alunos": _texto_lista,
                "localizar_no_campus": _texto_local,
            }[nome](resultado)
            if nome == "indicadores_curso" and resultado.get("encontrado"):
                resposta += _texto_grafico(resultado, texto)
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
    try:
        import openai
    except ImportError:  # pragma: no cover
        return "O pacote `openai` não está instalado (`pip install -r requirements.txt`)."
    status, codigo, _ = detalhe_erro(erro)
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
        return f"A OpenAI recusou o pedido ({codigo or 'erro 400'})."
    if isinstance(erro, (openai.APIConnectionError, openai.APITimeoutError)):
        return "Não foi possível falar com a OpenAI (conexão)."
    return f"A OpenAI não conseguiu responder agora{f' (erro {status})' if status else ''}."


def _item_para_entrada(item):
    if hasattr(item, "model_dump"):
        return item.model_dump(exclude_none=True)
    return dict(item)


def responder_openai(ctx, historico, texto, cliente=None):
    from django.utils import timezone

    cliente = cliente or cliente_openai()
    nome = ctx.user.get_full_name() or ctx.user.get_username()
    instrucoes = INSTRUCOES.format(
        hoje=timezone.localdate().strftime("%d/%m/%Y"),
        pessoa=f"{nome} ({'equipe pedagógica' if ctx.user.is_staff else 'aluno(a)'})",
        restricao="" if ctx.pode_ver_alunos else RESTRICAO_SEM_ALUNOS,
    )
    entrada = [
        {"role": "user" if m["papel"] == "usuario" else "assistant", "content": m["texto"]}
        for m in historico[-HISTORICO_MAX:] if m["texto"]
    ]
    entrada.append({"role": "user", "content": texto})
    ferramentas = F.ferramentas_openai(ctx)

    for _ in range(MAX_RODADAS):
        try:
            stream = cliente.responses.create(
                model=settings.OPENAI_MODEL,
                instructions=instrucoes,
                input=entrada,
                tools=ferramentas,
                parallel_tool_calls=False,
                stream=True,
            )
            saida = None
            for evento in stream:
                tipo = getattr(evento, "type", "")
                if tipo == "response.output_text.delta":
                    yield "texto", evento.delta
                elif tipo == "response.output_item.added" and getattr(evento.item, "type", "") == "function_call":
                    definicao = F.DEFINICOES.get(evento.item.name)
                    yield "status", definicao["status"] if definicao else "Consultando o SIMPA"
                elif tipo == "response.completed":
                    saida = list(evento.response.output)
                elif tipo in ("error", "response.failed"):
                    raise ErroOpenAI(getattr(evento, "message", "") or "falha na resposta")
        except ErroOpenAI:
            raise
        except Exception as erro:  # erros do SDK (rede, chave, limite)
            status, codigo, msg = detalhe_erro(erro)
            logger.warning("Atlas: erro na OpenAI (status=%s, codigo=%s): %s", status, codigo, msg or erro)
            raise ErroOpenAI(_mensagem_erro(erro)) from erro

        chamadas = [i for i in (saida or []) if getattr(i, "type", "") == "function_call"]
        if not chamadas:
            return
        entrada += [_item_para_entrada(i) for i in saida]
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
        for evento in responder_openai(ctx, historico, texto, cliente):
            if evento[0] == "texto":
                produziu_texto = True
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
