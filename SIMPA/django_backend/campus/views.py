from decimal import Decimal, InvalidOperation

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response

from . import guia
from .models import LocalCampus, PontoCampus


def _ponto_dict(p):
    return {
        "id": p.id,
        "codigo": p.codigo,
        "nome": p.nome,
        "tipo": p.tipo,
        "descricao": p.descricao,
        "latitude": float(p.latitude),
        "longitude": float(p.longitude),
        "locais": [
            {"id": l.id, "nome": l.nome, "categoria": l.categoria,
             "piso": l.piso, "sala": l.sala, "endereco": l.endereco}
            for l in p.locais.all()
        ],
    }


@api_view(["GET"])
@permission_classes([AllowAny])
def api_campus(request):
    """Blocos, pontos de referência e locais do campus para a seção GPS."""
    pontos = PontoCampus.objects.filter(ativo=True).prefetch_related("locais")
    return Response({
        "campus": "UniEVANGÉLICA — Campus Anápolis",
        "centro": guia.CENTRO,
        "limites": guia.LIMITES,
        "categorias": dict(LocalCampus.CATEGORIAS),
        "pontos": [_ponto_dict(p) for p in pontos],
        "pode_ajustar": bool(request.user.is_authenticated and request.user.is_staff),
    })


@api_view(["PATCH"])
@permission_classes([IsAdminUser])
def api_campus_ponto(request, ponto_id):
    """Ajusta a posição de um ponto (modo "Ajustar pontos", somente equipe)."""
    ponto = PontoCampus.objects.filter(id=ponto_id).first()
    if not ponto:
        return Response({"detail": "Ponto não encontrado."}, status=status.HTTP_404_NOT_FOUND)
    erros = {}
    for campo, limite in (("latitude", 90), ("longitude", 180)):
        if campo not in request.data:
            continue
        try:
            valor = Decimal(str(request.data[campo])).quantize(Decimal("0.000001"))
        except (InvalidOperation, TypeError, ValueError):
            erros[campo] = ["Informe um número."]
            continue
        if abs(valor) > limite:
            erros[campo] = [f"Fora do intervalo ±{limite}."]
        else:
            setattr(ponto, campo, valor)
    if erros:
        return Response(erros, status=status.HTTP_400_BAD_REQUEST)
    ponto.save(update_fields=["latitude", "longitude", "atualizado_em"])
    return Response(_ponto_dict(ponto))
