import json
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from campus import guia
from campus.models import LocalCampus, PontoCampus

from . import agente
from .models import Conversa, Mensagem


def ler_eventos(resposta):
    corpo = b"".join(resposta.streaming_content).decode()
    eventos = []
    for bloco in corpo.split("\n\n"):
        if not bloco.strip():
            continue
        linhas = dict(l.split(": ", 1) for l in bloco.split("\n"))
        eventos.append((linhas["event"], json.loads(linhas["data"])))
    return eventos


def texto_de(eventos):
    return "".join(d["texto"] for e, d in eventos if e == "texto")


class BaseAtlas(TestCase):
    @classmethod
    def setUpTestData(cls):
        guia.carregar(PontoCampus, LocalCampus)
        cls.equipe = User.objects.create_user("prof", password="x", first_name="Geovani", is_staff=True)
        cls.aluna = User.objects.create_user("aluna", password="x", first_name="Carla")

    def perguntar(self, texto, user=None, **extra):
        self.client.force_login(user or self.equipe)
        corpo = {"texto": texto, **extra}
        return self.client.post("/api/atlas/mensagens/", json.dumps(corpo), content_type="application/json")


@override_settings(OPENAI_API_KEY="", ATLAS_LIMITE_DIARIO=3)
class ModoSimplesTests(BaseAtlas):
    def setUp(self):
        patcher = mock.patch("atlas.agente.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_exige_login(self):
        self.assertEqual(self.client.get("/api/atlas/").status_code, 401)
        r = self.client.post("/api/atlas/mensagens/", "{}", content_type="application/json")
        self.assertEqual(r.status_code, 401)

    def test_inicio(self):
        self.client.force_login(self.equipe)
        dados = self.client.get("/api/atlas/").json()
        self.assertEqual(dados["modo"], "simples")
        self.assertEqual(dados["nome"], "Geovani")
        self.assertTrue(dados["pode_ver_alunos"])

    def test_analise_de_aluno_da_demonstracao(self):
        eventos = self.perguntar("Como posso intervir no aluno Bruno Henrique Lima?")
        eventos = ler_eventos(eventos)
        self.assertEqual(eventos[0][0], "conversa")
        self.assertIn(("status", {"texto": "Fazendo análise do aluno"}), eventos)
        texto = texto_de(eventos)
        self.assertIn("Bruno Henrique Lima", texto)
        self.assertIn("Como intervir", texto)
        fim = eventos[-1]
        self.assertEqual(fim[0], "fim")
        self.assertEqual(fim[1]["conversa"]["titulo"], "Intervenção em aluno")
        conversa = Conversa.objects.get()
        self.assertEqual(conversa.mensagens.count(), 2)
        resposta = conversa.mensagens.last()
        self.assertEqual(resposta.motor, "modo simples")
        self.assertEqual(resposta.ferramentas[0]["nome"], "analisar_aluno")

    def test_rota_no_campus_tem_cartao_de_mapa(self):
        eventos = ler_eventos(self.perguntar("Onde fica o curso de Inteligência Artificial?", user=self.aluna))
        anexos = [d for e, d in eventos if e == "anexo"]
        self.assertEqual(anexos[0]["tipo"], "mapa")
        self.assertEqual(anexos[0]["ponto"]["codigo"], "H")
        self.assertIn("Inteligência Artificial", texto_de(eventos))
        eventos = ler_eventos(self.perguntar("Como posso chegar à FTT?", user=self.aluna))
        self.assertEqual([d for e, d in eventos if e == "anexo"][0]["ponto"]["codigo"], "FTT")
        self.assertEqual(Mensagem.objects.filter(papel="atlas").first().anexos[0]["tipo"], "mapa")

    def test_bloco_pelo_codigo(self):
        eventos = ler_eventos(self.perguntar("Como posso chegar ao Bloco C?"))
        self.assertEqual([d for e, d in eventos if e == "anexo"][0]["ponto"]["codigo"], "C")

    def test_indicadores_do_curso(self):
        texto = texto_de(ler_eventos(self.perguntar(
            "Faça uma análise dos indicadores do curso de Engenharia de Software")))
        self.assertIn("Engenharia de Software", texto)
        self.assertIn("Média geral", texto)

    def test_aluno_sem_permissao_no_banco_real(self):
        from estudantes.models import Estudante

        Estudante.objects.create(nome="Bruno Real", matricula="999", email="b@x.com", curso="ES")
        texto = texto_de(ler_eventos(self.perguntar("Como posso intervir no aluno Bruno Real?", user=self.aluna)))
        self.assertIn("restritos à equipe", texto)
        self.assertNotIn("risco de evasão", texto)

    def test_continua_e_refaz_a_conversa(self):
        fim = ler_eventos(self.perguntar("Onde fica a Biblioteca?"))[-1][1]
        cid = fim["conversa"]["id"]
        ler_eventos(self.perguntar("E o Bloco C?", conversa=cid))
        conversa = Conversa.objects.get(id=cid)
        self.assertEqual(conversa.mensagens.count(), 4)
        self.client.force_login(self.equipe)
        r = self.client.post("/api/atlas/mensagens/", json.dumps({"conversa": cid, "refazer": True}),
                             content_type="application/json")
        ler_eventos(r)
        self.assertEqual(conversa.mensagens.count(), 4)
        self.assertEqual(conversa.mensagens.last().papel, "atlas")
        dados = self.client.get(f"/api/atlas/conversas/{cid}/").json()
        self.assertEqual([m["papel"] for m in dados["mensagens"]], ["usuario", "atlas", "usuario", "atlas"])

    def test_conversa_de_outra_pessoa(self):
        c = Conversa.objects.create(user=self.equipe, titulo="x")
        self.client.force_login(self.aluna)
        self.assertEqual(self.client.get(f"/api/atlas/conversas/{c.id}/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/atlas/conversas/{c.id}/").status_code, 404)
        self.client.force_login(self.equipe)
        self.assertEqual(self.client.delete(f"/api/atlas/conversas/{c.id}/").status_code, 204)

    def test_limite_diario(self):
        for _ in range(3):
            ler_eventos(self.perguntar("oi"))
        r = self.perguntar("oi")
        self.assertEqual(r.status_code, 429)

    def test_mensagem_vazia(self):
        self.assertEqual(self.perguntar("   ").status_code, 400)


def evento(tipo, **campos):
    return SimpleNamespace(type=tipo, **campos)


class ItemFalso(SimpleNamespace):
    def model_dump(self, exclude_none=True):
        return {k: v for k, v in vars(self).items() if v is not None}


class ClienteFalso:
    """Imita ``client.responses.create(stream=True)`` com respostas pré-definidas."""

    def __init__(self, rodadas):
        self.rodadas = list(rodadas)
        self.chamadas = []
        self.responses = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        self.chamadas.append(json.loads(json.dumps(kwargs, default=str)))
        return iter(self.rodadas.pop(0))


@override_settings(OPENAI_API_KEY="sk-teste", OPENAI_MODEL="gpt-6-luna", ATLAS_LIMITE_DIARIO=0)
class OpenAITests(BaseAtlas):
    def rodar(self, cliente, texto, user=None):
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            return ler_eventos(self.perguntar(texto, user=user))

    def test_chama_ferramenta_e_responde(self):
        chamada = ItemFalso(type="function_call", name="localizar_no_campus",
                            arguments=json.dumps({"destino": "Bloco C"}), call_id="call_1", id="fc_1")
        cliente = ClienteFalso([
            [
                evento("response.output_item.added", item=chamada),
                evento("response.completed", response=SimpleNamespace(output=[chamada])),
            ],
            [
                evento("response.output_text.delta", delta="O Bloco C "),
                evento("response.output_text.delta", delta="fica perto da Biblioteca."),
                evento("response.completed", response=SimpleNamespace(output=[
                    ItemFalso(type="message", role="assistant", content=[]),
                ])),
            ],
        ])
        eventos = self.rodar(cliente, "Como posso chegar ao Bloco C?")
        self.assertIn(("status", {"texto": "Procurando no mapa do campus"}), eventos)
        self.assertEqual(texto_de(eventos), "O Bloco C fica perto da Biblioteca.")
        self.assertEqual([d for e, d in eventos if e == "anexo"][0]["ponto"]["codigo"], "C")

        primeira, segunda = cliente.chamadas
        self.assertEqual(primeira["model"], "gpt-6-luna")
        self.assertTrue(primeira["stream"])
        nomes = {f["name"] for f in primeira["tools"]}
        self.assertIn("analisar_aluno", nomes)
        saida = segunda["input"][-1]
        self.assertEqual(saida["type"], "function_call_output")
        self.assertEqual(saida["call_id"], "call_1")
        self.assertEqual(json.loads(saida["output"])["ponto"]["codigo"], "C")

        msg = Mensagem.objects.filter(papel="atlas").get()
        self.assertEqual(msg.motor, "gpt-6-luna")
        self.assertEqual(msg.ferramentas, [{"nome": "localizar_no_campus", "argumentos": {"destino": "Bloco C"}, "ok": True}])
        self.assertEqual(msg.conversa.titulo, "Rota no campus")

    def test_aluno_nao_recebe_ferramentas_de_alunos_no_banco_real(self):
        from estudantes.models import Estudante

        Estudante.objects.create(nome="Bruno Real", matricula="999", email="b@x.com", curso="ES")
        cliente = ClienteFalso([[
            evento("response.output_text.delta", delta="Isso é restrito."),
            evento("response.completed", response=SimpleNamespace(output=[])),
        ]])
        self.rodar(cliente, "Analise o aluno Bruno Real", user=self.aluna)
        nomes = {f["name"] for f in cliente.chamadas[0]["tools"]}
        self.assertEqual(nomes, {"localizar_no_campus"})
        self.assertIn("não faz parte da equipe", cliente.chamadas[0]["instructions"])

    def test_ferramenta_de_alunos_negada_mesmo_se_chamada(self):
        from estudantes.models import Estudante
        from . import ferramentas as F

        Estudante.objects.create(nome="Bruno Real", matricula="999", email="b@x.com", curso="ES")
        self.client.force_login(self.aluna)
        request = SimpleNamespace(user=self.aluna, session={})
        resultado, anexo = F.executar(F.Contexto(request), "analisar_aluno", {"aluno": "Bruno Real"})
        self.assertIn("erro", resultado)
        self.assertIsNone(anexo)

    def test_falha_da_openai_cai_no_modo_simples(self):
        class ClienteQuebrado:
            responses = SimpleNamespace(create=mock.Mock(side_effect=RuntimeError("sem rede")))

        with mock.patch("atlas.agente.time.sleep"):
            eventos = self.rodar(ClienteQuebrado(), "Onde fica a Biblioteca?")
        texto = texto_de(eventos)
        self.assertIn("Biblioteca", texto)
        self.assertIn("Respondi no modo simples", texto)
        self.assertEqual(Mensagem.objects.filter(papel="atlas").get().motor, "modo simples")

    def test_proposta_de_intervencao_nao_grava(self):
        from registros.models import Intervencao

        chamada = ItemFalso(type="function_call", name="propor_intervencao", call_id="c2", id="fc_2",
                            arguments=json.dumps({"aluno": "Bruno Henrique Lima", "tipo": "Monitoria",
                                                  "responsavel": "", "prazo": "2026-12-20"}))
        cliente = ClienteFalso([
            [evento("response.completed", response=SimpleNamespace(output=[chamada]))],
            [evento("response.output_text.delta", delta="Confirme no cartão."),
             evento("response.completed", response=SimpleNamespace(output=[]))],
        ])
        eventos = self.rodar(cliente, "Registre uma monitoria para o Bruno")
        anexo = [d for e, d in eventos if e == "anexo"][0]
        self.assertEqual(anexo["tipo"], "intervencao")
        self.assertEqual(anexo["tipo_intervencao"], "Monitoria")
        self.assertEqual(anexo["aluno"]["nome"], "Bruno Henrique Lima")
        self.assertEqual(Intervencao.objects.count(), 0)

    def test_titulo(self):
        self.assertEqual(agente.titulo_para("Oi, tudo bem?", []), "Oi, tudo bem")
        self.assertEqual(agente.titulo_para("x", [{"nome": "indicadores_curso"}]), "Indicadores do curso")


class DiagnosticoTests(TestCase):
    def _erro_auth(self):
        import openai

        # Sem chamar __init__: o SDK exige um objeto de resposta HTTP real
        erro = openai.AuthenticationError.__new__(openai.AuthenticationError)
        erro.status_code = 401
        erro.body = {"error": {"code": "invalid_api_key", "message": "Incorrect API key provided: sk-proj-****abcd"}}
        return erro

    @override_settings(OPENAI_API_KEY="sk-proj-1234567890abcd")
    def test_mensagem_de_chave_recusada(self):
        texto = agente._mensagem_erro(self._erro_auth())
        self.assertIn("sk-proj…abcd", texto)
        self.assertIn("invalid_api_key", texto)
        self.assertIn("`OPENAI_API_KEY`", texto)
        self.assertNotIn("1234567890", texto)

    def test_aluno_inexistente_sugere_parecidos(self):
        from . import ferramentas as F

        request = SimpleNamespace(user=SimpleNamespace(is_staff=True), session={})
        r = F.analisar_aluno(F.Contexto(request), "Bruno Henrique Limma")
        self.assertTrue(r["encontrado"])  # nome quase igual é achado pelos termos
        r = F.analisar_aluno(F.Contexto(request), "Bruna Lima")
        self.assertFalse(r["encontrado"])
        self.assertIn("Bruno Henrique Lima", r["parecidos"])

    def test_sugestoes_usam_nomes_existentes(self):
        from estudantes.models import Estudante
        from . import ferramentas as F

        Estudante.objects.create(nome="Maria Real", matricula="1", email="m@x.com", curso="Direito")
        request = SimpleNamespace(user=SimpleNamespace(is_staff=True), session={})
        sugestoes = F.sugestoes(F.Contexto(request))
        self.assertIn("Maria Real", sugestoes[0])
        self.assertIn("Direito", sugestoes[1])


@override_settings(OPENAI_API_KEY="")
class GraficosTests(BaseAtlas):
    def test_pergunta_do_grafico_traz_correlacoes(self):
        with mock.patch("atlas.agente.time.sleep"):
            eventos = ler_eventos(self.perguntar(
                "Analise a correlação entre média e frequência dos alunos. O que ela sugere para as intervenções?"))
        texto = texto_de(eventos)
        self.assertIn("Correlações", texto)
        self.assertIn("Média × frequência", texto)
        self.assertEqual(eventos[-1][1]["conversa"]["titulo"], "Gráfico de correlação")

    def test_indicadores_trazem_dados_dos_graficos(self):
        from . import ferramentas as F

        request = SimpleNamespace(user=self.equipe, session={})
        r = F.indicadores_curso(F.Contexto(request))
        self.assertIn("alunos_por_faixa_de_media", r["graficos"])
        self.assertEqual(sum(r["graficos"]["alunos_por_faixa_de_media"].values()),
                         sum(1 for a in F.Contexto(request).alunos if a["registros"]))
