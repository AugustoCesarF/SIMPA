# Registro de Alterações (Changelog)

## Modo claro

- **Modo claro / Modo escuro:** nova opção no menu do perfil, com os ícones "Modo Claro" (sol) e "Modo Escuro" (lua) do protótipo do Figma (`icons/modo-claro.svg` e `icons/modo-escuro.svg`). A escolha fica salva no navegador (`localStorage`, chave `simpa-tema`) e é aplicada antes da primeira pintura, sem piscar; o Modo escuro continua o padrão.
- **Esquema de cores claro:** os mesmos papéis do protótipo com valores claros — Noite (fundo) `#F2F4F7`, Grafite (cartões) `#FFFFFF`, Cinza-escuro (bordas e controles) `#DCE0E5`, Cinza-claro (texto secundário) `#5D6369` e Branco (texto) `#16191B`; azul `#2563EB`, vermelho `#DC2626` e roxo `#4F46E5`. As cores fixas do CSS (realces de hover, sombras, dica, erros, mapa) viraram tokens de tema, e o texto sobre azul e vermelho usa `--sobre-cor`.
- **Ícones:** os ícones brancos e cinza ficam escuros no Modo claro (filtro no CSS); os azuis (ativos), a logo, a bússola e os ícones sobre botões coloridos continuam como estão.
- **Plano de fundo e mapas:** o gradiente animado ganhou uma versão em tons claros, e o mapa 3D do GPS e do Atlas passa do modo noturno para o diurno junto com o tema. A troca de tema é suave (cores em transição de 0,35 s). A tela de login continua escura, com a logo cromada.
- **Testes:** opção no menu, script do tema no `<head>`, tokens do Modo claro e os dois ícones.

## Avisos pelo WhatsApp com o WAHA e exclusão de avisos

- **WAHA (WhatsApp HTTP API, https://waha.devlike.pro/):** substitui a integração com a Meta Cloud API, que dependia de aprovação de conta e de templates. O SIMPA chama o WAHA (`comunidade/waha.py`): verifica se o número tem WhatsApp (`/api/contacts/check-exists`, com o chatId certo para números do Brasil), mostra "digitando…" e envia (`/api/sendText`). O contêiner sobe com `docker-compose.waha.yml`; a configuração fica no `.env` (`WAHA_URL`, `WAHA_API_KEY`, `WAHA_SESSION`, `WAHA_WEBHOOK_URL`, `WAHA_WEBHOOK_HMAC_KEY`).
- **Conectar WhatsApp (Avisos):** botão com o status da conexão ao lado de **Novo aviso**. O modal mostra o QR code (renovado a cada 15 s) ou gera o código de pareamento pelo número, acompanha a leitura e mostra a conta conectada, com **Desconectar**. Só administradores conectam e desconectam.
- **Envio:** com o número conectado, o aviso sai na hora; sem o WAHA ou desconectado, fica **Pendente** (`PENDENTE_CONEXAO`) com o link direto, e o botão **Enviar** da tabela (ou **Enviar pelo WhatsApp do SIMPA**, no menu) reenvia pelo WAHA depois. Número sem WhatsApp ou falha do WAHA viram **Erro no envio**, com o motivo.
- **Entregue e lido:** o webhook `POST /api/comunidade/whatsapp/webhook/` recebe o `message.ack` (assinatura HMAC SHA-512 obrigatória) e o status do aviso passa de **Enviado** para **Entregue** e **Lido**, sem voltar atrás.
- **Excluir avisos:** **Excluir aviso** no menu da linha e **Excluir (n)** para os avisos selecionados, com confirmação (`DELETE /api/comunidade/whatsapp/<id>/` e `POST /api/comunidade/whatsapp/excluir/`). Excluir apaga só o registro no SIMPA.
- **Banco:** migração `comunidade/0012_whatsapp_waha` (provedor, entrega e data da entrega; os pendentes antigos passam a `PENDENTE_CONEXAO`).
- **Testes:** `comunidade/test_waha.py`, com um WAHA falso no próprio teste (envio, sessão desconectada e reenvio, número sem WhatsApp, WAHA fora do ar, chave errada, QR code, código de pareamento, webhook com e sem assinatura e exclusão).

## Novo aviso e Nova turma no layout do protótipo

- **Novo aviso (Avisos):** modal de 505px como no Figma, sem o X e sem o texto de explicação no topo. **Aluno (opcional)** e **Curso (opcional)** lado a lado (o curso entrou no lugar da turma e filtra a lista de alunos; escolher um aluno preenche destinatário, telefone e o curso dele), **Destinatário** e **Telefone**, **Tipo de aviso**, **Mensagem** e **Cancelar / Registrar**. Depois de registrar, o resultado continua com o botão para abrir a conversa no WhatsApp e o formulário fica limpo para o próximo aviso.
- **Nova turma (Turmas):** **Curso** (lista dos cursos cadastrados), **Disciplina** e **Código**, **Mentores**, **Local** (lista dos locais, "Não definido" quando vazio) e **Horário** num campo só ("Quinta-feira, 19h"), **WhatsApp** (link do grupo) e **Cancelar / Registrar** ("Salvar" ao editar). O período sai do código da turma (ES0404-2026.2-A → 2026/2; sem período no código, vale o semestre atual ou o da turma). O dia e a hora são separados ao salvar ("19h" vira 19:00, e o cartão mostra de novo "19h"); ao editar, o horário guardado aparece inteiro (ex.: "19:00 - 22:30") para não perder o fim da aula. A carga horária continua 60 h nas turmas novas e não muda nas editadas.
- **Testes:** campos dos dois modais.

## Editar comunidade: Gerenciar membros do protótipo

- **Gerenciar membros (n):** mostra todos os membros menos os administradores, com o campo **Pesquisar membros** (ignora acentos). O modal traz os 3 primeiros e o botão **Ver tudo (mais n)**, que abre por cima a lista completa em ordem alfabética, separada pelas iniciais, com a própria pesquisa; o **X**, o Esc e o clique fora voltam para o Editar comunidade. "Remover"/"Desfazer" vale nas duas listas, e a saída só acontece ao **Salvar**.
- **Alunos do curso também podem sair:** quem entra pelo curso vinculado e é removido fica registrado em `RemocaoMembro` (migração `comunidade/0011_remocao_membro`, visível no `/admin/`) e deixa de aparecer na comunidade. Ele volta a aparecer em "Adicionar membros" e, ao ser adicionado de novo, o registro é apagado. Administradores não saem por aqui.
- **Ícone novo:** `icons/lista.svg` (botão "Ver tudo"), exportado do Figma.
- **Testes:** remoção e volta de um aluno do curso e os elementos novos do modal.

## Comunidades e Perfil: ajustes do protótipo

- **Cartão da comunidade:** saíram o banner e os botões de Instagram e WhatsApp. Fica só o ícone (com o degradê do protótipo), o nome com o selo, o número de membros e as configurações.
- **Editar comunidade:** ícone (passar o mouse mostra "Enviar"), **Nome**, **Descrição** (agora editável) e **Gerenciar membros** (detalhes na seção acima). "Remover" só marca a pessoa ("Desfazer" volta atrás); a saída acontece ao clicar em **Salvar**, e **Cancelar** desfaz tudo. O banner e os links do Instagram e do WhatsApp saíram do formulário (os campos continuam no banco e na API, sem uso na tela).
- **Excluir comunidade:** texto da confirmação igual ao do protótipo.
- **Enquetes:** o prazo foi para o título ("ENQUETE · ENCERRA EM 30 MIN" ou "· ENCERRADA") e a linha "0 votos · termina em…" embaixo das opções saiu; o total de votos aparece ao passar o mouse no título.
- **Campo de mensagem:** botão de enviar com o avião de papel do protótipo, sempre visível.
- **Perfil e preferências:** ao passar o mouse na foto aparecem o ícone de mídia e "Enviar", como no protótipo.
- **Backend:** `PATCH /api/social/comunidades/<id>/` aceita `descricao`; `DELETE /api/social/comunidades/<id>/membros/` com `{"estudante": id}` ou `{"conta": id}` remove um aluno ou uma conta que entrou por pedido (só equipe e administradores da comunidade; administradores não saem por aqui). A lista de membros marca, para quem gerencia, quem pode ser removido (`removivel`).
- **Testes:** descrição editável, quem aparece em "Gerenciar membros", remoção e permissões, e o cartão sem banner nem redes.

## Login com a logo cromada, Perfil do protótipo e ajustes no Social

Telas "Login" e "Perfil" do protótipo do Figma.

- **Login (e recuperação de senha):** fundo liso Noite, cartão à esquerda (69 px da borda, centralizado na altura) e, no fundo, a logo do SIMPA gigante, cortada pela borda direita, com o efeito **Chromatic metal** do Figma portado para WebGL 2 (`logo-cromada.js`, mesmos parâmetros do protótipo: gradiente Noite/Azul, Rounding 7,5, Depth 100 %, RGB split 10 %, Scale 50 %, Stretch 200 %, Angle 30°, Repeats 2). Por cima entra uma **iluminação lenta e suave**: o reflexo desliza pelas faixas do metal em um ciclo de 20 s e o relevo ondula de leve em 46 s, sempre passando pelo quadro do protótipo. Só a parte visível da logo é desenhada, a no máximo 30 quadros por segundo; com "reduzir movimento" a logo fica parada, e sem WebGL aparece uma versão em CSS (máscara da logo com faixas em degradê). O gradiente animado do Painel deixou de ser usado nas telas de acesso. Em telas estreitas o cartão volta ao centro e a logo fica mais apagada atrás dele.
- **Menu do perfil:** foto (30 px), nome e papel no topo; **Perfil**, **Administração** (só administradores), divisória e **Encerrar sessão** (antes "Sair", em vermelho).
- **Perfil e preferências (modal):** foto de 62 px, nome com **@usuário** e papel; **Descrição**, **Instituição**, **Cidade** e **Estado / UF** lado a lado, **Telefone**, "Receber alertas acadêmicos via WhatsApp" e **Cancelar / Salvar**. Clicar na foto troca a foto de perfil: o navegador recorta no centro e reduz para 256 × 256 antes de enviar. Os campos de URL do avatar, RA e curso saíram da tela (continuam na API).
- **Backend:** campo `PerfilUsuario.instituicao` (migração `comunidade/0010_perfil_instituicao`, padrão "Universidade Evangélica de Goiás"); a UF é validada contra os 27 estados. `POST /api/perfil/avatar/` (multipart, campo `arquivo`) aceita PNG, JPG ou WebP de até 2 MB, confere o tipo pelos primeiros bytes, gera o nome do arquivo (nada do nome enviado chega ao disco), apaga a foto anterior e grava em `MEDIA_ROOT/avatares/`; `DELETE` volta para as iniciais. `/media/` é servido pelo `runserver` com `DEBUG` ligado (a pasta `media/` já está no `.gitignore`).
- **Removidos:** o botão **Explorar comunidades** do Social (com a tela do Explorar; endereços `#explorar` antigos abrem o Social) e o botão **Novo local** de Turmas. Quem ainda não participa de nenhuma comunidade vê todas em "Suas comunidades" e pede para entrar pelo campo de mensagem da comunidade; os locais de aula continuam editáveis pelos botões da lista. Clicar em uma comunidade a partir do Fórum, Turmas ou Avisos agora troca para o Social.
- **Testes:** menu do perfil por papel, campos do modal, instituição e UF, envio, troca e remoção da foto (tipos e tamanho inválidos recusados), ausência de Explorar e Novo local e a logo cromada no login.

## Fórum, Turmas e Avisos no Social, como no protótipo do Figma

Telas novas do protótipo aplicadas às funções do WhatsApp Business, Turmas e Fórum da Entrega 3, sem tirar nenhuma função.

- **Navegação:** Fórum, Turmas e Avisos saíram do painel do Início e foram para o painel do **Social**, acima de "Suas comunidades" (ícones novos do Figma). O Início fica com Dashboard, Alunos e Intervenções (o aluno vê Meu desempenho). O selo de papel saiu do cabeçalho; o papel aparece no menu do perfil.
- **Turmas:** cartões de duas colunas com nome e código, **Mentores** (professor), **Informações** (local e dia/horário, ex.: "Bloco A, Sala 110 · Quinta-feira, 19h"), **WhatsApp** (grupo da turma com **Abrir grupo** e **Copiar convite**) e **Ver no mapa** / **Alunos (n)**. Filtro por curso no botão **Filtrar**; **Nova turma**, **Novo local** e a lista de locais continuam para a equipe. Com muitas turmas, aparecem 24 por vez (**Mostrar mais turmas**).
- **Avisos:** tabela **Avisos e alertas** no padrão da tela de Alunos: abas **Todos / Pendente / Concluído** com contagem, coluna Aluno com nome e RA, mensagem, status, data (ordenável), botão **Enviar** (abre a conversa no WhatsApp) e menu com **Marcar como concluído/pendente**, **Copiar mensagem** e **Novo aviso para este aluno**. Seleção com caixas, **Exportar** (CSV dos selecionados ou de todos), filtro por curso e por tipo de aviso. O botão **Novo aviso** abre o mesmo formulário de antes, que agora diz se o envio sai pela API oficial ou pelo link direto. Os grupos de turma saíram desta tela (estão nos cartões de Turmas).
- **Fórum:** filtro **Todas / Em aberto / Resolvidas / Minhas dúvidas**, **Nova dúvida** e cartões no padrão das publicações: autor e tempo, selo Resolvida/Em aberto, título, texto, seta para **apoiar** a dúvida com contagem, número de respostas, **Respostas (n)** e o campo "Escreva um comentário" com o botão de enviar. O menu do cartão (autor ou equipe) tem **Marcar como (não) resolvida** e **Excluir dúvida**.
- **Backend:** `TopicoDuvida.apoios` (migração `comunidade/0009_duvida_apoios`) e `POST /api/comunidade/duvidas/<id>/apoiar/`; a API das dúvidas devolve `total_apoios`, `apoiei` e `pode_gerenciar`. `POST /api/comunidade/whatsapp/<id>/status/` marca um aviso como concluído (`CONCLUIDO_MANUAL`) ou pendente, só para a equipe; avisos enviados pela API oficial não mudam. A lista de avisos traz RA, curso e turma do aluno e mostra até 200 avisos.
- **Testes:** apoiar/retirar apoio, quem pode gerenciar e excluir, concluir/reabrir aviso, RA no aviso e os menus do Social.

## Comunidades criadas pelos usuários e correção do campo de publicação

- **Sem comunidades predefinidas:** o sistema não cria mais as comunidades de curso (Inteligência Artificial, Engenharia de Software e Engenharia Civil). Quem cria cada comunidade é o próprio usuário (professor ou equipe), em **Criar comunidade**; ao vincular um curso, os alunos dele entram como membros. A migração `comunidade/0008_sem_comunidades_predefinidas` apaga dos bancos existentes as três comunidades criadas pelo sistema (as que não têm autor), junto com as publicações delas; comunidades criadas por alguém, mesmo com o mesmo nome, ficam. A `0007_engenharia_civil` não cria mais nada.
- **Social vazio:** sem nenhuma comunidade, o Social mostra só um convite centralizado, "Nenhuma comunidade ainda", com o botão **Criar comunidade** para quem pode criar (para os demais, um aviso de que as comunidades aparecem quando um professor criar). Somem a barra de canal e filtro, o campo de publicação e o cartão lateral vazios.
- **Correção: não dava para publicar em comunidades com alunos.** Uma chave `}` sobrando no fim do bloco do Mapa para telas estreitas, no `painel.css`, invalidava a regra seguinte, que fixa o Social na altura da tela. Com isso, numa comunidade com muitos membros a lista lateral esticava a página e o campo de publicação (com o botão de publicar) ia parar abaixo da tela, cortado. A chave saiu, e a grade do Social também limita a altura da linha, para que a lista de membros role dentro do próprio cartão.
- **Mapa:** o botão X do cartão de navegação tem tamanho fixo (38 px) e o título longo da rota termina em reticências; os passos da rota seguem a métrica do protótipo (12 px entre linhas, 8 px entre ícone e texto e entre instrução e distância).

## Últimas alterações: dados sintéticos, três cursos, rotas no Mapa e fim do login com Google

- **Login sem Google:** saíram o botão "Ou entre com Google", as rotas `/login/google/` e `/login/google/retorno/`, o código de OAuth em `config/acesso.py` e as variáveis `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` (settings e `.env.example`). O acesso é só por e-mail (ou usuário) e senha. O ícone `icons/google.svg` não é mais usado.
- **Alunos sintéticos com nome completo:** os 120 alunos do dataset ("Estudante Sintético 001"…) recebem um nome completo aleatório e único, com prenome (às vezes composto) e dois sobrenomes, como "Tatiane Lima Fonseca". O sorteio usa semente fixa: o mesmo aluno tem o mesmo nome em qualquer computador.
- **RA com prefixo 202:** as matrículas do dataset trocam "AES" por "202" ("AES0001" vira "2020001").
- **Três cursos:** os alunos do dataset são divididos em partes iguais entre **Engenharia de Software**, **Inteligência Artificial** e **Engenharia Civil** (40 em cada, sorteio fixo). Nos gráficos, cada curso tem sua cor (IA azul, ES vermelho, Eng. Civil roxo). Os dados de demonstração ganharam três alunos de Engenharia Civil.
- **Como aplicar:** basta rodar `python manage.py migrate` (o `INICIAR.bat` já faz isso). A migração `estudantes/0003_dados_sinteticos` atualiza os bancos que já têm o dataset, e o `importar_dataset` já grava nomes, RAs e cursos novos. Para um banco importado depois da migração, use `python manage.py atualizar_dados_sinteticos` (os comandos antigos `renomear_estudantes_sinteticos` e `criar_curso_ia` fazem o mesmo). Alunos cadastrados à mão não mudam. Código em `estudantes/sinteticos.py`.
- **Mapa: rotas entre blocos e serviços:** na navegação, os campos **Saindo de** e **Indo para** aceitam a minha localização, os blocos, os pontos de referência e os serviços do campus (Biblioteca, Secretaria, Praça de Alimentação…; o serviço leva ao bloco onde fica). Saindo de um lugar do campus, a rota não depende do GPS: o cartão mostra o tempo, a distância a pé e todos os passos de uma vez. Quando origem e destino ficam no mesmo prédio, o cartão avisa e mostra o piso e a sala. Sem permissão de localização, a navegação continua aberta e pede para escolher de onde a pessoa está saindo.
- **Intervenções:** o estado vazio de EM INTERVENÇÃO mostra só "Nenhum aluno em intervenção."
- **Atlas:** Parar a resposta, Editar a pergunta, gráficos do Dashboard dentro da conversa e "Pergunte ao Atlas" ao selecionar um motivo na análise de risco voltaram a este código (ver as seções abaixo). Comparações e gráficos já incluem Engenharia Civil.
- **Testes:** novos testes dos dados sintéticos (nomes únicos, RA 202, três cursos iguais, comando idempotente) e do login sem Google; testes antigos de nomes e do curso de IA foram trocados.

## Atlas mais simples: sem modo agente, com Parar, Editar e "Pergunte ao Atlas" na análise de risco

- **Sem modo agente:** o Atlas não assume mais o cursor nem age nas telas. Saíram a ferramenta `executar_no_painel`, as ferramentas de painel do modo local (`mover_para_intervencao`, `tirar_da_intervencao`, `abrir_aluno_no_painel`, `mostrar_alunos_no_painel`, `abrir_tela`, `preencher_intervencao`), o cartão "Ações no painel" e o arquivo `agente.js`. Pedidos como "Coloque o X em intervenção" agora recebem a análise do aluno na conversa. Gráficos e a proposta de intervenção (que só grava com **Confirmar**) continuam. Conversas antigas com cartões de plano abrem normalmente (o cartão não aparece).
- **Parar a resposta:** enquanto o Atlas escreve, o botão de enviar vira **Parar** (Esc no campo também para). O servidor encerra a resposta no próximo trecho, fecha a conexão com o modelo (o Ollama para de gerar) e salva o texto até ali, marcado como "Resposta interrompida". Se a página for fechada no meio, a parte já escrita também fica salva. Rota nova: `POST /api/atlas/parar/`; cada pergunta leva um identificador (`pedido`).
- **Editar a pergunta:** passe o mouse sobre uma pergunta enviada e clique no lápis. Ao enviar a nova versão, ela e tudo o que veio depois são substituídos, e o Atlas responde de novo (`editar` em `POST /api/atlas/mensagens/`). Editar não conta duas vezes no limite diário.
- **Pergunte ao Atlas na análise de risco** (como no vídeo de lançamento): ao selecionar o texto de um motivo (ou clicar nele), aparece um popover com **Pergunte ao Atlas** e **Copiar**. A recomendação chega dentro da própria janela, com "Analisando <aluno>" enquanto ele trabalha, **Parar** e **Continuar no Atlas** (a conversa fica salva na lista do Atlas).
- Campo novo `Mensagem.interrompida` (migração `atlas/0003_interrompida`): rode `python manage.py migrate`.
- 12 testes novos; os do modo agente saíram.

## Atlas: raciocínio resumido em frases de status

- O texto do raciocínio do modelo não é mais mostrado nem salvo. Enquanto ele pensa, a linha de status do Atlas diz em poucas palavras o que está fazendo ("Entendendo o pedido", "Analisando notas e frequência", "Pensando na melhor intervenção", "Preparando o gráfico"…), com a mesma animação das outras etapas. Ao terminar, fica só "Pensou por N s" acima da resposta.
- A frase é montada no servidor (`ResumoDoRaciocinio`): usa o título da etapa quando o modelo dá um em português (resumos da OpenAI) e, senão, palavras-chave do trecho mais recente, em português ou inglês (modelos locais costumam pensar em inglês). A frase troca no máximo a cada 1,2 s, para não piscar.
- O raciocínio continua ligado no modelo (melhora as respostas); `ATLAS_RACIOCINIO=0` desliga.
- 4 testes novos; os de raciocínio foram atualizados.

## Atlas: melhor entendimento com modelos locais

Modelos locais pequenos erravam a ferramenta, ignoravam pedidos ou "esqueciam" as instruções. Mudanças, só para o modo local (com a OpenAI nada muda):

- **Comandos claros não dependem do modelo:** pedidos que as regras do modo simples reconhecem com segurança ("Coloque X em intervenção", "Abra o aluno X", "Mostre os alunos críticos de X", "Onde fica a biblioteca?", "Mostre a distribuição…") executam a ferramenta antes de chamar o modelo. O resultado entra na conversa como se o modelo tivesse chamado a ferramenta, e ele só escreve a resposta. Se ele não escrever nada, entra o texto do modo simples.
- **Ferramentas simples:** no lugar de `executar_no_painel` (uma lista de passos aninhada, difícil para modelos pequenos), o modelo local recebe ferramentas de um campo ou dois: `mover_para_intervencao`, `tirar_da_intervencao`, `abrir_aluno_no_painel`, `mostrar_alunos_no_painel`, `abrir_tela` e `preencher_intervencao`. Por baixo, todas montam o mesmo plano validado.
- **Instruções enxutas** (`INSTRUCOES_LOCAL`), com uma tabela de "pedido → ferramenta", e histórico menor (6 mensagens), para caber na janela de contexto.
- **Janela de contexto:** com menos de 24 GB de VRAM, o Ollama usa 4.096 tokens por padrão e corta o começo da conversa (onde ficam as instruções). O `atlas_verificar` mostra a janela do modelo e avisa quando ela é menor que 16.384; o servidor também registra esse aviso no terminal uma vez.
- 7 testes novos.

## Atlas: resposta interrompida pelo modelo

- Quando o servidor interrompe a resposta (eventos `error`/`response.failed`), o Atlas lê o motivo que vem no evento (antes aparecia só "falha na resposta") e tenta a rodada de novo uma vez, se nada tinha sido escrito ainda.
- Se falhar de novo, a mensagem mostra o motivo e, com modelo local, recomenda atualizar o Ollama (o Gemma 4 só chama ferramentas corretamente a partir da versão 0.20.2) ou testar outro modelo.
- 2 testes novos.

## Atlas com Ollama: correção do erro 400 depois de usar uma ferramenta

- Com servidor local, os itens da resposta anterior voltam no formato mais simples (chamada de ferramenta só com `call_id`, `name` e `arguments`; texto como mensagem comum; sem blocos de raciocínio, ids e `status`). Antes eles voltavam no formato completo da OpenAI, que o Ollama recusava com `invalid_request_error` na segunda rodada.
- A mensagem de pedido recusado (erro 400) mostra a explicação do servidor e, com modelo local, diz "O servidor local (`modelo`)" em vez de "A OpenAI".
- 2 testes novos.

## Atlas: mover alunos entre os quadros de Intervenções

- O modo agente ganhou as ações `colocar_em_intervencao` e `encerrar_intervencao`. Pedidos como "Coloque a Isabela Moraes e a Júlia Reis em intervenção" ou "Tire o Bruno da intervenção" agora funcionam (antes o Atlas não tinha essa ação e ignorava o pedido).
- Como isso grava dados, o Atlas pergunta antes, na pílula de status (**Confirmar** / **Cancelar**; Esc cancela). Depois de confirmado, ele abre Intervenções, rola a lista, marca os alunos e os arrasta de SEUS ALUNOS para EM INTERVENÇÃO (ou de volta) com o mesmo arraste do quadro; alunos que já estão no quadro de destino são pulados.
- O cursor do Atlas rola listas com rolagem própria antes de clicar, e o mouse real não interfere num arraste em andamento.
- O modo simples entende "coloque/mova/arraste … em intervenção" e "tire/encerre … da intervenção". `registrar_intervencao` continua sendo o formulário de Nova intervenção (tipo, responsável e prazo).
- 3 testes novos.

## Atlas: etapas de raciocínio

- **Raciocínio visível:** enquanto o modelo pensa, a resposta do Atlas mostra o bloco **Pensando** com as etapas chegando ao vivo. Quando a resposta começa, o bloco recolhe para **Pensou por N s**; um clique abre as etapas de novo. Funciona com o Ollama (`think`, em modelos com raciocínio como Qwen3 e Gemma 4) e com a OpenAI (resumo do raciocínio, `reasoning.summary`).
- O raciocínio e o tempo ficam salvos com a mensagem (campos novos `raciocinio` e `tempo_raciocinio`, migração `atlas/0002_raciocinio`) e aparecem ao reabrir a conversa. Ele não volta para o modelo nas perguntas seguintes.
- Se o modelo não tiver raciocínio e recusar a opção, o Atlas repete o pedido sem ela e responde normalmente. `ATLAS_RACIOCINIO=0` no `.env` desliga o recurso.
- O `atlas_verificar` testa o pedido com o raciocínio ligado e diz se o modelo enviou as etapas.
- 5 testes novos.

## Atlas com modelo local (Ollama)

- **Modelo rodando no computador:** com `OPENAI_BASE_URL=http://localhost:11434/v1` no `.env`, o Atlas fala com o Ollama (ou outro servidor compatível com a API Responses da OpenAI) em vez da OpenAI. Sem custo e sem limite de uso; `OPENAI_API_KEY` pode ficar vazia e `OPENAI_MODEL` recebe o nome do modelo baixado (ex.: `qwen3:8b`). Todas as funções do Atlas continuam iguais (ferramentas, gráficos, ações no painel).
- O campo `parallel_tool_calls`, que o Ollama não documenta, deixa de ser enviado ao servidor local, e o prazo de resposta sobe para 5 minutos (modelos locais são mais lentos e o primeiro pedido carrega o modelo na memória).
- Mensagens de erro próprias para o servidor local: Ollama fechado ("confira se o Ollama está aberto") e modelo não baixado (`ollama pull <modelo>`). O `atlas_verificar` testa o servidor local sem exigir chave.
- **Diagnóstico:** quando a falha não tem código HTTP, a mensagem do Atlas mostra o tipo e o motivo do erro (com chaves mascaradas), e o `atlas_verificar` passou a repetir o pedido completo do Atlas (streaming com todas as ferramentas).
- 6 testes novos.

## Atlas: gráficos na conversa e modo agente

- **Gráficos na conversa:** nova ferramenta `gerar_grafico` mostra, como cartão, os gráficos do Dashboard com o mesmo visual (cores por curso, eixos, grade e dicas): distribuição de uma métrica por curso, dispersão média × frequência (um ponto por aluno; clicar abre a análise de risco), proporção por nível de risco ou por curso e comparação de uma métrica entre os cursos. Cada cartão tem "Ver no Dashboard" (abre o gráfico equivalente, com o mesmo eixo e curso) e "Ver os dados" (tabela com os valores). O modelo recebe só o resumo (contagens, médias e correlação); os dados de cada aluno vão apenas para o cartão.
- **Modo agente:** nova ferramenta `executar_no_painel`. Quando a pessoa pede para o Atlas fazer algo nas telas ("Mostre os alunos críticos de Engenharia de Software", "Abra o aluno Bruno Henrique Lima", "Registre uma tutoria individual para…"), ele monta um plano (abrir tela, filtrar por curso ou status, pesquisar ou abrir um aluno, preencher uma intervenção) e o executa com um cursor virtual (`agente.js`), clicando nos mesmos botões que a pessoa. A tela ganha uma aura e uma pílula de status com o passo atual; o cartão do plano marca cada passo concluído.
- **A pessoa no controle:** o Atlas para na hora com o botão **Parar**, com Esc ou com um clique em qualquer lugar da tela. Ele não grava nada: no registro de intervenção, só preenche o formulário (aluno, tipo, responsável e prazo) e devolve o controle com o botão **Salvar** em destaque; a intervenção só é registrada quando a própria pessoa clica em Salvar (Cancelar ou Esc descartam). Ao terminar, "Voltar ao Atlas" retorna à conversa.
- **Validação no servidor:** cada passo é conferido antes de chegar ao navegador (aluno único, curso e tipo de intervenção existentes, prazo no formato certo); passos inválidos são ignorados e informados ao modelo. As duas ferramentas exigem permissão para ver dados de alunos, como as demais.
- **Modo simples (sem chave da OpenAI):** pedidos diretos ("Abra…", "Mostre os alunos…", "Registre…") viram um plano no painel; perguntas sobre distribuição, histograma, correlação, dispersão, proporção ou comparação entre cursos passam a trazer o gráfico como cartão, além do texto. Perguntas comuns continuam sendo respondidas na conversa.
- **Painel:** `painel.js` expõe as peças dos gráficos (`window.SIMPA_GRAFICO`) e alguns ganchos para o agente (`window.SIMPA_PAINEL`). O formulário de Nova intervenção aceita um aluno que ainda não está EM INTERVENÇÃO quando aberto pelo Atlas.
- **Testes:** 18 testes novos cobrem os quatro gráficos, a separação entre resumo e dados do cartão, a validação do plano, o registro que só preenche (nenhuma intervenção é gravada), os esquemas estritos da OpenAI e as permissões.

## Curso de Inteligência Artificial

- O banco passa a ter dois cursos: metade dos alunos do dataset (60 de 120) é sorteada para Inteligência Artificial, e a outra metade continua em Engenharia de Software. O sorteio tem semente fixa (`estudantes/cursos.py`): todos do grupo recebem a mesma divisão.
- `importar_dataset` já grava o curso sorteado, e importar de novo não desfaz a divisão. Se um dia o dataset trouxer o curso de IA de verdade, o sorteio deixa de ser usado.
- Para banco que já existe: `python manage.py criar_curso_ia` move os alunos sorteados. Pode ser rodado mais de uma vez; alunos cadastrados à mão não mudam de curso.
- Turmas, notas e frequências não mudam (as turmas já eram "Engenharia de Software / IA"). Filtros, legendas e gráficos do Dashboard e de Alunos mostram os dois cursos, e a comunidade Inteligência Artificial passa a listar os alunos do curso.
- Testes novos cobrem o sorteio e o comando.

## Correção: botão Publicar sumia na Comunidade

- O botão de enviar (Publicar) da nova publicação ficava oculto enquanto o campo estava vazio, então parecia ter sumido (o caso da comunidade de Engenharia de Software). Agora ele aparece sempre para quem pode participar e só habilita quando há texto, link, imagem ou enquete, como descrito em "Comunidades: ajustes do protótipo".
- Quem não participa da comunidade continua vendo "Pedir para entrar" no lugar da publicação, sem o botão.

## Nomes brasileiros para os alunos sintéticos

- Os alunos do dataset chamados "Estudante Sintético NNN" passam a ter nomes brasileiros, metade femininos e metade masculinos, em ordem aleatória (`estudantes/nomes.py`). A lista tem semente fixa: o mesmo aluno recebe sempre o mesmo nome e nenhum nome se repete.
- `importar_dataset` já grava os nomes novos. Alunos importados antes são renomeados quando a importação roda de novo, sem duplicar registros.
- Para banco que já existe: `python manage.py renomear_estudantes_sinteticos` troca só o nome, sem mexer em matrícula, CPF, notas ou demais dados. Pode ser rodado mais de uma vez.
- O arquivo `simpa_visao_analitica.csv` dentro do zip do dataset ainda traz os nomes originais. O sistema não lê esse arquivo, e ele não foi alterado.
- Testes novos cobrem a unicidade, a mistura de gêneros e o comando.

## Sistema de animações único e ajuste da tela de Login

- **Movimento unificado:** novo módulo `movimento.js` (expõe `window.SIMPA_MOV`) e `movimento.css`, com durações (`micro`, `rapido`, `medio`, `lento`, `grafico`) e curvas (`saida`, `entrada`, `suave`) compartilhadas. Painel, Social, Atlas, Mapa e telas de acesso usam esses tokens; os valores soltos (120 ms, 0.15 s, "ease-in", cubic-bezier próprios) saíram do código. Mapbox continua com as animações do próprio mapa.
- **Atlas (micro interações):** a pergunta e a resposta entram em sequência ao enviar; cada bloco novo da resposta (parágrafo ou lista) aparece suavemente durante o streaming, sem redesenhar o texto que já chegou; o botão de enviar surge com um leve zoom; o ícone de copiar vira "check" por um instante; a conversa excluída sai antes da lista ser atualizada; trocar de conversa faz uma transição suave; o campo de mensagem ganha um anel de foco azul. Em "Nova conversa", a conversa atual some com suavidade e a tela inicial (saudação e sugestões) entra em sequência.
- **Login:** o campo de texto tem só a borda de 1 px (Cinza-escuro) no repouso e a borda Azul no foco, sem o halo de 3 px e sem a troca de borda no passar do mouse, como no protótipo. O botão "Entrar com Google" e o divisor "Ou entre com" saíram da tela (as rotas OAuth continuam no servidor). Os campos preenchidos pelo navegador (autofill) não mostram mais arcos claros nos cantos: o fundo do autofill fica transparente e só o texto recebe a cor do sistema.
- **Testes:** `test_tela_de_login` agora verifica que a tela não mostra o botão do Google.

## Entrada pela tela de Login

- **Página inicial protegida:** `/` e `/dashboard/` exigem sessão. Quem abre o sistema sem estar conectado é direcionado para a tela de Login (`/login/?next=/`) e, depois de entrar, volta para a página pedida. Quem já está conectado vai direto para o painel.
- Teste novo cobre o redirecionamento; o teste do painel passou a fazer login antes de abrir `/`.

## Tela de Login

- **Login (protótipo):** nova tela em `/login/` com o logotipo, "Faça login", e-mail, senha, "Esqueceu a sua senha?", "Lembre-se de mim", "Entrar" e "Ou entre com Google". Aceita e-mail (sem diferenciar maiúsculas) ou nome de usuário e funciona para alunos e equipe — antes o acesso passava pelo `/admin/login/`, que só aceitava a equipe. Os botões "Entrar" do Social e do Atlas levam para a nova tela e voltam para a seção de origem.
- **Lembre-se de mim:** desmarcado, a sessão termina quando o navegador é fechado.
- **Esqueceu a sua senha?:** fluxo completo com as telas do SIMPA (pedir link, e-mail enviado, nova senha, senha alterada), usando a recuperação de senha do Django. O e-mail sai pelo servidor configurado no `.env` (`EMAIL_*`); sem configuração, aparece no terminal do `runserver`.
- **Google:** login com OAuth do Google (sem bibliotecas novas), só para contas do SIMPA que já tenham o mesmo e-mail — não cria contas sozinho. Configure `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` no `.env`; sem isso, o botão avisa que o login com Google não está configurado.
- **Segurança:** proteção contra força bruta (8 tentativas erradas por endereço bloqueiam o login por 15 minutos), redirecionamento só para endereços do próprio site e "Sair" por POST (com proteção CSRF).
- **Plano de fundo:** as telas de acesso usam o mesmo gradiente animado do Painel ("sheen"), agora num trecho compartilhado (`templates/partes/fundo_gradiente.html`). Sem internet, fica o gradiente em CSS; com "reduzir movimento", o gradiente para.
- **Menu do perfil:** saíram "Portal do aluno", "Versão anterior do painel" e "Django Admin"; ficaram o nome e "Sair" (ou "Entrar", para visitantes).

## Animação em cadeia nas listas

- A animação da lista de membros (cada item sobe e aparece um pouco depois do anterior) virou um recurso comum (`SIMPA_UTIL.cascata`) e passou a valer para as outras listas: tabelas de Alunos e de Intervenções, motivos da análise de risco, alunos do modal de intervenção, "Suas comunidades", cartões do Explorar, "Suas conversas" e sugestões do Atlas, e a lista e o detalhe ("Neste bloco") do Mapa.
- Listas redesenhadas com frequência só animam quando o conteúdo muda: no Mapa, ao trocar de filtro ou de busca (não a cada atualização do GPS); em "Suas comunidades" e "Suas conversas", só os itens novos entram em cadeia. Com "reduzir movimento" ligado, nada anima.

## Mapa novo (protótipo) e campus atualizado

- **Mapa em tela cheia, como no protótipo:** sem cabeçalho; o painel flutuante (354px) traz a busca, os filtros Todos, Cursos, Blocos e Serviços e listas com nome e endereço ("Bloco B, Piso 04, Sala 401"). O detalhe do bloco tem o botão de voltar, o título, a descrição, "Como chegar", "Ver no mapa" e a lista "NESTE BLOCO".
- **Navegação a pé:** ao tocar em "Como chegar", o painel dá lugar a dois cartões — "Indo para Bloco A" (tempo, horário de chegada e distância) e o passo atual ("Siga em frente · 150 m", ou a próxima curva quando ela está perto). A rota é refeita conforme a pessoa anda; o × encerra a navegação e o painel volta.
- **Botões do mapa (componentes "Ações (Mapa)" e "Zoom e Bússola (Mapa)"):** Camadas (satélite), Centralizar (minha localização) e 3D no canto superior direito; aproximar, afastar e bússola no inferior direito. A agulha da bússola acompanha a rotação do mapa.
- **Submenu (página Recursos):** o trilho segue os estados do componente — hover com fundo no ícone e rótulo em Cinza-claro, ativo com fundo Azul 20% e borda Azul, foco com borda Cinza-claro.
- **Campus:** saem os blocos K, M, N, O, Q e R (e os locais que ficavam neles, como o Centro de Línguas); o Bloco CT passa a ser a **FTT (Fábrica de Tecnologia Turing)**; o Bloco J vai para o prédio entre a FTT e os Blocos H/I; os cursos de **Inteligência Artificial** e **Engenharia de Software** entram no Bloco H, Piso 01; descrições dos blocos iguais às do protótipo. Migração `campus/0003_mapa_dezembro` (mantém as posições já ajustadas pela equipe, exceto a do Bloco J).
- **Atlas:** sugestões de campus trocadas ("Onde fica o curso de Inteligência Artificial?", "Como posso chegar à FTT?"), já que o Centro de Línguas saiu do mapa.

## "Pergunte ao Atlas" nos gráficos e mais animações na Comunidade

- **Dashboard (protótipo):** cada gráfico (Distribuição, Proporção, Histograma e Correlação) ganhou o botão ⋮ com o menu "Pergunte ao Atlas". A pergunta é montada com o gráfico, os eixos escolhidos e o curso filtrado (por exemplo, "Analise a correlação entre média e frequência…") e abre uma conversa nova no Atlas.
- **Atlas:** a ferramenta de indicadores passa a trazer os dados dos gráficos (alunos por faixa de média e de frequência e as correlações entre média, frequência e risco). No modo simples, perguntas sobre um gráfico recebem um trecho próprio (distribuição ou correlações), e a conversa recebe o título "Gráfico de …".
- **Comunidade:** ao trocar de comunidade, o banner surge com um leve zoom e a identidade e o feed aparecem em sequência; a publicação recém-enviada sobe do campo de mensagem com um brilho azul; o número de curtidas e de comentários "rola" ao mudar; os comentários abrem e fecham deslizando, entram em cascata e o novo comentário brilha; a publicação excluída se recolhe; os cartões do Explorar entram em cascata e sobem ao passar o mouse; os anexos (link e imagem) saem suavemente. Com "reduzir movimento" ligado, nada disso anima.

## Animação da lista de membros

- No Social, ao trocar de comunidade, a lista de membros antiga sai deslizando para cima e a nova entra em cascata (um membro de cada vez, de baixo para cima). Atualizações da mesma comunidade (aceitar pedido, adicionar membros) não animam. Com "reduzir movimento" ligado, a lista troca sem animação.

## Mapa em tela cheia

- O módulo Mapa não tem mais o painel lateral: o mapa 3D ocupa toda a tela ao lado do trilho (Início, Social, Atlas e Mapa). A lista do campus (busca, categorias e detalhes do bloco) flutua sobre o mapa à esquerda, os controles ficam no topo e "Sincronizar" e o perfil flutuam no canto superior direito. Em telas estreitas, a lista vai para a parte de baixo do mapa.

## Atlas, o agente do SIMPA

- **Nova seção Atlas (protótipo):** item no trilho, painel com "Nova conversa" e "SUAS CONVERSAS" (com excluir), saudação ("Boa tarde, Geovani"), campo "Como posso ajudar você hoje?" e SUGESTÕES. Na conversa, as perguntas ficam à direita, o status ("··· Fazendo análise do aluno") aparece enquanto o Atlas consulta os dados e a resposta chega aos poucos (streaming), com "Copiar" e "Refazer". O "+" do campo traz atalhos (analisar aluno, indicadores, local no campus).
- **O que o Atlas faz:** analisa um aluno (risco, alertas, disciplinas e sugestões de intervenção), os indicadores de um curso (com a variação em relação ao período anterior), lista alunos em risco e encontra blocos, setores e serviços do campus — com um cartão do mapa 3D e os botões "Abrir no mapa" e "Como chegar".
- **Ações com confirmação:** quando você pede para registrar uma intervenção, o Atlas mostra um cartão com aluno, tipo, responsável e prazo; nada é gravado até clicar em "Confirmar".
- **OpenAI:** API Responses com chamada de ferramentas e streaming, configurada por `OPENAI_API_KEY` e `OPENAI_MODEL` (padrão `gpt-6-luna`) no `.env`. Sem chave, ou se a OpenAI falhar, o Atlas responde no modo simples. Limite diário por pessoa (`ATLAS_LIMITE_DIARIO`, padrão 50).
- **Permissões:** é preciso estar logado; dados de alunos do banco real só para a equipe (staff). Cada resposta guarda as ferramentas usadas e o modelo, para auditoria no Django Admin.
- **Pesquisa do cabeçalho:** "Pesquise ou pergunte ao Atlas" — perguntas (terminadas em "?" ou começando com "como", "qual", "onde"…) abrem uma conversa nova com o Atlas ao apertar Enter.
- **Animação enquanto o Atlas trabalha:** os três pontos pulam em sequência e um brilho atravessa o texto do status ("Fazendo análise do aluno"); quando o status muda, o texto novo sobe suavemente. Com "reduzir movimento" ligado, o status fica parado.
- **Diagnóstico da chave:** `python manage.py atlas_verificar` testa a chave e o modelo e mostra o erro exato da OpenAI (chave inválida, sem créditos, modelo indisponível). Aspas e espaços copiados junto com a chave no `.env` são ignorados, e o aviso na conversa mostra a chave mascarada (ex.: `sk-proj…abcd`) e o código do erro.
- **Sugestões com dados reais:** as SUGESTÕES usam um aluno e um curso que existem no banco (o aluno de maior risco), em vez de nomes da demonstração. Quando um nome não é encontrado, o Atlas sugere nomes parecidos.
- **Backend:** app `atlas` (modelos `Conversa` e `Mensagem`, migração `atlas/0001`), rotas `GET /api/atlas/`, `GET|DELETE /api/atlas/conversas/<id>/` e `POST /api/atlas/mensagens/` (Server-Sent Events). Novo pacote `openai` no `requirements.txt`.

## Mensagens de registro no Design System

- Os avisos do canto da tela (por exemplo, "Aluno colocado sob intervenção.") seguem o Design System: cartão Grafite com borda Cinza-escuro, raio de 12px e sombra dos menus, texto "p" em Branco e um selo de status — Azul com ✓ para ações concluídas, Vermelho com "!" para erros e Cinza-claro com "i" para avisos (saiu o verde, que não faz parte da paleta).
- Cada mensagem tem o botão "Fechar"; o tempo para sumir pausa com o mouse em cima, e as mensagens de erro ficam 6 segundos. Erros são anunciados como alerta para leitores de tela.

## Explorar e animações das enquetes

- **Social → Explorar (protótipo):** cartões de todas as comunidades com banner, ícone, selo de oficial, número de membros e "Pedir para entrar". O pedido vira "Pedido enviado" (clique de novo para cancelar); quem já participa vê "Abrir comunidade". A equipe (staff) entra direto. A pesquisa do cabeçalho filtra os cartões.
- **Pedidos para entrar:** os administradores da comunidade e a equipe veem "PEDIDOS PARA ENTRAR" no cartão de membros, com "Aceitar" e "Recusar".
- **Quem participa:** publicar, votar, curtir e comentar agora exige estar na comunidade (administrador ou aceito pelo Explorar) ou ser da equipe. Ler continua aberto. Fora da comunidade, o campo de mensagem mostra "Pedir para entrar". "SUAS COMUNIDADES" lista só as comunidades da pessoa; quem ainda não participa de nenhuma abre direto no Explorar.
- **Cores das comunidades:** azul, vermelho ou roxo no banner e no ícone padrão (Engenharia de Software fica vermelha, como no protótipo). A cor se troca no Django Admin.
- **Animações da enquete:** ao votar, as barras e os percentuais deslizam do valor antigo para o novo e a opção escolhida pulsa; no "Criar enquete", as respostas entram e saem deslizando e o campo vazio treme quando falta resposta.
- **Backend:** migração `comunidade/0006` (`Comunidade.cor`, `ParticipanteComunidade`, `PedidoEntrada`) e rotas `POST|DELETE /api/social/comunidades/<id>/entrar/` e `POST /api/social/comunidades/<id>/pedidos/<pedido>/`.

## Comunidades: nova tela de conversa e plano de fundo em gradiente

- **Plano de fundo:** gradiente animado "sheen" do Gradient Lab (backgrounds.supply) nos tons Noite, Grafite e Cinza-escuro (ângulo 60°, suavidade 0,9, brilho 0,7, largura 1,8, velocidade 0,25). Sem internet fica um gradiente equivalente em CSS; com "reduzir movimento" ligado no sistema, o gradiente fica parado.
- **Layout fixo na página (protótipo):** no Social só rolam as publicações e a lista de membros; o campo "O que está acontecendo?" fica fixo embaixo. As mensagens seguem a ordem de conversa, com a mais nova perto do campo, separadas por data ("Hoje, 01 de dezembro") e com a saudação "Bem-vindo(a) à comunidade de …" no início.
- **Canais:** "# Geral" e "Eventos" em cada comunidade. "Filtrar por" tem mais recentes, mais antigas e populares.
- **Campo de mensagem:** o "+" abre Enquete, Link e Mídia. Enter publica e Shift+Enter quebra a linha. A imagem pode ser escolhida, arrastada ou colada (JPG, PNG, GIF ou WebP de até 5 MB), com "Alterar" e "×" na prévia.
- **Criar enquete (modal):** pergunta, de 2 a 6 respostas e duração (1 hora a 7 dias, ou sem prazo). Depois do prazo, a enquete mostra o resultado e não aceita mais votos.
- **Comentários:** "Comentários (02)" dentro da publicação, com "Responder" e respostas ligadas por uma linha.
- **Cartão da comunidade:** banner, ícone, selo de comunidade oficial, número de membros, botões do Instagram e do WhatsApp do curso e a engrenagem com "Editar comunidade" (banner, ícone, nome e links oficiais) e "Excluir comunidade" (com confirmação).
- **Membros:** ADMINISTRADORES (com "· Você") e MEMBROS em um cartão próprio. No painel lateral: "Explorar" (em breve), "SUAS COMUNIDADES" e "Criar comunidade".
- **Backend:** migração `comunidade/0005` (`Comunidade.banner/icone/verificada/instagram/whatsapp`, `Postagem.canal/imagem/encerra_em`, `Comentario.resposta_a`), `MEDIA_ROOT` (pasta `media/`, fora do Git), rotas `PATCH|DELETE /api/social/comunidades/<id>/` e `GET /api/social/arquivos/<tipo>/<id>/`.

## Comunidades: ajustes do protótipo

- **Nova publicação:** "Publicar" sempre visível (habilita quando há conteúdo); ferramentas emoji, link e enquete. O campo de link ("Insira o link ou arraste o conteúdo até aqui") aceita arrastar um link de outra aba ou documento; texto solto vai para a mensagem.
- **Enquete:** o campo principal vira "Título da enquete", com o bloco ENQUETE (Opção 1, Opção 2, "Adicionar opção", até 6).
- **Filtrar por:** mais recentes, mais antigas ou populares (curtidas + comentários).
- **Ações da publicação (⋮):** nas suas, "Editar publicação" (no próprio cartão; aparece "· editada") e "Excluir publicação"; nas dos outros, "Ocultar publicação" (some só para você). A equipe (staff) também pode excluir qualquer publicação.
- **Adicionar membros:** administradores da comunidade e a equipe adicionam alunos cadastrados de outros cursos, com busca por nome, RA ou curso.
- O botão de compartilhar saiu do cartão, como no protótipo.
- **Backend:** migração `comunidade/0004` (`Postagem.editada_em`, `MembroComunidade`, `PostagemOculta`); novas rotas `PATCH /api/social/postagens/<id>/`, `POST|DELETE /api/social/postagens/<id>/ocultar/`, `GET /api/social/comunidades/<id>/candidatos/` e `POST /api/social/comunidades/<id>/membros/`.

## Social → Comunidades

- **Novo módulo Social** no trilho (como no protótipo): painel lateral com Conexões (em breve), a lista de COMUNIDADES (canais com `#`) e "Criar comunidade" (professores/equipe).
- **Canal da comunidade:** nova publicação com texto, emoji, link e enquete (2 a 6 opções); "Filtrar por" mais recente, mais curtidas ou mais comentadas; publicações com autor, tempo relativo, papel, link, curtidas, comentários e botão de compartilhar (copia o link `#social/<comunidade>/<publicação>`). Enquetes mostram o percentual de cada opção e destacam o seu voto (dá para mudar).
- **Membros:** administradores (professores que criam a comunidade ou publicam nela) e os estudantes do curso vinculado, com a contagem total.
- Ler é aberto; publicar, curtir, votar e comentar exigem login. A pesquisa do cabeçalho busca nas publicações da comunidade aberta.
- **Backend:** modelos `Comunidade`, `AdministradorComunidade`, `Postagem`, `OpcaoEnquete`, `VotoEnquete`, `Curtida` e `Comentario` (app `comunidade`, migrações `0002` e `0003`, que cria as comunidades Inteligência Artificial e Engenharia de Software) e a API `/api/social/`.
- **Inicialização mais segura:** `INICIAR.bat` (na pasta `SIMPA`) aplica as migrações e sobe o servidor novo; se as tabelas da Comunidade não existirem, a seção mostra a instrução para rodar `python manage.py migrate`; os arquivos JS/CSS do painel levam a versão no endereço (`?v=`), para o navegador não usar cópias antigas do cache. O `requirements.txt` passa a aceitar o Django 6.x.
- **Intervenções:** ao arrastar, a área de soltar cobre toda a lista do quadro de destino com fundo translúcido (Cinza-escuro a 50%), como no protótipo.

## Ajustes do Dashboard e da tipografia

- Removidos os botões "Pergunte ao Atlas" dos quatro gráficos do Dashboard; os cartões dos gráficos ficaram 54px mais baixos.
- O texto de 16px (estilo "p" do protótipo) voltou para SIMPA Sans Regular (peso 400). Rótulos (13,33px) e números dos indicadores seguem em Medium.

## Instalação documentada

- `SIMPA/django_backend/requirements.txt` com as dependências do sistema (Django, Django REST Framework, python-dotenv e o driver do PostgreSQL `psycopg2-binary`).
- Passo a passo de instalação e execução para um novo usuário no `SIMPA/README.md` e resumo no README da raiz.

## Mapa no trilho

- O mapa do campus saiu do painel lateral do Início e virou o módulo **Mapa** do trilho (depois de Atlas), como no protótipo: ícone de localização com estado ativo em azul, painel lateral vazio e cabeçalho sem a pesquisa. O endereço passou a ser `#mapa` (o antigo `#gps` continua funcionando) e "Início" no trilho volta para a última tela aberta (Dashboard, Alunos ou Intervenções).

## Seção GPS — campus Anápolis em 3D

- **Nova tela GPS** (hoje o módulo Mapa do trilho): mapa 3D do campus com o estilo Mapbox Standard (modo noturno, prédios em 3D), alternância 3D/2D e mapa/satélite e botão para ver o campus inteiro.
- **Blocos e pontos do Guia Acadêmico** ("Localize-se"): blocos A–R e CT (pinos azuis) e os pontos de referência 1–5 — túnel da Av. Universitária, pista de atletismo, parque aquático, NAI e ginásio (pinos roxos) —, com os 47 cursos, setores e serviços do guia (piso e sala).
- **Busca e filtros:** por bloco, curso ou serviço (sem acentos), com os chips Todos, Blocos, Cursos, Alimentação e Serviços; a pesquisa do cabeçalho também busca no campus quando a tela GPS está aberta.
- **Localização em tempo real:** ponto azul com círculo de precisão e cone de direção (bússola do celular ou direção do movimento), câmera que segue a pessoa em 3D, aviso de "No campus" ou da distância até ele, e distância até cada bloco na lista.
- **Como chegar:** rota a pé (Mapbox Directions) até o bloco escolhido, com distância e tempo; recalculada enquanto a pessoa anda e encerrada ao chegar.
- **Ajustar pontos:** usuários da equipe (staff) arrastam os pinos para corrigir a posição dos blocos; também é possível editar no Django Admin ("Campus e GPS").
- **Backend:** novo app `campus` (`PontoCampus`, `LocalCampus`, migrações `0001_inicial` e `0002_dados_do_guia`), `GET /api/campus/` e `PATCH /api/campus/pontos/<id>/`; `MAPBOX_TOKEN` (lido do `.env` ou de `config/local_settings.py`, fora do Git) e `MAPBOX_GL_VERSAO` em `config/settings.py`.

## Intervenções — instruções comentadas no protótipo

- **Arrastar nos dois sentidos:** além de SEUS ALUNOS → EM INTERVENÇÃO, agora é possível arrastar de EM INTERVENÇÃO de volta para SEUS ALUNOS, onde aparece "Arraste até aqui para encerrar a intervenção do aluno". Novo `POST /api/painel/intervencoes/encerrar/` (`{"alunos": [ids]}`).
- **Nova intervenção:** o campo ALUNO lista apenas os alunos que estão em intervenção; sem alunos marcados, já vêm escolhidos os que estão como "Não registrada". No menu da linha de SEUS ALUNOS, "Nova intervenção" virou "Colocar em intervenção".
- **Prazo de acompanhamento** escolhido em um calendário no estilo do painel (mês anterior/próximo, dia de hoje destacado, datas passadas desabilitadas, Limpar/Hoje e navegação pelo teclado), no lugar do campo de data do navegador.
- **Correção:** ao arrastar, a linha deixava de ter o mesmo respiro dos dois lados (a caixa de seleção ficava colada à borda) porque era ampliada durante o arraste; agora mantém exatamente os 12px do protótipo.

## Seção Intervenções e ajustes do protótipo

- **Intervenções** (nova tela): quadros SEUS ALUNOS (coluna ANÁLISE com o alerta mais relevante, colorido pela gravidade) e EM INTERVENÇÃO (tipo, responsável e prazo), cada um com chips de status, ordenação, seleção, Filtrar e Exportar.
- **Arrastar e soltar:** a linha (ou todas as marcadas) é levada até EM INTERVENÇÃO, onde aparece a área "Arraste até aqui para colocar o aluno sob intervenção"; o aluno entra como "Não registrada". No toque/teclado, o menu da linha oferece "Nova intervenção".
- **Nova intervenção:** modal com seleção múltipla de alunos (Selecionar todos), tipo, responsável (preenchido com o usuário conectado) e prazo de acompanhamento. Menu da linha: Ver análise de risco, Editar/Registrar intervenção e Encerrar intervenção.
- **Análise de risco** redesenhada: aluno, status e motivos identificados (vermelho = crítico, roxo = atenção), com os textos do protótipo ("Média geral crítica: 4.2", "Reprovação em 01 disciplina"…).
- **Alunos:** título SEUS ALUNOS; chips, Exportar, Filtrar e Novo aluno na mesma linha; sem paginação — a lista inteira rola dentro do cartão (borda de 2px); botão de ações com estado ativo (azul) enquanto o menu está aberto; aluna de demonstração Júlia Reis.
- **Texto** do painel em SIMPA Sans Medium (peso 500), como no estilo "p" do protótipo.
- **Backend:** modelo `Intervencao` (migração `registros/0003_intervencao`, também no Django Admin), `POST /api/painel/intervencoes/`, `DELETE /api/painel/intervencoes/<aluno_id>/` e o parâmetro `?intervencao=com|sem` em `/api/painel/alunos/`; a resposta de `/api/risco/<id>/` ganhou `alertas` (texto + gravidade). Encerrar mantém o histórico (`ativa=False`). Registrar exige login quando há alunos no banco.

## Fluxos do protótipo — Dashboard e Alunos

- **Estados dos componentes** iguais ao Figma: hover dos botões, seletores e caixas de seleção; estado ativo (azul) do Filtrar e dos seletores enquanto o menu está aberto; caixa marcada com ícone de check.
- **Menus suspensos** no padrão do protótipo: filtro por curso (Todos / cursos), eixos dos gráficos (Nota, Frequência, Risco · Alunos, Alunos (%)) e dados da proporção.
- **Exportar** abre o modal do protótipo: formato CSV, PDF, PNG ou JPEG e caminho de destino (no Chrome/Edge é possível escolher a pasta; nos demais navegadores o arquivo vai para Downloads). Bibliotecas em `app/static/simpa/vendor/` (html-to-image e jsPDF, licença MIT).
- **Alunos:** botão de ações com o menu Editar aluno / Excluir aluno; modais de novo aluno, edição e exclusão no formato do protótipo.
- **API:** `DELETE /api/estudantes/<id>/` agora exclui o aluno junto com seus registros acadêmicos (antes falhava por causa do `PROTECT`).

## Animações

- Gráficos animados ao carregar, ao trocar de seção e ao mudar um eixo (só o gráfico alterado): a distribuição se revela da esquerda para a direita, a rosca é desenhada segmento a segmento, as barras do histograma crescem da base e os pontos da correlação surgem em sequência; os indicadores contam até o valor.
- Micro interações: cores e bordas com transição suave, botões que "afundam" ao clicar, setas que giram ao abrir menus, menus e modais com entrada e saída suaves, linhas da tabela e barras de risco em cascata, check animado, painel lateral recolhendo em deslize e avisos que entram e saem.
- Quem ativa "reduzir movimento" no sistema operacional vê tudo sem animação; redimensionar a janela redesenha os gráficos sem animar.

## Fonte SIMPA Sans

- A fonte do protótipo (SIMPA Sans, 7 pesos com itálicos) agora é servida pelo próprio sistema em `app/static/simpa/fonts/` (WOFF2 + `simpa-sans.css`, licença SIL OFL 1.1 em `OFL.txt`).
- Aplicada ao painel (Dashboard e Alunos), à tela de login e ao portal do aluno; o painel não depende mais do Google Fonts, e as exportações em PNG/JPEG/PDF saem com a fonte correta.

## Redesign — Telas Dashboard e Alunos (protótipo do Figma)

- **Nova interface** (`app/templates/dashboard.html` + `app/static/simpa/`): trilho Início/Social/Atlas, painel lateral recolhível, cabeçalho com pesquisa e sincronização, tokens de cor e tipografia do protótipo e ícones exportados do Figma.
- **Dashboard:** indicadores com variação em relação ao período letivo anterior; gráficos de distribuição, proporção (risco ou curso), histograma e correlação, com seletores de eixo, legenda por curso e dicas ao passar o mouse; filtro por curso e exportação em CSV.
- **Alunos:** tabela com média, frequência, barra de risco e status; chips Todos/Crítico/Atenção/Regular; busca sem acentos; ordenação por coluna; paginação; seleção e exportação em CSV; análise de risco e edição por aluno; cadastro de novo aluno via `/api/estudantes/`.
- **API:** `GET /api/painel/resumo/` e `GET /api/painel/alunos/` (`registros/painel.py`).
- **Correções:** notas/frequências nulas do dataset não quebram mais `/api/indicadores/`, `/api/relatorios/` e `/api/risco/<id>/`; um único motor de risco para banco e demonstração; `importar_dataset` encontra o zip em `_recursos/` na raiz do repositório e grava o curso real de cada aluno.
- A interface anterior foi preservada em `dashboard_legado.html` (`/dashboard-original/`).

---

# Registro de Alterações (Changelog) - Entrega 1

**Documentado por:** Augusto (Líder do Projeto)  
**Objetivo:** Preparação para o primeiro commit no GitHub (Fechamento da Sprint / Entrega 1).

##  Métricas de Desenvolvimento desta Entrega
- **Tempo Estimado de Desenvolvimento:** ~15 a 18 horas (incluindo modelagem de arquitetura, design da interface, construção do web scraper e integração do protótipo no Flask).
- **Total de Linhas de Código Escritas/Modificadas (Diretório `app/`):** **1.361 linhas**.
- **Total de Arquivos Criados/Refatorados no Código:** 4 arquivos chave (+ arquivos de documentação).

##  Comentários Técnicos e Alterações (por Augusto)

### 1. Backend Unificado (`app/main.py`)
- **Linhas:** 178 linhas | **Tamanho:** 10 KB
- **O que mudou/foi acrescentado:**
  - Migração da prova de conceito original de FastAPI/Pydantic para **Flask** nativo. Isso eliminou gargalos de compilação em C++ (devido ao Pydantic no Windows) e tornou o setup da equipe 100% "plug and play".
  - Criação de todas as rotas da API (`/api/demo/kpis`, `/api/demo/alunos`, etc.) para simular a conexão que teremos no banco MySQL futuro.
  - Integração do endpoint `/api/ava/dados` com a mecânica de cache (TTL de 15 min) para evitar bans do Moodle.
  - Algoritmo heurístico provisório inserido diretamente no backend para calcular o "Score de Risco" (que futuramente será movido para Scikit-Learn/IA).

### 2. Microserviço de Raspagem (`app/moodle_scraper.py`)
- **Linhas:** 117 linhas | **Tamanho:** 5 KB
- **O que mudou/foi acrescentado:**
  - Implementação robusta de Web Scraping utilizando `BeautifulSoup`.
  - Mecânica de extração do `logintoken` para contornar a segurança anti-CSRF do portal.
  - Navegação automatizada pelos endpoints `/my/` (Cursos) e `/grade/report/overview/index.php` (Visão Geral de Notas).

### 3. Tela de Autenticação (`app/templates/login.html`)
- **Linhas:** 414 linhas | **Tamanho:** 15 KB
- **O que mudou/foi acrescentado:**
  - Design construído do zero usando HTML e CSS nativo (sem dependência de frameworks, atendendo restrição do front-end).
  - Implementação do layout escuro com "partículas" flutuantes em CSS puro para um visual imersivo e moderno.
  - Adição do Modal de Conexão com o AVA. O formulário não dá reload na página: ele faz um *fetch* assíncrono pro Flask, exibe um *loading spinner* e trata os erros (Ex: credenciais inválidas) com exibição na tela via JavaScript.

### 4. Dashboard Principal (`app/templates/dashboard.html`)
- **Linhas:** 652 linhas | **Tamanho:** 36 KB
- **O que mudou/foi acrescentado:**
  - Construção da interface com layout em grid (Painéis, Sidebar, Topbar).
  - **Sistema de Toast Notifications:** Criado via JavaScript para dar feedback em tempo real para o usuário ("Módulo em desenvolvimento", "Aluno excluído", etc.).
  - **CRUD Frontend Simulado:** Botões de "+ Novo Aluno", "Editar" e "Excluir" operam ativamente sobre o DOM (modais funcionais preenchem os dados na tabela e ajustam a contagem de KPIs no topo da tela).
  - **Modal de Análise de Risco:** Layout robusto contendo um medidor visual de Score (círculo com cores dinâmicas verde/amarelo/vermelho), recebendo os "Motivos" e "Recomendações" dinamicamente direto da API Flask.

##  Próximos Passos (Próxima Sprint)
- Transportar a lógica do `main.py` (Flask) para a estrutura final em **Django** e **Django REST Framework** (conforme RNF02).
- Levantar o banco MySQL e substituir as rotas de `demo` pela importação real dos 15 CSVs do Guia Didático do Dataset.
