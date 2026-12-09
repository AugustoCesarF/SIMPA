from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("atlas", "0002_raciocinio"),
    ]

    operations = [
        migrations.AddField(
            model_name="mensagem",
            name="interrompida",
            field=models.BooleanField(default=False),
        ),
    ]
