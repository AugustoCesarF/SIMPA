"""
IE03 — Avisos pelo WhatsApp com o WAHA (WhatsApp HTTP API).

Um servidor HTTP falso, no próprio teste, faz o papel do WAHA: responde às rotas
que o SIMPA usa e guarda as chamadas para conferir cabeçalhos e corpos.
"""
import hashlib
import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from estudantes.models import Estudante

from .models import LogNotificacaoWhatsApp
from .services import WhatsAppService
from .waha import ClienteWaha, chave_mensagem, id_mensagem

CHAVE = "chave-de-teste"
HMAC = "segredo-do-webhook"


class _FalsoWaha(BaseHTTPRequestHandler):
    estado = {}

    def log_message(self, *args):  # silencia o servidor nos testes
        pass

    def _responder(self, codigo, corpo=None):
        dados = json.dumps(corpo).encode() if corpo is not None else b""
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def _tratar(self, metodo):
        e = self.estado
        tamanho = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(tamanho) or b"null") if tamanho else None
        url = urlparse(self.path)
        e["chamadas"].append({"metodo": metodo, "caminho": url.path, "consulta": parse_qs(url.query),
                              "corpo": corpo, "chave": self.headers.get("X-Api-Key")})
        if self.headers.get("X-Api-Key") != CHAVE:
            return self._responder(401, {"message": "Unauthorized"})
        rota = (metodo, url.path)
        if rota == ("GET", "/api/sessions/default"):
            if e["sessao"] is None:
                return self._responder(404, {"message": "Session not found"})
            return self._responder(200, e["sessao"])
        if rota == ("POST", "/api/sessions"):
            e["sessao"] = {"name": corpo["name"], "status": "SCAN_QR_CODE", "config": corpo.get("config"), "me": None}
            return self._responder(201, e["sessao"])
        if rota == ("PUT", "/api/sessions/default"):
            e["sessao"]["config"] = corpo.get("config")
            return self._responder(200, e["sessao"])
        if rota == ("POST", "/api/sessions/default/start"):
            e["sessao"]["status"] = "SCAN_QR_CODE"
            return self._responder(201, e["sessao"])
        if rota == ("POST", "/api/sessions/default/logout"):
            e["sessao"].update(status="SCAN_QR_CODE", me=None)
            return self._responder(201, {})
        if rota == ("GET", "/api/default/auth/qr"):
            return self._responder(200, {"mimetype": "image/png", "data": "aW1hZ2Vt"})
        if rota == ("POST", "/api/default/auth/request-code"):
            return self._responder(201, {"code": "ABCD-EFGH"})
        if rota == ("GET", "/api/contacts/check-exists"):
            fone = parse_qs(url.query)["phone"][0]
            existe = fone not in e["sem_whatsapp"]
            return self._responder(200, {"numberExists": existe, "chatId": f"{fone[:4]}{fone[5:]}@c.us" if existe else None})
        if rota in (("POST", "/api/startTyping"), ("POST", "/api/stopTyping")):
            return self._responder(201, {})
        if rota == ("POST", "/api/sendText"):
            if e.get("falhar_envio"):
                return self._responder(500, {"message": "Session is not ready"})
            return self._responder(201, {"id": f"true_{corpo['chatId']}_3EB0ABC{len(e['chamadas'])}", "body": corpo["text"]})
        return self._responder(404, {"message": "not found"})

    def do_GET(self):
        self._tratar("GET")

    def do_POST(self):
        self._tratar("POST")

    def do_PUT(self):
        self._tratar("PUT")


class FalsoWahaMixin:
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), _FalsoWaha)
        cls.url_waha = f"http://127.0.0.1:{cls.servidor.server_address[1]}"
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        _FalsoWaha.estado = {
            "chamadas": [],
            "sem_whatsapp": set(),
            "sessao": {"name": "default", "status": "WORKING", "me": {"id": "5562900000000@c.us", "pushName": "SIMPA"}},
        }
        self.waha = _FalsoWaha.estado
        self.config = override_settings(
            WAHA_URL=self.url_waha, WAHA_API_KEY=CHAVE, WAHA_SESSION="default", WAHA_DIGITANDO_SEGUNDOS=0,
            WAHA_WEBHOOK_URL="http://host.docker.internal:8000/api/comunidade/whatsapp/webhook/",
            WAHA_WEBHOOK_HMAC_KEY=HMAC, WAHA_TIMEOUT=5,
        )
        self.config.enable()
        self.addCleanup(self.config.disable)

    def chamadas(self, metodo, caminho):
        return [c for c in self.waha["chamadas"] if c["metodo"] == metodo and c["caminho"] == caminho]


class AvisosPeloWahaTests(FalsoWahaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser("admin_wa", "admin@x.com", "senha-teste-123")
        self.prof = User.objects.create_user("prof_wa", "prof@x.com", "senha-teste-123", is_staff=True)
        self.aluno = User.objects.create_user("aluno_wa", "aluno@x.com", "senha-teste-123")
        self.c_admin, self.c_prof, self.c_aluno = APIClient(), APIClient(), APIClient()
        self.c_admin.force_authenticate(self.admin)
        self.c_prof.force_authenticate(self.prof)
        self.c_aluno.force_authenticate(self.aluno)
        self.estudante = Estudante.objects.create(nome="João Cardoso", matricula="AES0084", email="joao@x.com",
                                                  curso="Inteligência Artificial", telefone="(62) 99184-2710")

    def enviar(self, **extra):
        corpo = {"destinatario_nome": "João Cardoso", "destinatario_telefone": "(62) 99184-2710",
                 "mensagem": "Oi, João! Podemos conversar sobre a sua frequência?", **extra}
        return self.c_prof.post("/api/comunidade/whatsapp/", corpo, format="json")

    def test_envia_pelo_waha_com_chave_e_chat_id_verificado(self):
        r = self.enviar(aluno_id=self.estudante.id)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["sucesso"])
        self.assertEqual(r.data["status"], "ENVIADO")
        # Verifica o número antes e usa o chatId devolvido pelo WAHA
        verif = self.chamadas("GET", "/api/contacts/check-exists")[0]
        self.assertEqual(verif["consulta"]["phone"], ["5562991842710"])
        envio = self.chamadas("POST", "/api/sendText")[0]
        self.assertEqual(envio["corpo"]["chatId"], "556291842710@c.us")
        self.assertEqual(envio["corpo"]["session"], "default")
        self.assertIn("frequência", envio["corpo"]["text"])
        self.assertTrue(all(c["chave"] == CHAVE for c in self.waha["chamadas"]))
        log = LogNotificacaoWhatsApp.objects.get(pk=r.data["log_id"])
        self.assertEqual((log.status_envio, log.provedor, log.entrega), ("ENVIADO", "WAHA", "SERVER"))
        self.assertTrue(log.meta_message_id.startswith("true_556291842710@c.us_3EB0ABC"))
        self.assertEqual(log.estudante, self.estudante)

    def test_sessao_desconectada_deixa_pendente_e_reenvia_depois(self):
        self.waha["sessao"]["status"] = "SCAN_QR_CODE"
        r = self.enviar()
        self.assertEqual((r.status_code, r.data["status"]), (200, "PENDENTE_CONEXAO"))
        self.assertIn("link_acionamento_direto", r.data)
        self.assertFalse(self.chamadas("POST", "/api/sendText"))
        # Depois de conectar, o botão Enviar reenvia o mesmo aviso
        self.waha["sessao"]["status"] = "WORKING"
        url = f"/api/comunidade/whatsapp/{r.data['log_id']}/enviar/"
        self.assertEqual(self.c_aluno.post(url).status_code, 403)
        r2 = self.c_prof.post(url)
        self.assertEqual(r2.data["status"], "ENVIADO")
        self.assertEqual(r2.data["aviso"]["status_envio"], "ENVIADO")
        self.assertEqual(LogNotificacaoWhatsApp.objects.count(), 1)
        self.assertEqual(self.c_prof.post(url).status_code, 400)

    def test_numero_sem_whatsapp_e_falha_do_waha_viram_erro(self):
        self.waha["sem_whatsapp"].add("5562991842710")
        r = self.enviar()
        self.assertEqual((r.data["status"], r.data["sucesso"]), ("ERRO_API", False))
        self.assertIn("não tem WhatsApp", r.data["mensagem"])
        self.waha["sem_whatsapp"].clear()
        self.waha["falhar_envio"] = True
        r = self.enviar()
        self.assertEqual(r.data["status"], "ERRO_API")
        self.assertIn("Session is not ready", r.data["erro"])
        self.assertEqual(LogNotificacaoWhatsApp.objects.filter(status_envio="ERRO_API").count(), 2)

    def test_waha_fora_do_ar_e_chave_errada(self):
        with override_settings(WAHA_URL="http://127.0.0.1:9"):
            r = self.enviar()
        self.assertEqual(r.data["status"], "ERRO_API")
        self.assertIn("Verifique se o contêiner está rodando", r.data["erro"])
        with override_settings(WAHA_API_KEY="outra"):
            estado = self.c_prof.get("/api/comunidade/whatsapp/conexao/").data
        self.assertEqual(estado["status"], "INDISPONIVEL")
        self.assertIn("WAHA_API_KEY", estado["erro"])

    def test_telefone_sem_ddd_e_recusado(self):
        r = self.enviar(destinatario_telefone="99184-2710")
        self.assertEqual(r.status_code, 400)
        self.assertIn("destinatario_telefone", r.data)

    def test_estado_da_conexao(self):
        self.assertEqual(self.c_aluno.get("/api/comunidade/whatsapp/conexao/").status_code, 403)
        d = self.c_prof.get("/api/comunidade/whatsapp/conexao/").data
        self.assertEqual((d["status"], d["conectado"], d["numero"], d["nome"]), ("WORKING", True, "5562900000000", "SIMPA"))
        self.assertFalse(d["pode_gerenciar"])
        self.assertTrue(self.c_admin.get("/api/comunidade/whatsapp/conexao/").data["pode_gerenciar"])
        with override_settings(WAHA_URL=""):
            d = self.c_prof.get("/api/comunidade/whatsapp/conexao/").data
        self.assertEqual((d["configurado"], d["status"]), (False, "NAO_CONFIGURADO"))

    def test_conectar_cria_sessao_com_webhook_e_mostra_qr(self):
        self.waha["sessao"] = None
        self.assertEqual(self.c_prof.post("/api/comunidade/whatsapp/conexao/", {"acao": "conectar"}, format="json").status_code, 403)
        r = self.c_admin.post("/api/comunidade/whatsapp/conexao/", {"acao": "conectar"}, format="json")
        self.assertEqual((r.status_code, r.data["status"]), (200, "SCAN_QR_CODE"))
        criada = self.chamadas("POST", "/api/sessions")[0]["corpo"]
        self.assertEqual((criada["name"], criada["start"]), ("default", True))
        gancho = criada["config"]["webhooks"][0]
        self.assertEqual(gancho["url"], "http://host.docker.internal:8000/api/comunidade/whatsapp/webhook/")
        self.assertEqual(set(gancho["events"]), {"message.ack", "session.status"})
        self.assertEqual(gancho["hmac"], {"key": HMAC})
        qr = self.c_admin.get("/api/comunidade/whatsapp/conexao/qr/")
        self.assertEqual((qr.status_code, qr.data["mimetype"], qr.data["data"]), (200, "image/png", "aW1hZ2Vt"))
        self.assertEqual(self.c_prof.get("/api/comunidade/whatsapp/conexao/qr/").status_code, 403)
        # Sessão existente parada: atualiza o webhook e inicia
        self.waha["sessao"]["status"] = "STOPPED"
        self.c_admin.post("/api/comunidade/whatsapp/conexao/", {"acao": "conectar"}, format="json")
        self.assertTrue(self.chamadas("PUT", "/api/sessions/default"))
        self.assertTrue(self.chamadas("POST", "/api/sessions/default/start"))

    def test_qr_so_quando_aguardando_leitura_e_codigo_de_pareamento(self):
        self.assertEqual(self.c_admin.get("/api/comunidade/whatsapp/conexao/qr/").status_code, 409)
        r = self.c_admin.post("/api/comunidade/whatsapp/conexao/", {"acao": "codigo", "telefone": "(62) 99184-2710"}, format="json")
        self.assertEqual(r.data["codigo"], "ABCD-EFGH")
        self.assertEqual(self.chamadas("POST", "/api/default/auth/request-code")[0]["corpo"], {"phoneNumber": "5562991842710"})
        self.assertEqual(self.c_admin.post("/api/comunidade/whatsapp/conexao/", {"acao": "codigo", "telefone": "123"}, format="json").status_code, 400)
        r = self.c_admin.post("/api/comunidade/whatsapp/conexao/", {"acao": "desconectar"}, format="json")
        self.assertEqual((r.data["status"], r.data["conectado"]), ("SCAN_QR_CODE", False))
        self.assertEqual(self.c_admin.post("/api/comunidade/whatsapp/conexao/", {"acao": "x"}, format="json").status_code, 400)


class ExcluirAvisosTests(TestCase):
    def setUp(self):
        self.prof = User.objects.create_user("prof_ex", "p@x.com", "senha-teste-123", is_staff=True)
        self.aluno = User.objects.create_user("aluno_ex", "a@x.com", "senha-teste-123")
        self.c_prof, self.c_aluno = APIClient(), APIClient()
        self.c_prof.force_authenticate(self.prof)
        self.c_aluno.force_authenticate(self.aluno)
        self.logs = [LogNotificacaoWhatsApp.objects.create(destinatario_nome=f"Aluno {i}", destinatario_telefone="5562999990000",
                                                           mensagem="Olá!") for i in range(4)]

    def test_exclui_um_aviso(self):
        url = f"/api/comunidade/whatsapp/{self.logs[0].id}/"
        self.assertEqual(self.c_aluno.delete(url).status_code, 403)
        self.assertEqual(self.c_prof.delete(url).status_code, 204)
        self.assertEqual(self.c_prof.delete(url).status_code, 404)
        self.assertEqual(LogNotificacaoWhatsApp.objects.count(), 3)

    def test_exclui_os_selecionados(self):
        url = "/api/comunidade/whatsapp/excluir/"
        ids = [self.logs[1].id, self.logs[2].id]
        self.assertEqual(self.c_aluno.post(url, {"ids": ids}, format="json").status_code, 403)
        self.assertEqual(self.c_prof.post(url, {"ids": "x"}, format="json").status_code, 400)
        r = self.c_prof.post(url, {"ids": ids}, format="json")
        self.assertEqual(r.data["excluidos"], 2)
        self.assertEqual(set(LogNotificacaoWhatsApp.objects.values_list("id", flat=True)), {self.logs[0].id, self.logs[3].id})


class WebhookDoWahaTests(FalsoWahaMixin, TestCase):
    URL = "/api/comunidade/whatsapp/webhook/"

    def setUp(self):
        super().setUp()
        self.log = LogNotificacaoWhatsApp.objects.create(
            destinatario_nome="Ana", destinatario_telefone="5562999990000", mensagem="Olá!",
            status_envio="ENVIADO", provedor="WAHA", entrega="SERVER",
            meta_message_id="true_556299990000@c.us_3EB0F00D",
        )

    def postar(self, evento, chave=HMAC, assinatura=None):
        corpo = json.dumps(evento).encode()
        if assinatura is None:
            assinatura = hmac.new(chave.encode(), corpo, hashlib.sha512).hexdigest()
        return self.client.post(self.URL, data=corpo, content_type="application/json",
                                HTTP_X_WEBHOOK_HMAC=assinatura, HTTP_X_WEBHOOK_HMAC_ALGORITHM="sha512")

    def ack(self, ack, id_msg="true_556299990000@c.us_3EB0F00D"):
        return {"event": "message.ack", "session": "default",
                "payload": {"id": id_msg, "fromMe": True, "ack": ack, "ackName": {2: "DEVICE", 3: "READ"}.get(ack, "")}}

    def test_entregue_e_lido_sem_voltar_atras(self):
        self.assertEqual(self.postar(self.ack(2)).data["atualizados"], 1)
        self.log.refresh_from_db()
        self.assertEqual(self.log.entrega, "DEVICE")
        self.postar(self.ack(3))
        self.postar(self.ack(2))  # chega atrasado: não rebaixa o "lido"
        self.log.refresh_from_db()
        self.assertEqual(self.log.entrega, "READ")
        self.assertIsNotNone(self.log.entrega_em)

    def test_ack_casa_pelo_final_do_id_quando_o_chat_muda(self):
        r = self.postar(self.ack(2, "true_123456789@lid_3EB0F00D"))
        self.assertEqual(r.data["atualizados"], 1)

    def test_ack_de_erro_marca_o_aviso(self):
        self.postar({"event": "message.ack", "payload": {"id": self.log.meta_message_id, "fromMe": True, "ack": -1}})
        self.log.refresh_from_db()
        self.assertEqual((self.log.entrega, self.log.status_envio), ("ERROR", "ERRO_API"))

    def test_assinatura_obrigatoria(self):
        self.assertEqual(self.postar(self.ack(3), assinatura="").status_code, 403)
        self.assertEqual(self.postar(self.ack(3), chave="outra").status_code, 403)
        with override_settings(WAHA_WEBHOOK_HMAC_KEY=""):
            self.assertEqual(self.postar(self.ack(3)).status_code, 403)
        self.log.refresh_from_db()
        self.assertEqual(self.log.entrega, "SERVER")

    def test_outros_eventos_sao_aceitos_sem_mudar_nada(self):
        r = self.postar({"event": "session.status", "payload": {"status": "WORKING"}})
        self.assertEqual((r.status_code, r.data["atualizados"]), (200, 0))


class ClienteWahaTests(TestCase):
    def test_ids_das_mensagens(self):
        self.assertEqual(id_mensagem({"id": "true_1@c.us_AAA"}), "true_1@c.us_AAA")
        self.assertEqual(id_mensagem({"id": {"_serialized": "true_1@c.us_BBB", "id": "BBB"}}), "true_1@c.us_BBB")
        self.assertEqual(id_mensagem({"key": {"id": "CCC"}}), "CCC")
        self.assertEqual(chave_mensagem("true_1@c.us_AAA"), "AAA")

    @override_settings(WAHA_URL="")
    def test_sem_url_nao_configurado(self):
        self.assertFalse(ClienteWaha().configurado)
        self.assertFalse(WhatsAppService().is_configured())
