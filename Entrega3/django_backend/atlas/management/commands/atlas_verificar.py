"""
Verifica a configuração do Atlas com a OpenAI:

    python manage.py atlas_verificar

Mostra a chave mascarada, o modelo e o resultado de um teste real (consulta
gratuita ao modelo e uma resposta curta), com a mensagem de erro da OpenAI.
"""
import json

from django.conf import settings
from django.core.management.base import BaseCommand

from atlas.agente import chave_mascarada, detalhe_erro


class Command(BaseCommand):
    help = "Testa a chave da OpenAI e o modelo usados pelo Atlas."

    def add_arguments(self, parser):
        parser.add_argument("--sem-resposta", action="store_true",
                            help="Só consulta o modelo, sem gerar uma resposta de teste.")

    def handle(self, *args, **opcoes):
        chave = settings.OPENAI_API_KEY
        self.local = bool(settings.OPENAI_BASE_URL)
        self.stdout.write(f"Modelo (OPENAI_MODEL): {settings.OPENAI_MODEL}")
        if self.local:
            self.stdout.write(f"Servidor local (OPENAI_BASE_URL): {settings.OPENAI_BASE_URL}")
        elif not chave:
            self.stdout.write(self.style.WARNING(
                "OPENAI_API_KEY está vazia: o Atlas está no modo simples. Coloque a chave no arquivo "
                ".env da pasta django_backend e reinicie o servidor."))
            return
        if not self.local:
            self.stdout.write(f"Chave (OPENAI_API_KEY): {chave_mascarada()}  ({len(chave)} caracteres)")
            if not chave.startswith("sk-"):
                self.stdout.write(self.style.WARNING("A chave deveria começar com “sk-”. Confira se colou o valor certo."))
            if any(c.isspace() for c in chave):
                self.stdout.write(self.style.WARNING("A chave tem espaços ou quebras de linha no meio."))

        try:
            from openai import OpenAI
        except ImportError:
            self.stdout.write(self.style.ERROR("Pacote openai ausente: rode pip install -r requirements.txt"))
            return
        if self.local:
            cliente = OpenAI(api_key=chave or "ollama", base_url=settings.OPENAI_BASE_URL, timeout=300, max_retries=0)
        else:
            cliente = OpenAI(api_key=chave, timeout=30, max_retries=0)

        try:
            cliente.models.retrieve(settings.OPENAI_MODEL)
            self.stdout.write(self.style.SUCCESS("Servidor local respondeu e o modelo está baixado." if self.local
                                                 else "Chave aceita e modelo disponível."))
        except Exception as erro:  # noqa: BLE001 — queremos mostrar qualquer falha
            self._falha("Consulta ao modelo", erro)
            return

        if opcoes["sem_resposta"]:
            return
        try:
            r = cliente.responses.create(model=settings.OPENAI_MODEL, input="Responda apenas: ok", max_output_tokens=16)
            self.stdout.write(self.style.SUCCESS(f"Resposta de teste: {getattr(r, 'output_text', '') or 'recebida'}"))
        except Exception as erro:  # noqa: BLE001
            self._falha("Resposta de teste", erro)
            return
        self._teste_completo(cliente)

    def _teste_completo(self, cliente):
        """O mesmo pedido que o Atlas faz: streaming com todas as ferramentas (esquemas estritos)."""
        from types import SimpleNamespace

        from atlas import ferramentas as F

        ctx = F.Contexto(SimpleNamespace(user=SimpleNamespace(is_staff=True), session={}))
        ferramentas = F.ferramentas_openai(ctx)
        self.stdout.write(f"Teste completo (streaming + {len(ferramentas)} ferramentas do Atlas)…")
        try:
            from atlas.agente import opcoes_do_pedido

            extras = opcoes_do_pedido()  # inclui o raciocínio, como no Atlas
            stream = cliente.responses.create(
                model=settings.OPENAI_MODEL, instructions="Responda apenas: ok", input="ok",
                tools=ferramentas, stream=True, **extras,
            )
            tipos = []
            for evento in stream:
                tipos.append(getattr(evento, "type", "?"))
                if tipos[-1] in ("error", "response.failed"):
                    detalhe = getattr(evento, "message", "") or getattr(getattr(evento, "response", None), "error", "")
                    self.stdout.write(self.style.ERROR(f"A OpenAI interrompeu a resposta ({tipos[-1]}): {detalhe}"))
                    return
            self.stdout.write(self.style.SUCCESS(f"Teste completo ok ({len(tipos)} eventos). O Atlas deve responder normalmente."))
            if self.local:
                self._conferir_contexto(len(json.dumps(ferramentas, ensure_ascii=False)))
            if settings.ATLAS_RACIOCINIO:
                if any("reasoning" in tipo for tipo in tipos):
                    self.stdout.write(self.style.SUCCESS("Raciocínio: o modelo enviou as etapas; o Atlas vai mostrá-las."))
                else:
                    self.stdout.write("Raciocínio: o modelo não enviou etapas nesta resposta curta (normal em perguntas simples).")
        except Exception as erro:  # noqa: BLE001
            self._falha("Teste completo", erro)
            self.stdout.write(f"  Detalhe: {type(erro).__name__}: {str(erro)[:300]}")

    def _conferir_contexto(self, tamanho_ferramentas):
        """A janela de contexto do Ollama precisa caber instruções, ferramentas, histórico e raciocínio."""
        from atlas.agente import CONTEXTO_RECOMENDADO, INSTRUCOES_LOCAL, contexto_ollama

        janelas = contexto_ollama()
        modelo = settings.OPENAI_MODEL
        janela = janelas.get(modelo) or next((v for k, v in janelas.items() if k.split(":")[0] == modelo.split(":")[0]), None)
        base = round((len(INSTRUCOES_LOCAL) + tamanho_ferramentas) / 3.5)
        if not janela:
            self.stdout.write(f"Contexto: não consegui ler a janela do modelo (rode `ollama ps`). O Atlas usa ~{base} tokens "
                              "só de instruções e ferramentas.")
            return
        self.stdout.write(f"Contexto do modelo no Ollama: {janela} tokens (instruções e ferramentas do Atlas: ~{base}).")
        if janela < CONTEXTO_RECOMENDADO:
            self.stdout.write(self.style.WARNING(
                f"A janela de {janela} tokens é pequena: com o histórico, os resultados e o raciocínio, o Ollama corta o "
                "começo da conversa, onde ficam as instruções, e o modelo deixa de entender os pedidos. Aumente para "
                f"{CONTEXTO_RECOMENDADO} ou mais: no app do Ollama, Settings → Context length; ou defina a variável "
                f"OLLAMA_CONTEXT_LENGTH={CONTEXTO_RECOMENDADO} no Windows e reabra o Ollama."))

    def _falha(self, etapa, erro):
        status, codigo, msg = detalhe_erro(erro)
        self.stdout.write(self.style.ERROR(f"{etapa} falhou: {type(erro).__name__} (status {status}, código {codigo or '—'})"))
        if msg:
            self.stdout.write(f"  Mensagem do servidor: {msg}")
        dicas = {
            401: "A chave é inválida, foi revogada ou foi copiada incompleta. Gere uma nova em "
                 "https://platform.openai.com/api-keys, cole no .env sem aspas e reinicie o servidor.",
            403: "A chave não tem acesso a este modelo/projeto. Confira as permissões do projeto da chave "
                 "ou troque OPENAI_MODEL.",
            404: "O modelo não existe para esta conta. Troque OPENAI_MODEL no .env.",
            429: "Limite de uso ou conta sem créditos. Confira o faturamento em https://platform.openai.com/settings/organization/billing.",
        }
        if self.local:
            modelo = settings.OPENAI_MODEL
            dicas = {404: f"O modelo não está baixado. Rode: ollama pull {modelo}  (ou veja os baixados com: ollama list)",
                     400: "O servidor local recusou o pedido. Atualize o Ollama (precisa da versão 0.13.3 ou mais nova). "
                          "Se a mensagem fala de \"thinking\", o modelo não tem raciocínio: use ATLAS_RACIOCINIO=0 no .env."}
            if status is None:
                dicas[None] = ("Não consegui falar com o servidor local. Abra o Ollama (ou rode: ollama serve) e confira "
                               f"o endereço {settings.OPENAI_BASE_URL}.")
        if status in dicas:
            self.stdout.write(f"  Dica: {dicas[status]}")
