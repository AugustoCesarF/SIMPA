"""Antes criava a comunidade de Engenharia Civil. As comunidades de curso deixaram de ser
predefinidas (ver 0008): agora quem cria cada uma é o próprio usuário, pelo Social."""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("comunidade", "0006_explorar_pedidos")]
    operations = []
