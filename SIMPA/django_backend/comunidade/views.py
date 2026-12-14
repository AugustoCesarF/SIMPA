import hashlib
import hmac
import json
import secrets

from django.conf import settings
from django.core.files.storage import default_storage
from rest_framework import viewsets, filters, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated

from config.permissions import IsEquipe

from .models import PerfilUsuario, TopicoDuvida, RespostaDuvida, LogNotificacaoWhatsApp
from .serializers import (
    PerfilUsuarioSerializer,
    TopicoDuvidaSerializer,
    RespostaDuvidaSerializer,
    LogNotificacaoWhatsAppSerializer,
)
from .services import WhatsAppService
from .waha import ErroWaha
from estudantes.models import Estudante
from turmas.models import Turma


class IsAuthorOrReadOnly(permissions.BasePermission):
    """Permite edição/exclusão apenas ao autor ou a administradores."""
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if getattr(view, "action", None) in ("responder", "apoiar"):
            return True
        return obj.autor == request.user or request.user.is_staff


# ---------------------------------------------------------------------------
# IE01 — Avatar e Perfil do Usuário
# ---------------------------------------------------------------------------
class PerfilUsuarioView(APIView):
    """
    IE01 — Consulta e Edição do Perfil e Avatar do usuário autenticado.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        perfil, _ = PerfilUsuario.objects.get_or_create(user=request.user)
        serializer = PerfilUsuarioSerializer(perfil)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request):
        perfil, _ = PerfilUsuario.objects.get_or_create(user=request.user)
        serializer = PerfilUsuarioSerializer(perfil, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request):
        return self.put(request)


class PerfilAvatarView(APIView):
    """
    IE01 — Foto de perfil enviada pelo próprio usuário (clique no avatar do modal "Perfil e preferências").

    POST (multipart, campo "arquivo"): PNG, JPEG ou WebP de até 2 MB. A interface já reduz a foto para
    256 × 256 antes de enviar. O tipo é conferido pelos primeiros bytes do arquivo (não pela extensão),
    e o nome é gerado aqui — nada do nome enviado chega ao disco. A foto anterior enviada é apagada.
    DELETE: remove a foto enviada e volta para as iniciais.
    """
    permission_classes = [IsAuthenticated]
    TAMANHO_MAX = 2 * 1024 * 1024
    PASTA = "avatares"

    @staticmethod
    def _tipo(cabecalho):
        if cabecalho.startswith(b"\x89PNG\r\n\x1a\n"):
            return "png"
        if cabecalho.startswith(b"\xff\xd8\xff"):
            return "jpg"
        if cabecalho[:4] == b"RIFF" and cabecalho[8:12] == b"WEBP":
            return "webp"
        return None

    def _apagar_anterior(self, perfil):
        prefixo = settings.MEDIA_URL.rstrip("/") + f"/{self.PASTA}/"
        if perfil.avatar_url and perfil.avatar_url.startswith(prefixo):
            nome = perfil.avatar_url[len(settings.MEDIA_URL.rstrip("/")) + 1:]
            if default_storage.exists(nome):
                default_storage.delete(nome)

    def post(self, request):
        arquivo = request.FILES.get("arquivo")
        if not arquivo:
            return Response({"detail": "Escolha uma imagem."}, status=status.HTTP_400_BAD_REQUEST)
        if arquivo.size > self.TAMANHO_MAX:
            return Response({"detail": "A imagem deve ter no máximo 2 MB."}, status=status.HTTP_400_BAD_REQUEST)
        cabecalho = arquivo.read(16)
        arquivo.seek(0)
        extensao = self._tipo(cabecalho)
        if not extensao:
            return Response({"detail": "Use uma imagem PNG, JPG ou WebP."}, status=status.HTTP_400_BAD_REQUEST)

        perfil, _ = PerfilUsuario.objects.get_or_create(user=request.user)
        self._apagar_anterior(perfil)
        nome = default_storage.save(f"{self.PASTA}/u{request.user.pk}-{secrets.token_hex(6)}.{extensao}", arquivo)
        perfil.avatar_url = settings.MEDIA_URL.rstrip("/") + "/" + nome
        perfil.save(update_fields=["avatar_url", "atualizado_em"])
        return Response(PerfilUsuarioSerializer(perfil).data, status=status.HTTP_200_OK)

    def delete(self, request):
        perfil, _ = PerfilUsuario.objects.get_or_create(user=request.user)
        self._apagar_anterior(perfil)
        perfil.avatar_url = ""
        perfil.save(update_fields=["avatar_url", "atualizado_em"])
        return Response(PerfilUsuarioSerializer(perfil).data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# IE02 — Comunidade: Dúvidas e Respostas
# ---------------------------------------------------------------------------
class TopicoDuvidaViewSet(viewsets.ModelViewSet):
    """
    IE02 — Publicação e Consulta de Dúvidas na Comunidade.
    """
    queryset = TopicoDuvida.objects.select_related("autor", "turma").prefetch_related("respostas__autor").all()
    serializer_class = TopicoDuvidaSerializer
    permission_classes = [IsAuthenticated, IsAuthorOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["titulo", "conteudo", "disciplina_nome", "turma__nome", "autor__username"]
    ordering_fields = ["criado_em", "resolvido"]

    def perform_create(self, serializer):
        serializer.save(autor=self.request.user)

    @action(detail=True, methods=["post"], url_path="responder")
    def responder(self, request, pk=None):
        topico = self.get_object()
        conteudo = request.data.get("conteudo", "").strip()
        if not conteudo:
            return Response({"error": "O conteúdo da resposta é obrigatório."}, status=status.HTTP_400_BAD_REQUEST)

        resposta = RespostaDuvida.objects.create(
            topico=topico,
            autor=request.user,
            conteudo=conteudo,
            eh_solucao=request.data.get("eh_solucao", False),
        )
        serializer = RespostaDuvidaSerializer(resposta)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="marcar-resolvido")
    def marcar_resolvido(self, request, pk=None):
        topico = self.get_object()
        if topico.autor != request.user and not request.user.is_staff:
            return Response({"error": "Apenas o autor da dúvida ou professor pode marcá-la como resolvida."}, status=status.HTTP_403_FORBIDDEN)

        topico.resolvido = not topico.resolvido
        topico.save()
        return Response({"resolvido": topico.resolvido, "mensagem": "Status do tópico atualizado com sucesso."}, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="apoiar")
    def apoiar(self, request, pk=None):
        """Seta para cima do Fórum: apoia a dúvida (ou retira o apoio)."""
        topico = self.get_object()
        if topico.apoios.filter(pk=request.user.pk).exists():
            topico.apoios.remove(request.user)
            apoiei = False
        else:
            topico.apoios.add(request.user)
            apoiei = True
        return Response({"apoiei": apoiei, "total_apoios": topico.apoios.count()}, status=status.HTTP_200_OK)


class RespostaDuvidaViewSet(viewsets.ModelViewSet):
    """
    IE02 — Gerenciamento de Respostas individuais.
    """
    queryset = RespostaDuvida.objects.select_related("autor", "topico").all()
    serializer_class = RespostaDuvidaSerializer
    permission_classes = [IsAuthenticated, IsAuthorOrReadOnly]

    def perform_create(self, serializer):
        serializer.save(autor=self.request.user)


# ---------------------------------------------------------------------------
# IE03 — Avisos pelo WhatsApp (WAHA — WhatsApp HTTP API)
# ---------------------------------------------------------------------------
class WhatsAppNotificacaoView(APIView):
    """
    IE03 — Avisos pelo WhatsApp: lista os avisos registrados e envia novos pelo WAHA.
    Restrito a professores/equipe e administradores (RBAC).
    """
    permission_classes = [IsEquipe]

    def get(self, request):
        """Avisos recentes e os grupos das turmas. A conexão do WAHA fica em whatsapp/conexao/."""
        service = WhatsAppService()
        logs = LogNotificacaoWhatsApp.objects.select_related("estudante", "turma").all()[:200]
        serializer = LogNotificacaoWhatsAppSerializer(logs, many=True)
        turmas_whatsapp = list(
            Turma.objects.filter(ativa=True)
            .exclude(link_grupo_whatsapp="")
            .values("id", "codigo", "nome", "curso", "horario", "dia_semana", "link_grupo_whatsapp")
            .order_by("nome")[:50]
        )

        return Response(
            {
                "integracao_oficial": "WAHA — WhatsApp HTTP API (https://waha.devlike.pro/)",
                "configurado": service.is_configured(),
                "politica_grupos": (
                    "Os avisos individuais saem pelo número do SIMPA conectado ao WAHA. Os grupos das "
                    "turmas continuam pelo link de convite (https://chat.whatsapp.com/...) cadastrado em cada turma."
                ),
                "total_notificacoes_registradas": LogNotificacaoWhatsApp.objects.count(),
                "logs_recentes": serializer.data,
                "turmas_whatsapp": turmas_whatsapp,
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        """
        Registra um aviso (alerta de risco ou mensagem personalizada) e o envia pelo WAHA.
        O aviso fica salvo mesmo quando o envio não acontece: a resposta diz o status e
        traz o link direto para abrir a conversa à mão.
        """
        destinatario_nome = request.data.get("destinatario_nome")
        destinatario_telefone = request.data.get("destinatario_telefone")
        aluno_id = request.data.get("aluno_id")
        turma_id = request.data.get("turma_id")
        motivo_risco = request.data.get("motivo_risco", "")
        recomendacao = request.data.get("recomendacao", "")
        mensagem_personalizada = str(request.data.get("mensagem") or "").strip()
        tipo_notificacao = str(request.data.get("tipo_notificacao") or "ALERTA_RISCO").strip()

        aluno = None
        if aluno_id:
            aluno = Estudante.objects.filter(id=aluno_id).first()
            if aluno and not destinatario_nome:
                destinatario_nome = aluno.nome
            if aluno and not destinatario_telefone and aluno.telefone:
                destinatario_telefone = aluno.telefone

        if not destinatario_nome or not destinatario_telefone:
            return Response(
                {"error": "Informe 'destinatario_nome' e 'destinatario_telefone' (ou 'aluno_id' cadastrado com telefone)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(WhatsAppService().sanitizar_telefone(destinatario_telefone)) < 12:
            return Response(
                {"destinatario_telefone": ["Informe o telefone com DDD, por exemplo (62) 99184-2710."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        turma = Turma.objects.filter(id=turma_id).first() if turma_id else None

        resultado = WhatsAppService().enviar_notificacao_risco(
            destinatario_nome=destinatario_nome,
            destinatario_telefone=destinatario_telefone,
            aluno=aluno,
            turma=turma,
            motivo_risco=motivo_risco,
            recomendacao=recomendacao,
            mensagem_personalizada=mensagem_personalizada,
            tipo_notificacao=tipo_notificacao,
        )
        return Response(resultado, status=status.HTTP_200_OK)


class WhatsAppAvisoExcluirView(APIView):
    """
    IE03 — Avisos: exclui registros da tabela de avisos (equipe e administradores).
    DELETE whatsapp/<pk>/ exclui um aviso; POST whatsapp/excluir/ {"ids": [...]} exclui os selecionados.
    Excluir só apaga o registro no SIMPA: uma mensagem já enviada continua no WhatsApp do aluno.
    """
    permission_classes = [IsEquipe]

    def delete(self, request, pk):
        apagados, _ = LogNotificacaoWhatsApp.objects.filter(pk=pk).delete()
        if not apagados:
            return Response({"error": "Aviso não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def post(self, request):
        ids = request.data.get("ids")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, int) for i in ids):
            return Response({"ids": ["Informe a lista de avisos a excluir."]}, status=status.HTTP_400_BAD_REQUEST)
        apagados, _ = LogNotificacaoWhatsApp.objects.filter(pk__in=ids).delete()
        return Response({"excluidos": apagados}, status=status.HTTP_200_OK)


class WhatsAppAvisoEnviarView(APIView):
    """IE03 — Avisos: envia pelo WAHA um aviso que ficou pendente ou deu erro."""
    permission_classes = [IsEquipe]

    def post(self, request, pk):
        log = LogNotificacaoWhatsApp.objects.filter(pk=pk).first()
        if log is None:
            return Response({"error": "Aviso não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if log.status_envio == "ENVIADO":
            return Response({"error": "Este aviso já foi enviado pelo WhatsApp."}, status=status.HTTP_400_BAD_REQUEST)
        resultado = WhatsAppService().enviar_log(log)
        resultado["aviso"] = LogNotificacaoWhatsAppSerializer(log).data
        return Response(resultado, status=status.HTTP_200_OK)


class WhatsAppAvisoStatusView(APIView):
    """
    IE03 — Avisos: marca um aviso como concluído (enviado pelo link direto do WhatsApp)
    ou o devolve para pendente.
    """
    permission_classes = [IsEquipe]

    def post(self, request, pk):
        log = LogNotificacaoWhatsApp.objects.filter(pk=pk).first()
        if log is None:
            return Response({"error": "Aviso não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if log.status_envio == "ENVIADO":
            return Response({"error": "Este aviso já foi enviado pelo WhatsApp."}, status=status.HTTP_400_BAD_REQUEST)
        concluido = bool(request.data.get("concluido", True))
        log.status_envio = "CONCLUIDO_MANUAL" if concluido else "PENDENTE_CONEXAO"
        log.save(update_fields=["status_envio"])
        return Response(LogNotificacaoWhatsAppSerializer(log).data, status=status.HTTP_200_OK)


class WhatsAppConexaoView(APIView):
    """
    IE03 — Conexão do número do SIMPA no WAHA.
    GET (equipe): status da sessão. POST (administrador): {"acao": "conectar" | "desconectar" | "codigo",
    "telefone": "..."} — "codigo" pede o código de pareamento pelo número, em vez do QR code.
    """
    permission_classes = [IsEquipe]

    def get(self, request):
        estado = WhatsAppService().estado_conexao()
        estado["pode_gerenciar"] = request.user.is_superuser
        return Response(estado, status=status.HTTP_200_OK)

    def post(self, request):
        if not request.user.is_superuser:
            return Response({"error": "Só administradores conectam ou desconectam o WhatsApp do SIMPA."},
                            status=status.HTTP_403_FORBIDDEN)
        service = WhatsAppService()
        if not service.is_configured():
            return Response({"error": "Defina WAHA_URL no .env do SIMPA e reinicie o servidor."},
                            status=status.HTTP_400_BAD_REQUEST)
        acao = str(request.data.get("acao") or "").strip()
        extra = {}
        try:
            if acao == "conectar":
                service.conectar()
            elif acao == "desconectar":
                service.waha.desconectar()
            elif acao == "codigo":
                telefone = service.sanitizar_telefone(request.data.get("telefone") or "")
                if len(telefone) < 12:
                    return Response({"telefone": ["Informe o número com DDD, por exemplo (62) 99184-2710."]},
                                    status=status.HTTP_400_BAD_REQUEST)
                extra["codigo"] = (service.waha.pedir_codigo(telefone) or {}).get("code", "")
            else:
                return Response({"error": "Ação inválida: use conectar, desconectar ou codigo."},
                                status=status.HTTP_400_BAD_REQUEST)
        except ErroWaha as e:
            return Response({"error": str(e)}, status=status.HTTP_502_BAD_GATEWAY)
        estado = service.estado_conexao()
        estado.update(extra, pode_gerenciar=True)
        return Response(estado, status=status.HTTP_200_OK)


class WhatsAppQrView(APIView):
    """IE03 — QR code atual da sessão do WAHA (base64), para parear o número pelo celular."""
    permission_classes = [IsEquipe]

    def get(self, request):
        if not request.user.is_superuser:
            return Response({"error": "Só administradores conectam o WhatsApp do SIMPA."},
                            status=status.HTTP_403_FORBIDDEN)
        service = WhatsAppService()
        estado = service.estado_conexao()
        if estado["status"] != "SCAN_QR_CODE":
            return Response({"status": estado["status"], "error": "Não há QR code para ler agora."},
                            status=status.HTTP_409_CONFLICT)
        try:
            qr = service.waha.qr() or {}
        except ErroWaha as e:
            return Response({"error": str(e)}, status=status.HTTP_502_BAD_GATEWAY)
        return Response({"status": estado["status"], "mimetype": qr.get("mimetype", "image/png"),
                         "data": qr.get("data", "")}, status=status.HTTP_200_OK)


class WhatsAppWebhookView(APIView):
    """
    IE03 — Webhook do WAHA: recebe message.ack (enviado, entregue, lido) e session.status.
    Sem login: a autenticidade vem da assinatura HMAC SHA-512 do corpo (X-Webhook-Hmac),
    feita com WAHA_WEBHOOK_HMAC_KEY. Sem essa chave no .env, o webhook fica desligado.
    """
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        chave = str(getattr(settings, "WAHA_WEBHOOK_HMAC_KEY", "") or "")
        if not chave:
            return Response({"error": "Webhook desligado: defina WAHA_WEBHOOK_HMAC_KEY."},
                            status=status.HTTP_403_FORBIDDEN)
        assinatura = request.headers.get("X-Webhook-Hmac", "")
        esperada = hmac.new(chave.encode("utf-8"), request.body, hashlib.sha512).hexdigest()
        if not assinatura or not hmac.compare_digest(assinatura.lower(), esperada):
            return Response({"error": "Assinatura inválida."}, status=status.HTTP_403_FORBIDDEN)
        try:
            evento = json.loads(request.body.decode("utf-8") or "{}")
        except ValueError:
            return Response({"error": "JSON inválido."}, status=status.HTTP_400_BAD_REQUEST)
        atualizados = 0
        if evento.get("event") == "message.ack":
            atualizados = WhatsAppService.registrar_ack(evento.get("payload") or {})
        return Response({"ok": True, "atualizados": atualizados}, status=status.HTTP_200_OK)
