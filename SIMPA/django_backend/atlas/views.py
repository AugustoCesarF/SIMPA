"""API do Atlas: conversas, histórico e respostas em streaming (Server-Sent Events)."""
import json
import logging

from django.conf import settings
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from . import agente
from .ferramentas import Contexto, sugestoes
from .models import Conversa, Mensagem

logger = logging.getLogger("simpa.atlas")
LIMITE_TEXTO = 2000


def _negado():
    return JsonResponse({"detail": "Entre na sua conta para conversar com o Atlas."}, status=401)


def _conversa_dict(c):
    return {"id": c.id, "titulo": c.titulo, "atualizada_em": c.atualizada_em.isoformat()}


def _mensagem_dict(m):
    return {
        "id": m.id, "papel": m.papel, "texto": m.texto, "anexos": m.anexos,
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


def _sse(evento, dados):
    return f"event: {evento}\ndata: {json.dumps(dados, ensure_ascii=False, default=str)}\n\n"


@require_http_methods(["POST"])
def mensagem(request):
    """
    Envia uma pergunta e devolve a resposta em streaming (text/event-stream).
    Corpo: ``{"texto": str, "conversa": id|null}`` ou ``{"conversa": id, "refazer": true}``
    para gerar de novo a última resposta.
    Eventos: ``conversa``, ``status``, ``texto``, ``anexo``, ``fim`` e ``erro``.
    """
    if not request.user.is_authenticated:
        return _negado()
    try:
        corpo = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"detail": "JSON inválido."}, status=400)

    refazer = bool(corpo.get("refazer"))
    conversa_id = corpo.get("conversa")
    c = None
    if conversa_id:
        c = Conversa.objects.filter(id=conversa_id, user=request.user).first()
        if not c:
            return JsonResponse({"detail": "Conversa não encontrada."}, status=404)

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
        if limite and _usadas_hoje(request.user) >= limite:
            return JsonResponse(
                {"detail": f"Você chegou ao limite de {limite} perguntas ao Atlas por hoje."}, status=429
            )

    nova = c is None
    if nova:
        c = Conversa.objects.create(user=request.user, titulo="Nova conversa")
    historico = [
        {"papel": m.papel, "texto": m.texto}
        for m in c.mensagens.exclude(id=ultima_pergunta.id).order_by("criada_em", "id")
    ] if refazer else [{"papel": m.papel, "texto": m.texto} for m in c.mensagens.all()]
    if not refazer:
        Mensagem.objects.create(conversa=c, papel=Mensagem.USUARIO, texto=texto)

    ctx = Contexto(request)

    def eventos():
        yield _sse("conversa", _conversa_dict(c))
        partes, anexos, usadas, motor = [], [], [], ""
        try:
            for tipo, dados in agente.responder(ctx, historico, texto):
                if tipo == "texto":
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
        except Exception:  # nunca deixa a conversa sem resposta
            logger.exception("Atlas: falha ao responder")
            partes.append("\n\nTive um problema para responder agora. Tente de novo em instantes.")
            yield _sse("texto", {"texto": partes[-1]})

        resposta = Mensagem.objects.create(
            conversa=c, papel=Mensagem.ATLAS, texto="".join(partes).strip(),
            anexos=anexos, ferramentas=usadas, motor=motor[:60],
        )
        if nova or c.titulo == "Nova conversa":
            c.titulo = agente.titulo_para(texto, usadas)
        c.save()  # atualiza "atualizada_em" (ordem da lista)
        logger.info(
            "Atlas: user=%s conversa=%s motor=%s ferramentas=%s",
            request.user.pk, c.pk, motor, [u["nome"] for u in usadas],
        )
        yield _sse("fim", {"mensagem": _mensagem_dict(resposta), "conversa": _conversa_dict(c)})

    resposta = StreamingHttpResponse(eventos(), content_type="text/event-stream; charset=utf-8")
    resposta["Cache-Control"] = "no-cache"
    resposta["X-Accel-Buffering"] = "no"
    return resposta
