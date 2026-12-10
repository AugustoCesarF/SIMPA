"""
Controle de acesso baseado em papéis (RBAC) para as APIs do SIMPA.

Papéis reconhecidos:
- Administrador (`is_superuser=True`): acesso total, incluindo exclusão de alunos e `/admin/`.
- Professor / Equipe (`is_staff=True`): gestão acadêmica, intervenções, turmas, avisos WhatsApp e comunidades.
- Aluno (`is_staff=False`): leitura do próprio desempenho (`/api/meu-desempenho/`), consulta de turmas/locais,
  participação em Dúvidas/Social e edição do próprio perfil (`/api/perfil/`).
"""
from rest_framework.permissions import BasePermission, SAFE_METHODS


def usuario_eh_equipe(user) -> bool:
    return bool(user and user.is_authenticated and (user.is_staff or user.is_superuser))


class IsEquipe(BasePermission):
    """Permite acesso somente a professores/equipe (is_staff) ou administradores (is_superuser)."""
    message = "Acesso restrito a professores e administradores."

    def has_permission(self, request, view):
        return usuario_eh_equipe(request.user)


class IsEquipeOuLeitura(BasePermission):
    """Leitura liberada para usuários autenticados; escrita restrita à equipe/professores."""
    message = "Somente professores ou administradores podem alterar estes dados."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return usuario_eh_equipe(request.user)
