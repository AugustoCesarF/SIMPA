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
        rodada = self.rodadas.pop(0)
        if isinstance(rodada, Exception):
            raise rodada
        return iter(rodada)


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


def anexos_de(eventos, tipo=None):
    return [d for e, d in eventos if e == "anexo" and (tipo is None or d["tipo"] == tipo)]


def _esquema_estrito(esquema):
    """Toda propriedade obrigatória e sem extras, em todos os níveis (exigência do strict da OpenAI)."""
    if esquema.get("type") == "object":
        assert esquema["additionalProperties"] is False
        assert set(esquema["required"]) == set(esquema["properties"]), esquema
        for filho in esquema["properties"].values():
            _esquema_estrito(filho)
    if esquema.get("type") == "array":
        _esquema_estrito(esquema["items"])


@override_settings(OPENAI_API_KEY="")
class GraficosNaConversaTests(BaseAtlas):
    def setUp(self):
        patcher = mock.patch("atlas.agente.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def ctx(self, user=None):
        from . import ferramentas as F
        return F.Contexto(SimpleNamespace(user=user or self.equipe, session={}))

    def test_os_quatro_graficos_geram_cartao(self):
        from . import ferramentas as F

        ctx = self.ctx()
        for tipo, chave in (("distribuicao", "series"), ("dispersao", "pontos"),
                            ("proporcao", "fatias"), ("comparacao", "por_curso")):
            resultado, anexo = F.executar(ctx, "gerar_grafico", {"tipo": tipo, "curso": "", "metrica": "media", "agrupar": "status"})
            self.assertTrue(resultado["encontrado"], tipo)
            self.assertEqual(anexo["tipo"], "grafico")
            self.assertEqual(anexo["grafico"], tipo)
            self.assertIn(chave, anexo)
            self.assertNotIn("_anexo", resultado)
            self.assertEqual(anexo["cursos"], sorted({a["curso"] for a in ctx.alunos}))

    def test_dados_de_cada_aluno_ficam_so_no_cartao(self):
        from . import ferramentas as F

        resultado, anexo = F.executar(self.ctx(), "gerar_grafico", {"tipo": "dispersao", "curso": "IA", "metrica": "media", "agrupar": "status"})
        self.assertEqual(resultado["curso"], "Inteligência Artificial")
        self.assertNotIn("pontos", json.dumps(resultado))  # o modelo recebe só o resumo
        self.assertIsNotNone(resultado["resumo"]["correlacao_media_frequencia"])
        self.assertTrue(anexo["pontos"])
        self.assertTrue(all(p["curso"] == "Inteligência Artificial" for p in anexo["pontos"]))
        self.assertNotIn("email", anexo["pontos"][0])

    def test_proporcao_e_comparacao(self):
        from . import ferramentas as F

        _, anexo = F.executar(self.ctx(), "gerar_grafico", {"tipo": "proporcao", "curso": "", "metrica": "media", "agrupar": "status"})
        self.assertEqual([f["nome"] for f in anexo["fatias"]][:3], ["Crítico", "Atenção", "Regular"])
        self.assertEqual(sum(f["valor"] for f in anexo["fatias"]), len(self.ctx().alunos))
        resultado, anexo = F.executar(self.ctx(), "gerar_grafico", {"tipo": "comparacao", "curso": "IA", "metrica": "frequencia", "agrupar": "status"})
        self.assertEqual(len(anexo["por_curso"]), 3)  # comparação ignora o filtro de curso (IA, ES e Eng. Civil)
        self.assertIn("Frequência", resultado["titulo"])

    def test_curso_ou_tipo_invalido(self):
        from . import ferramentas as F

        resultado, anexo = F.executar(self.ctx(), "gerar_grafico", {"tipo": "pizza", "curso": "", "metrica": "media", "agrupar": "status"})
        self.assertFalse(resultado["encontrado"])
        self.assertIsNone(anexo)
        resultado, anexo = F.executar(self.ctx(), "gerar_grafico", {"tipo": "distribuicao", "curso": "Medicina Veterinária", "metrica": "media", "agrupar": "status"})
        self.assertFalse(resultado["encontrado"])
        self.assertIsNone(anexo)

    def test_pergunta_de_distribuicao_mostra_o_grafico(self):
        eventos = ler_eventos(self.perguntar("Mostre a distribuição de frequência do curso de Engenharia de Software"))
        grafico = anexos_de(eventos, "grafico")[0]
        self.assertEqual((grafico["grafico"], grafico["metrica"], grafico["curso"]),
                         ("distribuicao", "frequencia", "Engenharia de Software"))
        self.assertIn("Média geral", texto_de(eventos))
        self.assertEqual(Mensagem.objects.filter(papel="atlas").get().anexos[0]["tipo"], "grafico")

    def test_pergunta_do_dashboard_sobre_correlacao_mostra_dispersao(self):
        eventos = ler_eventos(self.perguntar(
            "Analise a correlação entre média e frequência dos alunos. O que ela sugere para as intervenções?"))
        self.assertEqual(anexos_de(eventos, "grafico")[0]["grafico"], "dispersao")

    def test_comparacao_entre_cursos(self):
        eventos = ler_eventos(self.perguntar("Compare os cursos pelo risco de evasão"))
        grafico = anexos_de(eventos, "grafico")[0]
        self.assertEqual((grafico["grafico"], grafico["metrica"]), ("comparacao", "risco"))
        self.assertIn("Comparação entre cursos", texto_de(eventos))
        self.assertEqual(eventos[-1][1]["conversa"]["titulo"], "Gráfico de comparação")

    def test_grafico_negado_para_aluno_no_banco_real(self):
        from estudantes.models import Estudante
        from . import ferramentas as F

        Estudante.objects.create(nome="Bruno Real", matricula="999", email="b@x.com", curso="ES")
        resultado, anexo = F.executar(self.ctx(self.aluna), "gerar_grafico", {"tipo": "dispersao", "curso": "", "metrica": "media", "agrupar": "status"})
        self.assertIn("erro", resultado)
        self.assertIsNone(anexo)


@override_settings(OPENAI_API_KEY="")
class SemModoAgenteTests(BaseAtlas):
    """O Atlas não age sozinho nas telas: responde na conversa e, no máximo, propõe um registro."""

    def setUp(self):
        patcher = mock.patch("atlas.agente.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_nao_ha_ferramentas_de_painel(self):
        from . import ferramentas as F

        ctx = F.Contexto(SimpleNamespace(user=self.equipe, session={}))
        nomes = {f["name"] for f in F.ferramentas_openai(ctx)}
        self.assertEqual(nomes, {"analisar_aluno", "indicadores_curso", "listar_alunos", "localizar_no_campus",
                                 "propor_intervencao", "gerar_grafico"})
        self.assertEqual(F.executar(ctx, "executar_no_painel", {})[0], {"erro": "Ferramenta desconhecida: executar_no_painel"})

    def test_pedidos_de_acao_viram_resposta_na_conversa(self):
        from registros.models import Intervencao

        for pedido in ("Coloque o Bruno Henrique Lima em intervenção", "Abra o aluno Bruno Henrique Lima",
                       "Registre uma tutoria individual para Bruno Henrique Lima"):
            eventos = ler_eventos(self.perguntar(pedido))
            self.assertEqual([a["tipo"] for a in anexos_de(eventos)], [], pedido)
            self.assertIn("Bruno Henrique Lima", texto_de(eventos), pedido)
        self.assertEqual(Intervencao.objects.count(), 0)

    def test_conversa_antiga_com_plano_continua_abrindo(self):
        c = Conversa.objects.create(user=self.equipe, titulo="Ações no painel")
        Mensagem.objects.create(conversa=c, papel="usuario", texto="Abra o Bruno")
        Mensagem.objects.create(conversa=c, papel="atlas", texto="Vou fazer isso.", anexos=[{"tipo": "acoes", "passos": []}])
        self.client.force_login(self.equipe)
        self.assertEqual(self.client.get(f"/api/atlas/conversas/{c.id}/").status_code, 200)


@override_settings(OPENAI_API_KEY="sk-teste", OPENAI_MODEL="gpt-6-luna", ATLAS_LIMITE_DIARIO=0)
class FerramentasNovasOpenAITests(BaseAtlas):
    def rodar(self, cliente, texto, user=None):
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            return ler_eventos(self.perguntar(texto, user=user))

    def test_esquemas_estritos(self):
        from . import ferramentas as F

        ctx = F.Contexto(SimpleNamespace(user=self.equipe, session={}))
        ferramentas = {f["name"]: f for f in F.ferramentas_openai(ctx)}
        self.assertIn("gerar_grafico", ferramentas)
        self.assertNotIn("executar_no_painel", ferramentas)
        for f in ferramentas.values():
            _esquema_estrito(f["parameters"])

    def test_modelo_pede_um_grafico(self):
        chamada = ItemFalso(type="function_call", name="gerar_grafico", call_id="c4", id="fc_4",
                            arguments=json.dumps({"tipo": "proporcao", "curso": "", "metrica": "media", "agrupar": "curso"}))
        cliente = ClienteFalso([
            [evento("response.completed", response=SimpleNamespace(output=[chamada]))],
            [evento("response.output_text.delta", delta="Veja a proporção."),
             evento("response.completed", response=SimpleNamespace(output=[]))],
        ])
        eventos = self.rodar(cliente, "Qual a proporção de alunos por curso?")
        grafico = anexos_de(eventos, "grafico")[0]
        self.assertEqual((grafico["grafico"], grafico["agrupar"]), ("proporcao", "curso"))
        self.assertIn("gerar_grafico", cliente.chamadas[0]["instructions"])


class DiagnosticoOpenAITests(TestCase):
    def test_erro_sem_codigo_mostra_o_motivo_sem_a_chave(self):
        erro = RuntimeError("Illegal header value b'Bearer sk-proj-abcdefghijklmnop'")
        texto = agente._mensagem_erro(erro)
        self.assertIn("RuntimeError", texto)
        self.assertIn("Illegal header value", texto)
        self.assertNotIn("abcdefghijklmnop", texto)

    @override_settings(OPENAI_API_KEY="sk-teste-1234567890", OPENAI_MODEL="gpt-6-luna")
    def test_verificar_faz_o_pedido_completo_do_atlas(self):
        from io import StringIO

        from django.core.management import call_command

        pedidos = []

        def criar(**kwargs):
            pedidos.append(kwargs)
            if kwargs.get("stream"):
                return iter([SimpleNamespace(type="response.created"), SimpleNamespace(type="response.completed")])
            return SimpleNamespace(output_text="ok")

        falso = SimpleNamespace(models=SimpleNamespace(retrieve=lambda m: None),
                                responses=SimpleNamespace(create=criar))
        saida = StringIO()
        with mock.patch("openai.OpenAI", return_value=falso):
            call_command("atlas_verificar", stdout=saida)
        self.assertIn("Teste completo ok", saida.getvalue())
        completo = pedidos[-1]
        self.assertTrue(completo["stream"])
        self.assertIn("gerar_grafico", [f["name"] for f in completo["tools"]])


@override_settings(OPENAI_API_KEY="", OPENAI_BASE_URL="http://localhost:11434/v1", OPENAI_MODEL="qwen3:8b",
                   ATLAS_LIMITE_DIARIO=0)
class ModeloLocalTests(BaseAtlas):
    def test_servidor_local_ativa_o_atlas_sem_chave(self):
        self.assertEqual(agente.modo(), "openai")
        self.assertTrue(agente.local())
        with mock.patch("openai.OpenAI") as classe:
            agente.cliente_openai()
        kwargs = classe.call_args.kwargs
        self.assertEqual(kwargs["base_url"], "http://localhost:11434/v1")
        self.assertEqual(kwargs["api_key"], "ollama")
        self.client.force_login(self.equipe)
        dados = self.client.get("/api/atlas/").json()
        self.assertEqual((dados["modo"], dados["modelo"], dados["local"]), ("openai", "qwen3:8b", True))

    def test_pedido_sem_campo_que_o_ollama_nao_documenta(self):
        cliente = ClienteFalso([[evento("response.output_text.delta", delta="Olá!"),
                                 evento("response.completed", response=SimpleNamespace(output=[]))]])
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            eventos = ler_eventos(self.perguntar("Oi"))
        self.assertEqual(texto_de(eventos), "Olá!")
        self.assertNotIn("parallel_tool_calls", cliente.chamadas[0])
        self.assertEqual(cliente.chamadas[0]["model"], "qwen3:8b")
        self.assertEqual(Mensagem.objects.filter(papel="atlas").get().motor, "qwen3:8b")

    def test_mensagens_de_erro_do_servidor_local(self):
        import openai

        sem_conexao = openai.APIConnectionError.__new__(openai.APIConnectionError)
        self.assertIn("Ollama está aberto", agente._mensagem_erro(sem_conexao))
        nao_achou = openai.NotFoundError.__new__(openai.NotFoundError)
        nao_achou.status_code, nao_achou.body = 404, {"error": {"message": "model not found"}}
        self.assertIn("ollama pull qwen3:8b", agente._mensagem_erro(nao_achou))

    def test_sem_servidor_e_sem_chave_continua_no_modo_simples(self):
        with self.settings(OPENAI_BASE_URL=""):
            self.assertEqual(agente.modo(), "simples")
            self.assertFalse(agente.local())


@override_settings(OPENAI_API_KEY="sk-teste", OPENAI_MODEL="gpt-6-luna", OPENAI_BASE_URL="",
                   ATLAS_RACIOCINIO=True, ATLAS_LIMITE_DIARIO=0)
class RaciocinioTests(BaseAtlas):
    def rodar(self, cliente, texto="Como está o Bruno Henrique Lima?"):
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            return ler_eventos(self.perguntar(texto))

    def resposta_com_raciocinio(self, tipo="response.reasoning_summary_text.delta"):
        return [
            evento(tipo, delta="**Lendo os dados**\n\nO aluno tem média baixa."),
            evento("response.reasoning_summary_part.added"),
            evento(tipo, delta="Vou sugerir tutoria."),
            evento("response.output_text.delta", delta="Ele está em risco."),
            evento("response.completed", response=SimpleNamespace(output=[])),
        ]

    def test_raciocinio_vira_status_e_nao_e_mostrado_nem_salvo(self):
        cliente = ClienteFalso([self.resposta_com_raciocinio()])
        eventos = self.rodar(cliente)
        tipos = [e for e, _ in eventos]
        self.assertNotIn("raciocinio", tipos)
        frases = [d["texto"] for e, d in eventos if e == "status"]
        self.assertIn("Lendo os dados", frases)  # título da etapa, em português
        self.assertLess(tipos.index("status"), tipos.index("texto"))
        self.assertNotIn("média baixa", json.dumps(eventos, ensure_ascii=False))  # o texto bruto não sai do servidor
        self.assertEqual(texto_de(eventos), "Ele está em risco.")
        msg = Mensagem.objects.filter(papel="atlas").get()
        self.assertEqual(msg.raciocinio, "")
        self.assertIsNotNone(msg.tempo_raciocinio)
        fim = eventos[-1][1]["mensagem"]
        self.assertNotIn("raciocinio", fim)
        self.assertIsNotNone(fim["tempo_raciocinio"])
        self.assertEqual(cliente.chamadas[0]["reasoning"], {"summary": "auto"})

    def test_resumo_e_raciocinio_bruto_nao_duplicam(self):
        from . import agente as A

        rodada = self.resposta_com_raciocinio()
        rodada.insert(1, evento("response.reasoning_text.delta", delta="texto bruto repetido"))
        cliente = ClienteFalso([rodada])
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            pensado = "".join(d for e, d in A.responder(self.ctx(), [], "Oi") if e == "raciocinio")
        self.assertNotIn("bruto", pensado)

    def ctx(self):
        from . import ferramentas as F
        return F.Contexto(SimpleNamespace(user=self.equipe, session={}))

    def test_modelo_local_pede_think(self):
        with self.settings(OPENAI_BASE_URL="http://localhost:11434/v1", OPENAI_MODEL="qwen3:8b"):
            cliente = ClienteFalso([self.resposta_com_raciocinio("response.reasoning_text.delta")])
            eventos = self.rodar(cliente)
        self.assertEqual(cliente.chamadas[0]["extra_body"], {"think": True})
        self.assertNotIn("reasoning", cliente.chamadas[0])
        self.assertTrue([d for e, d in eventos if e == "status"])

    def test_modelo_sem_raciocinio_responde_mesmo_assim(self):
        import openai

        recusa = openai.BadRequestError.__new__(openai.BadRequestError)
        recusa.status_code, recusa.body = 400, {"error": {"message": '"gemma3" does not support thinking'}}
        recusa.args = ('"gemma3" does not support thinking',)
        with self.settings(OPENAI_BASE_URL="http://localhost:11434/v1", OPENAI_MODEL="gemma3"):
            cliente = ClienteFalso([recusa, [evento("response.output_text.delta", delta="Oi!"),
                                             evento("response.completed", response=SimpleNamespace(output=[]))]])
            eventos = self.rodar(cliente, "Oi")
        self.assertEqual(texto_de(eventos), "Oi!")
        self.assertIn("extra_body", cliente.chamadas[0])
        self.assertNotIn("extra_body", cliente.chamadas[1])
        self.assertIsNone(Mensagem.objects.filter(papel="atlas").get().tempo_raciocinio)

    def test_raciocinio_desligado(self):
        with self.settings(ATLAS_RACIOCINIO=False):
            cliente = ClienteFalso([[evento("response.completed", response=SimpleNamespace(output=[]))]])
            self.rodar(cliente, "Oi")
        self.assertNotIn("reasoning", cliente.chamadas[0])
        self.assertNotIn("extra_body", cliente.chamadas[0])


@override_settings(OPENAI_API_KEY="", OPENAI_BASE_URL="http://localhost:11434/v1", OPENAI_MODEL="gemma4:e4b",
                   ATLAS_RACIOCINIO=True, ATLAS_LIMITE_DIARIO=0)
class OllamaSegundaRodadaTests(BaseAtlas):
    def test_itens_devolvidos_no_formato_simples(self):
        raciocinio = ItemFalso(type="reasoning", id="rs_1", summary=[], content=[{"type": "reasoning_text", "text": "pensando"}])
        chamada = ItemFalso(type="function_call", id="fc_1", call_id="call_1", name="listar_alunos", status="completed",
                            arguments=json.dumps({"curso": "", "status": "Crítico", "limite": 5}))
        cliente = ClienteFalso([
            [evento("response.completed", response=SimpleNamespace(output=[raciocinio, chamada]))],
            [evento("response.output_text.delta", delta="Pronto."), evento("response.completed", response=SimpleNamespace(output=[]))],
        ])
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            eventos = ler_eventos(self.perguntar("Me dê um panorama"))
        self.assertEqual(texto_de(eventos), "Pronto.")
        devolvidos = cliente.chamadas[1]["input"][1:]
        self.assertEqual(devolvidos[0], {"type": "function_call", "call_id": "call_1", "name": "listar_alunos",
                                         "arguments": json.dumps({"curso": "", "status": "Crítico", "limite": 5})})
        self.assertEqual(devolvidos[1]["type"], "function_call_output")
        self.assertNotIn("reasoning", json.dumps(cliente.chamadas[1]["input"]))

    def test_erro_400_mostra_o_motivo_e_nao_culpa_a_openai(self):
        import openai

        erro = openai.BadRequestError.__new__(openai.BadRequestError)
        erro.status_code, erro.body = 400, {"error": {"type": "invalid_request_error", "message": "invalid input item type"}}
        texto = agente._mensagem_erro(erro)
        self.assertIn("O servidor local (`gemma4:e4b`)", texto)
        self.assertIn("invalid input item type", texto)
        self.assertNotIn("OpenAI", texto)


@override_settings(OPENAI_API_KEY="", OPENAI_BASE_URL="http://localhost:11434/v1", OPENAI_MODEL="gemma4:e4b",
                   ATLAS_RACIOCINIO=True, ATLAS_LIMITE_DIARIO=0)
class FalhaNoMeioTests(BaseAtlas):
    def falha(self, msg="failed to parse tool call"):
        return evento("response.failed", response=SimpleNamespace(error=SimpleNamespace(message=msg, code="server_error")))

    def test_repete_uma_vez_e_responde(self):
        cliente = ClienteFalso([[self.falha()], [evento("response.output_text.delta", delta="Tudo certo."),
                                                 evento("response.completed", response=SimpleNamespace(output=[]))]])
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            eventos = ler_eventos(self.perguntar("Oi"))
        self.assertEqual(texto_de(eventos), "Tudo certo.")
        self.assertEqual(len(cliente.chamadas), 2)

    def test_falha_repetida_mostra_o_motivo(self):
        cliente = ClienteFalso([[self.falha()], [self.falha()]])
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente), mock.patch("atlas.agente.time.sleep"):
            texto = texto_de(ler_eventos(self.perguntar("Onde fica a Biblioteca?")))
        self.assertIn("failed to parse tool call", texto)
        self.assertIn("0.20.2", texto)
        self.assertIn("Respondi no modo simples", texto)


@override_settings(OPENAI_API_KEY="", OPENAI_BASE_URL="http://localhost:11434/v1", OPENAI_MODEL="qwen3:8b",
                   ATLAS_RACIOCINIO=False, ATLAS_LIMITE_DIARIO=0)
class ModeloPequenoTests(BaseAtlas):
    def ctx(self):
        from . import ferramentas as F
        return F.Contexto(SimpleNamespace(user=self.equipe, session={}))

    def test_previas_so_para_pedidos_claros(self):
        ctx = self.ctx()
        self.assertEqual(agente.previas(ctx, "Como está o aluno Bruno Henrique Lima?"),
                         [("analisar_aluno", {"aluno": "Bruno Henrique Lima"})])
        self.assertEqual([n for n, _ in agente.previas(ctx, "Mostre a distribuição das notas")],
                         ["indicadores_curso", "gerar_grafico"])
        self.assertEqual(agente.previas(ctx, "Me dê um panorama"), [])
        self.assertEqual(agente.previas(ctx, "Fale sobre o aluno Fulano Qualquer"), [])

    def test_comando_claro_funciona_mesmo_se_o_modelo_nao_chamar_ferramenta(self):
        cliente = ClienteFalso([[evento("response.output_text.delta", delta="O Bruno precisa de tutoria."),
                                 evento("response.completed", response=SimpleNamespace(output=[]))]])
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            eventos = ler_eventos(self.perguntar("Como está o aluno Bruno Henrique Lima?"))
        self.assertIn(("status", {"texto": "Fazendo análise do aluno"}), eventos)
        pedido = cliente.chamadas[0]
        tipos = [i.get("type") for i in pedido["input"]]
        self.assertEqual(tipos[-2:], ["function_call", "function_call_output"])  # o resultado já vai para o modelo
        self.assertIn("Qual ferramenta usar", pedido["instructions"])  # instruções enxutas do modo local

    def test_modelo_mudo_recebe_o_texto_do_modo_simples(self):
        cliente = ClienteFalso([[evento("response.completed", response=SimpleNamespace(output=[]))]])
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            eventos = ler_eventos(self.perguntar("Onde fica a Biblioteca?"))
        self.assertIn("Biblioteca", texto_de(eventos))
        self.assertEqual(len(anexos_de(eventos, "mapa")), 1)

    def test_historico_menor_no_modelo_local(self):
        from .models import Conversa

        c = Conversa.objects.create(user=self.equipe, titulo="x")
        for i in range(10):
            Mensagem.objects.create(conversa=c, papel="usuario", texto=f"pergunta {i}")
            Mensagem.objects.create(conversa=c, papel="atlas", texto=f"resposta {i}")
        cliente = ClienteFalso([[evento("response.output_text.delta", delta="Oi."),
                                 evento("response.completed", response=SimpleNamespace(output=[]))]])
        self.client.force_login(self.equipe)
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            ler_eventos(self.client.post("/api/atlas/mensagens/", {"texto": "Oi", "conversa": c.id},
                                         content_type="application/json"))
        self.assertEqual(len(cliente.chamadas[0]["input"]), agente.HISTORICO_LOCAL + 1)

    def test_janela_de_contexto_do_ollama(self):
        resposta = mock.MagicMock()
        resposta.__enter__.return_value.read.return_value = json.dumps(
            {"models": [{"name": "qwen3:8b", "context_length": 4096}]}).encode()
        with mock.patch("urllib.request.urlopen", return_value=resposta) as abrir:
            self.assertEqual(agente.contexto_ollama(), {"qwen3:8b": 4096})
        self.assertEqual(abrir.call_args.args[0], "http://localhost:11434/api/ps")
        with mock.patch("urllib.request.urlopen", side_effect=OSError("fora do ar")):
            self.assertEqual(agente.contexto_ollama(), {})


class ResumoDoRaciocinioTests(TestCase):
    def resumo(self):
        self.agora = 0.0
        return agente.ResumoDoRaciocinio(relogio=lambda: self.agora)

    def test_titulo_em_portugues(self):
        r = self.resumo()
        self.assertEqual(r.alimentar("**Avaliando a turma**\n\nVejo que..."), "Avaliando a turma")

    def test_pensamento_em_ingles_vira_frase_em_portugues(self):
        r = self.resumo()
        self.assertEqual(r.alimentar("Okay, the user wants to know. "), "Entendendo o pedido")
        self.agora = 2
        self.assertEqual(r.alimentar("Let me check the attendance and grades. "), "Analisando notas e frequência")
        self.agora = 4
        self.assertEqual(r.alimentar("I should suggest a tutoring intervention."), "Pensando na melhor intervenção")
        self.agora = 6
        self.assertIsNone(r.alimentar(" Tutoring seems right."))  # mesma frase: nada muda

    def test_nao_troca_rapido_demais(self):
        r = self.resumo()
        r.alimentar("the student")
        self.agora = 0.5
        self.assertIsNone(r.alimentar(" and the chart"))
        self.agora = 2
        self.assertEqual(r.alimentar(" chart"), "Preparando o gráfico")

    def test_titulo_em_ingles_e_ignorado(self):
        r = self.resumo()
        self.assertEqual(r.alimentar("**Checking a student risk** looking at dropout risk"), "Avaliando o risco de evasão")
        self.assertEqual(self.resumo().alimentar("**Revisando notas**"), "Revisando notas")


class StreamFalso:
    """Stream que registra se foi fechado (o botão Parar fecha a conexão com o modelo)."""

    def __init__(self, eventos):
        self.eventos = eventos
        self.fechado = False

    def __iter__(self):
        for e in self.eventos:
            yield e() if callable(e) else e

    def close(self):
        self.fechado = True


@override_settings(OPENAI_API_KEY="sk-teste", OPENAI_MODEL="gpt-6-luna", ATLAS_LIMITE_DIARIO=0)
class PararRespostaTests(BaseAtlas):
    PEDIDO = "pedido-teste-123"

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        relogio = iter(range(1000, 100000))
        patcher = mock.patch("atlas.views.time.monotonic", side_effect=lambda: next(relogio))
        patcher.start()
        self.addCleanup(patcher.stop)

    def apertar_parar(self):
        self.client.force_login(self.equipe)
        r = self.client.post("/api/atlas/parar/", json.dumps({"pedido": self.PEDIDO}), content_type="application/json")
        self.assertEqual(r.status_code, 204)
        return evento("response.output_text.delta", delta=" isso não deveria aparecer")

    def test_parar_guarda_o_que_ja_foi_escrito(self):
        stream = StreamFalso([
            evento("response.output_text.delta", delta="Começo da resposta."),
            self.apertar_parar,
            evento("response.output_text.delta", delta=" Nem isso."),
            evento("response.completed", response=SimpleNamespace(output=[])),
        ])
        cliente = SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: stream))
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            eventos = ler_eventos(self.perguntar("Oi", pedido=self.PEDIDO))
        self.assertEqual(texto_de(eventos), "Começo da resposta.")
        fim = eventos[-1]
        self.assertEqual(fim[0], "fim")
        self.assertTrue(fim[1]["mensagem"]["interrompida"])
        self.assertTrue(stream.fechado)
        salva = Mensagem.objects.get(id=fim[1]["mensagem"]["id"])
        self.assertEqual((salva.texto, salva.interrompida), ("Começo da resposta.", True))

    def test_parar_de_outra_resposta_nao_interrompe(self):
        from django.core.cache import cache

        from .views import _chave_parada

        cache.set(_chave_parada(self.equipe, "outro-pedido-999"), True)
        cliente = ClienteFalso([[evento("response.output_text.delta", delta="Resposta completa."),
                                 evento("response.completed", response=SimpleNamespace(output=[]))]])
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            eventos = ler_eventos(self.perguntar("Oi", pedido=self.PEDIDO))
        self.assertFalse(eventos[-1][1]["mensagem"]["interrompida"])
        self.assertEqual(texto_de(eventos), "Resposta completa.")

    def test_pedido_de_parada_um_pedido_antigo_nao_vale(self):
        from django.core.cache import cache

        from .views import _chave_parada

        cache.set(_chave_parada(self.equipe, self.PEDIDO), True)  # sobra de uma resposta anterior
        cliente = ClienteFalso([[evento("response.output_text.delta", delta="Resposta."),
                                 evento("response.completed", response=SimpleNamespace(output=[]))]])
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            eventos = ler_eventos(self.perguntar("Oi", pedido=self.PEDIDO))
        self.assertFalse(eventos[-1][1]["mensagem"]["interrompida"])

    def test_conexao_fechada_guarda_a_resposta_parcial(self):
        cliente = ClienteFalso([[evento("response.output_text.delta", delta="Parte 1."),
                                 evento("response.output_text.delta", delta=" Parte 2."),
                                 evento("response.completed", response=SimpleNamespace(output=[]))]])
        with mock.patch("atlas.agente.cliente_openai", return_value=cliente):
            r = self.perguntar("Oi")
            conteudo = iter(r.streaming_content)
            recebidos = [next(conteudo) for _ in range(3)]  # conversa, pergunta e o primeiro trecho
            r.close()  # o navegador cancelou
        self.assertIn(b"Parte 1.", recebidos[-1])
        salva = Mensagem.objects.filter(papel="atlas").get()
        self.assertTrue(salva.interrompida)
        self.assertEqual(salva.texto, "Parte 1.")

    def test_parar_exige_login_e_pedido_valido(self):
        r = self.client.post("/api/atlas/parar/", json.dumps({"pedido": self.PEDIDO}), content_type="application/json")
        self.assertEqual(r.status_code, 401)
        self.client.force_login(self.equipe)
        r = self.client.post("/api/atlas/parar/", json.dumps({"pedido": "x"}), content_type="application/json")
        self.assertEqual(r.status_code, 400)


@override_settings(OPENAI_API_KEY="", ATLAS_LIMITE_DIARIO=0)
class EditarPerguntaTests(BaseAtlas):
    def setUp(self):
        patcher = mock.patch("atlas.agente.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def conversa_com_duas_perguntas(self):
        eventos = ler_eventos(self.perguntar("Onde fica a Biblioteca?"))
        cid = eventos[-1][1]["conversa"]["id"]
        primeira = dict(eventos)["pergunta"]["id"]
        segunda = dict(ler_eventos(self.perguntar("E o Bloco C?", conversa=cid)))["pergunta"]["id"]
        return cid, primeira, segunda

    def editar(self, cid, mensagem_id, texto, user=None):
        return self.perguntar(texto, user=user, conversa=cid, editar=mensagem_id)

    def test_editar_a_ultima_pergunta_troca_a_pergunta_e_a_resposta(self):
        cid, _, segunda = self.conversa_com_duas_perguntas()
        eventos = ler_eventos(self.editar(cid, segunda, "E o Bloco D?"))
        self.assertIn("Bloco D", texto_de(eventos))
        dados = self.client.get(f"/api/atlas/conversas/{cid}/").json()
        self.assertEqual([m["texto"] for m in dados["mensagens"] if m["papel"] == "usuario"],
                         ["Onde fica a Biblioteca?", "E o Bloco D?"])
        self.assertEqual(len(dados["mensagens"]), 4)
        self.assertNotIn(segunda, [m["id"] for m in dados["mensagens"]])

    def test_editar_uma_pergunta_antiga_descarta_o_que_veio_depois(self):
        cid, primeira, _ = self.conversa_com_duas_perguntas()
        eventos = ler_eventos(self.editar(cid, primeira, "Onde fica o Bloco C?"))
        dados = self.client.get(f"/api/atlas/conversas/{cid}/").json()
        self.assertEqual([m["papel"] for m in dados["mensagens"]], ["usuario", "atlas"])
        self.assertEqual(dados["mensagens"][0]["texto"], "Onde fica o Bloco C?")
        self.assertEqual(eventos[-1][1]["conversa"]["titulo"], "Rota no campus")

    def test_nao_edita_pergunta_de_outra_pessoa_nem_resposta_do_atlas(self):
        cid, primeira, _ = self.conversa_com_duas_perguntas()
        resposta_atlas = Mensagem.objects.filter(conversa_id=cid, papel="atlas").first().id
        self.assertEqual(self.editar(cid, resposta_atlas, "x").status_code, 404)
        outra = User.objects.create_user("outra", password="x", is_staff=True)
        self.assertEqual(self.editar(cid, primeira, "x", user=outra).status_code, 404)
        self.assertEqual(Conversa.objects.get(id=cid).mensagens.count(), 4)

    @override_settings(ATLAS_LIMITE_DIARIO=2)
    def test_editar_no_limite_diario_nao_conta_duas_vezes(self):
        cid, _, segunda = self.conversa_com_duas_perguntas()
        self.assertEqual(self.perguntar("Mais uma", conversa=cid).status_code, 429)
        self.assertEqual(self.editar(cid, segunda, "E o Bloco D?").status_code, 200)
