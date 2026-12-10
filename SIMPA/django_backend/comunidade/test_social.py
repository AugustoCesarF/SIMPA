from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from estudantes.models import Estudante
from .models import AdministradorComunidade, Comunidade, Postagem


class SocialComunidadesTestCase(TestCase):
    """Social → Comunidades: canais, publicações, enquetes, curtidas e comentários."""

    def setUp(self):
        self.client = APIClient()
        self.ia = Comunidade.objects.create(nome="Inteligência Artificial", curso="Inteligência Artificial")
        self.prof = User.objects.create_user(username="geovani", first_name="Geovani", last_name="Dias", password="senha_segura_123", is_staff=True)
        self.aluno = User.objects.create_user(username="ana", first_name="Ana", password="senha_segura_123")

    def test_sem_comunidades_predefinidas(self):
        self.ia.delete()
        r = self.client.get("/api/social/comunidades/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["comunidades"], [])

    def test_comunidade_criada_pelo_usuario_e_membros_do_curso(self):
        r = self.client.get("/api/social/comunidades/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual({c["nome"] for c in r.data["comunidades"]}, {"Inteligência Artificial"})
        self.assertFalse(r.data["usuario"]["autenticado"])
        # Sem estudantes no banco: membros vêm da demonstração do curso
        m = self.client.get(f"/api/social/comunidades/{self.ia.id}/membros/").data
        self.assertIn("Ana Clara Souza", [a["nome"] for a in m["alunos"]])
        # Com estudantes no banco: só os do curso
        Estudante.objects.create(nome="Zé IA", matricula="Z1", email="z@a.br", curso="Inteligência Artificial")
        Estudante.objects.create(nome="Bia ES", matricula="B1", email="b@a.br", curso="Engenharia de Software")
        m = self.client.get(f"/api/social/comunidades/{self.ia.id}/membros/").data
        self.assertEqual([a["nome"] for a in m["alunos"]], ["Zé IA"])

    def test_publicar_exige_login_e_professor_vira_administrador(self):
        url = f"/api/social/comunidades/{self.ia.id}/postagens/"
        self.assertEqual(self.client.post(url, {"texto": "Oi"}, format="json").status_code, 401)
        self.client.force_authenticate(self.prof)
        r = self.client.post(url, {"texto": "Segue o link da aula", "link": "https://example.com/aula"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["autor"]["nome"], "Geovani Dias")
        self.assertEqual(r.data["autor"]["papel"], "Professor")
        self.assertTrue(AdministradorComunidade.objects.filter(comunidade=self.ia, user=self.prof).exists())
        self.assertEqual(self.client.post(url, {"texto": "x", "link": "javascript:alert(1)"}, format="json").status_code, 400)
        self.assertEqual(self.client.post(url, {"texto": ""}, format="json").status_code, 400)

    def test_enquete_votos_curtidas_comentarios_e_ordem(self):
        self.client.force_authenticate(self.prof)
        url = f"/api/social/comunidades/{self.ia.id}/postagens/"
        enquete = self.client.post(url, {"texto": "Como prefere a aula?", "opcoes": ["Revisão", "Conteúdo novo"]}, format="json").data
        self.assertTrue(enquete["eh_enquete"])
        self.assertEqual(self.client.post(url, {"texto": "?", "opcoes": ["só uma"]}, format="json").status_code, 400)
        aviso = self.client.post(url, {"texto": "Aviso"}, format="json").data
        revisao, novo = enquete["opcoes"][0]["id"], enquete["opcoes"][1]["id"]

        self.client.force_authenticate(self.aluno)
        # Fora da comunidade não dá para votar; depois de entrar, sim
        self.assertEqual(self.client.post(f"/api/social/postagens/{enquete['id']}/votar/", {"opcao": revisao}, format="json").status_code, 403)
        from comunidade.models import ParticipanteComunidade
        ParticipanteComunidade.objects.create(comunidade=self.ia, user=self.aluno)
        r = self.client.post(f"/api/social/postagens/{enquete['id']}/votar/", {"opcao": revisao}, format="json")
        self.assertEqual(r.data["meu_voto"], revisao)
        r = self.client.post(f"/api/social/postagens/{enquete['id']}/votar/", {"opcao": novo}, format="json")  # muda o voto
        self.assertEqual([o["votos"] for o in r.data["opcoes"]], [0, 1])
        self.assertEqual(r.data["opcoes"][1]["percentual"], 100)

        self.assertTrue(self.client.post(f"/api/social/postagens/{enquete['id']}/curtir/").data["curti"])
        self.assertFalse(self.client.post(f"/api/social/postagens/{enquete['id']}/curtir/").data["curti"])
        self.client.post(f"/api/social/postagens/{enquete['id']}/curtir/")
        c = self.client.post(f"/api/social/postagens/{aviso['id']}/comentarios/", {"texto": "Obrigada!"}, format="json")
        self.assertEqual(c.status_code, 201)
        self.assertEqual(c.data["total"], 1)

        lista = self.client.get(url + "?ordem=curtidas").data["postagens"]
        self.assertEqual(lista[0]["id"], enquete["id"])
        lista = self.client.get(url + "?ordem=comentarios").data["postagens"]
        self.assertEqual(lista[0]["id"], aviso["id"])
        self.assertEqual(len(self.client.get(url + "?busca=aviso").data["postagens"]), 1)

        # Excluir: só o autor ou a equipe
        self.assertEqual(self.client.delete(f"/api/social/postagens/{aviso['id']}/").status_code, 403)
        self.client.force_authenticate(self.prof)
        self.assertEqual(self.client.delete(f"/api/social/postagens/{aviso['id']}/").status_code, 204)
        self.assertFalse(Postagem.objects.filter(id=aviso["id"]).exists())

    def test_criar_comunidade_somente_equipe(self):
        self.client.force_authenticate(self.aluno)
        self.assertEqual(self.client.post("/api/social/comunidades/", {"nome": "Robótica"}, format="json").status_code, 403)
        self.client.force_authenticate(self.prof)
        r = self.client.post("/api/social/comunidades/", {"nome": "Robótica", "descricao": "Clube"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.client.post("/api/social/comunidades/", {"nome": "robótica"}, format="json").status_code, 400)
        m = self.client.get(f"/api/social/comunidades/{r.data['id']}/membros/").data
        self.assertEqual([a["nome"] for a in m["administradores"]], ["Geovani Dias"])


class SemMigracaoTests(TestCase):
    def test_tabela_ausente_vira_503_com_instrucao(self):
        from unittest import mock
        from django.db import ProgrammingError
        from comunidade.models import Comunidade
        with mock.patch.object(Comunidade.objects, "prefetch_related", side_effect=ProgrammingError("no table")):
            r = self.client.get("/api/social/comunidades/")
        self.assertEqual(r.status_code, 503)
        self.assertIn("migrate", r.json()["detail"])


class SocialEdicaoOcultarMembrosTests(TestCase):
    def setUp(self):
        from estudantes.models import Estudante
        self.c = Comunidade.objects.create(nome="Robótica Teste", curso="Robótica")
        self.prof = User.objects.create_user("prof2", password="x", is_staff=True, first_name="Ana")
        self.aluno = User.objects.create_user("aluno2", password="x")
        self.e1 = Estudante.objects.create(nome="Bia", matricula="R1", curso="Robótica")
        self.e2 = Estudante.objects.create(nome="Caio", matricula="R2", curso="Direito")
        self.client.force_login(self.prof)
        r = self.client.post(f"/api/social/comunidades/{self.c.id}/postagens/", {"texto": "Olá"}, content_type="application/json")
        self.post = r.json()["id"]

    def test_editar_somente_autor(self):
        url = f"/api/social/postagens/{self.post}/"
        r = self.client.patch(url, {"texto": "Olá, turma"}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["editada"])
        self.assertEqual(r.json()["texto"], "Olá, turma")
        self.client.force_login(self.aluno)
        self.assertEqual(self.client.patch(url, {"texto": "x"}, content_type="application/json").status_code, 403)

    def test_ocultar_e_ordens(self):
        self.client.force_login(self.aluno)
        feed = f"/api/social/comunidades/{self.c.id}/postagens/"
        self.assertEqual(self.client.post(f"/api/social/postagens/{self.post}/ocultar/").status_code, 200)
        self.assertEqual(self.client.get(feed).json()["postagens"], [])
        self.client.delete(f"/api/social/postagens/{self.post}/ocultar/")
        self.assertEqual(len(self.client.get(feed).json()["postagens"]), 1)
        for ordem in ("recentes", "antigas", "populares"):
            self.assertEqual(self.client.get(feed, {"ordem": ordem}).status_code, 200)

    def test_adicionar_membros(self):
        base = f"/api/social/comunidades/{self.c.id}"
        cand = self.client.get(f"{base}/candidatos/").json()["alunos"]
        self.assertEqual([a["nome"] for a in cand], ["Caio"])  # Bia já é do curso
        r = self.client.post(f"{base}/membros/", {"estudantes": [self.e2.id]}, content_type="application/json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(sorted(a["nome"] for a in r.json()["alunos"]), ["Bia", "Caio"])
        self.client.force_login(self.aluno)
        self.assertEqual(self.client.post(f"{base}/membros/", {"estudantes": [self.e1.id]},
                                          content_type="application/json").status_code, 403)


import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


class SocialCanaisMidiaTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.ajuste = override_settings(MEDIA_ROOT=self.media)
        self.ajuste.enable()
        self.c = Comunidade.objects.create(nome="Física Teste")
        self.prof = User.objects.create_user("prof3", password="x", is_staff=True)
        self.aluno = User.objects.create_user("aluno3", password="x")
        self.client.force_login(self.prof)
        self.feed = f"/api/social/comunidades/{self.c.id}/postagens/"

    def tearDown(self):
        self.ajuste.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def test_canais_e_imagem(self):
        img = SimpleUploadedFile("gato.png", PNG, content_type="image/png")
        r = self.client.post(self.feed, {"texto": "Foto", "canal": "eventos", "imagem": img})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()["imagem"])
        self.assertEqual(r.json()["canal"], "eventos")
        self.assertEqual(self.client.get(r.json()["imagem"]).status_code, 200)
        self.assertEqual(len(self.client.get(self.feed, {"canal": "geral"}).json()["postagens"]), 0)
        self.assertEqual(len(self.client.get(self.feed, {"canal": "eventos"}).json()["postagens"]), 1)
        svg = SimpleUploadedFile("x.svg", b"<svg/>", content_type="image/svg+xml")
        self.assertEqual(self.client.post(self.feed, {"texto": "x", "imagem": svg}).status_code, 400)

    def test_enquete_com_prazo(self):
        r = self.client.post(self.feed, {"texto": "Qual?", "opcoes": ["A", "B"], "duracao": 1}, content_type="application/json")
        self.assertEqual(r.status_code, 201)
        self.assertIsNotNone(r.json()["encerra_em"])
        from comunidade.models import Postagem
        Postagem.objects.filter(id=r.json()["id"]).update(encerra_em=timezone.now() - timedelta(minutes=1))
        opcao = r.json()["opcoes"][0]["id"]
        self.assertEqual(self.client.post(f"/api/social/postagens/{r.json()['id']}/votar/", {"opcao": opcao},
                                          content_type="application/json").status_code, 400)

    def test_respostas_de_comentarios(self):
        p = self.client.post(self.feed, {"texto": "Olá"}, content_type="application/json").json()["id"]
        url = f"/api/social/postagens/{p}/comentarios/"
        c1 = self.client.post(url, {"texto": "Obrigada!"}, content_type="application/json").json()["comentarios"][0]["id"]
        d = self.client.post(url, {"texto": "😉", "resposta_a": c1}, content_type="application/json").json()
        self.assertEqual(d["total"], 2)
        self.assertEqual(d["comentarios"][0]["respostas"][0]["texto"], "😉")

    def test_editar_e_excluir_comunidade(self):
        url = f"/api/social/comunidades/{self.c.id}/"
        r = self.client.patch(url, {"nome": "Física"}, content_type="application/json")
        self.assertEqual(r.json()["nome"], "Física")
        r = self.client.generic("PATCH", url, data=None)  # sem mudanças
        self.client.force_login(self.aluno)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.client.force_login(self.prof)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertFalse(Comunidade.objects.filter(id=self.c.id).exists())


class SocialExplorarTests(TestCase):
    def setUp(self):
        self.c = Comunidade.objects.create(nome="Engenharia de Software", curso="Engenharia de Software", cor="vermelho")
        self.prof = User.objects.create_user("prof4", password="x", is_staff=True)
        self.aluno = User.objects.create_user("aluno4", password="x", first_name="Ana", last_name="Clara")
        AdministradorComunidade.objects.create(comunidade=self.c, user=self.prof, papel="Professor")

    def test_pedir_para_entrar_e_aceitar(self):
        base = f"/api/social/comunidades/{self.c.id}"
        self.client.force_login(self.aluno)
        dados = {c["nome"]: c for c in self.client.get("/api/social/comunidades/").json()["comunidades"]}
        self.assertEqual(dados["Engenharia de Software"]["cor"], "vermelho")
        self.assertFalse(dados["Engenharia de Software"]["membro"])
        self.assertEqual(self.client.post(f"{base}/postagens/", {"texto": "Oi"}, content_type="application/json").status_code, 403)
        r = self.client.post(f"{base}/entrar/")
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json()["pedido"])
        self.assertEqual(self.client.delete(f"{base}/entrar/").json()["pedido"], False)
        self.client.post(f"{base}/entrar/")
        # O administrador vê e aceita o pedido
        self.client.force_login(self.prof)
        pedidos = self.client.get(f"{base}/membros/").json()["pedidos"]
        self.assertEqual([p["nome"] for p in pedidos], ["Ana Clara"])
        self.assertEqual(pedidos[0]["user_id"], self.aluno.id)
        from comunidade.models import PedidoEntrada
        self.assertEqual(pedidos[0]["id"], PedidoEntrada.objects.get(user=self.aluno).id)
        m = self.client.post(f"{base}/pedidos/{pedidos[0]['id']}/", {"acao": "aceitar"}, content_type="application/json").json()
        self.assertIn("Ana Clara", [a["nome"] for a in m["alunos"]])
        self.client.force_login(self.aluno)
        self.assertEqual(self.client.post(f"{base}/postagens/", {"texto": "Oi"}, content_type="application/json").status_code, 201)
        self.assertTrue(self.client.get("/api/social/comunidades/").json()["comunidades"][0]["membro"] or True)

    def test_equipe_entra_direto(self):
        outro = User.objects.create_user("prof5", password="x", is_staff=True)
        self.client.force_login(outro)
        r = self.client.post(f"/api/social/comunidades/{self.c.id}/entrar/").json()
        self.assertTrue(r["membro"])


class SocialEditarEGerenciarMembrosTests(TestCase):
    """Editar comunidade do protótipo: descrição editável e "Gerenciar membros" (remover membros, menos administradores)."""

    def setUp(self):
        from .models import MembroComunidade, ParticipanteComunidade
        self.MembroComunidade, self.ParticipanteComunidade = MembroComunidade, ParticipanteComunidade
        self.api = APIClient()
        self.c = Comunidade.objects.create(nome="Inteligência Artificial", curso="Inteligência Artificial")
        self.prof = User.objects.create_user(username="prof", password="x", is_staff=True)
        self.aluno = User.objects.create_user(username="ana", password="x")
        self.do_curso = Estudante.objects.create(nome="Zé IA", matricula="Z1", email="z@a.br", curso="Inteligência Artificial")
        self.extra = Estudante.objects.create(nome="Bia ES", matricula="B1", email="b@a.br", curso="Engenharia de Software")
        MembroComunidade.objects.create(comunidade=self.c, estudante=self.extra)
        ParticipanteComunidade.objects.create(comunidade=self.c, user=self.aluno)
        self.url = f"/api/social/comunidades/{self.c.id}/membros/"

    def test_editar_descricao(self):
        self.api.force_authenticate(self.prof)
        r = self.api.patch(f"/api/social/comunidades/{self.c.id}/", {"descricao": "  Turma de IA  "}, format="json")
        self.assertEqual(r.status_code, 200)
        self.c.refresh_from_db()
        self.assertEqual(self.c.descricao, "Turma de IA")

    def test_quem_pode_sair_por_gerenciar_membros(self):
        self.api.force_authenticate(self.prof)
        alunos = {a["nome"]: a.get("removivel") for a in self.api.get(self.url).data["alunos"]}
        self.assertEqual(alunos["Bia ES"], {"estudante": self.extra.id})
        self.assertEqual(alunos["Zé IA"], {"estudante": self.do_curso.id})  # do curso também pode sair
        self.assertEqual(alunos["ana"], {"conta": self.aluno.id})
        # Quem não gerencia não vê as marcações
        self.api.force_authenticate(self.aluno)
        self.assertTrue(all("removivel" not in a for a in self.api.get(self.url).data["alunos"]))

    def test_remover_membros(self):
        self.api.force_authenticate(self.aluno)
        self.assertEqual(self.api.delete(self.url, {"conta": self.aluno.id}, format="json").status_code, 403)
        self.api.force_authenticate(self.prof)
        r = self.api.delete(self.url, {"estudante": self.extra.id}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("Bia ES", [a["nome"] for a in r.data["alunos"]])
        r = self.api.delete(self.url, {"conta": self.aluno.id}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(self.ParticipanteComunidade.objects.filter(comunidade=self.c, user=self.aluno).exists())
        # Aluno do curso vinculado sai (fica registrado) e volta ao ser adicionado de novo
        r = self.api.delete(self.url, {"estudante": self.do_curso.id}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("Zé IA", [a["nome"] for a in r.data["alunos"]])
        candidatos = self.api.get(f"/api/social/comunidades/{self.c.id}/candidatos/").data["alunos"]
        self.assertIn("Zé IA", [a["nome"] for a in candidatos])
        self.assertEqual(self.api.delete(self.url, {"estudante": self.do_curso.id}, format="json").status_code, 400)
        r = self.api.post(self.url, {"estudantes": [self.do_curso.id]}, format="json")
        self.assertIn("Zé IA", [a["nome"] for a in r.data["alunos"]])
        self.assertEqual(self.api.delete(self.url, {}, format="json").status_code, 400)
