from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("atlas", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="mensagem",
            name="raciocinio",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="mensagem",
            name="tempo_raciocinio",
            field=models.FloatField(blank=True, null=True),
        ),
    ]
