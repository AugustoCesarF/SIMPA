from django.contrib import admin

from .models import LocalCampus, PontoCampus


class LocalInline(admin.TabularInline):
    model = LocalCampus
    extra = 0
    fields = ("nome", "categoria", "piso", "sala", "ordem")


@admin.register(PontoCampus)
class PontoCampusAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nome", "tipo", "latitude", "longitude", "ativo")
    list_filter = ("tipo", "ativo")
    search_fields = ("codigo", "nome", "descricao")
    inlines = [LocalInline]


@admin.register(LocalCampus)
class LocalCampusAdmin(admin.ModelAdmin):
    list_display = ("nome", "categoria", "ponto", "piso", "sala")
    list_filter = ("categoria", "ponto")
    search_fields = ("nome",)
