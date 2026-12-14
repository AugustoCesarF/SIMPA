from django.conf import settings
import shutil
import tempfile

from django.test import TestCase, override_settings
from django.contrib.auth.models import User
from rest_framework.test import APIClient
from rest_framework import status
from .models import PerfilUsuario, TopicoDuvida, RespostaDuvida, LogNotificacaoWhatsApp
from turmas.models import Turma
from estudantes.models import Estudante


class ExtrasFuncionalidadesTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="aluno_estatistica",
            email="aluno.estat@aluno.edu.br",
            password="senha_forte_123",
            first_name="Lucas",
            last_name="Fernandes",
        )
        self.user_outro = User.objects.create_user(
            username="prof_monitor",
            email="prof.monitor@docente.edu.br",
            password="senha_forte_123",
            first_name="Prof",
            last_name="Monitor",
            is_staff=True,
        )
        self.client_prof = APIClient()
        self.client_prof.force_authenticate(user=self.user_outro)
        self.client.force_authenticate(user=self.user)

        self.turma = Turma.objects.create(
            nome="Probabilidade e Estatística",
            codigo="EST201",
            curso="Inteligência Artificial",
            periodo="2026/2",
        )

        self.estudante = Estudante.objects.create(
            nome="Lucas Fernandes",
            matricula="20269001",
            email="aluno.estat@aluno.edu.br",
            telefone="62998877665",
            curso="Inteligência Artificial",
        )

    # -----------------------------------------------------------------------
    # IE01 — Avatar / Perfil
    # -----------------------------------------------------------------------
    def test_visualizar_e_editar_perfil_avatar(self):
        """IE01 — Consulta e edição de avatar/perfil com persistência vinculada ao usuário."""
        # 1. Visualizar perfil
        res_get = self.client.get("/api/perfil/")
        self.assertEqual(res_get.status_code, status.HTTP_200_OK)
        self.assertEqual(res_get.data["username"], "aluno_estatistica")
        self.assertIn("avatar_exibicao", res_get.data)

        # 2. Editar perfil e avatar
        payload = {
            "avatar_url": "https://minha-imagem.com/avatar.png",
            "biografia": "Estudante do 2º período de IA focado em Aprendizado de Máquina.",
            "telefone": "(62) 99887-7665",
            "cidade": "Anápolis",
            "uf": "GO",
            "curso": "Inteligência Artificial",
        }
        res_put = self.client.put("/api/perfil/", payload, format="json")
        self.assertEqual(res_put.status_code, status.HTTP_200_OK)
        self.assertEqual(res_put.data["avatar_url"], "https://minha-imagem.com/avatar.png")
        self.assertEqual(res_put.data["biografia"], payload["biografia"])

        # 3. Validar persistência no banco
        perfil = PerfilUsuario.objects.get(user=self.user)
        self.assertEqual(perfil.avatar_url, "https://minha-imagem.com/avatar.png")
        self.assertEqual(perfil.cidade, "Anápolis")

    # -----------------------------------------------------------------------
    # IE02 — Comunidade: Publicação de Dúvidas e Respostas
    # -----------------------------------------------------------------------
    def test_publicar_duvida_e_responder(self):
        """IE02 — Publicação de dúvidas, respostas e identificação correta dos autores."""
        # 1. Publicar dúvida
        payload_duvida = {
            "titulo": "Dúvida sobre Desvio-Padrão Amostral vs Populacional",
            "conteudo": "Como calcular o desvio-padrão no pandas usando n-1 ou n?",
            "disciplina_nome": "Estatística Descritiva",
            "turma": self.turma.id,
        }
        res_duvida = self.client.post("/api/comunidade/duvidas/", payload_duvida, format="json")
        self.assertEqual(res_duvida.status_code, status.HTTP_201_CREATED)
        duvida_id = res_duvida.data["id"]
        self.assertEqual(res_duvida.data["autor_username"], "aluno_estatistica")
        self.assertFalse(res_duvida.data["resolvido"])

        # 2. Outro usuário responde à dúvida
        client_outro = APIClient()
        client_outro.force_authenticate(user=self.user_outro)

        payload_resposta = {
            "conteudo": "Por padrão o pandas usa ddof=1 (amostral). Se quiser populacional, use ddof=0.",
            "eh_solucao": True,
        }
        res_resp = client_outro.post(
            f"/api/comunidade/duvidas/{duvida_id}/responder/",
            payload_resposta,
            format="json",
        )
        self.assertEqual(res_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_resp.data["autor_username"], "prof_monitor")

        # 3. Autor marca a dúvida como resolvida
        res_resolv = self.client.post(f"/api/comunidade/duvidas/{duvida_id}/marcar-resolvido/")
        self.assertEqual(res_resolv.status_code, status.HTTP_200_OK)
        self.assertTrue(res_resolv.data["resolvido"])

        # 4. Validar consulta do tópico com respostas aninhadas
        res_detalhe = self.client.get(f"/api/comunidade/duvidas/{duvida_id}/")
        self.assertEqual(res_detalhe.status_code, status.HTTP_200_OK)
        self.assertEqual(res_detalhe.data["total_respostas"], 1)
        self.assertEqual(res_detalhe.data["respostas"][0]["autor_username"], "prof_monitor")

    # -----------------------------------------------------------------------
    # IE03 — Avisos pelo WhatsApp (WAHA; sem WAHA_URL o aviso fica pendente com o link direto)
    # -----------------------------------------------------------------------
    @override_settings(WAHA_URL="")
    def test_whatsapp_status_e_notificacao_risco(self):
        """IE03 — Auditoria e envio de alerta com documentação de dependência externa e grupos."""
        # Aluno não pode acessar/disparar WhatsApp em massa (RBAC 403)
        self.assertEqual(self.client.get("/api/comunidade/whatsapp/").status_code, status.HTTP_403_FORBIDDEN)

        # 1. Consulta de status e conformidade oficial de grupos (como professor/equipe)
        res_status = self.client_prof.get("/api/comunidade/whatsapp/")
        self.assertEqual(res_status.status_code, status.HTTP_200_OK)
        self.assertIn("politica_grupos", res_status.data)
        self.assertIn("integracao_oficial", res_status.data)

        # 2. Disparar notificação de risco para aluno
        payload_notif = {
            "aluno_id": self.estudante.id,
            "motivo_risco": "Média abaixo de 5.0 em Estatística",
            "recomendacao": "Agendar reforço na tutoria",
        }
        res_envio = self.client_prof.post("/api/comunidade/whatsapp/", payload_notif, format="json")
        self.assertEqual(res_envio.status_code, status.HTTP_200_OK)
        self.assertTrue(res_envio.data["sucesso"])
        self.assertIn("link_acionamento_direto", res_envio.data)
        self.assertEqual(res_envio.data["status"], "PENDENTE_CONEXAO")
        self.assertIn("WAHA", res_envio.data["mensagem"])

        # 3. Validar registro de log no banco
        log = LogNotificacaoWhatsApp.objects.filter(estudante=self.estudante).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.status_envio, "PENDENTE_CONEXAO")
        self.assertIn("Média abaixo de 5.0", log.mensagem)

    def test_whatsapp_aviso_personalizado_e_grupos_turma(self):
        """IE03 — Envio com mensagem personalizada e retorno dos grupos de turmas."""
        self.turma.link_grupo_whatsapp = "https://chat.whatsapp.com/Abc123GrupoTeste"
        self.turma.save()

        res_get = self.client_prof.get("/api/comunidade/whatsapp/")
        self.assertEqual(res_get.status_code, status.HTTP_200_OK)
        self.assertIn("turmas_whatsapp", res_get.data)
        self.assertEqual(len(res_get.data["turmas_whatsapp"]), 1)
        self.assertEqual(res_get.data["turmas_whatsapp"][0]["codigo"], "EST201")

        res_post = self.client_prof.post(
            "/api/comunidade/whatsapp/",
            {
                "destinatario_nome": "Lucas Fernandes",
                "destinatario_telefone": "62998877665",
                "turma_id": self.turma.id,
                "tipo_notificacao": "AVISO_ACADEMICO",
                "mensagem": "Lembrete: plantão de monitoria hoje às 18h na Sala 204.",
            },
            format="json",
        )
        self.assertEqual(res_post.status_code, status.HTTP_200_OK)
        self.assertTrue(res_post.data["sucesso"])
        self.assertIn("link_acionamento_direto", res_post.data)

        log = LogNotificacaoWhatsApp.objects.get(id=res_post.data["log_id"])
        self.assertEqual(log.tipo_notificacao, "AVISO_ACADEMICO")
        self.assertIn("plantão de monitoria", log.mensagem)

    def test_rbac_seguranca_e_monitoramento_entrega3(self):
        """Entrega 3 — RBAC (Aluno/Professor/Admin), /api/health/ e logging de requisições."""
        # Health check responde 200 com status do banco e papel
        res_health = self.client.get("/api/health/")
        self.assertEqual(res_health.status_code, status.HTTP_200_OK)
        self.assertEqual(res_health.data["status"], "ok")
        self.assertEqual(res_health.data["papel"], "Aluno")

        # Anônimo NÃO acessa dados acadêmicos reais nem indicadores restritos
        anon = APIClient()
        self.assertEqual(anon.get("/api/painel/alunos/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(anon.get("/api/indicadores/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(anon.get("/api/relatorios/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(anon.get(f"/api/risco/{self.estudante.id}/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(anon.get("/api/demo/alunos").status_code, 401)

        # Aluno NÃO pode criar estudante, turma, registro acadêmico, intervenção, excluir aluno nem consultar painel/relatórios
        self.assertEqual(self.client.get("/api/indicadores/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/relatorios/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f"/api/risco/{self.estudante.id}/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/demo/alunos").status_code, 403)
        self.assertEqual(
            self.client.post("/api/estudantes/", {"nome": "X", "matricula": "999", "email": "x@x.com", "curso": "IA"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post("/api/turmas/", {"nome": "T", "codigo": "T99", "curso": "IA", "periodo": "2026/2"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post("/api/painel/intervencoes/", {"alunos": [self.estudante.id]}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(self.client.get("/api/painel/alunos/").status_code, status.HTTP_403_FORBIDDEN)

        # Professor pode cadastrar estudante, mas NÃO pode excluir (exclusivo de Administrador)
        self.assertEqual(
            self.client_prof.delete(f"/api/estudantes/{self.estudante.id}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # RequestLogMiddleware grava log de requisição
        with self.assertLogs("simpa.requests", level="INFO") as logs:
            self.client.get("/api/health/")
        self.assertTrue(any("GET /api/health/ status=200" in linha for linha in logs.output))

    def test_painel_renderiza_secoes_extras_figma(self):
        """UI — Renderiza visões distintas para Aluno, Professor e Administrador na HUD Figma."""
        from django.test import Client
        # 1. Visão Aluno (não vê links administrativos nem criação de turma, vê Meu desempenho)
        PerfilUsuario.objects.update_or_create(
            user=self.user,
            defaults={"matricula_ra": self.estudante.matricula},
        )
        web = Client()
        web.force_login(self.user)
        resp_aluno = web.get("/")
        self.assertEqual(resp_aluno.status_code, 200)
        self.assertContains(resp_aluno, 'id="secao-meu-painel"')
        self.assertContains(resp_aluno, 'id="secao-turmas"')
        self.assertContains(resp_aluno, 'id="secao-duvidas"')
        self.assertNotContains(resp_aluno, 'id="novaTurma"')
        self.assertNotContains(resp_aluno, 'Administração do sistema')

        desempenho = self.client.get("/api/meu-desempenho/")
        self.assertEqual(desempenho.status_code, status.HTTP_200_OK)
        self.assertTrue(desempenho.data["vinculado"])
        self.assertEqual(desempenho.data["estudante"]["matricula"], self.estudante.matricula)

        # 2. Visão Professor (staff, não superuser)
        prof = User.objects.create_user(username="prof_ui", password="123", is_staff=True)
        web.force_login(prof)
        resp_prof = web.get("/")
        self.assertEqual(resp_prof.status_code, 200)
        self.assertContains(resp_prof, 'id="secao-avisos"')
        self.assertContains(resp_prof, 'id="novaTurma"')
        self.assertContains(resp_prof, 'id="riscoWhatsapp"')
        self.assertNotContains(resp_prof, 'id="graficoCorrelacao"')
        self.assertNotContains(resp_prof, 'href="/admin/"')

        # 3. Visão Administrador (superuser)
        admin_u = User.objects.create_superuser(username="admin_ui", email="adm@simpa.local", password="123")
        web.force_login(admin_u)
        resp_adm = web.get("/")
        self.assertEqual(resp_adm.status_code, 200)
        self.assertContains(resp_adm, 'href="/admin/"')
        self.assertContains(resp_adm, 'simpa/extras.js')


class ForumEAvisosDoPrototipoTestCase(TestCase):
    """Fórum (apoiar, pode_gerenciar, excluir) e Avisos (concluir/pendente) das telas do Figma."""

    def setUp(self):
        self.aluno = User.objects.create_user(username="ana", password="123", first_name="Ana")
        self.outro = User.objects.create_user(username="bruno", password="123")
        self.prof = User.objects.create_user(username="prof", password="123", is_staff=True)
        self.c_aluno, self.c_outro, self.c_prof = APIClient(), APIClient(), APIClient()
        self.c_aluno.force_authenticate(self.aluno)
        self.c_outro.force_authenticate(self.outro)
        self.c_prof.force_authenticate(self.prof)
        self.duvida = TopicoDuvida.objects.create(titulo="Dúvida sobre a atividade", conteudo="Quais questões?", autor=self.aluno)

    def test_apoiar_e_retirar_apoio(self):
        url = f"/api/comunidade/duvidas/{self.duvida.id}/apoiar/"
        r = self.c_outro.post(url, {}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.data["apoiei"], r.data["total_apoios"]), (True, 1))
        lista = self.c_outro.get("/api/comunidade/duvidas/").data
        item = (lista["results"] if isinstance(lista, dict) else lista)[0]
        self.assertTrue(item["apoiei"])
        self.assertEqual(item["total_apoios"], 1)
        self.assertFalse(item["pode_gerenciar"])
        r = self.c_outro.post(url, {}, format="json")
        self.assertEqual((r.data["apoiei"], r.data["total_apoios"]), (False, 0))

    def test_pode_gerenciar_e_excluir(self):
        detalhe = f"/api/comunidade/duvidas/{self.duvida.id}/"
        self.assertTrue(self.c_aluno.get(detalhe).data["pode_gerenciar"])
        self.assertTrue(self.c_prof.get(detalhe).data["pode_gerenciar"])
        self.assertEqual(self.c_outro.delete(detalhe).status_code, 403)
        self.assertEqual(self.c_aluno.delete(detalhe).status_code, 204)
        self.assertFalse(TopicoDuvida.objects.filter(pk=self.duvida.id).exists())

    def test_aviso_concluido_e_pendente(self):
        log = LogNotificacaoWhatsApp.objects.create(destinatario_nome="Ana", destinatario_telefone="62999990000", mensagem="Olá!")
        url = f"/api/comunidade/whatsapp/{log.id}/status/"
        self.assertEqual(self.c_aluno.post(url, {"concluido": True}, format="json").status_code, 403)
        r = self.c_prof.post(url, {"concluido": True}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["status_envio"], "CONCLUIDO_MANUAL")
        r = self.c_prof.post(url, {"concluido": False}, format="json")
        self.assertEqual(r.data["status_envio"], "PENDENTE_CONEXAO")
        log.status_envio = "ENVIADO"
        log.save()
        self.assertEqual(self.c_prof.post(url, {"concluido": False}, format="json").status_code, 400)

    def test_aviso_traz_ra_do_aluno(self):
        e = Estudante.objects.create(nome="Ana Clara", matricula="2020001", email="ana@x.com", curso="Engenharia Civil")
        LogNotificacaoWhatsApp.objects.create(destinatario_nome="Ana Clara", destinatario_telefone="62999990000", mensagem="Olá!", estudante=e)
        log = self.c_prof.get("/api/comunidade/whatsapp/").data["logs_recentes"][0]
        self.assertEqual((log["estudante_matricula"], log["estudante_curso"]), ("2020001", "Engenharia Civil"))

    def test_menus_do_social_no_painel(self):
        self.client.force_login(self.prof)
        r = self.client.get("/dashboard/")
        html = r.content.decode()
        painel_social = html[html.index('data-nav="social"'):html.index('data-nav="atlas"')]
        for item in ('href="#duvidas"', 'href="#turmas"', 'href="#avisos"', "Fórum", "Criar comunidade"):
            self.assertIn(item, painel_social)
        # Cartão da comunidade sem banner nem Instagram/WhatsApp; Editar comunidade com "Gerenciar membros"
        self.assertNotIn('id="comunidadeBanner"', html)
        self.assertNotIn('id="redeInstagram"', html)
        self.assertNotIn('name="instagram"', html)
        self.assertIn('id="gerenciarMembros"', html)
        self.assertIn('id="buscaGerenciar"', html)
        self.assertIn('id="modalGerenciarMembros"', html)  # "Ver tudo"
        # Novo aviso e Nova turma no layout do protótipo
        aviso = html[html.index('id="modalWhatsapp"'):html.index('id="modalTurma"')]
        for item in ("Aluno (opcional)", "Curso (opcional)", 'id="waCursoSelect"', ">Telefone<", ">Registrar<", ">Cancelar<"):
            self.assertIn(item, aviso)
        self.assertNotIn('id="waTurmaSelect"', aviso)
        turma = html[html.index('id="modalTurma"'):html.index('id="modalLocal"')]
        for item in ('id="turmaCursoSelect"', ">Disciplina<", ">Código<", ">Mentores<", ">Local<", ">Horário<", ">WhatsApp<", ">Registrar<"):
            self.assertIn(item, turma)
        for removido in ('name="periodo"', 'name="carga_horaria"', 'name="dia_semana"'):
            self.assertNotIn(removido, turma)
        self.assertIn('name="descricao" maxlength="255" autocomplete="off" placeholder="Insira uma descrição para a comunidade"', html)
        # "Explorar comunidades" (Social) e "Novo local" (Turmas) saíram do sistema
        self.assertNotIn("Explorar comunidades", html)
        self.assertNotIn('id="novoLocal"', html)
        self.assertIn('id="novaTurma"', html)
        painel_inicio = html[html.index('data-nav="inicio"'):html.index('data-nav="social"')]
        self.assertNotIn('href="#avisos"', painel_inicio)
        self.client.force_login(self.aluno)
        html = self.client.get("/dashboard/").content.decode()
        self.assertNotIn('href="#avisos"', html)


class PerfilDoPrototipoTestCase(TestCase):
    """Protótipo "Perfil": menu do perfil, modal "Perfil e preferências" e foto enviada pelo usuário."""

    PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64

    def setUp(self):
        self.midia = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.midia, True)
        ajuste = override_settings(MEDIA_ROOT=self.midia)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        self.prof = User.objects.create_user(username="geovanidias", password="123", first_name="Geovani", last_name="Dias", is_staff=True)
        self.admin = User.objects.create_superuser(username="root", password="123", email="root@x.com")
        self.api = APIClient()
        self.api.force_authenticate(self.prof)

    def test_menu_do_perfil(self):
        self.client.force_login(self.prof)
        html = self.client.get("/dashboard/").content.decode()
        menu = html[html.index('id="menuPerfil"'):html.index("</header>")]
        for item in ("Geovani Dias", "Professor", ">Perfil<", "Encerrar sessão"):
            self.assertIn(item, menu)
        self.assertNotIn(">Administração<", menu)
        self.assertNotIn('class="perigo"', menu)
        self.client.force_login(self.admin)
        menu = self.client.get("/dashboard/").content.decode()
        self.assertIn(">Administração<", menu[menu.index('id="menuPerfil"'):menu.index("</header>")])

    def test_modo_claro(self):
        """Modo claro: opção no menu do perfil, tema salvo aplicado antes da pintura e tokens claros no CSS."""
        self.client.force_login(self.prof)
        html = self.client.get("/dashboard/").content.decode()
        menu = html[html.index('id="menuPerfil"'):html.index("</header>")]
        self.assertIn('id="alternarTema"', menu)
        self.assertIn("Modo claro", menu)
        self.assertIn("icons/modo-claro.svg", menu)
        self.assertIn("icons/modo-escuro.svg", menu)
        cabeca = html[:html.index("</head>")]
        self.assertIn('localStorage.getItem("simpa-tema")', cabeca)
        self.assertIn("data-animado-claro", html)
        base = settings.BASE_DIR.parent / "app" / "static" / "simpa"
        css = (base / "painel.css").read_text(encoding="utf-8")
        self.assertIn('html[data-tema="claro"]', css)
        for icone in ("modo-claro.svg", "modo-escuro.svg"):
            self.assertTrue((base / "icons" / icone).exists())

    def test_modal_perfil_e_preferencias(self):
        self.client.force_login(self.prof)
        html = self.client.get("/dashboard/").content.decode()
        modal = html[html.index('id="modalPerfil"'):html.index('id="dica"')]
        for item in ("Perfil e preferências", "@geovanidias", 'name="biografia"', 'name="instituicao"', 'name="cidade"',
                     'name="uf"', 'name="telefone"', "Receber alertas acadêmicos via WhatsApp", ">Salvar<", ">Cancelar<"):
            self.assertIn(item, modal)
        self.assertNotIn('name="avatar_url"', modal)

    def test_instituicao_e_uf(self):
        p = self.api.get("/api/perfil/").data
        self.assertEqual((p["instituicao"], p["cidade"], p["uf"]), ("Universidade Evangélica de Goiás", "Anápolis", "GO"))
        r = self.api.put("/api/perfil/", {"instituicao": "UniEVANGÉLICA", "uf": "sp"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.data["instituicao"], r.data["uf"]), ("UniEVANGÉLICA", "SP"))
        r = self.api.put("/api/perfil/", {"uf": "XX"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("uf", r.data)

    def _enviar(self, conteudo, nome="foto.png"):
        from django.core.files.uploadedfile import SimpleUploadedFile
        return self.api.post("/api/perfil/avatar/", {"arquivo": SimpleUploadedFile(nome, conteudo)}, format="multipart")

    def test_foto_de_perfil(self):
        import os
        r = self._enviar(self.PNG)
        self.assertEqual(r.status_code, 200)
        url = r.data["avatar_url"]
        self.assertTrue(url.startswith("/media/avatares/u%d-" % self.prof.pk) and url.endswith(".png"))
        arquivo = os.path.join(self.midia, url[len("/media/"):])
        self.assertTrue(os.path.exists(arquivo))
        # Trocar a foto apaga a anterior; o nome enviado nunca chega ao disco
        r = self._enviar(b"\xff\xd8\xff\xe0" + b"\x00" * 64, nome="../../x.jpg")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(os.path.exists(arquivo))
        self.assertTrue(r.data["avatar_url"].endswith(".jpg"))
        self.assertNotIn("..", r.data["avatar_url"])
        # Remover volta para as iniciais
        r = self.api.delete("/api/perfil/avatar/")
        self.assertEqual(r.data["avatar_url"], "")
        self.assertEqual(os.listdir(os.path.join(self.midia, "avatares")), [])

    def test_foto_invalida(self):
        self.assertEqual(self._enviar(b"<svg onload=alert(1)>", nome="x.png").status_code, 400)
        self.assertEqual(self._enviar(self.PNG + b"\x00" * (2 * 1024 * 1024)).status_code, 400)
        self.assertEqual(self.api.post("/api/perfil/avatar/", {}, format="multipart").status_code, 400)
        self.assertIn(APIClient().post("/api/perfil/avatar/").status_code, (401, 403))


class LoginComLogoCromadaTestCase(TestCase):
    def test_login_tem_logo_cromada_e_fundo_liso(self):
        html = self.client.get("/login/").content.decode()
        self.assertIn('class="logo-cromada"', html)
        self.assertIn("simpa/logo-cromada.js", html)
        self.assertNotIn("fundoGradiente", html)
        self.assertIn("Faça login", html)
