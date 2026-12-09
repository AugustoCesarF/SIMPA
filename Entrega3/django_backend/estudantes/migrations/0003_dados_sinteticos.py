"""Alunos do dataset: nome completo aleatório, RA com prefixo 202 e três cursos (ES, IA e Eng. Civil)."""
from django.db import migrations


def aplicar(apps, schema_editor):
    from estudantes.atualizar import atualizar_alunos_sinteticos

    atualizar_alunos_sinteticos(apps.get_model("estudantes", "Estudante"))


class Migration(migrations.Migration):
    dependencies = [("estudantes", "0002_estudante_cpf_estudante_data_nascimento_and_more")]
    operations = [migrations.RunPython(aplicar, migrations.RunPython.noop)]
