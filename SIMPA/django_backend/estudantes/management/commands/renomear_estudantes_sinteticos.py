"""Compatibilidade: use `python manage.py atualizar_dados_sinteticos` (nomes, RA e cursos de uma vez)."""
from estudantes.management.commands.atualizar_dados_sinteticos import Command  # noqa: F401
