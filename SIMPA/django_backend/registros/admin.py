
from django.contrib import admin
from .models import Intervencao, RegistroAcademico


@admin.register(RegistroAcademico)
class RegistroAcademicoAdmin(admin.ModelAdmin):
    list_display = (
        "estudante",
        "turma",
        "periodo",
        "nota",
        "frequencia",
        "atualizado_em",
    )
    search_fields = (
        "estudante__nome",
        "estudante__matricula",
        "turma__nome",
        "turma__codigo",
    )
    list_filter = ("periodo", "turma")


@admin.register(Intervencao)
class IntervencaoAdmin(admin.ModelAdmin):
    list_display = ("estudante", "tipo", "responsavel", "prazo", "ativa", "criada_em")
    list_filter = ("ativa", "tipo")
    search_fields = ("estudante__nome", "estudante__matricula", "responsavel")
