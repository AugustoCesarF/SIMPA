"""Aplica nome completo, RA "202…" e curso aos alunos do dataset que já estão no banco."""
from estudantes import sinteticos


def atualizar_alunos_sinteticos(Estudante):
    """`Estudante` é o modelo (o real ou o histórico da migração). Devolve quantos alunos mudaram."""
    alunos = [e for e in Estudante.objects.all() if sinteticos.numero_da_matricula(e.matricula) is not None]
    cursos = sinteticos.cursos_por_numero(sinteticos.numero_da_matricula(e.matricula) for e in alunos)
    existentes = set(Estudante.objects.values_list("matricula", flat=True))
    alterados = 0
    for e in alunos:
        numero = sinteticos.numero_da_matricula(e.matricula)
        campos = []
        novo_ra = sinteticos.ra(e.matricula)
        if novo_ra != e.matricula and novo_ra not in existentes:
            existentes.discard(e.matricula)
            existentes.add(novo_ra)
            e.matricula = novo_ra
            campos.append("matricula")
        numero_nome = sinteticos.numero_do_nome(e.nome)
        if numero_nome is not None:
            e.nome = sinteticos.nome_completo(numero_nome)
            campos.append("nome")
        curso = cursos.get(numero)
        if curso and e.curso != curso:
            e.curso = curso
            campos.append("curso")
        if campos:
            e.save(update_fields=campos)
            alterados += 1
    return alterados
