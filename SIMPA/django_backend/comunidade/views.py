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
# IE03 — Integração WhatsApp (Notificações e Status Oficial Meta)
# ---------------------------------------------------------------------------
class WhatsAppNotificacaoView(APIView):
    """
    IE03 — Envio oficial de Notificação via WhatsApp e Auditoria de Grupos.
    Restrito a professores/equipe e administradores (RBAC).
    """
    permission_classes = [IsEquipe]

    def get(self, request):
        """Retorna o status da integração e os logs recentes de notificação."""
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
                "integracao_oficial": "Meta WhatsApp Business Cloud API (Graph API v19.0)",
                "configurado": service.is_configured(),
                "phone_number_id_definido": bool(service.phone_number_id),
                "politica_meta_grupos": (
                    "Conforme as diretrizes oficiais da Meta, a WhatsApp Business Cloud API "
                    "não suporta o envio programático automático de templates para grupos públicos. "
                    "Para grupos de turmas, a solução homologada pela plataforma consiste na "
                    "disponibilização do link de convite oficial (https://chat.whatsapp.com/...) "
                    "através do cadastro de cada turma (IE04) ou canais de transmissão autorizados."
                ),
                "total_notificacoes_registradas": LogNotificacaoWhatsApp.objects.count(),
                "logs_recentes": serializer.data,
                "turmas_whatsapp": turmas_whatsapp,
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        """
        Dispara uma notificação de risco ou aviso acadêmico via WhatsApp.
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

        turma = Turma.objects.filter(id=turma_id).first() if turma_id else None

        service = WhatsAppService()
        resultado = service.enviar_notificacao_risco(
            destinatario_nome=destinatario_nome,
            destinatario_telefone=destinatario_telefone,
            aluno=aluno,
            turma=turma,
            motivo_risco=motivo_risco,
            recomendacao=recomendacao,
            mensagem_personalizada=mensagem_personalizada,
            tipo_notificacao=tipo_notificacao,
        )

        return Response(resultado, status=status.HTTP_200_OK if resultado.get("sucesso") else status.HTTP_502_BAD_GATEWAY)


class WhatsAppAvisoStatusView(APIView):
    """
    IE03 — Avisos: marca um aviso como concluído (enviado pelo link direto do WhatsApp)
    ou o devolve para pendente. Os avisos não são apagados: o histórico é a auditoria.
    """
    permission_classes = [IsEquipe]

    def post(self, request, pk):
        log = LogNotificacaoWhatsApp.objects.filter(pk=pk).first()
        if log is None:
            return Response({"error": "Aviso não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if log.status_envio == "ENVIADO":
            return Response({"error": "Este aviso já foi enviado pela API oficial."}, status=status.HTTP_400_BAD_REQUEST)
        concluido = bool(request.data.get("concluido", True))
        log.status_envio = "CONCLUIDO_MANUAL" if concluido else "PENDENTE_AUTORIZACAO_API"
        log.save(update_fields=["status_envio"])
        return Response(LogNotificacaoWhatsAppSerializer(log).data, status=status.HTTP_200_OK)
