"""Comunidade do curso de Engenharia Civil (a de Inteligência Artificial já existe desde a 0003)."""
from django.db import migrations


def criar(apps, schema_editor):
    Comunidade = apps.get_model("comunidade", "Comunidade")
    Comunidade.objects.get_or_create(
        nome="Engenharia Civil",
        defaults={"curso": "Engenharia Civil", "descricao": "Canal do curso de Engenharia Civil", "cor": "roxo", "verificada": True},
    )
    Comunidade.objects.get_or_create(
        nome="Inteligência Artificial",
        defaults={"curso": "Inteligência Artificial", "descricao": "Canal do curso de Inteligência Artificial", "verificada": True},
    )


class Migration(migrations.Migration):
    dependencies = [("comunidade", "0006_explorar_pedidos")]
    operations = [migrations.RunPython(criar, migrations.RunPython.noop)]
