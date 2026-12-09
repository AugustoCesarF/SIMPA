from django.db import migrations


def carregar_guia(apps, schema_editor):
    from campus.guia import carregar

    carregar(apps.get_model("campus", "PontoCampus"), apps.get_model("campus", "LocalCampus"))


class Migration(migrations.Migration):
    dependencies = [("campus", "0001_inicial")]
    operations = [migrations.RunPython(carregar_guia, migrations.RunPython.noop)]
