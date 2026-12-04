"""
Telas de acesso do SIMPA (protótipo "Login"): entrar com e-mail (ou usuário) e senha,
"Lembre-se de mim", recuperação de senha por e-mail, entrar com Google e sair.

Funciona para toda a equipe e para os alunos (o /admin/login/ só aceita a equipe).
"""
import json
import logging
import secrets
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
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


# ---------------------------------------------------------------------------
# Entrar com Google (OAuth 2.0 / OpenID Connect, sem bibliotecas extras)
# ---------------------------------------------------------------------------
GOOGLE_AUTORIZAR = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_USUARIO = "https://openidconnect.googleapis.com/v1/userinfo"


def google_configurado():
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def _retorno_google(request):
    return request.build_absolute_uri(reverse("login_google_retorno"))


def google_inicio(request):
    if not google_configurado():
        messages.error(request, "O login com Google ainda não foi configurado neste servidor. Entre com e-mail e senha.")
        return redirect(f"{reverse('login')}?next={urllib.parse.quote(_proximo(request))}" if _proximo(request) else "login")
    estado = secrets.token_urlsafe(24)
    request.session["google_oauth"] = {"estado": estado, "proximo": _proximo(request)}
    parametros = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": _retorno_google(request),
        "response_type": "code",
        "scope": "openid email profile",
        "state": estado,
        "prompt": "select_account",
    }
    return redirect(f"{GOOGLE_AUTORIZAR}?{urllib.parse.urlencode(parametros)}")


def _post_json(url, dados):
    corpo = urllib.parse.urlencode(dados).encode()
    pedido = urllib.request.Request(url, data=corpo, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(pedido, timeout=10) as resp:
        return json.loads(resp.read().decode())


def _get_json(url, token):
    pedido = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(pedido, timeout=10) as resp:
        return json.loads(resp.read().decode())


@never_cache
def google_retorno(request):
    dados = request.session.pop("google_oauth", None) or {}
    falha = "Não foi possível entrar com o Google. Tente de novo."
    if not google_configurado() or not dados or request.GET.get("state") != dados.get("estado"):
        messages.error(request, falha)
        return redirect("login")
    if request.GET.get("error") or not request.GET.get("code"):
        messages.info(request, "O login com Google foi cancelado.")
        return redirect("login")
    try:
        token = _post_json(GOOGLE_TOKEN, {
            "code": request.GET["code"],
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": _retorno_google(request),
            "grant_type": "authorization_code",
        })
        perfil = _get_json(GOOGLE_USUARIO, token["access_token"])
    except (urllib.error.URLError, KeyError, ValueError, TimeoutError) as erro:
        logger.warning("Login com Google falhou: %s", erro)
        messages.error(request, falha)
        return redirect("login")

    email = (perfil.get("email") or "").strip()
    if not email or not perfil.get("email_verified"):
        messages.error(request, "A conta Google não tem um e-mail verificado.")
        return redirect("login")
    # Só entra quem já tem conta no SIMPA com este e-mail (não cria contas automaticamente)
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user is None:
        messages.error(request, f"Nenhuma conta do SIMPA usa o e-mail {email}. Peça acesso à coordenação.")
        return redirect("login")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect(dados.get("proximo") or "/")
