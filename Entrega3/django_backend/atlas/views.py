"""API do Atlas: conversas, histórico e respostas em streaming (Server-Sent Events)."""
import json
import logging
import re
import time

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from . import agente
from .ferramentas import Contexto, sugestoes
from .models import Conversa, Mensagem

logger = logging.getLogger("simpa.atlas")
LIMITE_TEXTO = 2000
PEDIDO_VALIDO = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
PARAR_POR = 600  # segundos que o pedido de parada fica guardado


def _negado():
    return JsonResponse({"detail": "Entre na sua conta para conversar com o Atlas."}, status=401)


def _conversa_dict(c):
    return {"id": c.id, "titulo": c.titulo, "atualizada_em": c.atualizada_em.isoformat()}


def _mensagem_dict(m):
    return {
        "id": m.id, "papel": m.papel, "texto": m.texto, "anexos": m.anexos,
        "tempo_raciocinio": m.tempo_raciocinio, "interrompida": m.interrompida,
        "criada_em": m.criada_em.isoformat(),
    }


def _usadas_hoje(user):
    inicio = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    return Mensagem.objects.filter(conversa__user=user, papel=Mensagem.USUARIO, criada_em__gte=inicio).count()


@require_http_methods(["GET"])
def inicio(request):
    if not request.user.is_authenticated:
        return _negado()
    ctx = Contexto(request)
    conversas = Conversa.objects.filter(user=request.user)[:30]
    return JsonResponse({
        "nome": request.user.first_name or request.user.get_username(),
        "modo": agente.modo(),
        "modelo": settings.OPENAI_MODEL if agente.modo() == "openai" else None,
        "local": agente.local(),
        "pode_ver_alunos": ctx.pode_ver_alunos,
        "limite_diario": settings.ATLAS_LIMITE_DIARIO,
        "usadas_hoje": _usadas_hoje(request.user),
        "conversas": [_conversa_dict(c) for c in conversas],
        "sugestoes": sugestoes(ctx),
    })


@require_http_methods(["GET", "DELETE"])
def conversa(request, conversa_id):
    if not request.user.is_authenticated:
        return _negado()
    c = Conversa.objects.filter(id=conversa_id, user=request.user).first()
    if not c:
        return JsonResponse({"detail": "Conversa não encontrada."}, status=404)
    if request.method == "DELETE":
        c.delete()
        return HttpResponse(status=204)
    return JsonResponse({**_conversa_dict(c), "mensagens": [_mensagem_dict(m) for m in c.mensagens.all()]})


def _chave_parada(user, pedido):
    return f"atlas:parar:{user.pk}:{pedido}"


def _pedido(corpo):
    """Identificador que o navegador manda com cada pergunta (usado pelo botão Parar)."""
    pedido = str(corpo.get("pedido") or "")
    return pedido if PEDIDO_VALIDO.match(pedido) else ""


@require_http_methods(["POST"])
def parar(request):
    """Botão Parar: a resposta em andamento termina no próximo trecho e fica salva até ali."""
    if not request.user.is_authenticated:
        return _negado()
    try:
        corpo = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"detail": "JSON inválido."}, status=400)
    pedido = _pedido(corpo)
    if not pedido:
        return JsonResponse({"detail": "Pedido inválido."}, status=400)
    cache.set(_chave_parada(request.user, pedido), True, PARAR_POR)
    return HttpResponse(status=204)


def _sse(evento, dados):
    return f"event: {evento}\ndata: {json.dumps(dados, ensure_ascii=False, default=str)}\n\n"


@require_http_methods(["POST"])
def mensagem(request):
    """
    Envia uma pergunta e devolve a resposta em streaming (text/event-stream).
    Corpo: ``{"texto": str, "conversa": id|null}``; ``{"conversa": id, "refazer": true}`` para gerar
    de novo a última resposta; ou ``{"conversa": id, "editar": id_da_pergunta, "texto": str}`` para
    trocar uma pergunta já enviada (ela e tudo o que veio depois são substituídos).
    ``pedido`` (opcional) identifica a resposta para o botão Parar (``POST /api/atlas/parar/``).
    Eventos: ``conversa``, ``pergunta``, ``status``, ``texto``, ``anexo`` e ``fim``. O raciocínio do modelo
    não é enviado: vira só frases de ``status`` sobre o que ele está fazendo ("Analisando notas e frequência").
    """
    if not request.user.is_authenticated:
        return _negado()
    try:
        corpo = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"detail": "JSON inválido."}, status=400)

    refazer = bool(corpo.get("refazer"))
    editar_id = corpo.get("editar")
    pedido = _pedido(corpo)
    conversa_id = corpo.get("conversa")
    c = None
    if conversa_id:
        c = Conversa.objects.filter(id=conversa_id, user=request.user).first()
        if not c:
            return JsonResponse({"detail": "Conversa não encontrada."}, status=404)

    editada = None
    if editar_id:
        editada = c and c.mensagens.filter(id=editar_id, papel=Mensagem.USUARIO).first()
        if not editada:
            return JsonResponse({"detail": "Essa pergunta não existe mais."}, status=404)

    if refazer:
        if not c:
            return JsonResponse({"detail": "Informe a conversa."}, status=400)
        ultima_pergunta = c.mensagens.filter(papel=Mensagem.USUARIO).last()
        if not ultima_pergunta:
            return JsonResponse({"detail": "Não há pergunta para refazer."}, status=400)
        c.mensagens.filter(papel=Mensagem.ATLAS, id__gt=ultima_pergunta.id).delete()
        texto = ultima_pergunta.texto
    else:
        texto = str(corpo.get("texto") or "").strip()
        if not texto:
            return JsonResponse({"texto": ["Escreva uma mensagem."]}, status=400)
        if len(texto) > LIMITE_TEXTO:
            return JsonResponse({"texto": [f"Use no máximo {LIMITE_TEXTO} caracteres."]}, status=400)
        limite = settings.ATLAS_LIMITE_DIARIO
        usadas = _usadas_hoje(request.user)
        if editada and timezone.localtime(editada.criada_em).date() == timezone.localdate():
            usadas -= 1  # a pergunta editada sai e a nova entra no lugar dela
        if limite and usadas >= limite:
            return JsonResponse(
                {"detail": f"Você chegou ao limite de {limite} perguntas ao Atlas por hoje."}, status=429
            )

    nova = c is None
    if nova:
        c = Conversa.objects.create(user=request.user, titulo="Nova conversa")
    if editada:
        primeira = c.mensagens.filter(papel=Mensagem.USUARIO).first()
        if primeira and primeira.id == editada.id:
            c.titulo = "Nova conversa"  # o título vem da primeira pergunta
        c.mensagens.filter(id__gte=editada.id).delete()
    historico = [
        {"papel": m.papel, "texto": m.texto}
        for m in c.mensagens.exclude(id=ultima_pergunta.id).order_by("criada_em", "id")
    ] if refazer else [{"papel": m.papel, "texto": m.texto} for m in c.mensagens.all()]
    pergunta = None
    if not refazer:
        pergunta = Mensagem.objects.create(conversa=c, papel=Mensagem.USUARIO, texto=texto)

    ctx = Contexto(request)

    chave_parada = _chave_parada(request.user, pedido) if pedido else None
    if chave_parada:
        cache.delete(chave_parada)

    def pediu_parada():
        return bool(chave_parada and cache.get(chave_parada))

    def eventos():
        yield _sse("conversa", _conversa_dict(c))
        if pergunta:
            yield _sse("pergunta", {"id": pergunta.id})
        partes, anexos, usadas, motor = [], [], [], ""
        inicio_pensar, fim_pensar = time.monotonic(), None  # "Pensou por" conta desde o envio
        resumo = agente.ResumoDoRaciocinio()
        interrompida, salva = False, None
        conferido = 0.0

        def salvar():
            nonlocal salva
            if salva:
                return salva
            salva = Mensagem.objects.create(
                conversa=c, papel=Mensagem.ATLAS, texto="".join(partes).strip(),
                anexos=anexos, ferramentas=usadas, motor=motor[:60], interrompida=interrompida,
                tempo_raciocinio=round(fim_pensar - inicio_pensar, 1) if fim_pensar else None,
            )
            if nova or c.titulo == "Nova conversa":
                c.titulo = agente.titulo_para(texto, usadas)
            c.save()  # atualiza "atualizada_em" (ordem da lista)
            if chave_parada:
                cache.delete(chave_parada)
            logger.info(
                "Atlas: user=%s conversa=%s motor=%s ferramentas=%s%s",
                request.user.pk, c.pk, motor, [u["nome"] for u in usadas], " (interrompida)" if interrompida else "",
            )
            return salva

        gerador = agente.responder(ctx, historico, texto)
        try:
            for tipo, dados in gerador:
                agora = time.monotonic()
                if agora - conferido > 0.25:  # o botão Parar é conferido algumas vezes por segundo
                    conferido = agora
                    if pediu_parada():
                        interrompida = True
                        break
                if tipo == "raciocinio":
                    fim_pensar = agora
                    frase = resumo.alimentar(dados)
                    if frase:
                        yield _sse("status", {"texto": frase})
                elif tipo == "texto":
                    partes.append(dados)
                    yield _sse("texto", {"texto": dados})
                elif tipo == "status":
                    yield _sse("status", {"texto": dados})
                elif tipo == "anexo":
                    if dados not in anexos:
                        anexos.append(dados)
                        yield _sse("anexo", dados)
                elif tipo == "ferramenta":
                    usadas.append(dados)
                elif tipo == "motor":
                    motor = dados
        except GeneratorExit:
            # A pessoa fechou a página ou cancelou a conexão: guarda o que já tinha sido escrito
            interrompida = True
            gerador.close()
            salvar()
            raise
        except Exception:  # nunca deixa a conversa sem resposta
            logger.exception("Atlas: falha ao responder")
            partes.append("\n\nTive um problema para responder agora. Tente de novo em instantes.")
            yield _sse("texto", {"texto": partes[-1]})
        gerador.close()  # parado no meio: fecha a conexão com o modelo

        resposta = salvar()
        yield _sse("fim", {"mensagem": _mensagem_dict(resposta), "conversa": _conversa_dict(c)})

    resposta = StreamingHttpResponse(eventos(), content_type="text/event-stream; charset=utf-8")
    resposta["Cache-Control"] = "no-cache"
    resposta["X-Accel-Buffering"] = "no"
    return resposta
