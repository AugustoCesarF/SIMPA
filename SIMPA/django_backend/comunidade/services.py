import re
import urllib.parse

from django.conf import settings
from django.utils import timezone

from .models import LogNotificacaoWhatsApp
from .waha import ACKS, STATUS_CONECTADO, ClienteWaha, ErroWaha, chave_mensagem

# Status do aviso (LogNotificacaoWhatsApp.status_envio)
ENVIADO = "ENVIADO"                    # enviado pelo WAHA
PENDENTE = "PENDENTE_CONEXAO"          # registrado; WAHA desligado ou WhatsApp do SIMPA desconectado
ERRO = "ERRO_API"                      # o WAHA recusou (número sem WhatsApp, sessão caiu etc.)
CONCLUIDO_MANUAL = "CONCLUIDO_MANUAL"  # enviado à mão pelo link direto
# Valor antigo (integração com a Meta), tratado como pendente
PENDENTE_LEGADO = "PENDENTE_AUTORIZACAO_API"


class WhatsAppService:
    """
    IE03 — Avisos do SIMPA pelo WhatsApp, enviados pelo WAHA (WhatsApp HTTP API).

    O WAHA mantém o WhatsApp Web de um número da instituição conectado num contêiner
    Docker; o SIMPA chama a API dele para enviar cada aviso e recebe pelo webhook as
    confirmações de entrega e leitura (message.ack). Sem o WAHA configurado ou com o
    número desconectado, o aviso fica registrado como pendente e pode ser enviado pelo
    link direto (https://api.whatsapp.com/send) ou reenviado depois pelo próprio SIMPA.
    """

    provedor = "WAHA"

    def __init__(self, cliente=None):
        self.waha = cliente or ClienteWaha()

    def is_configured(self) -> bool:
        return self.waha.configurado

    # ------------------------------------------------------------------
    # Conexão
    # ------------------------------------------------------------------
    def estado_conexao(self, timeout=4) -> dict:
        """Resumo da sessão do WAHA para a tela de Avisos."""
        estado = {
            "provedor": "WAHA (WhatsApp HTTP API)",
            "configurado": self.is_configured(),
            "sessao": self.waha.sessao_nome,
            "status": "NAO_CONFIGURADO",
            "conectado": False,
            "numero": "",
            "nome": "",
            "erro": "",
            "webhook": bool(getattr(settings, "WAHA_WEBHOOK_URL", "")),
        }
        if not estado["configurado"]:
            return estado
        try:
            sessao = self.waha.sessao(timeout=timeout)
        except ErroWaha as e:
            estado.update(status="INDISPONIVEL", erro=str(e))
            return estado
        if sessao is None:
            estado["status"] = "SEM_SESSAO"
            return estado
        me = sessao.get("me") or {}
        estado.update(
            status=sessao.get("status") or "STOPPED",
            conectado=sessao.get("status") == STATUS_CONECTADO,
            numero=str(me.get("id") or "").split("@")[0],
            nome=me.get("pushName") or "",
        )
        return estado

    def conectar(self):
        hmac_chave = str(getattr(settings, "WAHA_WEBHOOK_HMAC_KEY", "") or "")
        self.waha.conectar(str(getattr(settings, "WAHA_WEBHOOK_URL", "") or ""), hmac_chave)

    # ------------------------------------------------------------------
    # Telefone e link direto
    # ------------------------------------------------------------------
    def sanitizar_telefone(self, telefone: str) -> str:
        """Limpa caracteres especiais e garante o formato internacional DDI + DDD + Número."""
        numeros = re.sub(r"\D", "", str(telefone))
        if len(numeros) in (10, 11) and not numeros.startswith("55"):
            numeros = "55" + numeros
        return numeros

    def gerar_link_compartilhamento(self, telefone: str, mensagem: str) -> str:
        """Link que abre a conversa no WhatsApp Web ou no app, com a mensagem pronta."""
        tel_limpo = self.sanitizar_telefone(telefone)
        msg_enc = urllib.parse.quote(mensagem)
        return f"https://api.whatsapp.com/send?phone={tel_limpo}&text={msg_enc}"

    # ------------------------------------------------------------------
    # Envio
    # ------------------------------------------------------------------
    def enviar_notificacao_risco(
        self,
        destinatario_nome: str,
        destinatario_telefone: str,
        aluno=None,
        turma=None,
        motivo_risco: str = "",
        recomendacao: str = "",
        mensagem_personalizada: str = "",
        tipo_notificacao: str = "ALERTA_RISCO",
    ) -> dict:
        """Registra o aviso no SIMPA e tenta enviá-lo pelo WAHA."""
        tel_limpo = self.sanitizar_telefone(destinatario_telefone)
        msg_custom = str(mensagem_personalizada or "").strip()
        mensagem = msg_custom or (
            f"Olá, {destinatario_nome}! Aqui é do acompanhamento acadêmico SIMPA da UniEVANGÉLICA. "
            f"Identificamos um ponto de atenção no seu semestre: {motivo_risco or 'Desempenho acadêmico'}. "
            f"Recomendação: {recomendacao or 'Procure a tutoria ou o plantão de monitoria para agendar apoio individualizado.'}"
        )
        log = LogNotificacaoWhatsApp(
            destinatario_nome=destinatario_nome,
            destinatario_telefone=tel_limpo,
            estudante=aluno,
            turma=turma,
            tipo_notificacao=(tipo_notificacao or "ALERTA_RISCO")[:60],
            mensagem=mensagem,
            template_utilizado="simpa_aviso_academico" if msg_custom else "simpa_alerta_academico",
            provedor=self.provedor,
        )
        return self.enviar_log(log)

    def enviar_log(self, log) -> dict:
        """Envia (ou reenvia) um aviso registrado e devolve o resultado para a tela."""
        log.provedor = self.provedor
        link_direto = self.gerar_link_compartilhamento(log.destinatario_telefone, log.mensagem)
        base = {
            "destinatario": log.destinatario_nome,
            "telefone": log.destinatario_telefone,
            "link_acionamento_direto": link_direto,
        }

        def concluir(status, sucesso, mensagem, resposta="", **extra):
            log.status_envio = status
            log.resposta_api = str(resposta or mensagem)[:4000]
            log.save()
            return {"sucesso": sucesso, "status": status, "mensagem": mensagem, "log_id": log.id, **base, **extra}

        if not self.is_configured():
            return concluir(
                PENDENTE, True,
                "Aviso registrado no SIMPA. O envio automático usa o WAHA (defina WAHA_URL no .env); "
                "por enquanto, abra a conversa pelo link direto.",
            )
        try:
            sessao = self.waha.sessao()
            status_sessao = (sessao or {}).get("status") or "SEM_SESSAO"
            if status_sessao != STATUS_CONECTADO:
                return concluir(
                    PENDENTE, True,
                    "Aviso registrado no SIMPA. O WhatsApp do SIMPA não está conectado: conecte o número "
                    "em Avisos → WhatsApp e reenvie, ou abra a conversa pelo link direto.",
                    f"Sessão {self.waha.sessao_nome} no WAHA: {status_sessao}",
                )
            verificacao = self.waha.verificar_numero(log.destinatario_telefone)
            if not verificacao.get("numberExists"):
                return concluir(
                    ERRO, False,
                    f"O número {log.destinatario_telefone} não tem WhatsApp. Confira o telefone e reenvie.",
                    verificacao,
                    erro="Número sem WhatsApp.",
                )
            # Para números do Brasil, o WAHA pede o chatId devolvido pela verificação (com ou sem o 9)
            chat_id = verificacao.get("chatId") or f"{log.destinatario_telefone}@c.us"
            id_msg, resposta = self.waha.enviar_texto(chat_id, log.mensagem)
        except ErroWaha as e:
            return concluir(ERRO, False, f"O aviso foi registrado, mas não foi enviado. {e}", str(e), erro=str(e))

        log.meta_message_id = id_msg
        log.entrega = "SERVER"
        log.entrega_em = timezone.now()
        return concluir(ENVIADO, True, "O aluno recebe o aviso no WhatsApp; entregue e lido aparecem na tabela de avisos.",
                        resposta, mensagem_id=id_msg)

    # ------------------------------------------------------------------
    # Webhook (confirmações de entrega e leitura)
    # ------------------------------------------------------------------
    @staticmethod
    def registrar_ack(payload: dict) -> int:
        """Atualiza a entrega do aviso com o message.ack do WAHA. Devolve quantos avisos mudaram."""
        id_completo = str((payload or {}).get("id") or "")
        if isinstance((payload or {}).get("id"), dict):
            id_completo = payload["id"].get("_serialized", "")
        if not id_completo or not (payload or {}).get("fromMe", True):
            return 0
        try:
            ack = int(payload.get("ack"))
        except (TypeError, ValueError):
            ack = {v: k for k, v in ACKS.items()}.get(str(payload.get("ackName") or ""), None)
            if ack is None:
                return 0
        nome = ACKS.get(ack, str(payload.get("ackName") or ""))
        chave = chave_mensagem(id_completo)
        logs = LogNotificacaoWhatsApp.objects.filter(meta_message_id=id_completo)
        if not logs.exists() and chave:
            logs = LogNotificacaoWhatsApp.objects.filter(meta_message_id__endswith=f"_{chave}")
        ordem = {v: k for k, v in ACKS.items()}
        mudou = 0
        for log in logs:
            atual = ordem.get(log.entrega, -2)
            # A entrega só avança (lido não volta a entregue); erro sempre é registrado
            if ack == -1 or ack > atual:
                log.entrega = nome
                log.entrega_em = timezone.now()
                campos = ["entrega", "entrega_em"]
                if ack == -1:
                    log.status_envio = ERRO
                    campos.append("status_envio")
                log.save(update_fields=campos)
                mudou += 1
        return mudou
