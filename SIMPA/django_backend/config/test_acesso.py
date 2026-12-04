from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings


class LoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.aluna = User.objects.create_user("carla", email="Carla@Exemplo.com", password="senha-forte-123", first_name="Carla")

    def setUp(self):
        cache.clear()

    def test_tela_de_login(self):
        r = self.client.get("/login/")
        self.assertContains(r, "Faça login")
        self.assertContains(r, "Lembre-se de mim")
        self.assertContains(r, "Esqueceu a sua senha?")
        self.assertContains(r, "Google")

    def test_entra_com_email_sem_diferenciar_maiusculas(self):
        r = self.client.post("/login/", {"email": "carla@exemplo.com", "senha": "senha-forte-123", "lembrar": "1"})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.aluna.id)
        self.assertFalse(self.client.session.get_expire_at_browser_close())

    def test_entra_com_usuario_e_sem_lembrar(self):
        r = self.client.post("/login/", {"email": "carla", "senha": "senha-forte-123"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_senha_errada(self):
        r = self.client.post("/login/", {"email": "carla@exemplo.com", "senha": "errada"})
        self.assertEqual(r.status_code, 401)
        self.assertContains(r, "E-mail ou senha incorretos.", status_code=401)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_bloqueia_depois_de_muitas_tentativas(self):
        for _ in range(8):
            self.client.post("/login/", {"email": "carla", "senha": "x"})
        r = self.client.post("/login/", {"email": "carla", "senha": "senha-forte-123"})
        self.assertEqual(r.status_code, 429)

    def test_next_seguro(self):
        r = self.client.post("/login/?next=/%23atlas", {"email": "carla", "senha": "senha-forte-123", "next": "/#atlas"})
        self.assertEqual(r["Location"], "/#atlas")
        self.client.logout()
        r = self.client.post("/login/", {"email": "carla", "senha": "senha-forte-123", "next": "https://malicioso.com/"})
        self.assertEqual(r["Location"], "/")

    def test_sair(self):
        self.client.force_login(self.aluna)
        self.assertEqual(self.client.get("/sair/").status_code, 405)
        r = self.client.post("/sair/")
        self.assertRedirects(r, "/login/", fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_menu_do_perfil_so_tem_sair(self):
        self.client.force_login(self.aluna)
        r = self.client.get("/")
        self.assertContains(r, 'action="/sair/"')
        self.assertNotContains(r, "Versão anterior do painel")
        self.assertNotContains(r, "Portal do aluno")
        self.assertNotContains(r, "Django Admin")

    def test_recuperar_senha_envia_email(self):
        r = self.client.post("/senha/esqueci/", {"email": "carla@exemplo.com"})
        self.assertRedirects(r, "/senha/enviada/", fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/senha/nova/", mail.outbox[0].body)

    @override_settings(GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="")
    def test_google_sem_configuracao(self):
        r = self.client.get("/login/google/", follow=True)
        self.assertContains(r, "ainda não foi configurado")

    @override_settings(GOOGLE_CLIENT_ID="cliente", GOOGLE_CLIENT_SECRET="segredo")
    def test_google_entra_com_conta_existente(self):
        r = self.client.get("/login/google/?next=/%23social")
        self.assertTrue(r["Location"].startswith("https://accounts.google.com/"))
        estado = self.client.session["google_oauth"]["estado"]
        with mock.patch("config.acesso._post_json", return_value={"access_token": "t"}), \
             mock.patch("config.acesso._get_json", return_value={"email": "carla@exemplo.com", "email_verified": True}):
            r = self.client.get(f"/login/google/retorno/?state={estado}&code=abc")
        self.assertEqual(r["Location"], "/#social")
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.aluna.id)

    @override_settings(GOOGLE_CLIENT_ID="cliente", GOOGLE_CLIENT_SECRET="segredo")
    def test_google_rejeita_estado_invalido_e_email_desconhecido(self):
        self.client.get("/login/google/")
        r = self.client.get("/login/google/retorno/?state=outro&code=abc", follow=True)
        self.assertContains(r, "Não foi possível entrar com o Google")
        self.client.get("/login/google/")
        estado = self.client.session["google_oauth"]["estado"]
        with mock.patch("config.acesso._post_json", return_value={"access_token": "t"}), \
             mock.patch("config.acesso._get_json", return_value={"email": "outra@x.com", "email_verified": True}):
            r = self.client.get(f"/login/google/retorno/?state={estado}&code=abc", follow=True)
        self.assertContains(r, "Nenhuma conta do SIMPA usa o e-mail outra@x.com")
        self.assertNotIn("_auth_user_id", self.client.session)
