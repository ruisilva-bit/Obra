# Obra — desenho aprovado e preparação da execução

## Estatuto e precedência
Desenho funcional validado por Rui em 2026-12-02. O pedido atual autoriza documentar o desenho, usar Git/GitHub e preparar trabalho no Kanban. Não inicia implementação nem instalação no servidor real.

Este documento substitui os pressupostos do plano inicial `.hermes/plans/2026-12-02_152535-webapp-orcamentos-obra.md`. Esse plano é histórico: NÃO implementar login, anexos, IVA, especialidades, capítulos, múltiplos pacotes, seleção ou os seus estados antigos.

## Objetivo
Ajudar Rui e Jéssica a acompanhar empreiteiros para a construção completa da habitação e comparar preços globais sem IVA.

## Requisitos aprovados
- Uma obra e uma ficha por empreiteiro, com cartão no quadro.
- Utilização partilhada na LAN de casa, por computador e telemóvel, sem login e sem contas.
- Registo manual, sem documentos ou anexos.
- Apenas preço global sem IVA, em EUR. Sem impostos, parcelas ou cálculos de adjudicação.
- Editar dados na ficha, nunca diretamente em células da comparação.
- Comentários cronológicos, observações gerais e histórico de alterações de preço/estado.
- Data opcional de voltar a contactar, com indicações visuais de hoje e atraso. Sem notificações externas.
- Instalação fácil a partir de repositório GitHub e execução persistente como serviço systemd do sistema.

## Fora do âmbito
Pagamentos, orçamento previsto, faturas, diário de obra, planeamento de trabalhos, OCR, IA na aplicação, emails, chamadas, NAS, sincronização externa, exportações não solicitadas, multiobra, especialidades, adjudicação e controlo de acessos. Não introduzir dependências pagas ou subscrições.

## Desenho dos ecrãs

### Quadro principal
Colunas fixas nesta ordem:
1. Por contactar
2. Sem resposta
3. Orçamento pedido
4. Orçamento recebido
5. Descartado

Cartão: nome, contacto principal, telefone, preço sem IVA quando conhecido e próxima data de contacto. Mostrar contagem por coluna. Pesquisa por nome/contacto/telefone; não acrescentar um dashboard separado.

Arrastar para mudar de estado no computador. Oferecer também seletor de estado acessível por teclado e toque. Não depender de drag-and-drop no telemóvel. Mudar de estado não apaga preço, comentários ou data. Qualquer estado pode passar a qualquer outro; registar a transição.

### Ficha do empreiteiro
Campos: nome/empresa obrigatório; pessoa de contacto, telefone, email, localidade e observações opcionais. Secção de acompanhamento: estado, preço sem IVA e data de voltar a contactar.

Guardar explicitamente com botão “Guardar”; cancelar não persiste alterações. Validar nomes vazios e email inválido. Telefone é texto, preservando indicativos e espaços. Datas usam calendário; preço aceita representação PT-PT e não aceita negativos. Nome igual pode gerar aviso, mas não bloquear contactos diferentes.

Preço vazio significa desconhecido e aparece como “Sem orçamento”. Zero é conhecido e aparece como 0,00 €. Guardar valor exato a cêntimos com Decimal ou inteiro de cêntimos, nunca float. Um único preço atual por empreiteiro; mudanças conservam preço anterior no histórico. Não construir entidade de propostas versionadas desnecessária.

### Comentários e histórico
Comentários novos têm texto obrigatório e data/hora do servidor; não inventar autoria, pois não existem contas. Exibir em ordem cronológica com distinção entre comentário e evento de sistema. Comentários são texto simples, sem HTML executável.

Atualizações de preço e estado registam antes/depois e data numa transação com a alteração. Não manter uma atualização sem o respetivo evento. Comentários append-only na primeira versão, sem edição ou eliminação silenciosa.

### Voltar a contactar
Campo de data independente do estado. Usar dia civil Europe/Lisbon. Data de hoje mostra “Hoje”; passada mostra “Em atraso”; futura mostra a data. Data ausente não mostra aviso. O utilizador limpa ou altera a data; nenhuma rotina muda estados ou envia mensagens.

### Comparação tipo Excel
Uma linha por empreiteiro: nome, contacto, estado, preço sem IVA e observações. Cabeçalhos fixos e nome visível na deslocação horizontal; vista utilizável em ecrã estreito. Ordenação por preço com desconhecidos no fim. Seleção de linhas para comparar um subconjunto e filtro por estado; permitir consultar descartados sem os misturar silenciosamente.

A comparação é de preços globais declarados, não uma verificação de equivalência técnica. Mostrar aviso de que incluídos/exclusões podem diferir. Não atribuir automaticamente um vencedor ou mudar estado. Observações podem registar as diferenças relevantes sem criar capítulos financeiros.

## Dados e concorrência
Modelo mínimo sugerido, cuja implementação pertence ao especialista:
- Empreiteiro: identidade, contactos, observações, estado, preço, próxima data de contacto, versão de concorrência e timestamps.
- Comentário: empreiteiro, texto, timestamp.
- Evento: empreiteiro, tipo, valores anterior/novo, timestamp.

Persistência partilhada no servidor. Usar controlo de concorrência otimista em todas as mutações relevantes: uma ficha desatualizada não pode sobrescrever alterações entretanto guardadas. Alertar, conservar os dados escritos no formulário e permitir recarregar antes de reaplicar. Movimento de cartão falhado reverte visualmente e apresenta erro. Não inventar gravação bem-sucedida sem confirmação do servidor.

Não oferecer eliminação definitiva no MVP. Descartado é reversível e mantém todo o histórico.

## Arquitetura proposta e autonomia técnica
Preferir monólito leve, base de dados SQLite local e assets servidos pela própria aplicação. Django ou alternativa equivalente é decisão do especialista; não exigir frontend separado, Docker, Redis, worker ou serviço externo sem necessidade demonstrada.

Usar servidor de aplicação adequado a serviço persistente, não servidor de desenvolvimento. Fixar dependências e documentar sistema operativo suportado; alvo de referência Linux Debian/Ubuntu com systemd. Confirmar distribuição, arquitetura, IP e porta do servidor real antes de instalação. Não presumir que o workspace é o servidor de destino.

## Segurança sem login
Acesso sem autenticação é uma escolha explícita: qualquer dispositivo que alcance o serviço pode ler e alterar dados. Não publicar na Internet nem abrir firewall/router automaticamente.

Sem login não significa sem proteção: validar Host/Origin, aplicar proteção contra CSRF, validar todos os dados no servidor e escapar texto. Restringir bind ao endereço LAN escolhido, parametrizável, com valores seguros por defeito. Não assumir que um IP privado dispensa estas medidas. Nunca colocar dados pessoais, base de dados, backups, logs reais ou segredos no Git.

## Instalação e operação exigidas
O repositório deve oferecer um percurso documentado: obter código do GitHub, escolher versão, instalar dependências e instalar/ativar `obra.service`.

Entregáveis operacionais propostos:
- `README.md`: percurso curto de instalação e utilização.
- `docs/installation.md`: pré-requisitos, configuração LAN, instalação e solução de problemas.
- `docs/operations.md`: estado, logs, atualização, backup, restauro e desinstalação preservando dados.
- `scripts/install.sh`: instalação explícita e repetível, validação de pré-requisitos e erros claros.
- `scripts/update.sh`: atualização para versão identificada, backup antes de migrações e tratamento de falha.
- `scripts/backup.sh` e `scripts/restore.sh`: cópia SQLite consistente e restauro validado, com confirmação antes de substituir dados.
- `deploy/systemd/obra.service`: unidade de sistema com utilizador dedicado sem privilégios, reinício em falha e arranque no boot.
- `.github/workflows/ci.yml`: checks aplicáveis, testes e validação de instalação isolada quando viável.

Nomes de ficheiros podem ser ajustados pelo especialista com justificação, sem perder capacidades. Separar código, configuração e dados, por exemplo `/opt/obra`, `/etc/obra/` e `/var/lib/obra/`. Não executar servidor como root. Não criar timers de backup ou atualizações automáticas sem pedido. A instalação deve terminar com URL e comandos de diagnóstico reais. Não usar `curl | sudo bash` como único percurso.

A atualização não pode apagar dados nem fazer `reset --hard` sobre alterações desconhecidas. Distinguir reversão de código de reversão de schema; backup é obrigatório antes de migrações. A aplicação instalada deve funcionar sem ligação contínua ao GitHub e sem credenciais do GitHub no serviço.

## Git e GitHub
Conta autenticada verificada: `ruisilva-bit`. Destino proposto: repositório privado `ruisilva-bit/Obra`, para não expor documentação pessoal por defeito. Criar e verificar o remoto antes de o declarar publicado. Não colocar tokens em URLs ou ficheiros.

Branches e commits identificáveis, CI antes de integrar, e versão de entrega identificada por commit/tag. O especialista escolhe a cadência; não é necessário um commit por teste. CI remoto só pode ser descrito como aprovado mediante evidência para o SHA exato. Nenhum deployment automático para a LAN a partir de GitHub Actions.

## Plano de trabalho para o Kanban
Um objetivo funcional atribuído ao `specialist`, que mantém responsabilidade ponta a ponta. Os blocos abaixo são backlog proposto, não uma equipa nem seis implementações paralelas. O especialista decide o desdobramento técnico útil, dependências e os seus próprios model routes por tarefa; Alex não fixa modelos ou reasoning.

| Bloco | Resultado funcional | Dependência | Evidência de aceitação |
|---|---|---|---|
| O1 — Fundação e persistência | Projeto executável, modelo mínimo, migrações e testes de valores/estados/concorrência | Desenho aprovado | Comandos de arranque e testes reais; dados persistem após reinício |
| O2 — Quadro e ficha | Criar e editar empreiteiro; cinco estados; movimento por arrasto e alternativa de toque | O1 | Fluxo real no browser, desktop e mobile; falha de gravação não perde o formulário |
| O3 — Histórico e contactos | Comentários, eventos de preço/estado e próxima data com hoje/atraso | O2 | Histórico transacional; testes de datas e conflito de duas sessões |
| O4 — Comparação | Grelha de leitura, seleção, filtros e ordenação monetária | O2 | Valores PT-PT corretos; desconhecido distinto de zero; sem edição em células |
| O5 — Instalação como serviço | Instalar a partir de clone limpo, configurar LAN, systemd, atualizar e recuperar dados | O1–O4 | Ensaio isolado num Linux suportado; serviço ativo/enabled, HTTP e backup/restauro verificados |
| O6 — Entrega GitHub | Documentação final, CI, versão identificável e provas dos percursos essenciais | O1–O5 | URL do repo/PR/commit, CI do SHA entregue, capturas e relatório de instalação |

### Primeira tarefa efetiva do especialista
Preparar o plano técnico executável e, se útil, tarefas dependentes alinhadas com O1–O6. Inspecionar este desenho, workspace e regras do perfil; escolher stack, comandos de verificação e model routes autonomamente. Acrescentar um plano técnico, sem duplicar o desenho funcional, e apresentar para revisão. Não implementar código, instalar serviços ou lançar tarefas de implementação antes da aprovação de execução do Rui.

Se criar cartões de implementação antes dessa aprovação, têm de permanecer explicitamente não executáveis; em alternativa, deixar os blocos no backlog do cartão principal até aprovação. Não encerrar o objetivo de implementação como concluído por terminar o planeamento.

## Critérios de aceitação da aplicação final
1. Criar empreiteiro só com nome, editar a ficha e recuperar os dados após reload e reinício.
2. Mostrar exatamente os cinco estados aprovados; nenhuma fase Contactado, Em análise ou Selecionado.
3. Mover cartão por arrasto e por controlo acessível em mobile/teclado.
4. Histórico preserva comentários e transições de estado/preço com timestamps; sem autoria fictícia.
5. Campo opcional de retorno mostra hoje/atraso segundo Europe/Lisbon, sem notificações.
6. Preço sem IVA aceita cêntimos; rejeita negativo; desconhecido difere de zero; ordenação é numérica.
7. Comparação só de leitura, com filtro/seleção de empreiteiros e sem vencedor automático.
8. Duas sessões a editar a mesma ficha não perdem alterações silenciosamente.
9. Texto malicioso não executa; mutações cross-origin não autorizadas são recusadas apesar da ausência de login.
10. Browser real a 390 px e 1440 px, incluindo estados vazios, erros, foco e interação.
11. Clone limpo permite instalar aplicação sem editar código e sem depender do checkout de desenvolvimento.
12. Serviço systemd de sistema com identidade dedicada fica ativo e enabled; reinício do serviço mantém dados.
13. Backup e restauro ensaiados sobre dados fictícios isolados; atualização preserva dados e reporta falhas.
14. Distinguir boot configurado de reboot realmente testado; não reiniciar servidor real para obter prova sem autorização.
15. README inclui comandos exatos e resultados esperados para instalação, estado, logs, atualização e recuperação.
16. Entrega contém SHA e evidência dos testes, CI e UI da mesma versão; sem alegações de testes não executados.

## Permissões e pontos a confirmar
- Autorizado agora: documentação, Git/GitHub privado, preparação no Kanban e planeamento técnico do especialista.
- Não autorizado nesta fase: implementação, deploy no servidor real, abertura de portas, alteração de firewall/router, reinícios ou serviços persistentes no host real.
- Antes da instalação real: identificar servidor, SO, arquitetura, acesso administrativo, IP LAN e porta sem conflito. Estas decisões não impedem preparar o pacote instalável.
- A passagem de planeamento para implementação exige aprovação do Rui; não confundir aprovação do desenho com um deployment autorizado.
