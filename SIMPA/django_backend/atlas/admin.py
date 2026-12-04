from django.contrib import admin

from .models import Conversa, Mensagem


class MensagemInline(admin.TabularInline):
    model = Mensagem
    extra = 0
    fields = ("papel", "texto", "ferramentas", "motor", "criada_em")
    readonly_fields = fields
    can_delete = False


@admin.register(Conversa)
class ConversaAdmin(admin.ModelAdmin):
    list_display = ("titulo", "user", "criada_em", "atualizada_em")
    search_fields = ("titulo", "user__username", "user__first_name")
    inlines = [MensagemInline]
