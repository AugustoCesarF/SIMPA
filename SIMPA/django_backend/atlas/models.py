from django.contrib.auth.models import User
from django.db import models


class Conversa(models.Model):
    """Conversa de uma pessoa com o Atlas (lista "SUAS CONVERSAS")."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="conversas_atlas")
    titulo = models.CharField(max_length=120)
    criada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-atualizada_em"]
        verbose_name = "Conversa com o Atlas"
        verbose_name_plural = "Conversas com o Atlas"

    def __str__(self):
        return f"{self.titulo} ({self.user})"


class Mensagem(models.Model):
    USUARIO = "usuario"
    ATLAS = "atlas"
    PAPEIS = [(USUARIO, "Pessoa"), (ATLAS, "Atlas")]

    conversa = models.ForeignKey(Conversa, on_delete=models.CASCADE, related_name="mensagens")
    papel = models.CharField(max_length=10, choices=PAPEIS)
    texto = models.TextField(blank=True)
    # Cartões exibidos junto da resposta (ex.: mapa do campus)
    anexos = models.JSONField(default=list, blank=True)
    # Ferramentas usadas para responder (registro para auditoria)
    ferramentas = models.JSONField(default=list, blank=True)
    motor = models.CharField(max_length=60, blank=True)
    # Etapas de raciocínio mostradas pelo modelo antes da resposta (resumo, quando o modelo oferece)
    raciocinio = models.TextField(blank=True)
    tempo_raciocinio = models.FloatField(null=True, blank=True)
    # A pessoa parou a resposta no meio (botão Parar): o texto é o que chegou a ser escrito
    interrompida = models.BooleanField(default=False)
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["criada_em", "id"]
        verbose_name = "Mensagem do Atlas"
        verbose_name_plural = "Mensagens do Atlas"

    def __str__(self):
        return f"{self.get_papel_display()}: {self.texto[:60]}"
