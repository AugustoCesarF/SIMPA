"""
Social → Comunidades (protótipo do Figma).

Canais por curso com publicações (texto, link ou enquete), curtidas, votos e
comentários. Ler é aberto; publicar, curtir, votar e comentar exigem login.
"""
import functools
import mimetypes
import os
import zlib
from datetime import timedelta

from django.db import DatabaseError, transaction
from django.http import FileResponse, Http404
from django.db.models import Count, F, Q
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from estudantes.models import Estudante
from .models import (
    AdministradorComunidade, Comentario, Comunidade, Curtida, MembroComunidade, OpcaoEnquete, ParticipanteComunidade, RemocaoMembro,
    PedidoEntrada, Postagem, PostagemOculta, VotoEnquete,
)

MAX_TEXTO = 3000
MAX_OPCOES = 6
MAX_IMAGEM = 5 * 1024 * 1024
EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
CANAIS = dict(Postagem.CANAIS)
# Duração da enquete (horas); 0 = sem prazo
DURACOES = {1, 6, 24, 72, 168, 0}


def _validar_imagem(arquivo, campo):
    """Aceita só imagens comuns (sem SVG, que pode carregar script) de até 5 MB."""
    if not arquivo:
        return None
    ext = os.path.splitext(arquivo.name or "")[1].lower()
    tipo = (getattr(arquivo, "content_type", "") or "").lower()
    if ext not in EXTENSOES_IMAGEM or not tipo.startswith("image/") or "svg" in tipo:
        return {campo: ["Envie uma imagem JPG, PNG, GIF ou WebP."]}
    if arquivo.size > MAX_IMAGEM:
        return {campo: ["A imagem deve ter no máximo 5 MB."]}
    return None


def _url_arquivo(tipo, obj_id, arquivo):
    if not arquivo:
        return ""
    # O nome do arquivo entra na URL só para invalidar o cache quando ele muda
    return f"/api/social/arquivos/{tipo}/{obj_id}/?v={zlib.crc32(arquivo.name.encode())}"


def _simbolo(c):
    """Ícone padrão quando a comunidade não enviou um."""
    nome = f"{c.nome} {c.curso}".lower()
    if "intelig" in nome or " ia" in f" {nome}":
        return "cpu-ai"
    if "software" in nome or "computa" in nome or "sistemas" in nome:
        return "janela"
    return "comunidade"


def _comunidade_dict(c, user, membros=None):
    gerenciar = _pode_gerenciar(user, c)
    membro = _membro(user, c)
    return {"id": c.id, "nome": c.nome, "descricao": c.descricao, "curso": c.curso, "cor": c.cor,
            "verificada": c.verificada, "instagram": c.instagram, "whatsapp": c.whatsapp,
            "banner": _url_arquivo("banner", c.id, c.banner), "icone": _url_arquivo("icone", c.id, c.icone),
            "simbolo": _simbolo(c),
            "membros": membros if membros is not None else _total_membros(c),
            "membro": membro,
            "pedido": bool(user.is_authenticated and not membro and c.pedidos.filter(user=user).exists()),
            "pedidos": c.pedidos.count() if gerenciar else 0,
            "pode_participar": bool(user.is_authenticated and (user.is_staff or membro)),
            "pode_adicionar": gerenciar, "pode_gerenciar": gerenciar}


def _membro(user, c):
    """Administra a comunidade ou entrou pela seção Explorar."""
    return bool(user.is_authenticated and (c.administradores.filter(user=user).exists()
                                           or c.participantes.filter(user=user).exists()))


def _participantes(c):
    """Contas que entraram pelo Explorar e não são administradoras."""
    admins = set(c.administradores.values_list("user_id", flat=True))
    return [p.user for p in c.participantes.select_related("user", "user__perfil") if p.user_id not in admins]


def _total_membros(c):
    return c.administradores.count() + len(_alunos(c)) + len(_participantes(c))


def _negar_fora(request, c):
    """Publicar, votar, curtir e comentar: só quem está na comunidade (ou a equipe)."""
    negado = _negar_anonimo(request)
    if negado:
        return negado
    if not (request.user.is_staff or _membro(request.user, c)):
        return Response({"detail": "Peça para entrar nesta comunidade (no campo de mensagem dela) para participar.", "codigo": "nao_membro"},
                        status=status.HTTP_403_FORBIDDEN)
    return None


MSG_SEM_TABELAS = ("As tabelas da Comunidade ainda não existem neste banco. "
                   "Pare o servidor, rode “python manage.py migrate” e inicie de novo.")


def _banco_pronto(view):
    """Responde 503 com instrução clara quando as migrações da Comunidade não foram aplicadas."""
    @functools.wraps(view)
    def envolvida(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except DatabaseError:
            return Response({"detail": MSG_SEM_TABELAS, "codigo": "migracao_pendente"},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return envolvida


def _nome(user):
    return user.get_full_name() or user.username


def _iniciais(nome):
    return (str(nome).strip()[:1] or "?").upper()


def _avatar(user):
    perfil = getattr(user, "perfil", None)
    return getattr(perfil, "avatar_url", "") or ""


def _papel(user, admins):
    if user.id in admins:
        return admins[user.id] or "Professor"
    return "Equipe" if user.is_staff else "Estudante"


def _pessoa(user, admins):
    nome = _nome(user)
    return {"id": user.id, "nome": nome, "iniciais": _iniciais(nome), "avatar": _avatar(user), "papel": _papel(user, admins)}


def _admins(comunidade):
    return {a.user_id: a.papel for a in comunidade.administradores.all()}


def _alunos(comunidade):
    """Estudantes do curso vinculado + os adicionados à mão (banco; ou a demonstração enquanto o banco está vazio)."""
    if Estudante.objects.exists():
        filtro = Q(comunidades__comunidade=comunidade)
        if comunidade.curso:
            # Alunos do curso, menos os tirados em "Gerenciar membros"
            filtro |= Q(ativo=True, curso=comunidade.curso) & ~Q(remocoes_comunidade__comunidade=comunidade)
        alunos = Estudante.objects.filter(filtro).distinct().order_by("nome").values_list("id", "nome")
    elif comunidade.curso:
        from registros.views import DEMO_ALUNOS
        alunos = sorted(((None, a["nome"]) for a in DEMO_ALUNOS if a.get("curso") == comunidade.curso), key=lambda a: a[1])
    else:
        alunos = []
    return [{"id": i, "nome": n, "iniciais": _iniciais(n), "papel": "Estudante"} for i, n in alunos]


def _pode_gerenciar(user, comunidade):
    """Equipe (staff) ou administradores da comunidade podem adicionar membros."""
    return bool(user.is_authenticated and (user.is_staff or comunidade.administradores.filter(user=user).exists()))


def _negar_anonimo(request):
    if not request.user.is_authenticated:
        return Response({"detail": "Entre com sua conta para participar da comunidade."},
                        status=status.HTTP_401_UNAUTHORIZED)
    return None


def _postagem_dict(p, user, admins):
    opcoes = []
    total = 0
    meu_voto = None
    if p.eh_enquete:
        contagem = {o.id: o.n for o in p.opcoes.annotate(n=Count("votos"))}
        total = sum(contagem.values())
        for o in p.opcoes.all():
            n = contagem.get(o.id, 0)
            opcoes.append({"id": o.id, "texto": o.texto, "votos": n, "percentual": round(100 * n / total) if total else 0})
        if user.is_authenticated:
            meu_voto = p.votos.filter(user=user).values_list("opcao_id", flat=True).first()
    return {
        "id": p.id,
        "autor": _pessoa(p.autor, admins),
        "texto": p.texto,
        "link": p.link,
        "eh_enquete": p.eh_enquete,
        "canal": p.canal,
        "imagem": _url_arquivo("imagem", p.id, p.imagem),
        "encerra_em": p.encerra_em.isoformat() if p.encerra_em else None,
        "encerrada": bool(p.encerra_em and p.encerra_em <= timezone.now()),
        "opcoes": opcoes,
        "total_votos": total,
        "meu_voto": meu_voto,
        "criada_em": p.criada_em.isoformat(),
        "editada": bool(p.editada_em),
        "curtidas": p.n_curtidas,
        "curti": bool(user.is_authenticated and p.curtidas.filter(user=user).exists()),
        "comentarios": p.n_comentarios,
        "pode_editar": bool(user.is_authenticated and user.id == p.autor_id),
        "pode_excluir": bool(user.is_authenticated and (user.id == p.autor_id or user.is_staff)),
        "pode_ocultar": bool(user.is_authenticated and user.id != p.autor_id),
    }


def _postagens(comunidade):
    return (Postagem.objects.filter(comunidade=comunidade)
            .select_related("autor", "autor__perfil")
            .prefetch_related("opcoes")
            .annotate(n_curtidas=Count("curtidas", distinct=True), n_comentarios=Count("comentarios", distinct=True)))


# ---------------------------------------------------------------------------
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@_banco_pronto
def comunidades(request):
    user = request.user
    if request.method == "POST":
        if not (user.is_authenticated and user.is_staff):
            return Response({"detail": "Só professores e a equipe (staff) podem criar comunidades."},
                            status=status.HTTP_403_FORBIDDEN)
        nome = str(request.data.get("nome") or "").strip()[:120]
        if not nome:
            return Response({"nome": ["Informe o nome da comunidade."]}, status=status.HTTP_400_BAD_REQUEST)
        if Comunidade.objects.filter(nome__iexact=nome).exists():
            return Response({"nome": ["Já existe uma comunidade com esse nome."]}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            c = Comunidade.objects.create(
                nome=nome,
                descricao=str(request.data.get("descricao") or "").strip()[:255],
                curso=str(request.data.get("curso") or "").strip()[:150],
                criada_por=user,
            )
            AdministradorComunidade.objects.create(comunidade=c, user=user, papel="Professor")
        return Response({"id": c.id, "nome": c.nome}, status=status.HTTP_201_CREATED)

    dados = [_comunidade_dict(c, user) for c in Comunidade.objects.prefetch_related("administradores")]
    nome = _nome(user) if user.is_authenticated else ""
    return Response({
        "comunidades": dados,
        "canais": [{"id": k, "nome": v} for k, v in Postagem.CANAIS],
        "usuario": {"autenticado": user.is_authenticated, "id": user.id if user.is_authenticated else None,
                    "nome": nome, "iniciais": _iniciais(nome) if nome else "",
                    "avatar": _avatar(user) if user.is_authenticated else "", "pode_criar": bool(user.is_authenticated and user.is_staff)},
    })


@api_view(["PATCH", "DELETE"])
@permission_classes([AllowAny])
@_banco_pronto
def comunidade(request, comunidade_id):
    """Editar (nome, descrição e ícone; banner e canais oficiais continuam aceitos pela API) ou excluir —
    equipe ou administradores da comunidade."""
    negado = _negar_anonimo(request)
    if negado:
        return negado
    c = Comunidade.objects.filter(id=comunidade_id).first()
    if not c:
        return Response({"detail": "Comunidade não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    if not _pode_gerenciar(request.user, c):
        return Response({"detail": "Só os administradores da comunidade e a equipe podem alterá-la."},
                        status=status.HTTP_403_FORBIDDEN)
    if request.method == "DELETE":
        for campo in (c.banner, c.icone):
            if campo:
                campo.delete(save=False)
        for p in c.postagens.exclude(imagem=""):
            p.imagem.delete(save=False)
        c.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    d = request.data
    erros = {}
    if "nome" in d:
        nome = str(d.get("nome") or "").strip()[:120]
        if not nome:
            erros["nome"] = ["Informe o nome da comunidade."]
        elif Comunidade.objects.filter(nome__iexact=nome).exclude(id=c.id).exists():
            erros["nome"] = ["Já existe uma comunidade com esse nome."]
        else:
            c.nome = nome
    if "descricao" in d:
        c.descricao = str(d.get("descricao") or "").strip()[:255]
    for rede in ("instagram", "whatsapp"):
        if rede in d:
            url = str(d.get(rede) or "").strip()
            if url and not url.lower().startswith(("http://", "https://")):
                erros[rede] = ["O link deve começar com https://."]
            else:
                setattr(c, rede, url[:300])
    novos = {}
    for campo in ("banner", "icone"):
        arquivo = request.FILES.get(campo)
        erro = _validar_imagem(arquivo, campo)
        if erro:
            erros.update(erro)
        elif arquivo:
            novos[campo] = arquivo
    if erros:
        return Response(erros, status=status.HTTP_400_BAD_REQUEST)
    for campo, arquivo in novos.items():
        antigo = getattr(c, campo)
        if antigo:
            antigo.delete(save=False)
        getattr(c, campo).save(arquivo.name, arquivo, save=False)
    for campo in ("banner", "icone"):
        if str(d.get(f"remover_{campo}") or "") in ("1", "true") and campo not in novos and getattr(c, campo):
            getattr(c, campo).delete(save=False)
    c.save()
    return Response(_comunidade_dict(c, request.user))


def arquivo(request, tipo, obj_id):
    """Entrega banners, ícones e imagens das publicações (funciona com DEBUG desligado)."""
    try:
        if tipo in ("banner", "icone"):
            f = getattr(Comunidade.objects.get(id=obj_id), tipo)
        elif tipo == "imagem":
            f = Postagem.objects.get(id=obj_id).imagem
        else:
            raise Http404
        if not f:
            raise Http404
        resposta = FileResponse(f.open("rb"), content_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream")
    except (Comunidade.DoesNotExist, Postagem.DoesNotExist, FileNotFoundError, DatabaseError):
        raise Http404
    resposta["X-Content-Type-Options"] = "nosniff"
    resposta["Cache-Control"] = "private, max-age=86400"
    return resposta


@api_view(["GET", "POST", "DELETE"])
@permission_classes([AllowAny])
@_banco_pronto
def membros(request, comunidade_id):
    c = Comunidade.objects.filter(id=comunidade_id).first()
    if not c:
        return Response({"detail": "Comunidade não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "DELETE":
        # "Gerenciar membros" (Editar comunidade): tira um aluno ({"estudante": id}; o do curso vinculado fica
        # registrado em RemocaoMembro) ou uma conta que entrou por pedido ({"conta": id}). Administradores não saem por aqui.
        negado = _negar_anonimo(request)
        if negado:
            return negado
        if not _pode_gerenciar(request.user, c):
            return Response({"detail": "Só os administradores da comunidade e a equipe podem remover membros."},
                            status=status.HTTP_403_FORBIDDEN)
        estudante, conta = str(request.data.get("estudante") or ""), str(request.data.get("conta") or "")
        if estudante.isdigit():
            eid = int(estudante)
            removidos, _ = MembroComunidade.objects.filter(comunidade=c, estudante_id=eid).delete()
            if c.curso and Estudante.objects.filter(id=eid, ativo=True, curso=c.curso).exists():
                _, criada = RemocaoMembro.objects.get_or_create(comunidade=c, estudante_id=eid,
                                                                defaults={"removido_por": request.user})
                removidos += criada
        elif conta.isdigit():
            removidos, _ = (ParticipanteComunidade.objects.filter(comunidade=c, user_id=int(conta))
                            .exclude(user_id__in=c.administradores.values_list("user_id", flat=True)).delete())
        else:
            return Response({"detail": "Informe o membro a remover."}, status=status.HTTP_400_BAD_REQUEST)
        if not removidos:
            return Response({"detail": "Este membro não pode ser removido aqui."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_membros_dict(c, request.user))
    if request.method == "POST":
        negado = _negar_anonimo(request)
        if negado:
            return negado
        if not _pode_gerenciar(request.user, c):
            return Response({"detail": "Só os administradores da comunidade e a equipe podem adicionar membros."},
                            status=status.HTTP_403_FORBIDDEN)
        ids = [int(i) for i in (request.data.get("estudantes") or []) if str(i).isdigit()]
        if not ids:
            return Response({"estudantes": ["Selecione ao menos um aluno."]}, status=status.HTTP_400_BAD_REQUEST)
        novos = 0
        RemocaoMembro.objects.filter(comunidade=c, estudante_id__in=ids).delete()  # quem foi tirado volta
        for e in Estudante.objects.filter(id__in=ids):
            _, criado = MembroComunidade.objects.get_or_create(comunidade=c, estudante=e,
                                                               defaults={"adicionado_por": request.user})
            novos += criado
        return Response({**_membros_dict(c, request.user), "adicionados": novos}, status=status.HTTP_201_CREATED)
    return Response(_membros_dict(c, request.user))


def _membros_dict(c, user):
    admins = _admins(c)
    administradores = [{**_pessoa(a.user, admins), "voce": a.user_id == user.id}
                       for a in c.administradores.select_related("user", "user__perfil")]
    alunos = _alunos(c)
    contas = [{**_pessoa(u, admins), "voce": u.id == user.id} for u in _participantes(c)]
    gerenciar = _pode_gerenciar(user, c)
    if gerenciar:
        # Quem pode sair por "Gerenciar membros": todos menos os administradores (os alunos da demonstração,
        # sem cadastro no banco, não têm id e ficam de fora)
        for conta in contas:
            conta["removivel"] = {"conta": conta["id"]}
        for aluno in alunos:
            if aluno["id"]:
                aluno["removivel"] = {"estudante": aluno["id"]}
    pedidos = ([{**_pessoa(p.user, admins), "id": p.id, "user_id": p.user_id, "criado_em": p.criado_em.isoformat()}
                for p in c.pedidos.select_related("user", "user__perfil")] if gerenciar else [])
    return {"total": len(administradores) + len(alunos) + len(contas), "administradores": administradores,
            "alunos": contas + alunos, "pedidos": pedidos, "pode_adicionar": gerenciar}


@api_view(["POST", "DELETE"])
@permission_classes([AllowAny])
@_banco_pronto
def entrar(request, comunidade_id):
    """"Pedir para entrar" (POST) ou cancelar o pedido (DELETE). A equipe (staff) entra direto."""
    negado = _negar_anonimo(request)
    if negado:
        return negado
    c = Comunidade.objects.filter(id=comunidade_id).first()
    if not c:
        return Response({"detail": "Comunidade não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    user = request.user
    if request.method == "DELETE":
        PedidoEntrada.objects.filter(comunidade=c, user=user).delete()
        return Response(_comunidade_dict(c, user))
    if _membro(user, c):
        return Response({"detail": "Você já participa desta comunidade."}, status=status.HTTP_400_BAD_REQUEST)
    if user.is_staff:
        ParticipanteComunidade.objects.get_or_create(comunidade=c, user=user)
        PedidoEntrada.objects.filter(comunidade=c, user=user).delete()
    else:
        PedidoEntrada.objects.get_or_create(comunidade=c, user=user)
    return Response(_comunidade_dict(c, user), status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([AllowAny])
@_banco_pronto
def responder_pedido(request, comunidade_id, pedido_id):
    """Administradores e equipe aceitam ou recusam um pedido para entrar."""
    negado = _negar_anonimo(request)
    if negado:
        return negado
    p = PedidoEntrada.objects.select_related("comunidade").filter(id=pedido_id, comunidade_id=comunidade_id).first()
    if not p:
        return Response({"detail": "Pedido não encontrado."}, status=status.HTTP_404_NOT_FOUND)
    if not _pode_gerenciar(request.user, p.comunidade):
        return Response({"detail": "Só os administradores da comunidade e a equipe podem responder pedidos."},
                        status=status.HTTP_403_FORBIDDEN)
    acao = str(request.data.get("acao") or "")
    if acao not in ("aceitar", "recusar"):
        return Response({"acao": ["Use “aceitar” ou “recusar”."]}, status=status.HTTP_400_BAD_REQUEST)
    if acao == "aceitar":
        ParticipanteComunidade.objects.get_or_create(comunidade=p.comunidade, user=p.user)
    p.delete()
    return Response(_membros_dict(p.comunidade, request.user))


@api_view(["GET"])
@permission_classes([AllowAny])
@_banco_pronto
def candidatos(request, comunidade_id):
    """Alunos cadastrados que ainda não são membros (lista do modal "Adicionar membros")."""
    c = Comunidade.objects.filter(id=comunidade_id).first()
    if not c:
        return Response({"detail": "Comunidade não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    if not _pode_gerenciar(request.user, c):
        return Response({"detail": "Só os administradores da comunidade e a equipe podem adicionar membros."},
                        status=status.HTTP_403_FORBIDDEN)
    ja = {a["id"] for a in _alunos(c)}
    qs = Estudante.objects.filter(ativo=True).exclude(id__in=ja).order_by("nome")
    busca = (request.query_params.get("busca") or "").strip()
    if busca:
        qs = qs.filter(Q(nome__icontains=busca) | Q(matricula__icontains=busca) | Q(curso__icontains=busca))
    return Response({"alunos": [{"id": e.id, "nome": e.nome, "matricula": e.matricula, "curso": e.curso,
                                 "iniciais": _iniciais(e.nome)} for e in qs[:200]],
                     "banco": Estudante.objects.exists()})


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@_banco_pronto
def postagens(request, comunidade_id):
    c = Comunidade.objects.filter(id=comunidade_id).first()
    if not c:
        return Response({"detail": "Comunidade não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    user = request.user

    if request.method == "POST":
        negado = _negar_fora(request, c)
        if negado:
            return negado
        d = request.data
        texto = str(d.get("texto") or "").strip()
        link = str(d.get("link") or "").strip()
        bruto = d.getlist("opcoes") if hasattr(d, "getlist") else (d.get("opcoes") or [])
        opcoes = [str(o).strip()[:120] for o in bruto if str(o).strip()]
        canal = str(d.get("canal") or "geral")
        imagem = request.FILES.get("imagem")
        try:
            duracao = int(d.get("duracao") if d.get("duracao") not in (None, "") else 24)
        except (TypeError, ValueError):
            duracao = -1
        erros = _validar_imagem(imagem, "imagem") or {}
        if canal not in CANAIS:
            erros["canal"] = ["Canal inválido."]
        if opcoes and duracao not in DURACOES:
            erros["duracao"] = ["Duração inválida."]
        if len(texto) > MAX_TEXTO:
            erros["texto"] = [f"Use no máximo {MAX_TEXTO} caracteres."]
        if link and not link.lower().startswith(("http://", "https://")):
            erros["link"] = ["O link deve começar com http:// ou https://."]
        if opcoes and (len(opcoes) < 2 or len(opcoes) > MAX_OPCOES):
            erros["opcoes"] = [f"A enquete precisa de 2 a {MAX_OPCOES} opções."]
        if opcoes and not texto:
            erros["texto"] = ["Escreva a pergunta da enquete."]
        if opcoes and imagem:
            erros["imagem"] = ["Publique a imagem separada da enquete."]
        if not texto and not link and not imagem:
            erros["texto"] = ["Escreva algo para publicar."]
        if erros:
            return Response(erros, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            p = Postagem(comunidade=c, autor=user, texto=texto, link=link, eh_enquete=bool(opcoes), canal=canal,
                         encerra_em=timezone.now() + timedelta(hours=duracao) if opcoes and duracao else None)
            if imagem:
                p.imagem.save(imagem.name, imagem, save=False)
            p.save()
            for i, o in enumerate(opcoes):
                OpcaoEnquete.objects.create(postagem=p, texto=o, ordem=i)
            # Professores que publicam no canal passam a administrá-lo
            if user.is_staff:
                AdministradorComunidade.objects.get_or_create(comunidade=c, user=user, defaults={"papel": "Professor"})
        p = _postagens(c).get(id=p.id)
        return Response(_postagem_dict(p, user, _admins(c)), status=status.HTTP_201_CREATED)

    qs = _postagens(c)
    canal = request.query_params.get("canal")
    if canal in CANAIS:
        qs = qs.filter(canal=canal)
    if user.is_authenticated:
        qs = qs.exclude(ocultacoes__user=user)
    busca = (request.query_params.get("busca") or "").strip()
    if busca:
        qs = qs.filter(Q(texto__icontains=busca) | Q(autor__first_name__icontains=busca)
                       | Q(autor__last_name__icontains=busca) | Q(autor__username__icontains=busca)
                       | Q(opcoes__texto__icontains=busca)).distinct()
    ordem = request.query_params.get("ordem") or "recentes"
    qs = {"antigas": qs.order_by("criada_em"),
          "populares": qs.annotate(popularidade=F("n_curtidas") + F("n_comentarios")).order_by("-popularidade", "-criada_em"),
          "curtidas": qs.order_by("-n_curtidas", "-criada_em"),
          "comentarios": qs.order_by("-n_comentarios", "-criada_em")}.get(ordem, qs.order_by("-criada_em"))
    admins = _admins(c)
    return Response({"comunidade": _comunidade_dict(c, user),
                     "postagens": [_postagem_dict(p, user, admins) for p in qs[:100]]})


def _achar_postagem(postagem_id):
    return Postagem.objects.select_related("comunidade").filter(id=postagem_id).first()


@api_view(["PATCH", "DELETE"])
@permission_classes([AllowAny])
@_banco_pronto
def postagem(request, postagem_id):
    negado = _negar_anonimo(request)
    if negado:
        return negado
    p = _achar_postagem(postagem_id)
    if not p:
        return Response({"detail": "Publicação não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "PATCH":
        if request.user.id != p.autor_id:
            return Response({"detail": "Só o autor pode editar esta publicação."}, status=status.HTTP_403_FORBIDDEN)
        texto = str(request.data.get("texto", p.texto) or "").strip()
        link = str(request.data.get("link", p.link) or "").strip()
        erros = {}
        if len(texto) > MAX_TEXTO:
            erros["texto"] = [f"Use no máximo {MAX_TEXTO} caracteres."]
        if link and not link.lower().startswith(("http://", "https://")):
            erros["link"] = ["O link deve começar com http:// ou https://."]
        if p.eh_enquete and not texto:
            erros["texto"] = ["Escreva o título da enquete."]
        if not p.eh_enquete and not texto and not link:
            erros["texto"] = ["A publicação não pode ficar vazia."]
        if erros:
            return Response(erros, status=status.HTTP_400_BAD_REQUEST)
        if (texto, link) != (p.texto, p.link):
            p.texto, p.link, p.editada_em = texto, link, timezone.now()
            p.save(update_fields=["texto", "link", "editada_em"])
        p = _postagens(p.comunidade).get(id=p.id)
        return Response(_postagem_dict(p, request.user, _admins(p.comunidade)))
    if not (request.user.id == p.autor_id or request.user.is_staff):
        return Response({"detail": "Só o autor ou a equipe pode excluir esta publicação."}, status=status.HTTP_403_FORBIDDEN)
    if p.imagem:
        p.imagem.delete(save=False)
    p.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST", "DELETE"])
@permission_classes([AllowAny])
@_banco_pronto
def ocultar(request, postagem_id):
    """POST oculta a publicação para quem pediu; DELETE desfaz."""
    negado = _negar_anonimo(request)
    if negado:
        return negado
    p = _achar_postagem(postagem_id)
    if not p:
        return Response({"detail": "Publicação não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "DELETE":
        PostagemOculta.objects.filter(postagem=p, user=request.user).delete()
        return Response({"oculta": False})
    if p.autor_id == request.user.id:
        return Response({"detail": "Você não pode ocultar a própria publicação."}, status=status.HTTP_400_BAD_REQUEST)
    PostagemOculta.objects.get_or_create(postagem=p, user=request.user)
    return Response({"oculta": True})


@api_view(["POST"])
@permission_classes([AllowAny])
@_banco_pronto
def curtir(request, postagem_id):
    negado = _negar_anonimo(request)
    if negado:
        return negado
    p = _achar_postagem(postagem_id)
    if not p:
        return Response({"detail": "Publicação não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    negado = _negar_fora(request, p.comunidade)
    if negado:
        return negado
    curtida, criada = Curtida.objects.get_or_create(postagem=p, user=request.user)
    if not criada:
        curtida.delete()
    return Response({"curti": criada, "curtidas": p.curtidas.count()})


@api_view(["POST"])
@permission_classes([AllowAny])
@_banco_pronto
def votar(request, postagem_id):
    negado = _negar_anonimo(request)
    if negado:
        return negado
    p = _achar_postagem(postagem_id)
    if not p or not p.eh_enquete:
        return Response({"detail": "Enquete não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    negado = _negar_fora(request, p.comunidade)
    if negado:
        return negado
    if p.encerra_em and p.encerra_em <= timezone.now():
        return Response({"detail": "Esta enquete já foi encerrada."}, status=status.HTTP_400_BAD_REQUEST)
    opcao = p.opcoes.filter(id=request.data.get("opcao")).first() if str(request.data.get("opcao") or "").isdigit() else None
    if not opcao:
        return Response({"opcao": ["Escolha uma opção da enquete."]}, status=status.HTTP_400_BAD_REQUEST)
    VotoEnquete.objects.update_or_create(postagem=p, user=request.user, defaults={"opcao": opcao})
    p = _postagens(p.comunidade).get(id=p.id)
    return Response(_postagem_dict(p, request.user, _admins(p.comunidade)))


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@_banco_pronto
def comentarios(request, postagem_id):
    p = _achar_postagem(postagem_id)
    if not p:
        return Response({"detail": "Publicação não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    admins = _admins(p.comunidade)
    if request.method == "POST":
        negado = _negar_fora(request, p.comunidade)
        if negado:
            return negado
        texto = str(request.data.get("texto") or "").strip()
        if not texto:
            return Response({"texto": ["Escreva o comentário."]}, status=status.HTTP_400_BAD_REQUEST)
        pai = None
        if str(request.data.get("resposta_a") or "").isdigit():
            pai = p.comentarios.filter(id=int(request.data["resposta_a"])).first()
            if not pai:
                return Response({"resposta_a": ["Comentário não encontrado."]}, status=status.HTTP_400_BAD_REQUEST)
            pai = pai.resposta_a or pai  # respostas ficam em um nível só
        Comentario.objects.create(postagem=p, autor=request.user, texto=texto[:MAX_TEXTO], resposta_a=pai)
    todos = list(p.comentarios.select_related("autor", "autor__perfil"))
    dic = lambda c: {"id": c.id, "autor": _pessoa(c.autor, admins), "texto": c.texto,
                     "criado_em": c.criado_em.isoformat(), "respostas": []}
    raiz, por_id = [], {}
    for c in todos:
        por_id[c.id] = dic(c)
    for c in todos:
        (por_id[c.resposta_a_id]["respostas"] if c.resposta_a_id in por_id else raiz).append(por_id[c.id])
    itens = raiz
    return Response({"comentarios": itens, "total": len(todos)},
                    status=status.HTTP_201_CREATED if request.method == "POST" else status.HTTP_200_OK)
