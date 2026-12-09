"""Remove as comunidades de curso que o sistema criava sozinho (Inteligência Artificial,
Engenharia de Software e Engenharia Civil). A partir daqui, as comunidades são criadas pelos
próprios usuários no Social. Só saem as que foram criadas por migração (sem `criada_por`);
uma comunidade com o mesmo nome criada por alguém fica. As publicações delas saem junto."""
from django.db import migrations

PREDEFINIDAS = ["Inteligência Artificial", "Engenharia de Software", "Engenharia Civil"]


def remover(apps, schema_editor):
    Comunidade = apps.get_model("comunidade", "Comunidade")
    Comunidade.objects.filter(nome__in=PREDEFINIDAS, criada_por__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("comunidade", "0007_engenharia_civil")]
    operations = [migrations.RunPython(remover, migrations.RunPython.noop)]
