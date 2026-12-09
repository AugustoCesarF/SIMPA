"""Compatibilidade: os nomes dos alunos sintéticos agora vêm de `estudantes.sinteticos`."""
from estudantes.sinteticos import nome_completo, numero_do_nome


def eh_nome_sintetico(nome):
    return numero_do_nome(nome) is not None


def nome_brasileiro(nome_atual):
    """Nome completo do aluno sintético ("Estudante Sintético 017"), ou None se o nome não for sintético."""
    numero = numero_do_nome(nome_atual)
    return nome_completo(numero) if numero else None
