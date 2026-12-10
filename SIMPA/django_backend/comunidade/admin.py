from django.contrib import admin
from .models import (
    AdministradorComunidade, Comentario, Comunidade, LogNotificacaoWhatsApp, OpcaoEnquete, ParticipanteComunidade,
    PedidoEntrada, PerfilUsuario, Postagem, RemocaoMembro, RespostaDuvida, TopicoDuvida,
)


@admin.register(PerfilUsuario)
class PerfilUsuarioAdmin(admin.ModelAdmin):
    list_display = ("user", "telefone", "cidade", "curso", "notificacoes_whatsapp", "atualizado_em")
    search_fields = ("user__username", "user__email", "telefone", "curso")


@admin.register(TopicoDuvida)
class TopicoDuvidaAdmin(admin.ModelAdmin):
    list_display = ("titulo", "autor", "disciplina_nome", "turma", "resolvido", "criado_em")
    list_filter = ("resolvido", "criado_em")
    search_fields = ("titulo", "conteudo", "autor__username")


@admin.register(RespostaDuvida)
class RespostaDuvidaAdmin(admin.ModelAdmin):
    list_display = ("topico", "autor", "eh_solucao", "criado_em")
    list_filter = ("eh_solucao", "criado_em")
    search_fields = ("conteudo", "autor__username")


@admin.register(LogNotificacaoWhatsApp)
class LogNotificacaoWhatsAppAdmin(admin.ModelAdmin):
    list_display = ("destinatario_nome", "destinatario_telefone", "tipo_notificacao", "status_envio", "criado_em")
    list_filter = ("status_envio", "tipo_notificacao", "criado_em")
    search_fields = ("destinatario_nome", "destinatario_telefone", "mensagem")


class AdministradorInline(admin.TabularInline):
    model = AdministradorComunidade
    extra = 0


class ParticipanteInline(admin.TabularInline):
    model = ParticipanteComunidade
    extra = 0


class PedidoInline(admin.TabularInline):
    model = PedidoEntrada
    extra = 0


@admin.register(Comunidade)
class ComunidadeAdmin(admin.ModelAdmin):
    list_display = ("nome", "curso", "cor", "verificada", "criada_por", "criada_em")
    list_filter = ("cor", "verificada")
    search_fields = ("nome", "curso")
    inlines = [AdministradorInline, ParticipanteInline, PedidoInline]


class OpcaoInline(admin.TabularInline):
    model = OpcaoEnquete
    extra = 0


@admin.register(Postagem)
class PostagemAdmin(admin.ModelAdmin):
    list_display = ("comunidade", "autor", "eh_enquete", "criada_em")
    list_filter = ("comunidade", "eh_enquete")
    search_fields = ("texto", "autor__username")
    inlines = [OpcaoInline]


@admin.register(Comentario)
class ComentarioAdmin(admin.ModelAdmin):
    list_display = ("postagem", "autor", "criado_em")
    search_fields = ("texto",)


@admin.register(RemocaoMembro)
class RemocaoMembroAdmin(admin.ModelAdmin):
    """Alunos do curso tirados de uma comunidade em "Gerenciar membros" (apagar o registro devolve o aluno)."""
    list_display = ("estudante", "comunidade", "removido_por", "removido_em")
    list_filter = ("comunidade",)
    search_fields = ("estudante__nome", "estudante__matricula")
