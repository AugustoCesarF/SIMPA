"""
IE03 — Cliente do WAHA (WhatsApp HTTP API), https://waha.devlike.pro/

O WAHA roda num contêiner Docker ao lado do SIMPA e mantém uma sessão do
WhatsApp Web conectada a um número da instituição (pareado pelo QR code).
O SIMPA conversa com ele por HTTP:

- GET  /api/sessions/{sessao}              status da sessão (STOPPED, STARTING, SCAN_QR_CODE, WORKING, FAILED)
- POST /api/sessions                       cria a sessão (com o webhook do SIMPA) e a inicia
- PUT  /api/sessions/{sessao}              atualiza a configuração (webhook)
- POST /api/sessions/{sessao}/start|restart|logout
- GET  /api/{sessao}/auth/qr               QR code para parear (base64 com Accept: application/json)
- POST /api/{sessao}/auth/request-code     código de pareamento pelo número de telefone
- GET  /api/contacts/check-exists          confirma se o número tem WhatsApp e devolve o chatId certo
- POST /api/sendText                       envia a mensagem de texto
- POST /api/startTyping | /api/stopTyping  "digitando..." antes do envio (recomendado contra bloqueios)

Toda chamada leva o cabeçalho X-Api-Key quando WAHA_API_KEY está definida.
Só usa a biblioteca padrão (urllib), como o resto do backend.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings

STATUS_CONECTADO = "WORKING"
STATUS_AGUARDANDO_QR = "SCAN_QR_CODE"

# Nomes do campo "ack" (message.ack) em ordem de progresso
ACKS = {-1: "ERROR", 0: "PENDING", 1: "SERVER", 2: "DEVICE", 3: "READ", 4: "PLAYED"}


class ErroWaha(Exception):
    """Falha ao falar com o WAHA, com uma mensagem pronta para mostrar na tela."""

    def __init__(self, mensagem, status=None):
        super().__init__(mensagem)
        self.status = status


def _cfg(nome, padrao=""):
    return str(getattr(settings, nome, padrao) or padrao).strip()


class ClienteWaha:
    def __init__(self, url=None, chave=None, sessao=None, timeout=None):
        self.url = (url if url is not None else _cfg("WAHA_URL")).rstrip("/")
        self.chave = chave if chave is not None else _cfg("WAHA_API_KEY")
        self.sessao_nome = sessao or _cfg("WAHA_SESSION", "default") or "default"
        self.timeout = timeout or float(getattr(settings, "WAHA_TIMEOUT", 15) or 15)

    @property
    def configurado(self) -> bool:
        return bool(self.url)

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------
    def _req(self, metodo, caminho, corpo=None, consulta=None, timeout=None):
        if not self.configurado:
            raise ErroWaha("O WAHA não está configurado: defina WAHA_URL no arquivo .env do SIMPA.")
        url = f"{self.url}{caminho}"
        if consulta:
            url += "?" + urllib.parse.urlencode(consulta)
        cabecalhos = {"Accept": "application/json"}
        dados = None
        if corpo is not None:
            dados = json.dumps(corpo).encode("utf-8")
            cabecalhos["Content-Type"] = "application/json"
        if self.chave:
            cabecalhos["X-Api-Key"] = self.chave
        req = urllib.request.Request(url, data=dados, headers=cabecalhos, method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                bruto = resp.read().decode("utf-8") or ""
        except urllib.error.HTTPError as e:
            detalhe = ""
            try:
                corpo_erro = json.loads(e.read().decode("utf-8") or "{}")
                detalhe = corpo_erro.get("message") or corpo_erro.get("error") or ""
                if isinstance(detalhe, list):
                    detalhe = "; ".join(map(str, detalhe))
            except Exception:  # noqa: BLE001 — corpo do erro é opcional
                pass
            if e.code == 401:
                raise ErroWaha("O WAHA recusou a chave: confira WAHA_API_KEY no .env do SIMPA.", 401)
            raise ErroWaha(f"O WAHA respondeu {e.code}{': ' + str(detalhe) if detalhe else ''}.", e.code)
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ErroWaha(
                f"Não foi possível falar com o WAHA em {self.url}. Verifique se o contêiner está rodando."
            )
        if not bruto.strip():
            return None
        try:
            return json.loads(bruto)
        except ValueError:
            return {"texto": bruto}

    # ------------------------------------------------------------------
    # Sessão
    # ------------------------------------------------------------------
    def sessao(self, timeout=None):
        """Dados da sessão ou None se ela ainda não existe no WAHA."""
        try:
            return self._req("GET", f"/api/sessions/{self.sessao_nome}", timeout=timeout)
        except ErroWaha as e:
            if e.status == 404:
                return None
            raise

    def _config(self, webhook_url="", hmac_chave=""):
        config = {}
        if webhook_url:
            gancho = {"url": webhook_url, "events": ["message.ack", "session.status"]}
            if hmac_chave:
                gancho["hmac"] = {"key": hmac_chave}
            config["webhooks"] = [gancho]
        return config

    def conectar(self, webhook_url="", hmac_chave=""):
        """Cria (ou atualiza) a sessão com o webhook do SIMPA e a inicia para gerar o QR code."""
        config = self._config(webhook_url, hmac_chave)
        atual = self.sessao()
        if atual is None:
            corpo = {"name": self.sessao_nome, "start": True}
            if config:
                corpo["config"] = config
            return self._req("POST", "/api/sessions", corpo)
        if config:
            self._req("PUT", f"/api/sessions/{self.sessao_nome}", {"name": self.sessao_nome, "config": config})
        status = (atual or {}).get("status")
        if status == "FAILED":
            return self._req("POST", f"/api/sessions/{self.sessao_nome}/restart")
        if status in ("STOPPED", None):
            return self._req("POST", f"/api/sessions/{self.sessao_nome}/start")
        return self.sessao()

    def desconectar(self):
        """Sai da conta do WhatsApp (o número deixa de enviar até ser pareado de novo)."""
        return self._req("POST", f"/api/sessions/{self.sessao_nome}/logout")

    def qr(self):
        """QR code atual em base64: {"mimetype": "image/png", "data": "..."}."""
        return self._req("GET", f"/api/{self.sessao_nome}/auth/qr", consulta={"format": "image"})

    def pedir_codigo(self, telefone):
        """Código de pareamento (ex.: ABCD-ABCD) para digitar no app, em vez do QR code."""
        return self._req("POST", f"/api/{self.sessao_nome}/auth/request-code", {"phoneNumber": telefone})

    # ------------------------------------------------------------------
    # Mensagens
    # ------------------------------------------------------------------
    def verificar_numero(self, telefone):
        """{"numberExists": bool, "chatId": "...", ...}"""
        return self._req("GET", "/api/contacts/check-exists",
                         consulta={"phone": telefone, "session": self.sessao_nome}) or {}

    def _digitando(self, chat_id, segundos):
        if segundos <= 0:
            return
        try:
            self._req("POST", "/api/startTyping", {"session": self.sessao_nome, "chatId": chat_id})
            time.sleep(segundos)
            self._req("POST", "/api/stopTyping", {"session": self.sessao_nome, "chatId": chat_id})
        except ErroWaha:
            pass  # o "digitando..." é só cortesia: não impede o envio

    def enviar_texto(self, chat_id, texto):
        """Envia o texto e devolve (id da mensagem, resposta do WAHA)."""
        self._digitando(chat_id, float(getattr(settings, "WAHA_DIGITANDO_SEGUNDOS", 1.5) or 0))
        resposta = self._req("POST", "/api/sendText", {
            "session": self.sessao_nome,
            "chatId": chat_id,
            "text": texto,
            "linkPreview": False,
        }) or {}
        return id_mensagem(resposta), resposta


def id_mensagem(dados):
    """O id vem como texto ("true_5562...@c.us_3EB0...") ou, no WEBJS, como objeto com _serialized."""
    if not isinstance(dados, dict):
        return ""
    bruto = dados.get("id")
    if isinstance(bruto, dict):
        bruto = bruto.get("_serialized") or bruto.get("id") or ""
    if not bruto and isinstance(dados.get("key"), dict):
        bruto = dados["key"].get("id", "")
    return str(bruto or "")[:120]


def chave_mensagem(id_completo):
    """Parte final do id ("3EB0..."), igual entre o envio e o message.ack mesmo se o chatId mudar (@lid/@c.us)."""
    return str(id_completo or "").rsplit("_", 1)[-1]
