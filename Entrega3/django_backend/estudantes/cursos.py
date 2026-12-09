"""Compatibilidade: os cursos dos alunos sintéticos agora vêm de `estudantes.sinteticos`."""
from estudantes.sinteticos import CURSO_EC, CURSO_ES, CURSO_IA, CURSOS, cursos_por_numero, numero_da_matricula  # noqa: F401


def eh_matricula_do_dataset(matricula):
    return numero_da_matricula(matricula) is not None
