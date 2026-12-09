"""
Telas de acesso do SIMPA (protótipo "Login"): entrar com e-mail (ou usuário) e senha,
"Lembre-se de mim", recuperação de senha por e-mail e sair.

Funciona para toda a equipe e para os alunos (o /admin/login/ só aceita a equipe).
"""
import logging

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

logger = logging.getLogger("simpa.acesso")
User = get_user_model()

MAX_TENTATIVAS = 8          # tentativas erradas seguidas por endereço de rede
JANELA_TENTATIVAS = 15 * 60  # segundos


def _proximo(request):
    """Para onde voltar depois de entrar (só endereços deste site)."""
    alvo = request.POST.get("next") or request.GET.get("next") or ""
    if alvo and url_has_allowed_host_and_scheme(alvo, allowed_hosts={request.get_host()},
                                                require_https=request.is_secure()):
        return alvo
    return ""


def _ip(request):
    # REMOTE_ADDR (e não X-Forwarded-For, que o próprio navegador pode inventar)
    return request.META.get("REMOTE_ADDR", "")


def _chave_tentativas(request):
    return f"simpa:login:falhas:{_ip(request)}"


def autenticar(request, identificador, senha):
    """Aceita o e-mail (sem diferenciar maiúsculas) ou o nome de usuário."""
    identificador = (identificador or "").strip()
    if not identificador or not senha:
        return None
    candidatos = list(User.objects.filter(email__iexact=identificador).values_list("username", flat=True)[:5])
    for username in candidatos + [identificador]:
        user = authenticate(request, username=username, password=senha)
        if user is not None:
            return user
    return None


@sensitive_post_parameters("senha")
@csrf_protect
@never_cache
def entrar(request):
    proximo = _proximo(request)
    if request.user.is_authenticated and request.method == "GET":
        return redirect(proximo or "/")

    contexto = {"proximo": proximo, "email": "", "lembrar": True, "erro": ""}
    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        senha = request.POST.get("senha", "")
        lembrar = bool(request.POST.get("lembrar"))
        contexto.update(email=email, lembrar=lembrar)
        chave = _chave_tentativas(request)
        if cache.get(chave, 0) >= MAX_TENTATIVAS:
            contexto["erro"] = "Muitas tentativas sem sucesso. Aguarde alguns minutos e tente de novo."
            return render(request, "acesso/entrar.html", contexto, status=429)
        if not email or not senha:
            contexto["erro"] = "Informe o e-mail e a senha."
            return render(request, "acesso/entrar.html", contexto, status=400)
        user = autenticar(request, email, senha)
        if user is None:
            cache.set(chave, cache.get(chave, 0) + 1, JANELA_TENTATIVAS)
            contexto["erro"] = "E-mail ou senha incorretos."
            return render(request, "acesso/entrar.html", contexto, status=401)
        cache.delete(chave)
        login(request, user)
        # Sem "Lembre-se de mim", a sessão termina quando o navegador é fechado
        request.session.set_expiry(None if lembrar else 0)
        return redirect(proximo or "/")
    return render(request, "acesso/entrar.html", contexto)


@require_POST
def sair(request):
    logout(request)
    messages.info(request, "Você saiu da sua conta.")
    return redirect("login")


# ---------------------------------------------------------------------------
# Recuperação de senha (views prontas do Django com as telas do SIMPA)
# ---------------------------------------------------------------------------
senha_esqueci = auth_views.PasswordResetView.as_view(
    template_name="acesso/senha_esqueci.html",
    email_template_name="acesso/senha_email.txt",
    subject_template_name="acesso/senha_assunto.txt",
    success_url=reverse_lazy("senha_enviada"),
)
senha_enviada = auth_views.PasswordResetDoneView.as_view(template_name="acesso/senha_enviada.html")
senha_nova = auth_views.PasswordResetConfirmView.as_view(
    template_name="acesso/senha_nova.html", success_url=reverse_lazy("senha_alterada"),
)
senha_alterada = auth_views.PasswordResetCompleteView.as_view(template_name="acesso/senha_alterada.html")
