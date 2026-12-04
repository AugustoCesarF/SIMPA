"""
Atualização do mapa (protótipo de dezembro):

* retira os blocos K, M, N, O, Q e R (e os locais que ficavam neles);
* o Bloco CT passa a se chamar FTT (Fábrica de Tecnologia Turing), mantendo a posição;
* o Bloco J vai para o prédio entre a FTT e os Blocos H/I;
* inclui os cursos de Inteligência Artificial e Engenharia de Software no Bloco H, Piso 01;
* descrições dos blocos iguais às do protótipo.
"""
from django.db import migrations


def atualizar(apps, schema_editor):
    from campus import guia

    Ponto = apps.get_model("campus", "PontoCampus")
    Local = apps.get_model("campus", "LocalCampus")

    Ponto.objects.filter(codigo__in=guia.REMOVIDOS).delete()  # locais saem junto (CASCADE)

    ct = Ponto.objects.filter(codigo="CT").first()
    if ct and not Ponto.objects.filter(codigo="FTT").exists():
        ct.codigo = "FTT"
        ct.save(update_fields=["codigo"])

    pontos = {}
    for ordem, (codigo, nome, tipo, descricao, lat, lon) in enumerate(guia.PONTOS):
        ponto = Ponto.objects.filter(codigo=codigo).first()
        if ponto is None:
            ponto = Ponto.objects.create(codigo=codigo, nome=nome, tipo=tipo, descricao=descricao,
                                         latitude=lat, longitude=lon, ordem=ordem)
        else:
            # Nome, descrição e ordem seguem o guia; a posição só muda no Bloco J
            # (as demais podem ter sido ajustadas pela equipe em "Ajustar pontos").
            ponto.nome, ponto.descricao, ponto.ordem = nome, descricao, ordem
            campos = ["nome", "descricao", "ordem"]
            if codigo == "J":
                ponto.latitude, ponto.longitude = lat, lon
                campos += ["latitude", "longitude"]
            ponto.save(update_fields=campos)
        pontos[codigo] = ponto

    Local.objects.filter(nome="Financiamento Estudantil – FIES").update(nome="Financiamento Estudantil (FIES)")
    for ordem, (nome, categoria, codigo, piso, sala) in enumerate(guia.LOCAIS):
        Local.objects.update_or_create(
            nome=nome, ponto=pontos[codigo],
            defaults={"categoria": categoria, "piso": piso, "sala": sala, "ordem": ordem},
        )


class Migration(migrations.Migration):
    dependencies = [("campus", "0002_dados_do_guia")]
    operations = [migrations.RunPython(atualizar, migrations.RunPython.noop)]
