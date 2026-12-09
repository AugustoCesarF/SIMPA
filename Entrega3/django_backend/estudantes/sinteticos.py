"""Dados sintéticos dos alunos do dataset: nome completo, RA e curso.

O dataset traz 120 alunos fictícios ("Estudante Sintético 001", matrícula "AES0001") de um único
curso. Para o SIMPA parecer um sistema de verdade, cada um deles recebe:

- um **nome completo aleatório** (prenome, às vezes composto, e dois sobrenomes), único;
- um **RA** com o prefixo "202" no lugar de "AES" ("AES0001" vira "2020001");
- um **curso** entre Engenharia de Software, Inteligência Artificial e Engenharia Civil, em partes
  iguais.

Tudo é sorteado com sementes fixas a partir do número do aluno: o mesmo aluno recebe sempre o mesmo
nome, RA e curso, em qualquer computador, seja pela migração (bancos já importados) ou pelo
`importar_dataset` (bancos novos). Alunos cadastrados à mão não são tocados.
"""
import random
import re

CURSO_ES = "Engenharia de Software"
CURSO_IA = "Inteligência Artificial"
CURSO_EC = "Engenharia Civil"
CURSOS = (CURSO_ES, CURSO_IA, CURSO_EC)

PREFIXO_ANTIGO = "AES"
PREFIXO_RA = "202"
_RA_ANTIGO = re.compile(r"^AES(\d+)$")
_RA_NOVO = re.compile(r"^202(\d{4})$")
_NOME_SINTETICO = re.compile(r"^Estudante Sintético (\d+)$")

_SEMENTE_NOMES = "simpa-nomes-completos-v2"
_SEMENTE_CURSOS = "simpa-cursos-v2"
_QUANTIDADE_NOMES = 1000

PRENOMES_FEMININOS = [
    "Ana", "Beatriz", "Camila", "Carolina", "Daniela", "Fernanda", "Gabriela", "Helena", "Isabela",
    "Juliana", "Larissa", "Letícia", "Mariana", "Natália", "Olívia", "Patrícia", "Priscila", "Rafaela",
    "Renata", "Sabrina", "Tatiane", "Vanessa", "Viviane", "Bruna", "Débora", "Eduarda", "Flávia",
    "Giovana", "Heloísa", "Jéssica", "Laís", "Lívia", "Márcia", "Paula", "Raquel", "Sofia", "Thaís",
    "Vitória", "Alice", "Lara", "Lorena", "Luana", "Mirella", "Pâmela", "Rosana", "Yasmin", "Aline",
    "Cristiane", "Talita", "Valéria", "Manuela", "Cecília", "Clara", "Luísa", "Isadora", "Bianca",
]
SEGUNDOS_FEMININOS = ["Clara", "Luísa", "Beatriz", "Júlia", "Vitória", "Cecília", "Eduarda", "Carolina"]
PRENOMES_MASCULINOS = [
    "André", "Bruno", "Caio", "Carlos", "Daniel", "Diego", "Eduardo", "Felipe", "Fernando", "Gabriel",
    "Guilherme", "Gustavo", "Henrique", "Igor", "João", "Júlio", "Leonardo", "Lucas", "Marcelo",
    "Marcos", "Mateus", "Miguel", "Murilo", "Otávio", "Paulo", "Pedro", "Rafael", "Ricardo", "Rodrigo",
    "Samuel", "Thiago", "Vinícius", "Vitor", "Wesley", "Yuri", "Arthur", "Enzo", "Davi", "Renan", "Raul",
    "Hugo", "Breno", "Caetano", "Douglas", "Jonas", "Renato", "Sérgio", "Alan", "Cauã", "Antônio",
    "Heitor", "Bernardo", "Lorenzo", "Matheus", "Benício", "Emanuel",
]
SEGUNDOS_MASCULINOS = ["Henrique", "Pedro", "Gabriel", "Lucas", "Miguel", "Augusto", "Vítor", "Eduardo"]
SOBRENOMES = [
    "Silva", "Santos", "Oliveira", "Souza", "Rodrigues", "Ferreira", "Alves", "Pereira", "Lima", "Gomes",
    "Costa", "Ribeiro", "Martins", "Carvalho", "Almeida", "Lopes", "Soares", "Fernandes", "Vieira",
    "Barbosa", "Rocha", "Dias", "Nascimento", "Andrade", "Moreira", "Nunes", "Machado", "Mendes",
    "Freitas", "Cardoso", "Ramos", "Gonçalves", "Santana", "Teixeira", "Araújo", "Pinto", "Castro",
    "Moura", "Miranda", "Azevedo", "Correia", "Batista", "Monteiro", "Nogueira", "Cavalcanti", "Rezende",
    "Borges", "Campos", "Peixoto", "Siqueira", "Brandão", "Fonseca", "Guimarães", "Pacheco", "Queiroz",
    "Xavier", "Duarte", "Macedo", "Toledo", "Prado", "Viana", "Barros", "Coelho", "Leite", "Assis",
]

_nomes = None


def _gerar_nomes():
    rng = random.Random(_SEMENTE_NOMES)
    usados, lista = set(), []
    while len(lista) < _QUANTIDADE_NOMES:
        feminino = rng.random() < 0.5
        prenome = rng.choice(PRENOMES_FEMININOS if feminino else PRENOMES_MASCULINOS)
        if rng.random() < 0.2:  # prenome composto ("Ana Clara", "João Pedro")
            segundo = rng.choice(SEGUNDOS_FEMININOS if feminino else SEGUNDOS_MASCULINOS)
            if segundo != prenome:
                prenome = f"{prenome} {segundo}"
        sobrenome1, sobrenome2 = rng.sample(SOBRENOMES, 2)
        nome = f"{prenome} {sobrenome1} {sobrenome2}"
        if nome not in usados:
            usados.add(nome)
            lista.append(nome)
    return lista


def nome_completo(numero):
    """Nome completo do aluno sintético de número `numero` (1, 2, 3...)."""
    global _nomes
    if _nomes is None:
        _nomes = _gerar_nomes()
    return _nomes[(int(numero) - 1) % _QUANTIDADE_NOMES]


def numero_do_nome(nome):
    """Número do aluno em "Estudante Sintético 017" (17), ou None."""
    m = _NOME_SINTETICO.match((nome or "").strip())
    return int(m.group(1)) if m else None


def numero_da_matricula(matricula):
    """Número do aluno do dataset pela matrícula antiga ("AES0017") ou nova ("2020017"), ou None."""
    texto = str(matricula or "").strip()
    m = _RA_ANTIGO.match(texto) or _RA_NOVO.match(texto)
    return int(m.group(1)) if m else None


def ra(matricula):
    """RA com o prefixo 202: "AES0017" → "2020017". Outras matrículas voltam sem mudança."""
    texto = str(matricula or "").strip()
    m = _RA_ANTIGO.match(texto)
    return f"{PREFIXO_RA}{m.group(1)}" if m else texto


def cursos_por_numero(numeros):
    """Divide os alunos do dataset em três cursos de tamanhos iguais (sorteio com semente fixa)."""
    ordem = sorted(set(int(n) for n in numeros))
    random.Random(_SEMENTE_CURSOS).shuffle(ordem)
    return {n: CURSOS[i * len(CURSOS) // len(ordem)] for i, n in enumerate(ordem)} if ordem else {}
