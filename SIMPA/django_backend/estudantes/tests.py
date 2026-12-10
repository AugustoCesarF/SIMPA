from django.test import TestCase
from django.contrib.auth.models import User
from rest_framework.test import APIClient
from rest_framework import status
from .models import Estudante
from turmas.models import Turma


class EstudanteModelAndAPITestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="prof_teste", password="password123", is_staff=True)
        self.client.force_authenticate(user=self.user)

        self.turma = Turma.objects.create(
            nome="Inteligência Artificial - Turma A",
            codigo="IA201",
            curso="Inteligência Artificial",
            periodo="2026/2",
        )

    def test_criar_estudante_sucesso(self):
        """RF01 — Cadastro de aluno com dados válidos e persistência no banco."""
        data = {
            "nome": "João Pedro Santos",
            "matricula": "20260101",
            "cpf": "11144477735",  # CPF com dígitos válidos
            "email": "joao.santos@aluno.edu.br",
            "curso": "Inteligência Artificial",
            "turma_id": self.turma.id,
        }
        response = self.client.post("/api/estudantes/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Verificar persistência no banco
        estudante = Estudante.objects.filter(matricula="20260101").first()
        self.assertIsNotNone(estudante)
        self.assertEqual(estudante.nome, "João Pedro Santos")
        self.assertEqual(estudante.email, "joao.santos@aluno.edu.br")

        # Verificar relacionamento com a turma
        self.assertTrue(self.turma.estudantes.filter(id=estudante.id).exists())

    def test_validacao_matricula_duplicada(self):
        """RF01 — Rejeitar cadastro com matrícula duplicada (HTTP 400)."""
        Estudante.objects.create(
            nome="Aluno Um",
            matricula="20269999",
            email="um@teste.com",
            curso="IA",
        )
        data = {
            "nome": "Aluno Dois",
            "matricula": "20269999",
            "email": "dois@teste.com",
            "curso": "IA",
        }
        response = self.client.post("/api/estudantes/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("matricula", response.data)

    def test_validacao_cpf_invalido(self):
        """RF01 — Rejeitar cadastro com CPF inválido (HTTP 400)."""
        data = {
            "nome": "Carlos Teste",
            "matricula": "20260102",
            "cpf": "12345678900",  # CPF matematicamente inválido
            "email": "carlos@teste.com",
            "curso": "IA",
        }
        response = self.client.post("/api/estudantes/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("cpf", response.data)

    def test_validacao_nome_obrigatorio(self):
        """RF01 — Rejeitar estudante sem nome ou com nome vazio (HTTP 400)."""
        data = {
            "nome": "   ",
            "matricula": "20260103",
            "email": "teste@teste.com",
            "curso": "IA",
        }
        response = self.client.post("/api/estudantes/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_alias_alunos_funciona(self):
        """RF07 — Rota /api/alunos/ deve operar identicamente a /api/estudantes/."""
        response = self.client.get("/api/alunos/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)



class DadosSinteticosTests(TestCase):
    """Nome completo, RA "202…" e três cursos para os alunos do dataset (estudantes/sinteticos.py)."""

    def test_nomes_completos_unicos_e_fixos(self):
        from .sinteticos import nome_completo
        nomes = [nome_completo(n) for n in range(1, 121)]
        self.assertEqual(len(set(nomes)), 120)
        self.assertTrue(all(len(n.split()) >= 3 for n in nomes))  # prenome + dois sobrenomes
        self.assertFalse(any("Sintético" in n for n in nomes))
        self.assertEqual(nome_completo(17), nome_completo(17))

    def test_ra_com_prefixo_202(self):
        from .sinteticos import numero_da_matricula, ra
        self.assertEqual(ra("AES0001"), "2020001")
        self.assertEqual(ra("AES0120"), "2020120")
        self.assertEqual(ra("20260101"), "20260101")  # matrícula cadastrada à mão não muda
        self.assertEqual(numero_da_matricula("AES0017"), 17)
        self.assertEqual(numero_da_matricula("2020017"), 17)
        self.assertIsNone(numero_da_matricula("RA999"))

    def test_tres_cursos_em_partes_iguais(self):
        from collections import Counter
        from .sinteticos import CURSOS, cursos_por_numero
        cursos = cursos_por_numero(range(1, 121))
        self.assertEqual(Counter(cursos.values()), {c: 40 for c in CURSOS})
        self.assertEqual(cursos, cursos_por_numero(reversed(range(1, 121))))

    def test_comando_atualiza_so_alunos_do_dataset_e_pode_rodar_de_novo(self):
        from io import StringIO
        from django.core.management import call_command
        for i in range(1, 7):
            Estudante.objects.create(nome=f"Estudante Sintético {i:03d}", matricula=f"AES{i:04d}", curso="Engenharia de Software")
        Estudante.objects.create(nome="Maria Clara Souza", matricula="RA999", curso="Engenharia de Software")
        call_command("atualizar_dados_sinteticos", stdout=StringIO())
        self.assertFalse(Estudante.objects.filter(matricula__startswith="AES").exists())
        self.assertFalse(Estudante.objects.filter(nome__startswith="Estudante Sintético").exists())
        self.assertEqual(Estudante.objects.filter(matricula__startswith="202").count(), 6)
        self.assertEqual(set(Estudante.objects.filter(matricula__startswith="202").values_list("curso", flat=True)),
                         {"Engenharia de Software", "Inteligência Artificial", "Engenharia Civil"})
        self.assertTrue(Estudante.objects.filter(matricula="RA999", nome="Maria Clara Souza").exists())
        antes = list(Estudante.objects.order_by("id").values_list("matricula", "nome", "curso"))
        saida = StringIO()
        call_command("atualizar_dados_sinteticos", stdout=saida)
        self.assertIn("0 alunos atualizados", saida.getvalue())
        self.assertEqual(antes, list(Estudante.objects.order_by("id").values_list("matricula", "nome", "curso")))
