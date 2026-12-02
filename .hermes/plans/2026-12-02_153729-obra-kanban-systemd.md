# Obra — plano vigente

## Objetivo
Preparar a webapp de empreiteiros e comparação de preços globais sem IVA, instalável do GitHub como serviço systemd.

## Fonte de verdade
Desenho aprovado e critérios de aceitação: [desenho funcional](../../docs/plans/2026-12-02-obra-design.md).
Stack, backlog de execução, operação e verificação: [plano técnico em revisão](2026-12-02-obra-plano-tecnico.md). A revisão não autoriza iniciar implementação.

O plano inicial `2026-12-02_152535-webapp-orcamentos-obra.md` está ultrapassado. Não implementar os seus anexos, login, IVA ou gestão por especialidades.

## Sequência
1. Guardar o desenho em Git e repositório GitHub privado.
2. Atribuir ao specialist, no board `obra`, um objetivo coerente de preparação técnica e planeamento da execução.
3. Specialist define stack, tarefas técnicas úteis, comandos e model routes, preservando a especificação aprovada.
4. Submeter o plano técnico a revisão antes de iniciar código ou tarefas de implementação.
5. Após autorização de execução, implementar os blocos funcionais O1–O6 do desenho, com testes e validação no browser.
6. Entregar repo, commit, CI, aplicação e instalação systemd ensaiada em ambiente isolado.
7. Confirmar destino e autorização antes de qualquer instalação no servidor real.

## Limites
Sem implementação nesta fase. Sem deployment automático, alterações de rede, reinícios ou serviços persistentes no host real. Sem modelos impostos por Alex e sem APIs pagas adicionais.

## Validação do planeamento
Documento funcional, caminho de workspace, repositório remoto verificado e cartão Kanban relido após criação. Planeamento concluído não significa aplicação implementada.
