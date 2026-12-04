from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from .models import LocalCampus, PontoCampus


class CampusAPITestCase(TestCase):
    """Seção GPS — /api/campus/ (dados do Guia Acadêmico carregados pela migração)."""

    def setUp(self):
        self.client = APIClient()

    def test_lista_pontos_e_locais_do_guia(self):
        r = self.client.get("/api/campus/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        codigos = {p["codigo"] for p in r.data["pontos"]}
        self.assertTrue({"A", "B", "C", "E", "I", "J", "FTT", "1", "5"} <= codigos)
        self.assertFalse({"K", "M", "N", "O", "Q", "R", "CT"} & codigos)
        ftt = next(p for p in r.data["pontos"] if p["codigo"] == "FTT")
        self.assertEqual(ftt["descricao"], "Fábrica de Tecnologia Turing")
        bloco_h = next(p for p in r.data["pontos"] if p["codigo"] == "H")
        cursos_h = {l["nome"]: l["endereco"] for l in bloco_h["locais"] if l["categoria"] == "cursos"}
        self.assertEqual(cursos_h["Inteligência Artificial"], "Bloco H, Piso 1")
        self.assertEqual(cursos_h["Engenharia de Software"], "Bloco H, Piso 1")
        bloco_b = next(p for p in r.data["pontos"] if p["codigo"] == "B")
        adm = next(l for l in bloco_b["locais"] if l["nome"] == "Administração")
        self.assertEqual(adm["endereco"], "Bloco B, Piso 4, Sala 401")
        self.assertFalse(r.data["pode_ajustar"])
        self.assertEqual(len(r.data["limites"]), 4)

    def test_ajustar_posicao_exige_equipe(self):
        ponto = PontoCampus.objects.get(codigo="A")
        url = f"/api/campus/pontos/{ponto.id}/"
        self.assertIn(self.client.patch(url, {"latitude": -16.29}, format="json").status_code, (401, 403))
        self.client.force_authenticate(User.objects.create_user(username="aluno", password="senha_segura_123"))
        self.assertEqual(self.client.patch(url, {"latitude": -16.29}, format="json").status_code, 403)
        self.client.force_authenticate(User.objects.create_user(username="equipe", password="senha_segura_123", is_staff=True))
        r = self.client.patch(url, {"latitude": -16.2951234, "longitude": -48.9447}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        ponto.refresh_from_db()
        self.assertEqual(str(ponto.latitude), "-16.295123")
        self.assertEqual(self.client.patch(url, {"latitude": 120}, format="json").status_code, 400)
        self.assertTrue(self.client.get("/api/campus/").data["pode_ajustar"])

    def test_locais_apontam_para_blocos_existentes(self):
        self.assertEqual(LocalCampus.objects.filter(ponto__ativo=False).count(), 0)
        self.assertGreaterEqual(LocalCampus.objects.count(), 38)
