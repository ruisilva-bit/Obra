# Obra — plano técnico para execução após aprovação

**Estado:** em revisão. Este documento não autoriza código, cartões executáveis ou instalação.
**Fonte funcional:** [desenho aprovado](../../docs/plans/2026-12-02-obra-design.md), incluindo os critérios C01–C16 abaixo.
**Coordenação:** cartão `t_9a33d6d2`, board `obra`. O plano histórico de 15:25 não é uma fonte de requisitos.

## Decisões técnicas

- Monólito Django 5.2 LTS, Python 3.13, SQLite local e templates Django. CSS e JavaScript nativo servidos localmente. Gunicorn em WSGI e WhiteNoise para assets versionados por `collectstatic`. Sem Node, CDN, Redis, Docker obrigatório ou serviço externo.
- Base de suporte inicial: Debian 13 amd64, Python do sistema e systemd. Ubuntu e outras arquiteturas só recebem estatuto suportado após ensaio equivalente. O sistema real continua por confirmar. Um serviço e um ficheiro SQLite bastam para duas sessões e escritas manuais esporádicas. A instância única implica indisponibilidade planeada nas atualizações; não prometer alta disponibilidade.
- `config/` configura Django e Gunicorn. `contractors/` contém modelos, formulários, consultas, serviço de mutação e views. `templates/` e `static/` contêm a UI. `tests/` contém testes Python e `tests/browser/` os testes Playwright. Migrações Django versionadas. Só configuração de desenvolvimento permite arrancar sem as variáveis de instalação.
- `requirements/runtime.in`, `requirements/dev.in`, `requirements/runtime.lock` e `requirements/dev.lock`. O1 confirma os patches suportados e fixa dependências diretas e transitivas com hashes para o alvo. O lock de desenvolvimento usa a mesma resolução de runtime. Django, Gunicorn e WhiteNoise são dependências de runtime; pytest, pytest-django, pytest-playwright e Ruff só de desenvolvimento. Fixar também a versão da ferramenta de resolução em O1 e documentar como regenerar os locks. Não congelar hoje versões sem resolver e testar a combinação.
- Referências de configuração: [SQLite no Django 5.2](https://docs.djangoproject.com/en/5.2/ref/databases/#sqlite-notes) e [proteção CSRF](https://docs.djangoproject.com/en/5.2/ref/csrf/). Confirmar suporte a sockets herdados e configuração sem proxy na versão Gunicorn que ficar no lock.

## Contratos de dados e HTTP

- `Contractor`: ID, nome não vazio após trim, contacto, telefone como texto, email, localidade, observações, estado, `price_cents` anulável, `follow_up_on` como data civil anulável, `version` inicial `1`, timestamps UTC. Sem unicidade do nome. Sem endpoint de eliminação. Defaults: Por contactar, sem preço e sem data.
- Enum persistente e ordem única: `to_contact` (Por contactar), `no_reply` (Sem resposta), `quote_requested` (Orçamento pedido), `quote_received` (Orçamento recebido), `discarded` (Descartado). Qualquer transição entre estados distintos é válida. A DB impõe estado válido, versão positiva e preço inteiro não negativo ou nulo, incluindo o tipo de armazenamento SQLite.
- Interpretar preços em formato PT-PT no servidor: `1234`, `1234,5`, `1234,56` e `1.234,56`. Vazio após trim é `NULL`. Rejeitar negativos, agrupamento inválido, expoentes, frações além de dois algarismos e overflow; não arredondar. Converter com matemática inteira ou `Decimal` exato. Mostrar `0,00 €` para zero e `Sem orçamento` para `NULL`. Ordenar numericamente nos dois sentidos com desconhecidos no fim e desempate por nome e ID.
- `Comment`: FK, texto simples não branco, timestamp UTC. `ChangeEvent`: FK, tipo `status` ou `price`, antes/depois (códigos ou cêntimos/nulo conforme tipo), timestamp UTC. Registar uma entrada por campo alterado. Criação estabelece os valores iniciais; não simula uma transição. Histórico unificado por timestamp, tipo e ID para desempate estável. Comentários append-only e sem autoria.
- Quadro `GET /`, criação `GET/POST /empreiteiros/novo/`, ficha `GET/POST /empreiteiros/<id>/`, movimento `POST /empreiteiros/<id>/estado/`, comentário `POST /empreiteiros/<id>/comentarios/`, comparação `GET /comparar/`. Readiness `GET /healthz`: `200` só com leitura funcional da tabela esperada, `503` sem detalhes internos em falha. `GET` não altera dados. Formulários HTML usam redirecionamento após sucesso; ações assíncronas só confirmam a alteração após resposta do servidor.
- Ficha e movimento enviam `version`. Usar transações curtas, SQLite com `transaction_mode=IMMEDIATE` nas transações de escrita e timeout inicial de 5 s; não ativar transações por pedido. Ler o valor anterior dentro da transação. Atualizar com `WHERE id = ? AND version = ?`, subir a versão e gravar os eventos na mesma transação. Identificar zero linhas como conflito (`409`) quando o registo existe. Uma submissão sem mudanças não cria eventos nem sobe a versão, mas verifica a versão. Distinguir DB ocupada (`503`, sem sucesso falso) de conflito. Testar com ficheiro e conexões distintas, não SQLite em memória partilhada pelo runner.
- No conflito da ficha, mostrar valores atuais ao lado do rascunho submetido. Só reaplicar após confirmação explícita, usando a versão recém-lida. Nunca trocar a versão e repetir automaticamente. Movimento falhado repõe o cartão na posição anterior; conflito sugere atualizar o quadro. Comentário é um append independente: validar a existência do empreiteiro, sem sobrescrever ficha, exigir uma revisão da ficha ou invalidar um formulário aberto. Desativar a submissão enquanto aguarda resposta. Em resultado incerto, consultar o histórico antes de repetir.
- Datas de retorno são independentes do estado. Comparar com o dia civil de `Europe/Lisbon` no servidor, com relógio injetável nos testes. Timestamps são guardados em UTC e apresentados em Lisboa. Não criar timers, notificações ou rotinas de mudança de estado.

## UI e limite de confiança

- Quadro com pesquisa por nome/contacto/telefone e contagem dos resultados por coluna. No telefone mostrar as cinco colunas em secções verticais, sem depender de arrasto. No desktop, drag-and-drop e o seletor acessível usam a mesma ação. Preservar foco após mover; anunciar progresso, sucesso e erro. A ficha é o único local de edição de atributos; o movimento é a ação de estado autorizada no quadro.
- Comparação com filtros, seleção independente dos filtros e opção explícita «Só selecionados». Por defeito, não mostrar Descartado; permitir incluí-lo com o filtro. Intersetar filtro e seleção quando ambos estão ativos e mostrar quando não há correspondências. Cabeçalhos fixos na área de scroll; coluna Nome fixa na deslocação horizontal. Aviso persistente sobre diferenças entre incluídos e exclusões. Nenhuma célula editável nem ordenação que anuncie um vencedor.
- Sem login: qualquer dispositivo com acesso ao serviço pode ler e escrever. Por defeito, `127.0.0.1:8080`. Configurar IP LAN explícito para acesso partilhado; rejeitar endereço wildcard. Sem abrir firewall/router, sem encaminhamento WAN/NetBird, sem proxy implícito. HTTP no modo LAN de referência não oferece sigilo no trânsito. Se a LAN não for confiável, não instalar nesse modo.
- Validar Host em todas as rotas, incluindo assets e saúde, antes de servir conteúdo. `ALLOWED_HOSTS` explícito, sem wildcard. Não confiar em headers de proxy. Para mutações, validar Origin quando presente contra a origem canónica exata (esquema, host e porta), além do CSRF do Django. Sem Origin, aplicar a política CSRF normal do Django, sem isenções. Sem CORS. Escapar texto nos templates e inseri-lo no DOM como texto. `DEBUG=False` em produção, chave Django fora do Git e sem campos pessoais, cookies ou corpos de pedidos nos logs.

## Backlog Kanban (não despachar antes da aprovação)

Um especialista e um escritor por worktree. Manter as fatias no mesmo objetivo de implementação. Só materializar cartões após Rui autorizar código. Se materializados, atribuir ao `specialist`, com dependências nativas e execução sequencial. O4 depende funcionalmente de O2; agendar após O3 para manter um único escritor e uma linha de integração. Cada bloco deixa SHA, testes e próximo passo. Sem delegação nesta fase. As rotas abaixo são opções de apoio futuro, não pins nem novos perfis; execução direta por defeito, Normal e só subscrição Codex autorizada.

| Bloco / depende de | Âmbito e primeiro RED útil | Prova de saída | Rota de apoio, se útil |
|---|---|---|---|
| O1 Fundação / aprovação de execução | Scaffold, locks, settings, migração e serviço de mutação. Testar estado/preço inválido na DB, persistência num ficheiro e tentativa de atualização com versão antiga. | Suite SQLite com conexões independentes; migração desde DB vazio; reload e reinício em loopback; C01/C02/C06/C08 parciais. | `deep` para transações e concorrência, `coding` para arranque e testes isolados. |
| O2 Quadro e ficha / O1 | Criar só com nome, rejeitar email inválido, cancelar sem gravar; mover por seletor e arrasto; falha preserva dados e foco. Testes HTTP com CSRF real; fechar com fluxo de browser. | C01–C03, C08–C10: browser real e conflito em duas sessões incluindo rascunho. | `deep` para UI e conflito, `coding` para regressões focadas. |
| O3 Histórico e retorno / O2 | Falhar a escrita de um evento e provar rollback do preço/estado; adicionar dois comentários de sessões distintas; fixar relógio junto da meia-noite de Lisboa e na transição DST. | C04/C05/C08: histórico ordenado, antes/depois exatos e retorno sem efeitos automáticos. | `coding`; `deep` se o teste transacional revelar um problema no desenho. |
| O4 Comparação / O2 funcional; O3 na sequência | Inserir zero, dois preços de magnitude diferente, `NULL` e descartado. Testar ambos os sentidos, filtro e seleção, depois grelha a 390 px. | C06/C07/C10: ordenação numérica, `NULL` no fim, leitura sem mutação, nota visível e scroll utilizável. | `coding`; `deep` se foco ou grelha móvel exigirem trabalho complexo. |
| O5 Serviço e recuperação / O1–O4 | Em VM descartável, especificar testes de instalação repetida, permissões, reinício/reboot, backup de DB ativa, restauro e atualização com falha real induzida em fixture. | C11–C15: comandos e resultados capturados na VM; revisão focada antes de aceitar rotinas privilegiadas e de recuperação. | `deep` para instalação/recuperação; `review` para revisão independente de dados e privilégios. |
| O6 Entrega / O1–O5 | README, guias, CI, checklist e versão. Conferir os 16 critérios e lacunas contra o candidato, sem inventar gates executados. | C16: SHA exato, CI, relatório, capturas e percurso de instalação coerentes com a versão. | `fast` para recolha de evidência; `review` se faltar revisão independente das fronteiras de escrita. |

Por comportamento: escrever teste focado, ver RED pelo motivo certo, aplicar o mínimo, ver GREEN, refatorar com testes verdes. Primeiro provar a mutação real na DB/HTTP; depois cobrir o percurso no browser. Um teste que apenas observa um mock não prova DB, segurança, persistência ou systemd.

## Modelo operacional para O5

| Local | Contrato |
|---|---|
| `/opt/obra/releases/<sha>/`, `/opt/obra/current` | Artefacto de commit Git completo, sem `.git` ou checkout ativo. Venv, assets e código por versão; `current` é link trocado atomicamente. Root gere; `obra` não escreve. |
| `/etc/obra/obra.env` | Configuração implantada pelo instalador, preservada em reinstalação e update. Diretório `root:obra` `0750`, ficheiro root `0600`; systemd fornece ambiente ao processo. `OBRA_BIND`, `OBRA_PORT`, `OBRA_ORIGIN`, `OBRA_DB_PATH`, `OBRA_SECRET_KEY`, `OBRA_SETTINGS=production`. Derivar origem da interface e porta por defeito, e Host permitido da origem. Chave gerada uma vez. |
| `/var/lib/obra/obra.sqlite3` | Diretório `0700` e ficheiro `0600`, de `obra`, em volume local. SQLite com journal padrão e sem mounts de rede. Backups locais manuais; substituição de DB sempre com serviço parado. |
| `/var/backups/obra/`, `/run/lock/obra-ops.lock` | Backups privados root `0700` (ficheiros `0600`); lock comum para operações de administração. Nome único, SHA de código, schema e checksum. Sem retenção automática; documentar como exportar cópia protegida fora da máquina. |
| `/etc/systemd/system/obra.service` | `User=obra`, `Group=obra`, sem shell nem sudo. `WorkingDirectory=/opt/obra/current`, ler `EnvironmentFile=/etc/obra/obra.env`. Execução Gunicorn da venv com `config/wsgi.py` (`config.wsgi:application`), dois workers sync no bind configurado, sem `--reload`. Dependência `After=network-online.target` e `Wants=network-online.target`; `Restart=on-failure`, `RestartSec=3s`, `WantedBy=multi-user.target`. Usar `UMask=0077`, `NoNewPrivileges=true`, `PrivateTmp=true`, `ProtectSystem=strict`, `ProtectHome=true`, `StateDirectory=obra`, `StateDirectoryMode=0700`. Sem writes em releases e sem migrações em `ExecStart`. |

- **Instalar:** obter clone privado com a identidade do operador. Antes de usar `sudo`, rever os scripts e verificar o SHA confiável. Script confirma plataforma, ferramentas, endereço atribuído, formato da configuração e porta disponível; a repetição distingue o próprio serviço de outro listener. Recusar diretórios/conta existentes que não correspondam à instalação. Executar `git archive` como dono do clone para o SHA exato, ignorando o working tree. Criar venv com wheels resolvidas e hashes exigidos. Correr instalação Python, `collectstatic`, `migrate` e checagens sem privilégios; root só orquestra ficheiros do sistema e systemd. Preparar e selar código, venv e assets antes de ativar. Passar configuração aos comandos administrativos sem fazer `source` de ficheiros nem expor chave em argumentos. Validar unit; arrancar, verificar readiness, ativar o boot e confirmar estado/listener. Não instalar pacotes de sistema automaticamente nem alterar a rede. O serviço não tem acesso ao clone nem precisa de GitHub após instalação.
- **Atualizar:** receber SHA explícito de clone obtido pelo operador, nunca fazer pull/reset no código instalado. Obter lock, preparar release e dependências, verificar pré-condições. Marcar manutenção em `/etc/obra/maintenance` (root) para recusar novas escritas com `503`; só depois drenar/parar o serviço. Fazer backup validado antes da migração, migrar parado, trocar `current`, arrancar e verificar saúde e leitura com a barreira ativa. Só abrir escritas no fim. Se falhar, manter a barreira, preservar o estado falhado e registar fase, saída e caminhos de recuperação. Antes de mexer no schema, a reversão pode ser só de código; após alteração possível, recuperar par código/DB do backup validado, com serviço parado e só enquanto não houve novas escritas. Se não provar essas condições ou a recuperação falhar, parar e exigir intervenção; nunca restaurar automaticamente sobre escritas aceites. Documentar como reconciliar interrupção a meio com manutenção ainda ativa, versão atual e DB real.
- **Backup:** `scripts/backup.sh` usa SQLite Backup API para snapshot consistente, incluindo com app ativa; não copiar o ficheiro aberto com `cp`. Escrever em ficheiro temporário privado, exigir `PRAGMA integrity_check` igual a `ok` e `PRAGMA foreign_key_check` sem linhas. Guardar metadados e checksum e publicar sem sobrescrever outra cópia. Mecanismo interno reutilizável sob o lock já obtido por atualização/restauro. Sem timer.
- **Restaurar:** `scripts/restore.sh` valida checksum, integridade, FK e compatibilidade de schema/release antes de pedir confirmação. O modo automatizado exige `--yes` explícito. Recusa caminho inválido e backup incompatível; documentar recuperação emparelhada com release anterior quando necessária. Sob lock, fechar escritas, parar, guardar snapshot da DB atual e reconciliar qualquer journal antes de substituir atomicamente no mesmo filesystem. Repor dono/modo, validar nova DB e provar leitura da fixture antes de reabrir. Falha não apaga snapshot anterior nem reabre escritas sem verificação. Ensaio e evidência só com dados fictícios.
- **Diagnóstico e remoção:** `scripts/diagnose.sh` lê path ativo/SHA, estado ativo/enabled, utilizador, listener e readiness, sem imprimir ambiente. Guia inclui logs, erros esperados, conflito de porta e procedimento de remoção que preserva dados/config/backups e não corre sem autorização. Criar `README.md`, `docs/installation.md`, `docs/operations.md`, `deploy/systemd/obra.service` e `.github/workflows/ci.yml` conforme desenho.

## Comandos previstos — ainda não executados

Contratos para implementar no repo. Não copiar estes comandos para o servidor real durante o planeamento. Para O1–O4, usar checkout dedicado e instalações isoladas. Os testes criam DB temporária e não reutilizam uma instância servida. Os testes de browser levantam Gunicorn/WhiteNoise em `127.0.0.1` com porta atribuída pelo sistema, DB/config próprias e encerram o processo no fim. Entregar o socket já vinculado ao processo para evitar corridas. Não expor a app de teste à LAN.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements/dev.lock
.venv/bin/python -m playwright install --with-deps chromium
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/pytest -q tests -k 'not browser'
.venv/bin/pytest -q tests/browser
```

Marcar os testes Playwright como `browser` e verificar que cada comando recolhe testes. No ensaio de produção, executar também `manage.py check --deploy` com a configuração efetiva: distinguir avisos esperados pelo HTTP em LAN de erros ou exceções não aprovadas; não silenciar a saída. Sem build Node. O ensaio cobre `collectstatic` e a leitura real de CSS/JS com `DEBUG=False`.

Arranque manual de desenvolvimento, só num checkout descartável. Sem serviço instalado e sem tocar em `/var/lib/obra`. Usar a mesma DB temporária para verificar leitura após parar e voltar a arrancar Gunicorn:

```sh
export OBRA_SETTINGS=development
export OBRA_DEV_DIR="$(mktemp -d)"
.venv/bin/python manage.py migrate --noinput
.venv/bin/gunicorn --bind 127.0.0.1:8080 config.wsgi:application
```

Abrir `http://127.0.0.1:8080/` para o teste manual, verificando antes que a porta está livre. Parar o processo e remover a pasta temporária no fim. O1 implementa `OBRA_DEV_DIR` como raiz para a DB e assets locais de desenvolvimento.

Instalação e operação **na VM descartável de referência**, a partir de clone privado limpo. Pré-requisitos: `git`, `gh` autenticado, `sudo`, `curl`, `python3`, `python3-venv`, `ca-certificates` e systemd de sistema. Obter `OBRA_RELEASE_SHA` e `OBRA_NEXT_SHA` dos commits aprovados para o ensaio. Definir `OBRA_BACKUP_FILE` com o caminho reportado pelo último `backup.sh` antes de correr o restauro:

```sh
gh repo clone ruisilva-bit/Obra Obra
cd Obra
git fetch origin
git switch --detach "${OBRA_RELEASE_SHA:?}"
sudo bash scripts/install.sh --ref "$OBRA_RELEASE_SHA" --bind 127.0.0.1 --port 8080
sudo systemd-analyze verify /etc/systemd/system/obra.service
systemctl is-active obra.service
systemctl is-enabled obra.service
systemctl show obra.service -p FragmentPath -p User -p MainPID -p ExecStart
sudo journalctl -u obra.service -n 50 --no-pager
curl --fail --silent --show-error http://127.0.0.1:8080/healthz
sudo bash scripts/diagnose.sh
sudo bash scripts/backup.sh
sudo systemctl restart obra.service
sudo bash scripts/update.sh --ref "${OBRA_NEXT_SHA:?}"
sudo bash scripts/backup.sh
sudo bash scripts/restore.sh --file "${OBRA_BACKUP_FILE:?}"
```

Esperar `active`, `enabled`, `User=obra`, PID não nulo, resposta `200` e `ok` na saúde. Provar persistência por leitura de fixture pela app após o restart. `update.sh` termina com novo SHA, caminho do backup e saúde, ou saída não zero com fase e recuperação. Para demonstrar restauro após upgrade, usar um snapshot compatível com a versão ativa ou recuperar deliberadamente o par código/schema do snapshot anterior. O README final inclui os dois casos, com confirmações e resultados esperados.

## Evidência e matriz de aceitação — por executar

- **Browser:** Chromium a 390 e 1440 px, contextos independentes, toque e teclado reais, arrasto desktop, foco após guardar/mover, contraste, scroll e coluna fixa. Verificar quadros vazio e preenchido, ausência de resultados, feedback enquanto operação está pendente e erro com recuperação. Manter fixture normal da DB para o sucesso; usar falhas controladas apenas para testar UI e identificá-las na evidência. Inspecionar capturas, DOM, console e pedidos relevantes. Guardar capturas sem PII para o SHA correspondente.
- **Instalação:** preparar VM Debian 13 com systemd como PID 1, rede privada de teste e fixtures descartáveis. Ensaio de instalação repetida, dependências, permissões e bind explícito à interface de laboratório; testar HTTP de segundo cliente isolado. Verificar que não há acesso por listener wildcard e que o serviço funciona sem GitHub depois da instalação. Provar restart normal, `Restart=on-failure` e reboot da VM em passos distintos. Se o reboot não for possível, não converter `enabled` em prova de arranque real. Exercitar atualização a partir de versão instalada, falha após migração, recusa de backup inválido, restauro bem sucedido e persistência de IDs/preços/eventos. Guardar versão do SO, SHA, comandos/saídas sanitizados e prova de limpeza da VM e fixtures. Nunca usar o host real para obter esta prova.
- **Git/CI:** PR de implementação para `main`, checks comuns e Playwright no GitHub Actions, sem deploy remoto. CI faz também verificações estáticas do instalador; validar o ciclo systemd na VM se o runner não oferecer isolamento equivalente. Verificar `gh pr checks` e associação das execuções ao SHA exato. A versão final tem de corresponder ao SHA dos testes de UI e instalação. Se o merge gerar um SHA novo, repetir a verificação de entrega para esse SHA antes de publicar a versão. Guardar links para runs e evidência no PR privado; sem screenshots com dados reais.

| Critério do desenho | Bloco | Prova prevista |
|---|---|---|
| C01 | O1/O2/O5 | Criar só com nome, editar, recarregar e verificar leitura após restart. |
| C02 | O1/O2 | Enum, constraints e cinco colunas exatas, sem fases antigas. |
| C03 | O2 | Arrasto a 1440 px e seletor operável com toque e teclado. |
| C04 | O3 | Comentários e eventos ordenados, sem autoria; rollback em falha do evento. |
| C05 | O3 | Hoje/Em atraso em Lisboa, data ausente/futura e ausência de tarefas automáticas. |
| C06 | O1/O4 | Parse exato, rejeições, `NULL` vs zero e ordenação nos dois sentidos. |
| C07 | O4 | Filtro, seleção e grelha sem mutações, com aviso e sem vencedor. |
| C08 | O1/O2/O3 | Dois escritores, resposta `409`, rascunho intacto e quadro revertido. |
| C09 | O2/O3/O4 | Testar texto não confiável como texto; verificar recusa de Host/Origin alheios e CSRF ausente; controlo same-origin funciona. |
| C10 | O2/O4/O6 | Capturas e interação real nas duas larguras, com foco e estados de feedback. |
| C11 | O5 | Clone privado limpo, release selado, sem dependência do checkout. |
| C12 | O5 | Utilizador dedicado, `active`, `enabled` e leitura após restart. |
| C13 | O5 | Snapshot ativo lido/restaurado, atualização normal e recuperação sob falha. |
| C14 | O5 | Provas independentes de configuração de boot e reboot da VM. |
| C15 | O5/O6 | Percorrer README e guias com os comandos escritos e resultados esperados. |
| C16 | O6 | Versão/SHA final com CI, UI, testes e ensaio de instalação rastreáveis. |

## Limites e passagem de fase

Nesta fase só se inspecionaram documentos, o estado Git e o remoto privado. A revisão do plano e a publicação do documento não provam nenhuma funcionalidade. Não se executaram testes da aplicação, CI de aplicação, instalação, systemd ou deploy. O handoff Kanban e o PR registam as verificações desta fase.

**Decisão agora:** Rui aprova explicitamente o início de O1–O6 após revisão do plano. Nenhum cartão executável é criado antes disso. **Decisão mais tarde:** antes de qualquer deploy real, confirmar servidor, distribuição, arquitetura, acesso administrativo, IP LAN e porta sem conflito. Confirmar também a fronteira de acesso à LAN e autorizar a instalação em separado. Não alterar firewall/router, expor a app ou reiniciar o servidor real sem autorização própria.
