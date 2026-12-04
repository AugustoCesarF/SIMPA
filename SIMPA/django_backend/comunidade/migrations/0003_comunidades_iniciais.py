from django.db import migrations

COMUNIDADES = [
    ("Inteligência Artificial", "Inteligência Artificial", "Canal do curso de Inteligência Artificial"),
    ("Engenharia de Software", "Engenharia de Software", "Canal do curso de Engenharia de Software"),
]


def criar(apps, schema_editor):
    Comunidade = apps.get_model("comunidade", "Comunidade")
    for nome, curso, descricao in COMUNIDADES:
        Comunidade.objects.get_or_create(nome=nome, defaults={"curso": curso, "descricao": descricao})


class Migration(migrations.Migration):
    dependencies = [("comunidade", "0002_comunidades_e_postagens")]
    operations = [migrations.RunPython(criar, migrations.RunPython.noop)]
