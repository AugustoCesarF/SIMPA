from django.db import transaction
from rest_framework import viewsets, filters, status
from rest_framework.response import Response

from config.permissions import IsEquipeOuLeitura
from .models import Estudante
from .serializers import EstudanteSerializer


class EstudanteViewSet(viewsets.ModelViewSet):
    queryset = Estudante.objects.all().prefetch_related("turmas").order_by("nome")
    serializer_class = EstudanteSerializer
    permission_classes = [IsEquipeOuLeitura]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["nome", "matricula", "cpf", "email", "curso"]
    ordering_fields = ["nome", "matricula", "criado_em"]

    def destroy(self, request, *args, **kwargs):
        """
        Exclusão definitiva do aluno (fluxo "Excluir aluno" da tela Alunos — exclusivo de administradores).
        Os registros acadêmicos usam ``on_delete=PROTECT``; por isso são apagados
        explicitamente, na mesma transação, antes do estudante.
        """
        if not request.user.is_superuser:
            return Response(
                {"detail": "Exclusão definitiva de alunos é restrita a administradores."},
                status=status.HTTP_403_FORBIDDEN,
            )
        estudante = self.get_object()
        with transaction.atomic():
            removidos = estudante.registros_academicos.count()
            estudante.registros_academicos.all().delete()
            estudante.delete()
        return Response(
            {"message": "Aluno excluído.", "registros_removidos": removidos},
            status=status.HTTP_200_OK,
        )
