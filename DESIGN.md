# Interface Obra

Identidade "Estaleiro": monocromática, densa e sóbria, com um único acento laranja-segurança (`#b83a07` no tema claro, `#ff8a3d` no escuro), usado na ação primária, no símbolo da marca, no sublinhado da navegação ativa, nos marcadores de comentário e nos estados de seleção. O cabeçalho é plano (`#fbfbfc`, `#09090b` no escuro) com um separador fino; o separador de navegação ativa é um sublinhado laranja. A superfície clara (`#f6f6f7`) separa os cartões e as pistas brancos, delimitados por traço fino (`#e2e3e8`); o texto principal é `#131417` e o secundário `#5b5d68`. No tema escuro, o fundo é `#09090b`, os cartões `#121317`, as pistas `#0d0e11` e o texto secundário `#9a9ca8`. O anel de foco tem 3 px (`#d9480f` no claro, `#ff9d5c` no escuro). As fases têm nome, contagem e sinal de forma e cor no ponto. Tipografia: Inter para a interface e JetBrains Mono, com numerais tabulares, para valores, datas e contagens; ambas são servidas a partir de `static/fonts/` (subconjunto latino em woff2, `font-display: swap`, licença SIL OFL em `static/fonts/OFL.txt`), com a fonte do sistema como alternativa. A unidade de espaçamento é de 4 px.

## Quadro

Pesquisa em linha e criação ao lado do título. Em ecrãs estreitos, a coluna ajusta-se à largura, deixa ver parte da próxima e encaixa ao deslizar. As setas e o indicador mostram a posição. No desktop, as cinco fases mantêm o alinhamento. As labels alinham à esquerda, abaixo do título. O preço tem mais peso que contacto e retorno. O euro permanece na mesma linha; zero não significa ausência de orçamento.

## Interação

No rato, arraste pelo cartão. No toque, mantenha premido para levantar; deslize sem espera para deslocar o quadro. Durante o gesto, o bordo percorre as colunas. Só uma resposta de sucesso muda o cartão no quadro. No teclado, Enter abre a ficha; Espaço pega e larga, setas escolhem a fase e Esc cancela. Os links de contacto mantêm a ação nativa.

## Fichas e comparação

O diálogo a meia largura no desktop transforma-se num ecrã completo no telemóvel. O cabeçalho fica fora da zona de scroll. Identificação, orçamento, labels e histórico têm secções próprias. As ações continuam a fazer parte do fluxo do formulário. A grelha de comparação tem scroll local com o nome e os cabeçalhos fixos. A importação Racius é opcional e apresenta os dados para revisão antes de os guardar.

[Padrões e referências do quadro](docs/ui-direction.md).

## Refinamento visual

- Cada coluna é um painel fino com cabeçalho compacto: ponto de fase (`--state`, forma própria por fase) e contagem em mono, sem pílula.
- Cartão denso: nome a 600, preço em mono a 600, contacto em tom secundário com ligações a `--ink`. Ao pairar, o cartão ganha um contorno de acento a 35 % e uma sombra suave; não há deslocamento. A coluna de destino do arrasto usa contorno tracejado de 2 px, fundo `--notice` e halo.
- Labels: contorno neutro, fundo sólido e ponto de cor (`--dot`); o texto é sempre `--ink`. Selecionada, a label ganha contorno de acento e um tom de acento a 12 %. Alinham à esquerda.
- Colunas vazias mostram "Sem empreiteiros" com a dica "Arraste um cartão para aqui." (CSS, só fora de pesquisa; a classe `is-search` suprime-a).
- Histórico: trilho vertical de 1 px com marcadores em losango. Comentários são caixas com contorno e marcador de acento; alterações de estado ou preço ficam sem caixa, com marcador oco e texto secundário. As datas usam mono e não mostram segundos.
- Botões são contornados e transparentes (fundo `#ffffff08` no escuro); a ação primária é cheia a laranja. Campos usam `--field`. Os estados de pairar, ativo, foco e desativado são coerentes. As transições (120-160 ms) só existem com `prefers-reduced-motion: no-preference`.
- A comparação usa cabeçalho de tabela discreto, linhas com realce ao pairar e valores em mono alinhados à direita.
- Contraste AA verificado nos dois temas para todos os pares de texto e fundo; alvos de toque de 44 px; campos a 16 px para evitar zoom no iOS.
