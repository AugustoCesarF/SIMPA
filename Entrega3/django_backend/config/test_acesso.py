
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase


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
        self.assertNotContains(r, "Google")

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

    def test_sem_login_com_google(self):
        self.assertEqual(self.client.get("/login/google/").status_code, 404)
