
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models


class RegistroAcademico(models.Model):
    estudante = models.ForeignKey(
        "estudantes.Estudante",
        on_delete=models.PROTECT,
        related_name="registros_academicos",
    )
    turma = models.ForeignKey(
        "turmas.Turma",
        on_delete=models.PROTECT,
        related_name="registros_academicos",
    )
    periodo = models.CharField(max_length=30)
    nota = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(10),
        ],
    )
    frequencia = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(100),
        ],
    )
    situacao_original = models.CharField(max_length=50, blank=True, default="EM_CURSO")
    observacoes = models.TextField(blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.estudante} - {self.turma} ({self.periodo})"

    class Meta:
        ordering = ["estudante__nome"]
        verbose_name = "Registro acadêmico"
        verbose_name_plural = "Registros acadêmicos"
        constraints = [
            models.UniqueConstraint(
                fields=["estudante", "turma", "periodo"],
                name="registro_unico_estudante_turma_periodo",
            )
        ]


class Intervencao(models.Model):
    """
    Intervenção pedagógica (tela Intervenções). Um aluno fica "em intervenção"
    enquanto houver uma intervenção ativa para ele; ao arrastá-lo para o quadro
    EM INTERVENÇÃO, ela é criada sem tipo ("Não registrada") e pode ser detalhada
    depois em "Nova intervenção".
    """

    TIPOS = [
        "Mentoria acadêmica",
        "Reforço acadêmico",
        "Monitoria",
        "Tutoria individual",
        "Acompanhamento psicopedagógico",
        "Reunião com a coordenação",
    ]

    estudante = models.ForeignKey(
        "estudantes.Estudante",
        on_delete=models.CASCADE,
        related_name="intervencoes",
    )
    tipo = models.CharField(max_length=80, blank=True)
    responsavel = models.CharField(max_length=150, blank=True)
    prazo = models.DateField(null=True, blank=True)
    ativa = models.BooleanField(default=True)
    criada_por = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    criada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)
    encerrada_em = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.estudante} - {self.tipo or 'Não registrada'}"

    class Meta:
        ordering = ["-criada_em"]
        verbose_name = "Intervenção"
        verbose_name_plural = "Intervenções"
        constraints = [
            models.UniqueConstraint(
                fields=["estudante"],
                condition=models.Q(ativa=True),
                name="intervencao_ativa_unica_por_estudante",
            )
        ]
