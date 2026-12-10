from django.test import TestCase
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
    # IE03 — Integração WhatsApp (Conformidade com API Oficial Meta)
    # -----------------------------------------------------------------------
    def test_whatsapp_status_e_notificacao_risco(self):
        """IE03 — Auditoria e envio de alerta com documentação de dependência externa e grupos."""
        # Aluno não pode acessar/disparar WhatsApp em massa (RBAC 403)
        self.assertEqual(self.client.get("/api/comunidade/whatsapp/").status_code, status.HTTP_403_FORBIDDEN)

        # 1. Consulta de status e conformidade oficial de grupos (como professor/equipe)
        res_status = self.client_prof.get("/api/comunidade/whatsapp/")
        self.assertEqual(res_status.status_code, status.HTTP_200_OK)
        self.assertIn("politica_meta_grupos", res_status.data)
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
        self.assertEqual(res_envio.data["status"], "PENDENTE_AUTORIZACAO_API")
        self.assertTrue(len(res_envio.data["dependencias_externas"]) > 0)

        # 3. Validar registro de log no banco
        log = LogNotificacaoWhatsApp.objects.filter(estudante=self.estudante).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.status_envio, "PENDENTE_AUTORIZACAO_API")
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
        self.assertNotContains(resp_prof, 'Administração do sistema')

        # 3. Visão Administrador (superuser)
        admin_u = User.objects.create_superuser(username="admin_ui", email="adm@simpa.local", password="123")
        web.force_login(admin_u)
        resp_adm = web.get("/")
        self.assertEqual(resp_adm.status_code, 200)
        self.assertContains(resp_adm, 'Administração do sistema')
        self.assertContains(resp_adm, 'simpa/extras.js')
