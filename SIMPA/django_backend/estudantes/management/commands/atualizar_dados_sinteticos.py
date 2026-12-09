from django.core.management.base import BaseCommand
from django.db import transaction

from estudantes.atualizar import atualizar_alunos_sinteticos
from estudantes.models import Estudante
from estudantes.sinteticos import CURSOS


class Command(BaseCommand):
    help = (
        "Dá aos alunos do dataset um nome completo aleatório, o RA com prefixo 202 (no lugar de AES) e um "
        "curso entre Engenharia de Software, Inteligência Artificial e Engenharia Civil. A migração "
        "estudantes/0003 já faz isso; o comando serve para bancos que importaram o dataset depois dela. "
        "Pode ser rodado mais de uma vez."
    )

    def handle(self, *args, **options):
        with transaction.atomic():
            alterados = atualizar_alunos_sinteticos(Estudante)
        resumo = ", ".join(f"{Estudante.objects.filter(curso=c).count()} em {c}" for c in CURSOS)
        self.stdout.write(self.style.SUCCESS(f"{alterados} alunos atualizados. Agora: {resumo}."))
