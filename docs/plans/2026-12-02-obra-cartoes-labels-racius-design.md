# Obra — cartões tipo ticket, labels, Racius e modo noturno

## Objetivo e aprovação
Rui pediu estas alterações à app existente e confirmou que a criação por link suporta apenas a Racius. Implementar como evolução da app, preservando dados e instalação systemd. Não recomeçar o projeto nem repetir o planeamento inicial.

## Contexto verificável
GitHub público `ruisilva-bit/Obra`.
Main aprovada: `25291128eb0c2a16628aa3f660b8e0f804ce249a`.
O DEV usa o serviço de sistema `obra.service`. Ver [operações](../operations.md). Não publicar endereços internos, dados de contactos ou segredos.

## Desenho funcional
1. Remover dos cartões o seletor de estado e botão Mover. Mudança de estado só por arrasto, com rato e toque; manter os cinco estados existentes. Não oferecer seletor equivalente no popup. Garantir alternativa de arrasto por teclado sem adicionar os controlos visuais removidos, se viável.
2. Clicar/tocar no cartão abre a ficha como popup tipo ticket sobre o quadro, sem navegação de página. Preservar quadro, pesquisa e scroll ao fechar. Distinguir gesto de arrasto de clique. Telefone/email e outros controlos internos não disparam inadvertidamente a abertura/arrasto.
3. Popup contém dados editáveis do empreiteiro, preço sem IVA, data de contacto, observações, labels e histórico/comentários existentes. Guardar explicitamente, manter dados em erro/conflito, não perder edições ao fechar sem aviso. Fecho por botão e Escape; foco contido e devolvido ao cartão, nome acessível e scroll interno apropriado ao telemóvel. Sem mudanças de estado por formulário.
4. Labels reutilizáveis com nome e cor: criar e atribuir na ficha, desassociar sem apagar a label global. Várias por empreiteiro, apresentadas no canto superior direito do cartão sem sobrepor nome ou preço. Preferir paleta curta com contraste em claro/escuro. Não criar módulo complexo de taxonomia ou apagar labels em utilização. Conservar atribuições após reload; avisar de nomes duplicados.
5. Telefone clicável com `tel:` e email com `mailto:` na ficha e no cartão onde existirem. Preservar apresentação legível e codificar valores com segurança. Não chamar nem enviar mensagens automaticamente.
6. Botão claro/escuro no cabeçalho, com preferência persistida por navegador. Primeiro acesso pode respeitar preferência do sistema; escolha explícita prevalece. Tema cobre quadro, popup, formulários, comparação, erros e labels, com contraste e foco legíveis. Evitar flash intenso de tema errado.

## Importação Racius
Entrada “Criar por link” no fluxo de criação, mantendo criação manual. Aceitar apenas URLs HTTPS de fichas de empresas Racius, sem autenticação, relatórios pagos ou CAPTCHA contornado.

Fluxo: colar URL, carregar dados públicos, mostrar pré-preenchimento editável e campos sem informação, confirmar Guardar para criar. Carregar não grava uma empresa automaticamente. Nome, NIF, morada/localidade e URL de origem são campos suportados, com migração aditiva quando necessário. Telefone e email só são preenchidos se estiverem efetivamente presentes na ficha pública. Nunca adivinhar nem pesquisar contactos noutros sites.

Testar também com a referência fornecida no cartão privado, sem a guardar como fixture nem publicar dados dessa empresa. A referência contém nome, NIF, morada e localidade, mas não telefone/email. Não substitui a extração real.

Guardar URL de origem com a empresa. Alertar para possível duplicado por NIF ou URL e permitir abrir ficha existente; não sobrescrever nem fundir contactos automaticamente. Informação que falta fica vazia e é indicada como não encontrada. Se Racius bloquear ou mudar estrutura, apresentar falha clara e permitir preenchimento manual; não fabricar resultado nem usar o exemplo hardcoded como extração.

## Fronteiras de segurança
Importador é fetch server-side de input do utilizador: allowlist exata de host Racius, HTTPS, porta padrão, sem userinfo, sem destinos arbitrários. Validar formato e path; bloquear localhost, IP privado, loopback, link-local, IPv6 reservado e endpoints internos. Proteger resolução DNS, redirecionamentos e rebinding; preferir não seguir redirects ou validar cada salto antes de qualquer pedido. Timeout, limite de resposta e tipo de conteúdo; não descarregar anexos. Tratar HTML remoto como dados não confiáveis e extrair apenas campos necessários; nunca inserir HTML do site no DOM.

Usar parser determinístico sem LLM ou APIs pagas; Scrapling pode ser considerado se adequado, sem Firecrawl por defeito. Não acrescentar browser pesado ou dependências operacionais desnecessárias. Sem credenciais Racius, sem guardar cookies/sessões. CSRF, Host/Origin, restrição LAN e controlo de concorrência existentes mantêm-se.

## Validação de aceitação
- Não existem botões Mover ou seletores de estado na UI; arrasto desktop e toque movem e persistem corretamente.
- Clicar abre ticket; arrastar não abre; links tel/mailto não provocam ações de cartão. Fechar mantém quadro e avisa sobre dados não guardados.
- Popup completo testado a 390 e 1440 px, por rato/toque/teclado, com erros e conflito entre sessões.
- Labels criadas/associadas/desassociadas, persistentes e legíveis no canto direito em ambos os temas; migrações preservam dados existentes.
- Tema alternável e persistente, cobrindo todos os ecrãs.
- Extração Racius testada com fixture sanitizada representativa e tentativa real da URL dada, indicando separadamente sucesso ou bloqueio de rede/site. Nome/NIF/morada não são inventados; ausências de telefone/email mantêm-se vazias.
- Fetch não cria DB antes da confirmação; duplicados, URL inválido, outros hosts, redirects perigosos, respostas excessivas e timeouts cobertos por testes.
- CI obrigatório aprovado no HEAD exato; capturas inspecionadas da app em execução, não mockup.
- Preparar e documentar atualização DEV com backup e migrações. Não alterar dados reais para testes, firewall/router ou outros serviços.

## Execução e entrega
Um objetivo funcional ao specialist, com responsabilidade técnica ponta a ponta e os seus model routes. Reutilizar código e evidência anteriores. Git branch/PR para main; nunca force-push. Publicação de código no GitHub público autorizada no contexto do projeto, sem dados reais ou segredos. No fim pedir revisão a Alex com SHA, PR, testes e capturas, incluindo limites do importador real. A atualização do DEV fica coordenada por Alex após aprovação técnica; o especialista não publica automaticamente durante a implementação.
