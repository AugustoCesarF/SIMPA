from django.db import models
from django.contrib.auth.models import User


class PerfilUsuario(models.Model):
    """
    IE01 — Avatar e Perfil do Usuário autenticado.
    Permite visualização e edição de bio, avatar, telefone e dados acadêmicos.
    """
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="perfil")
    avatar_url = models.CharField(
        max_length=500,
        blank=True,
        default="",
        help_text="URL da imagem de avatar do perfil",
    )
    biografia = models.TextField(blank=True, default="", help_text="Breve descrição ou bio do usuário")
    telefone = models.CharField(max_length=30, blank=True, default="", help_text="Telefone / WhatsApp com DDD")
    instituicao = models.CharField(max_length=150, blank=True, default="Universidade Evangélica de Goiás")
    cidade = models.CharField(max_length=100, blank=True, default="Anápolis")
    uf = models.CharField(max_length=2, blank=True, default="GO")
    matricula_ra = models.CharField(max_length=30, blank=True, default="", help_text="RA ou identificação funcional")
    curso = models.CharField(max_length=150, blank=True, default="Inteligência Artificial")
    notificacoes_whatsapp = models.BooleanField(
        default=True,
        help_text="IE03 — Aceita receber alertas e lembretes via WhatsApp",
    )
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Perfil de {self.user.username} ({self.user.get_full_name() or 'Sem nome'})"

    def get_avatar_exibicao(self):
        """Retorna avatar configurado ou gera avatar dinâmico com base nas iniciais."""
        if self.avatar_url:
            return self.avatar_url
        nome = self.user.get_full_name() or self.user.username
        return f"https://ui-avatars.com/api/?name={nome.replace(' ', '+')}&background=4e8cff&color=fff"

    class Meta:
        verbose_name = "Perfil de Usuário"
        verbose_name_plural = "Perfis de Usuários"


class TopicoDuvida(models.Model):
    """
    IE02 — Comunidade: Publicação de dúvidas e tópicos de discussão.
    """
    titulo = models.CharField(max_length=200, help_text="Título da dúvida")
    conteudo = models.TextField(help_text="Detalhamento da dúvida ou pergunta")
    autor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="topicos_duvida")
    turma = models.ForeignKey(
        "turmas.Turma",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="topicos_duvida",
        help_text="Turma relacionada à dúvida",
    )
    disciplina_nome = models.CharField(max_length=150, blank=True, default="", help_text="Nome da disciplina")
    resolvido = models.BooleanField(default=False)
    # "Apoiar" (seta para cima do Fórum): quem também tem a mesma dúvida
    apoios = models.ManyToManyField(User, blank=True, related_name="duvidas_apoiadas")
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"[{self.disciplina_nome or 'Geral'}] {self.titulo} (por {self.autor.username})"

    class Meta:
        ordering = ["-criado_em"]
        verbose_name = "Tópico de Dúvida"
        verbose_name_plural = "Tópicos de Dúvidas"


class RespostaDuvida(models.Model):
    """
    IE02 — Comunidade: Respostas para as dúvidas publicadas.
    """
    topico = models.ForeignKey(TopicoDuvida, on_delete=models.CASCADE, related_name="respostas")
    autor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="respostas_duvida")
    conteudo = models.TextField(help_text="Texto da resposta")
    eh_solucao = models.BooleanField(default=False, help_text="Marcada como resposta aceita pelo autor ou professor")
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Resposta de {self.autor.username} no tópico '{self.topico.titulo[:30]}'"

    class Meta:
        ordering = ["criado_em"]
        verbose_name = "Resposta de Comunidade"
        verbose_name_plural = "Respostas de Comunidade"


class LogNotificacaoWhatsApp(models.Model):
    """
    IE03 — Registro dos avisos enviados pelo WhatsApp (WAHA — WhatsApp HTTP API).
    Guarda o envio, o id da mensagem no WhatsApp e a confirmação de entrega/leitura
    que chega pelo webhook (message.ack).
    """
    destinatario_nome = models.CharField(max_length=150)
    destinatario_telefone = models.CharField(max_length=30)
    estudante = models.ForeignKey(
        "estudantes.Estudante",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logs_whatsapp",
    )
    turma = models.ForeignKey(
        "turmas.Turma",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logs_whatsapp",
    )
    tipo_notificacao = models.CharField(max_length=60, default="ALERTA_RISCO")
    mensagem = models.TextField()
    template_utilizado = models.CharField(max_length=100, default="simpa_alerta_academico")
    status_envio = models.CharField(
        max_length=60,
        default="PENDENTE_CONEXAO",
        help_text="Status do envio: ENVIADO (pelo WAHA), PENDENTE_CONEXAO (WAHA desligado ou WhatsApp "
                  "desconectado), ERRO_API ou CONCLUIDO_MANUAL (enviado pelo link direto e marcado como "
                  "concluído no painel de Avisos)",
    )
    # Id da mensagem no WhatsApp (o nome do campo vem da integração antiga com a Meta)
    meta_message_id = models.CharField("Id da mensagem", max_length=120, blank=True, default="", db_index=True)
    provedor = models.CharField(max_length=30, blank=True, default="", help_text="Quem enviou: WAHA")
    entrega = models.CharField(
        max_length=20, blank=True, default="",
        help_text="Confirmação do WhatsApp (message.ack): SERVER (enviado), DEVICE (entregue), READ (lido), ERROR",
    )
    entrega_em = models.DateTimeField(null=True, blank=True)
    resposta_api = models.TextField(blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"WhatsApp para {self.destinatario_nome} ({self.status_envio}) em {self.criado_em.strftime('%d/%m/%Y %H:%M')}"

    class Meta:
        ordering = ["-criado_em"]
        verbose_name = "Log de Notificação WhatsApp"
        verbose_name_plural = "Logs de Notificações WhatsApp"


# ---------------------------------------------------------------------------
# Social → Comunidades (protótipo do Figma): canais por curso com publicações,
# enquetes, curtidas e comentários.
# ---------------------------------------------------------------------------
class Comunidade(models.Model):
    nome = models.CharField(max_length=120, unique=True)
    descricao = models.CharField(max_length=255, blank=True, default="")
    # Quando preenchido, os estudantes desse curso aparecem como membros
    curso = models.CharField(max_length=150, blank=True, default="")
    criada_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    criada_em = models.DateTimeField(auto_now_add=True)
    # Identidade visual (opcional): sem arquivo, o painel usa o gradiente azul e um ícone padrão
    banner = models.FileField(upload_to="comunidades/banners/", blank=True, default="")
    icone = models.FileField(upload_to="comunidades/icones/", blank=True, default="")
    # Comunidade oficial do curso (selo de verificado)
    verificada = models.BooleanField(default=True)
    # Cor do banner e do ícone padrão (Explorar e cartão da comunidade)
    CORES = [("azul", "Azul"), ("vermelho", "Vermelho"), ("roxo", "Roxo")]
    cor = models.CharField(max_length=20, choices=CORES, default="azul")
    # Canais oficiais do curso (botões do cartão da comunidade)
    instagram = models.URLField(max_length=300, blank=True, default="")
    whatsapp = models.URLField(max_length=300, blank=True, default="")

    def __str__(self):
        return self.nome

    class Meta:
        ordering = ["nome"]
        verbose_name = "Comunidade"
        verbose_name_plural = "Comunidades"


class AdministradorComunidade(models.Model):
    """Professores/equipe que administram a comunidade (lista ADMINISTRADORES)."""
    comunidade = models.ForeignKey(Comunidade, on_delete=models.CASCADE, related_name="administradores")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="comunidades_administradas")
    papel = models.CharField(max_length=60, blank=True, default="Professor")
    adicionado_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user} em {self.comunidade}"

    class Meta:
        ordering = ["adicionado_em"]
        verbose_name = "Administrador de comunidade"
        verbose_name_plural = "Administradores de comunidades"
        constraints = [models.UniqueConstraint(fields=["comunidade", "user"], name="admin_unico_por_comunidade")]


class Postagem(models.Model):
    comunidade = models.ForeignKey(Comunidade, on_delete=models.CASCADE, related_name="postagens")
    autor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="postagens")
    texto = models.TextField(blank=True, default="")
    link = models.URLField(max_length=500, blank=True, default="")
    # Enquete: a pergunta é o próprio texto; as opções ficam em OpcaoEnquete
    eh_enquete = models.BooleanField(default=False)
    # Enquete com prazo: depois disso não aceita votos (vazio = sem prazo)
    encerra_em = models.DateTimeField(null=True, blank=True)
    CANAIS = [("geral", "Geral"), ("eventos", "Eventos")]
    canal = models.CharField(max_length=20, choices=CANAIS, default="geral", db_index=True)
    imagem = models.FileField(upload_to="comunidades/postagens/", blank=True, default="")
    criada_em = models.DateTimeField(auto_now_add=True)
    editada_em = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.autor} em {self.comunidade}: {self.texto[:40]}"

    class Meta:
        ordering = ["-criada_em"]
        verbose_name = "Postagem"
        verbose_name_plural = "Postagens"


class MembroComunidade(models.Model):
    """Estudantes adicionados à mão ("Adicionar membros"), além dos do curso vinculado."""
    comunidade = models.ForeignKey(Comunidade, on_delete=models.CASCADE, related_name="membros_extras")
    estudante = models.ForeignKey("estudantes.Estudante", on_delete=models.CASCADE, related_name="comunidades")
    adicionado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    adicionado_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.estudante} em {self.comunidade}"

    class Meta:
        ordering = ["adicionado_em"]
        verbose_name = "Membro de comunidade"
        verbose_name_plural = "Membros de comunidades"
        constraints = [models.UniqueConstraint(fields=["comunidade", "estudante"], name="membro_unico_por_comunidade")]


class RemocaoMembro(models.Model):
    """Aluno do curso vinculado tirado da comunidade em "Gerenciar membros" (ele volta se for adicionado de novo)."""
    comunidade = models.ForeignKey(Comunidade, on_delete=models.CASCADE, related_name="remocoes")
    estudante = models.ForeignKey("estudantes.Estudante", on_delete=models.CASCADE, related_name="remocoes_comunidade")
    removido_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    removido_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.estudante} fora de {self.comunidade}"

    class Meta:
        ordering = ["removido_em"]
        verbose_name = "Remoção de membro"
        verbose_name_plural = "Remoções de membros"
        constraints = [models.UniqueConstraint(fields=["comunidade", "estudante"], name="remocao_unica_por_comunidade")]


class ParticipanteComunidade(models.Model):
    """Contas (alunos, monitores, equipe) que entraram pela seção Explorar."""
    comunidade = models.ForeignKey(Comunidade, on_delete=models.CASCADE, related_name="participantes")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="comunidades_social")
    entrou_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["entrou_em"]
        verbose_name = "Participante de comunidade"
        verbose_name_plural = "Participantes de comunidades"
        constraints = [models.UniqueConstraint(fields=["comunidade", "user"], name="participante_unico")]


class PedidoEntrada(models.Model):
    """"Pedir para entrar": aguarda um administrador da comunidade ou a equipe aceitar."""
    comunidade = models.ForeignKey(Comunidade, on_delete=models.CASCADE, related_name="pedidos")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["criado_em"]
        verbose_name = "Pedido para entrar"
        verbose_name_plural = "Pedidos para entrar"
        constraints = [models.UniqueConstraint(fields=["comunidade", "user"], name="pedido_unico")]


class PostagemOculta(models.Model):
    """"Ocultar publicação": some só para quem ocultou."""
    postagem = models.ForeignKey("Postagem", on_delete=models.CASCADE, related_name="ocultacoes")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    ocultada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["postagem", "user"], name="ocultar_uma_vez")]


class OpcaoEnquete(models.Model):
    postagem = models.ForeignKey(Postagem, on_delete=models.CASCADE, related_name="opcoes")
    texto = models.CharField(max_length=120)
    ordem = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.texto

    class Meta:
        ordering = ["ordem", "id"]


class VotoEnquete(models.Model):
    postagem = models.ForeignKey(Postagem, on_delete=models.CASCADE, related_name="votos")
    opcao = models.ForeignKey(OpcaoEnquete, on_delete=models.CASCADE, related_name="votos")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["postagem", "user"], name="um_voto_por_enquete")]


class Curtida(models.Model):
    postagem = models.ForeignKey(Postagem, on_delete=models.CASCADE, related_name="curtidas")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["postagem", "user"], name="uma_curtida_por_usuario")]


class Comentario(models.Model):
    postagem = models.ForeignKey(Postagem, on_delete=models.CASCADE, related_name="comentarios")
    autor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    # Resposta a outro comentário (um nível, como no protótipo)
    resposta_a = models.ForeignKey("self", on_delete=models.CASCADE, null=True, blank=True, related_name="respostas")
    texto = models.TextField()
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["criado_em"]
        verbose_name = "Comentário"
        verbose_name_plural = "Comentários"
