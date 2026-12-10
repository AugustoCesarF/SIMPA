from decimal import Decimal
from django.test import TestCase
from django.contrib.auth.models import User
from rest_framework.test import APIClient
from rest_framework.authtoken.models import Token
from rest_framework import status

from estudantes.models import Estudante
from turmas.models import Turma
from .models import Intervencao, RegistroAcademico


class RegistrosEAPITestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="coordenador",
            email="coord@simpa.edu.br",
            password="senha_segura_123",
            first_name="Carlos",
            last_name="Silva",
            is_staff=True,
        )
        self.client.force_authenticate(user=self.user)

        self.estudante = Estudante.objects.create(
            nome="Beatriz Souza",
            matricula="20262001",
            email="beatriz@aluno.edu.br",
            curso="Inteligência Artificial",
        )
        self.turma = Turma.objects.create(
            nome="Algoritmos Avançados",
            codigo="AA301",
            curso="Inteligência Artificial",
            periodo="2026/2",
        )

    def test_criar_registro_sucesso(self):
        """RF03/RF07 — Cadastro de registro acadêmico e persistência."""
        data = {
            "estudante": self.estudante.id,
            "turma": self.turma.id,
            "periodo": "2026/2",
            "nota": "8.50",
            "frequencia": "92.00",
            "observacoes": "Excelente desempenho em sala.",
        }
        response = self.client.post("/api/registros/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["situacao"], "Aprovado")
        self.assertFalse(response.data["em_risco"])

        # Persistência
        reg = RegistroAcademico.objects.filter(estudante=self.estudante, turma=self.turma).first()
        self.assertIsNotNone(reg)
        self.assertEqual(reg.nota, Decimal("8.50"))

    def test_validacao_nota_invalida(self):
        """RF03 — Rejeitar nota fora do intervalo [0.00, 10.00] (HTTP 400)."""
        data = {
            "estudante": self.estudante.id,
            "turma": self.turma.id,
            "periodo": "2026/2",
            "nota": "11.50",
            "frequencia": "80.00",
        }
        response = self.client.post("/api/registros/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("nota", response.data)

    def test_validacao_frequencia_invalida(self):
        """RF03 — Rejeitar frequência fora do intervalo [0.00, 100.00] (HTTP 400)."""
        data = {
            "estudante": self.estudante.id,
            "turma": self.turma.id,
            "periodo": "2026/2",
            "nota": "7.00",
            "frequencia": "105.00",
        }
        response = self.client.post("/api/registros/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("frequencia", response.data)

    def test_indicadores_academicos(self):
        """RF04/RF05/RF07 — Rota /api/indicadores/ calcula métricas e estatísticas descritivas."""
        RegistroAcademico.objects.create(
            estudante=self.estudante,
            turma=self.turma,
            periodo="2026/2",
            nota=Decimal("7.50"),
            frequencia=Decimal("90.00"),
        )
        response = self.client.get("/api/indicadores/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("estatisticas_notas", response.data)
        self.assertIn("media", response.data["estatisticas_notas"])
        self.assertIn("mediana", response.data["estatisticas_notas"])
        self.assertIn("situacao", response.data)

    def test_relatorios_consolidados(self):
        """RF06/RF07 — Rota /api/relatorios/ consolida turmas e ranking de alunos."""
        RegistroAcademico.objects.create(
            estudante=self.estudante,
            turma=self.turma,
            periodo="2026/2",
            nota=Decimal("9.00"),
            frequencia=Decimal("95.00"),
        )
        response = self.client.get("/api/relatorios/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("turmas", response.data)
        self.assertIn("ranking_alunos", response.data)

    def test_risco_aluno_especifico(self):
        """RF09 — Endpoint de predição e análise de risco acadêmico por aluno."""
        RegistroAcademico.objects.create(
            estudante=self.estudante,
            turma=self.turma,
            periodo="2026/2",
            nota=Decimal("3.50"),
            frequencia=Decimal("60.00"),
        )
        response = self.client.get(f"/api/risco/{self.estudante.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["nivel"], "ALTO")
        self.assertTrue(len(response.data["motivos"]) > 0)
        self.assertTrue(len(response.data["recomendacoes"]) > 0)


class AuthTokenTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="docente1",
            email="docente1@simpa.edu.br",
            password="minha_senha_secreta",
            first_name="Docente",
            last_name="Exemplo",
        )

    def test_login_por_username_sucesso(self):
        """RF08 — Obtenção de Token simples via POST /api/auth/token/ com username."""
        data = {"username": "docente1", "password": "minha_senha_secreta"}
        response = self.client.post("/api/auth/token/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.data)
        self.assertEqual(response.data["username"], "docente1")

    def test_login_por_email_sucesso(self):
        """RF08 — Obtenção de Token simples via POST /api/auth/token/ com e-mail."""
        data = {"email": "docente1@simpa.edu.br", "password": "minha_senha_secreta"}
        response = self.client.post("/api/auth/token/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.data)

    def test_login_credenciais_invalidas(self):
        """RF08 — Rejeitar credenciais erradas com HTTP 401."""
        data = {"username": "docente1", "password": "senha_errada"}
        response = self.client.post("/api/auth/token/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("error", response.data)

    def test_autenticacao_obrigatoria_com_token(self):
        """RF08 — Requisições a endpoints protegidos exigem token de autenticação."""
        unauthenticated_client = APIClient()

        # Sem token → 401 Unauthorized
        response_sem_token = unauthenticated_client.get("/api/estudantes/")
        self.assertEqual(response_sem_token.status_code, status.HTTP_401_UNAUTHORIZED)

        # Com token válido no cabeçalho Authorization: Token <key>
        token = Token.objects.create(user=self.user)
        authenticated_client = APIClient()
        authenticated_client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response_com_token = authenticated_client.get("/api/estudantes/")
        self.assertEqual(response_com_token.status_code, status.HTTP_200_OK)

        # Testar /api/auth/me/
        response_me = authenticated_client.get("/api/auth/me/")
        self.assertEqual(response_me.status_code, status.HTTP_200_OK)
        self.assertEqual(response_me.data["username"], "docente1")
        self.assertEqual(response_me.data["papel"], "Aluno")

        # Testar /api/auth/logout/ (revogação)
        response_logout = authenticated_client.post("/api/auth/logout/")
        self.assertEqual(response_logout.status_code, status.HTTP_200_OK)
        self.assertFalse(Token.objects.filter(user=self.user).exists())


class PainelAPITestCase(TestCase):
    """Telas Dashboard e Alunos — endpoints /api/painel/resumo/ e /api/painel/alunos/."""

    def setUp(self):
        self.client = APIClient()
        self.equipe = User.objects.create_user(username="painel_prof", password="senha_segura_123", is_staff=True)
        self.turma_a = Turma.objects.create(nome="Cálculo I", codigo="CAL1", curso="Inteligência Artificial", periodo="2026/1")
        self.turma_b = Turma.objects.create(nome="Algoritmos", codigo="ALG1", curso="Inteligência Artificial", periodo="2026/2")

    def _aluno(self, nome, matricula, curso, notas):
        est = Estudante.objects.create(nome=nome, matricula=matricula, email=f"{matricula}@aluno.edu.br", curso=curso)
        for turma, periodo, nota, freq in notas:
            RegistroAcademico.objects.create(
                estudante=est, turma=turma, periodo=periodo,
                nota=None if nota is None else Decimal(str(nota)),
                frequencia=None if freq is None else Decimal(str(freq)),
            )
        return est

    def test_resumo_usa_demonstracao_com_banco_vazio(self):
        response = self.client.get("/api/painel/resumo/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["fonte"], "demo")
        self.assertEqual(response.data["total_alunos"], len(response.data["alunos"]))
        self.assertIsNone(response.data["variacao"]["media_geral"])

    def test_resumo_calcula_variacao_do_ultimo_periodo(self):
        self._aluno("Ana Lima", "A1", "Inteligência Artificial", [
            (self.turma_a, "2026/1", 8.0, 90.0), (self.turma_b, "2026/2", 6.0, 80.0)])
        self._aluno("Bruno Reis", "B1", "Engenharia de Software", [
            (self.turma_a, "2026/1", 3.0, 60.0), (self.turma_b, "2026/2", None, None)])
        # Anônimo não pode acessar dados reais do banco
        self.assertEqual(self.client.get("/api/painel/resumo/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.client.force_authenticate(self.equipe)
        response = self.client.get("/api/painel/resumo/")
        dados = response.data
        self.assertEqual(dados["fonte"], "banco")
        self.assertEqual(dados["periodo_atual"], "2026/2")
        self.assertEqual(dados["periodo_anterior"], "2026/1")
        # Média atual (8+6+3)/3 = 5.67; sem 2026/2: (8+3)/2 = 5.5
        self.assertAlmostEqual(dados["indicadores"]["media_geral"], 5.67, places=2)
        self.assertAlmostEqual(dados["variacao"]["media_geral"], 0.17, places=2)
        self.assertEqual(dados["indicadores"]["risco_critico"], 1)
        self.assertEqual(dados["cursos"], ["Engenharia de Software", "Inteligência Artificial"])

        filtrado = self.client.get("/api/painel/resumo/", {"curso": "Engenharia de Software"}).data
        self.assertEqual(filtrado["total_alunos"], 1)

    def test_listagem_filtra_ordena_e_pagina(self):
        self._aluno("Ana Lima", "A1", "Inteligência Artificial", [(self.turma_a, "2026/1", 9.0, 95.0)])
        self._aluno("Bruno Reis", "B1", "Inteligência Artificial", [(self.turma_a, "2026/1", 3.0, 60.0)])
        self._aluno("Célia Prado", "C1", "Engenharia de Software", [(self.turma_a, "2026/1", 5.5, 80.0)])
        self._aluno("Davi Nunes", "D1", "Engenharia de Software", [])

        self.assertEqual(self.client.get("/api/painel/alunos/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.client.force_authenticate(self.equipe)
        dados = self.client.get("/api/painel/alunos/").data
        self.assertEqual(dados["contagens"], {"todos": 4, "critico": 1, "atencao": 1, "regular": 1, "sem_dados": 1})
        self.assertEqual([r["nome"] for r in dados["resultados"]][:2], ["Bruno Reis", "Célia Prado"])

        criticos = self.client.get("/api/painel/alunos/", {"status": "critico"}).data
        self.assertEqual([r["status"] for r in criticos["resultados"]], ["Crítico"])

        busca = self.client.get("/api/painel/alunos/", {"busca": "celia"}).data
        self.assertEqual(busca["total"], 1)

        pagina = self.client.get("/api/painel/alunos/", {"ordenar": "nome", "por_pagina": 3, "pagina": 2}).data
        self.assertEqual(pagina["total_paginas"], 2)
        self.assertEqual([r["nome"] for r in pagina["resultados"]], ["Davi Nunes"])

        todos = self.client.get("/api/painel/alunos/", {"por_pagina": 0}).data
        self.assertEqual(len(todos["resultados"]), 4)

    def test_notas_nulas_nao_quebram_indicadores_e_risco(self):
        est = self._aluno("Eva Matos", "E1", "Inteligência Artificial", [
            (self.turma_a, "2026/1", None, None), (self.turma_b, "2026/2", 7.0, 90.0)])
        self.client.force_authenticate(self.equipe)
        self.assertEqual(self.client.get("/api/indicadores/").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get("/api/relatorios/").status_code, status.HTTP_200_OK)
        risco = self.client.get(f"/api/risco/{est.id}/").data
        self.assertEqual(risco["nivel"], "BAIXO")

    def test_pagina_do_painel_renderiza(self):
        User.objects.create_user(username="painel", password="senha_segura_123")
        self.client.login(username="painel", password="senha_segura_123")
        response = self.client.get("/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertContains(response, "simpa/painel.js")

    def test_raiz_sem_login_direciona_para_a_tela_de_login(self):
        response = self.client.get("/")
        self.assertRedirects(response, "/login/?next=/", fetch_redirect_response=False)
        response = self.client.get("/dashboard/")
        self.assertRedirects(response, "/login/?next=/dashboard/", fetch_redirect_response=False)

    def test_excluir_aluno_remove_registros(self):
        """Fluxo "Excluir aluno": apaga o estudante e seus registros acadêmicos."""
        est = self._aluno("Fábio Lins", "F1", "Inteligência Artificial", [(self.turma_a, "2026/1", 7.0, 90.0)])
        self.assertEqual(self.client.delete(f"/api/estudantes/{est.id}/").status_code, status.HTTP_401_UNAUTHORIZED)
        user = User.objects.create_superuser(username="coord2", email="coord2@simpa.local", password="senha_segura_123")
        self.client.force_authenticate(user=user)
        response = self.client.delete(f"/api/estudantes/{est.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["registros_removidos"], 1)
        self.assertFalse(Estudante.objects.filter(id=est.id).exists())
        self.assertFalse(RegistroAcademico.objects.filter(estudante_id=est.id).exists())


class IntervencoesAPITestCase(TestCase):
    """Tela Intervenções — /api/painel/intervencoes/ e /api/painel/alunos/?intervencao=."""

    def setUp(self):
        self.client = APIClient()
        self.turma = Turma.objects.create(nome="Cálculo I", codigo="CAL1", curso="Inteligência Artificial", periodo="2026/1")

    def _aluno(self, nome, matricula, nota, freq):
        est = Estudante.objects.create(nome=nome, matricula=matricula, email=f"{matricula}@aluno.edu.br", curso="Inteligência Artificial")
        RegistroAcademico.objects.create(estudante=est, turma=self.turma, periodo="2026/1",
                                         nota=Decimal(str(nota)), frequencia=Decimal(str(freq)))
        return est

    def _ids(self, filtro):
        r = self.client.get(f"/api/painel/alunos/?intervencao={filtro}&por_pagina=0")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        return [a["id"] for a in r.data["resultados"]]

    def test_analise_usa_textos_do_prototipo(self):
        a = self._aluno("Daniel Costa", "D1", 3.2, 90.0)
        b = self._aluno("Elena Martins", "E1", 8.0, 95.0)
        self.client.force_authenticate(User.objects.create_user(username="coord_int", password="senha_segura_123", is_staff=True))
        r = self.client.get("/api/painel/alunos/?por_pagina=0")
        por_id = {x["id"]: x for x in r.data["resultados"]}
        self.assertEqual(por_id[a.id]["analise"], {"texto": "Média geral crítica: 3.2", "gravidade": "critico"})
        self.assertEqual(por_id[b.id]["analise"]["texto"], "Sem alertas")
        risco = self.client.get(f"/api/risco/{a.id}/").data
        self.assertIn("Reprovação em 01 disciplina", risco["motivos"])

    def test_banco_exige_login_para_registrar(self):
        a = self._aluno("Bruno Lima", "B1", 4.2, 70.0)
        r = self.client.post("/api/painel/intervencoes/", {"alunos": [a.id]}, format="json")
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_arrastar_registrar_e_encerrar(self):
        a = self._aluno("Bruno Lima", "B1", 4.2, 70.0)
        b = self._aluno("Gabriela Nunes", "G1", 5.8, 88.0)
        self.client.force_authenticate(User.objects.create_user(username="coord", password="senha_segura_123", is_staff=True))

        # Arrastar: entra como "Não registrada"
        r = self.client.post("/api/painel/intervencoes/", {"alunos": [a.id]}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(self._ids("com"), [a.id])
        self.assertEqual(self._ids("sem"), [b.id])
        lista = self.client.get("/api/painel/alunos/?intervencao=com").data["resultados"]
        self.assertEqual(lista[0]["intervencao"]["rotulo"], "Não registrada")

        # Nova intervenção para os dois: atualiza a existente e cria a outra (sem duplicar)
        r = self.client.post("/api/painel/intervencoes/", {
            "alunos": [a.id, b.id], "tipo": "Mentoria acadêmica", "responsavel": "Geovani Dias", "prazo": "2026-11-12",
        }, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(Intervencao.objects.filter(ativa=True).count(), 2)
        lista = self.client.get("/api/painel/alunos/?intervencao=com&ordenar=nome").data["resultados"]
        self.assertEqual([x["intervencao"]["rotulo"] for x in lista], ["Mentoria acadêmica"] * 2)
        self.assertEqual(lista[0]["intervencao"]["prazo"], "2026-11-12")

        # Prazo inválido e aluno desconhecido
        self.assertEqual(self.client.post("/api/painel/intervencoes/", {"alunos": [a.id], "prazo": "31/02"}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/painel/intervencoes/", {"alunos": [9999]}, format="json").status_code, 400)

        # Encerrar: volta para SEUS ALUNOS e mantém o histórico
        self.assertEqual(self.client.delete(f"/api/painel/intervencoes/{a.id}/").status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self._ids("com"), [b.id])
        self.assertTrue(Intervencao.objects.filter(estudante=a, ativa=False).exists())
        self.assertEqual(self.client.delete(f"/api/painel/intervencoes/{a.id}/").status_code, status.HTTP_404_NOT_FOUND)

    def test_demonstracao_guarda_na_sessao(self):
        r = self.client.post("/api/painel/intervencoes/", {"alunos": [2], "tipo": "Monitoria"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        lista = self.client.get("/api/painel/alunos/?intervencao=com").data
        self.assertEqual(lista["fonte"], "demo")
        self.assertEqual([x["id"] for x in lista["resultados"]], [2])
        self.assertEqual(lista["resultados"][0]["intervencao"]["rotulo"], "Monitoria")
        self.assertNotIn(2, self._ids("sem"))
        self.assertEqual(self.client.delete("/api/painel/intervencoes/2/").status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self._ids("com"), [])
        self.assertEqual(Intervencao.objects.count(), 0)

    def test_encerrar_varios_ao_arrastar_de_volta(self):
        a = self._aluno("Bruno Lima", "B1", 4.2, 70.0)
        b = self._aluno("Gabriela Nunes", "G1", 5.8, 88.0)
        self.assertEqual(self.client.post("/api/painel/intervencoes/encerrar/", {"alunos": [a.id]}, format="json").status_code, 401)
        self.client.force_authenticate(User.objects.create_user(username="coord3", password="senha_segura_123", is_staff=True))
        self.client.post("/api/painel/intervencoes/", {"alunos": [a.id, b.id]}, format="json")
        r = self.client.post("/api/painel/intervencoes/encerrar/", {"alunos": [a.id, b.id]}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["encerradas"], 2)
        self.assertEqual(self._ids("com"), [])
        self.assertEqual(self.client.post("/api/painel/intervencoes/encerrar/", {"alunos": []}, format="json").status_code, 400)
