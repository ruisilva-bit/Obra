# Interface Obra

O cabeçalho azul-tinta (`#1b2c49`) liga o quadro, a comparação e as fichas. A superfície clara (`#f3f5f9`) separa os cartões brancos das pistas (`#e9eef6`). A ação primária usa azul (`#244eb0`); o texto secundário usa `#526179`. No tema escuro, o fundo é `#131d2e`, os cartões `#202c41` e as ações `#b0c8ff`. O anel de foco tem 3 px (`#315cc9` no tema claro), com um tom mais claro sobre o cabeçalho. As fases têm nome, contagem e sinal de cor. A fonte do sistema, a unidade de espaçamento de 4 px e os numerais tabulares mantêm a interface legível sem recursos externos.

## Quadro

Pesquisa em linha e criação ao lado do título. Em ecrãs estreitos, a coluna ajusta-se à largura, deixa ver parte da próxima e encaixa ao deslizar. As setas e o indicador mostram a posição. No desktop, as cinco fases mantêm o alinhamento. As labels alinham à direita na zona do título. O preço tem mais peso que contacto e retorno. O euro permanece na mesma linha; zero não significa ausência de orçamento.

## Interação

No rato, arraste pelo cartão. No toque, mantenha premido para levantar; deslize sem espera para deslocar o quadro. Durante o gesto, o bordo percorre as colunas. Só uma resposta de sucesso muda o cartão no quadro. No teclado, Enter abre a ficha; Espaço pega e larga, setas escolhem a fase e Esc cancela. Os links de contacto mantêm a ação nativa.

## Fichas e comparação

O diálogo a meia largura no desktop transforma-se num ecrã completo no telemóvel. O cabeçalho fica fora da zona de scroll. Identificação, orçamento, labels e histórico têm secções próprias. As ações continuam a fazer parte do fluxo do formulário. A grelha de comparação tem scroll local com o nome e os cabeçalhos fixos. A importação Racius é opcional e apresenta os dados para revisão antes de os guardar.

[Padrões e referências do quadro](docs/ui-direction.md).

## Refinamento visual

- Cada coluna tem uma barra de fase no topo (`--state`), além do ponto de cor. A contagem é uma pílula com texto `--ink` e contorno de controlo, mais legível que o cinzento anterior.
- Cartão: nome, preço a 1,25 rem com peso 750, contacto em tom secundário. Ao pairar, o cartão ganha uma sombra (`--shadow-lift`, com variante escura); não há deslocamento. A coluna de destino do arrasto usa contorno tracejado de 3 px, fundo `--notice` e halo.
- Colunas vazias mostram "Sem empreiteiros" com a dica "Arraste um cartão para aqui." (CSS, só fora de pesquisa; a classe `is-search` suprime-a). O total do quadro não foi adicionado: exigiria somar no template ou alterar Python.
- Histórico: trilho vertical com marcador por entrada. Comentários são caixas com marcador cheio e título a azul de ação; alterações de estado ou preço ficam sem caixa, com marcador oco e texto secundário. As datas deixam de mostrar segundos.
- Botões e campos têm estados de pairar, ativo, foco e desativado coerentes. As transições (120-160 ms) só existem com `prefers-reduced-motion: no-preference`.
- A coluna do preço na comparação alinha à direita, cabeçalho incluído.
- Cores novas derivam de variáveis que já têm variante escura, por isso mantêm contraste AA nos dois temas.
