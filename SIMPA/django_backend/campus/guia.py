"""
Dados do Guia Acadêmico da UniEVANGÉLICA (campus Anápolis, seção "Localize-se").

As coordenadas foram estimadas cruzando as fotos aéreas do guia com a imagem de
satélite do Mapbox; podem ser ajustadas no modo "Ajustar pontos" da tela GPS
(usuários da equipe) ou no Django Admin.
"""

CENTRO = {"latitude": -16.2944, "longitude": -48.9456}
# [oeste, sul, leste, norte] — usado para dizer se a pessoa está no campus
LIMITES = [-48.9486, -16.2966, -48.9425, -16.2922]

# (código, nome, tipo, descrição, latitude, longitude)
PONTOS = [
    ("A", "Bloco A", "bloco", "Secretaria Geral, Capelania e atendimento ao estudante", -16.294929, -48.944628),
    ("B", "Bloco B", "bloco", "Biblioteca", -16.295378, -48.944006),
    ("C", "Bloco C", "bloco", "Reitoria e pró-reitorias", -16.295144, -48.943955),
    ("D", "Bloco D", "bloco", "Praça de Alimentação 1", -16.294754, -48.943833),
    ("E", "Bloco E", "bloco", "Auditório Carlos Mendes e pós-graduação", -16.294305, -48.943741),
    ("F", "Bloco F", "bloco", "Farmácia e Comitê de Ética", -16.293876, -48.94363),
    ("H", "Bloco H", "bloco", "Praça de Alimentação 2 e Educação a Distância", -16.292859, -48.943626),
    ("I", "Bloco I", "bloco", "Engenharias, Agronomia e Arquitetura", -16.292754, -48.943386),
    ("CT", "Bloco CT", "bloco", "", -16.292629, -48.944323),
    ("J", "Bloco J", "bloco", "", -16.295483, -48.94734),
    ("K", "Bloco K", "bloco", "", -16.294872, -48.947021),
    ("L", "Bloco L", "bloco", "Parque aquático e pista de atletismo", -16.294223, -48.946943),
    ("M", "Bloco M", "bloco", "", -16.295908, -48.947676),
    ("N", "Bloco N", "bloco", "Prédio central — Mantenedora e Salão Nobre", -16.295092, -48.947694),
    ("O", "Bloco O", "bloco", "Instituto Superior de Educação (ISE)", -16.294702, -48.94757),
    ("Q", "Bloco Q", "bloco", "Moriá Lanches e Comunicação", -16.295466, -48.947605),
    ("R", "Bloco R", "bloco", "Centro de Línguas", -16.294838, -48.947216),
    ("1", "Túnel da Av. Universitária", "referencia", "Travessia entre os dois lados do campus", -16.294766, -48.945811),
    ("2", "Pista de atletismo", "referencia", "", -16.293781, -48.9462),
    ("3", "Parque Aquático", "referencia", "", -16.294223, -48.946943),
    ("4", "NAI — Núcleo de Assuntos Internacionais", "referencia", "", -16.293713, -48.947283),
    ("5", "Ginásio Poliesportivo", "referencia", "", -16.293507, -48.944911),
]

# (nome, categoria, código do bloco, piso, sala)
LOCAIS = [
    # Áreas administrativas
    ("Mantenedora", "administrativo", "N", "2", ""),
    ("Reitoria", "administrativo", "C", "5", ""),
    ("Pró-Reitoria Acadêmica (PROACAD)", "administrativo", "C", "5", ""),
    ("Pró-Reitoria de Pós-Graduação, Pesquisa, Extensão e Ação Comunitária (PROPPE)", "administrativo", "C", "5", ""),
    # Áreas de alimentação
    ("Praça de Alimentação 1", "alimentacao", "D", "2", ""),
    ("Praça de Alimentação 2", "alimentacao", "H", "2", ""),
    ("Moriá Lanches", "alimentacao", "Q", "", ""),
    # Apoio estudantil
    ("Capelania Institucional", "apoio", "A", "1", ""),
    ("UniATENDER", "apoio", "A", "1", "113"),
    ("UniSOCIAL", "apoio", "A", "1", "112"),
    ("UniCUIDAR", "apoio", "A", "1", ""),
    ("UniMISSÕES", "apoio", "C", "5", ""),
    ("UniINCUBADORA", "apoio", "E", "3", "313"),
    # Questões acadêmicas
    ("Biblioteca", "academico", "B", "2", ""),
    ("Secretaria Geral", "academico", "A", "1", ""),
    # Cursos e secretarias setoriais
    ("Administração", "cursos", "B", "4", "401"),
    ("Agronomia", "cursos", "I", "1", ""),
    ("Arquitetura e Urbanismo", "cursos", "I", "1", ""),
    ("Ciências Biológicas", "cursos", "I", "1", ""),
    ("Ciências Contábeis", "cursos", "E", "2", "209"),
    ("Direito", "cursos", "A", "2", "207"),
    ("Educação Física", "cursos", "E", "2", "209"),
    ("Enfermagem", "cursos", "B", "2", "301"),
    ("Engenharia Civil", "cursos", "I", "1", ""),
    ("Engenharia da Computação", "cursos", "I", "1", ""),
    ("Engenharia Mecânica", "cursos", "I", "1", ""),
    ("Farmácia", "cursos", "F", "1", "107"),
    ("Fisioterapia", "cursos", "B", "5", "501"),
    ("Medicina", "cursos", "E", "1", "102"),
    ("Odontologia", "cursos", "C", "4", "409"),
    ("Psicologia", "cursos", "E", "2", "209"),
    ("Pedagogia — Secretaria Setorial do ISE", "cursos", "O", "", "132"),
    ("Cursos superiores de tecnologia — Secretaria Setorial", "cursos", "N", "", "101"),
    # Finanças
    ("Tesouraria", "financas", "A", "1", "110"),
    ("Departamento Financeiro", "financas", "A", "1", "111"),
    ("Financiamento Estudantil – FIES", "financas", "A", "1", "111"),
    # Pós-graduação
    ("Lato sensu – Especialização e MBA", "pos", "E", "3", "310"),
    ("Stricto sensu – Mestrado", "pos", "E", "3", "312"),  # no guia: "Sala 31212"
    # Auditórios
    ("Salão Nobre Edward Richard Senn", "auditorios", "N", "1", ""),
    ("Auditório Carlos Mendes", "auditorios", "E", "3", ""),
    ("Auditório do Bloco F", "auditorios", "F", "", "F117"),
    # Outros
    ("Centro de Línguas", "outros", "R", "", ""),
    ("Coordenadoria de Extensão", "outros", "E", "3", "308"),
    ("Comitê de Ética", "outros", "F", "2", "211"),
    ("Parque aquático e pista de atletismo", "outros", "L", "", ""),
    ("Departamento de Comunicação e Marketing", "outros", "Q", "", "109"),
    ("Coordenadoria de Educação a Distância", "outros", "H", "3", ""),
]


def carregar(PontoCampus, LocalCampus):
    """Cria/atualiza os pontos e locais do guia (usado pela migração de dados)."""
    pontos = {}
    for ordem, (codigo, nome, tipo, descricao, lat, lon) in enumerate(PONTOS):
        ponto, _ = PontoCampus.objects.update_or_create(
            codigo=codigo,
            defaults={"nome": nome, "tipo": tipo, "descricao": descricao,
                      "latitude": lat, "longitude": lon, "ordem": ordem},
        )
        pontos[codigo] = ponto
    for ordem, (nome, categoria, codigo, piso, sala) in enumerate(LOCAIS):
        LocalCampus.objects.update_or_create(
            nome=nome, ponto=pontos[codigo],
            defaults={"categoria": categoria, "piso": piso, "sala": sala, "ordem": ordem},
        )
