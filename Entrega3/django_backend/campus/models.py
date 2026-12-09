from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class PontoCampus(models.Model):
    """
    Bloco ou ponto de referência do campus (seção GPS). Os códigos seguem os mapas
    "Localize-se" do Guia Acadêmico: letras para os blocos (A, B, …, CT) e números
    para os pontos de referência (1 a 5).
    """

    TIPO_BLOCO = "bloco"
    TIPO_REFERENCIA = "referencia"
    TIPOS = [(TIPO_BLOCO, "Bloco"), (TIPO_REFERENCIA, "Ponto de referência")]

    codigo = models.CharField(max_length=10, unique=True)
    nome = models.CharField(max_length=120)
    tipo = models.CharField(max_length=20, choices=TIPOS, default=TIPO_BLOCO)
    descricao = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, validators=[MinValueValidator(-90), MaxValueValidator(90)]
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, validators=[MinValueValidator(-180), MaxValueValidator(180)]
    )
    ordem = models.PositiveIntegerField(default=0)
    ativo = models.BooleanField(default=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.codigo} — {self.nome}"

    class Meta:
        ordering = ["ordem", "codigo"]
        verbose_name = "Ponto do campus"
        verbose_name_plural = "Pontos do campus"


class LocalCampus(models.Model):
    """Setor, curso ou serviço localizado em um bloco (lista do Guia Acadêmico)."""

    CATEGORIAS = [
        ("administrativo", "Áreas administrativas"),
        ("alimentacao", "Áreas de alimentação"),
        ("apoio", "Apoio estudantil"),
        ("academico", "Questões acadêmicas"),
        ("cursos", "Cursos e secretarias setoriais"),
        ("financas", "Finanças"),
        ("pos", "Pós-graduação"),
        ("auditorios", "Auditórios"),
        ("outros", "Outros"),
    ]

    nome = models.CharField(max_length=160)
    categoria = models.CharField(max_length=20, choices=CATEGORIAS)
    ponto = models.ForeignKey(PontoCampus, on_delete=models.CASCADE, related_name="locais")
    piso = models.CharField(max_length=20, blank=True)
    sala = models.CharField(max_length=20, blank=True)
    ordem = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.nome} ({self.ponto.nome})"

    @property
    def endereco(self):
        partes = [self.ponto.nome]
        if self.piso:
            partes.append(f"Piso {self.piso}")
        if self.sala:
            partes.append(f"Sala {self.sala}")
        return ", ".join(partes)

    class Meta:
        ordering = ["ordem", "nome"]
        verbose_name = "Local do campus"
        verbose_name_plural = "Locais do campus"
