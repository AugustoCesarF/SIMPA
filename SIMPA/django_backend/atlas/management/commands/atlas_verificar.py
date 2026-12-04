"""
Verifica a configuração do Atlas com a OpenAI:

    python manage.py atlas_verificar

Mostra a chave mascarada, o modelo e o resultado de um teste real (consulta
gratuita ao modelo e uma resposta curta), com a mensagem de erro da OpenAI.
"""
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
        self.stdout.write(f"Modelo (OPENAI_MODEL): {settings.OPENAI_MODEL}")
        if not chave:
            self.stdout.write(self.style.WARNING(
                "OPENAI_API_KEY está vazia: o Atlas está no modo simples. Coloque a chave no arquivo "
                ".env da pasta django_backend e reinicie o servidor."))
            return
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
        cliente = OpenAI(api_key=chave, timeout=30, max_retries=0)

        try:
            cliente.models.retrieve(settings.OPENAI_MODEL)
            self.stdout.write(self.style.SUCCESS("Chave aceita e modelo disponível."))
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

    def _falha(self, etapa, erro):
        status, codigo, msg = detalhe_erro(erro)
        self.stdout.write(self.style.ERROR(f"{etapa} falhou: {type(erro).__name__} (status {status}, código {codigo or '—'})"))
        if msg:
            self.stdout.write(f"  Mensagem da OpenAI: {msg}")
        dicas = {
            401: "A chave é inválida, foi revogada ou foi copiada incompleta. Gere uma nova em "
                 "https://platform.openai.com/api-keys, cole no .env sem aspas e reinicie o servidor.",
            403: "A chave não tem acesso a este modelo/projeto. Confira as permissões do projeto da chave "
                 "ou troque OPENAI_MODEL.",
            404: "O modelo não existe para esta conta. Troque OPENAI_MODEL no .env.",
            429: "Limite de uso ou conta sem créditos. Confira o faturamento em https://platform.openai.com/settings/organization/billing.",
        }
        if status in dicas:
            self.stdout.write(f"  Dica: {dicas[status]}")
