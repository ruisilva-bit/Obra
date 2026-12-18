# Obra

Quadro de empreiteiros e comparação de orçamentos globais sem IVA, para uma obra. A app guarda dados no servidor e não exige login.

**Apenas para uma LAN de confiança.** Qualquer dispositivo que alcance a app pode ler e escrever. HTTP não cifra o trânsito. Não publique a porta na Internet.

## Instalar

Alvo inicial: Debian 13 amd64, Python 3.13 e systemd de sistema. Instale os pré-requisitos da [instalação](docs/installation.md) e autentique a CLI GitHub como operador autorizado.

```sh
gh repo clone ruisilva-bit/Obra
cd Obra
git switch --detach "${OBRA_RELEASE_SHA:?Defina o SHA completo revisto}"
sudo bash scripts/install.sh --ref "$OBRA_RELEASE_SHA" --bind 127.0.0.1 --port 8080
```

A instalação comunica SHA, URL, estado e comandos de diagnóstico. O bind de exemplo só aceita clientes locais. Para partilhar na LAN, escolha e confirme o IP privado atribuído ao servidor **antes** da instalação.

```sh
systemctl is-active obra.service              # active
systemctl is-enabled obra.service             # enabled
sudo journalctl -u obra.service -n 50 --no-pager
curl -fsS http://127.0.0.1:8080/healthz        # ok
sudo bash scripts/diagnose.sh                 # SHA, URL, listener e Readiness: 200 ok
sudo bash scripts/backup.sh                   # caminho do snapshot validado
sudo bash scripts/update.sh --ref "${OBRA_NEXT_SHA:?Defina o SHA completo revisto}"
sudo bash scripts/restore.sh --file "${OBRA_BACKUP_FILE:?Defina o diretório snapshot}"
```

Faça `git fetch origin` e reveja o novo SHA e os scripts antes da atualização. O restauro pede confirmação e guarda o estado atual antes de o substituir. Consulte [operações](docs/operations.md) para falhas, recuperação emparelhada e remoção.

## Docker / Coolify

A app também corre em contentor (Railpack no Coolify), com Gunicorn a escutar em `0.0.0.0:3000`. Configure as variáveis de ambiente:

| Variável | Exemplo | Notas |
| --- | --- | --- |
| `OBRA_SETTINGS` | `production` | |
| `OBRA_SECRET_KEY` | (aleatória, 48+ caracteres) | Guarde como segredo do Coolify. |
| `OBRA_ORIGIN` | `http://192.168.100.218:3000` | Origem exata (esquema, IP e porta) que os browsers usam. |
| `OBRA_BIND` / `OBRA_PORT` | `0.0.0.0` / `3000` | Lidas por `config/gunicorn.py`. |
| `OBRA_DB_PATH` | `/data/obra.sqlite3` | Monte um volume persistente em `/data`. |
| `OBRA_CLIENT_NET` | `192.168.100.0/24,10.0.1.0/24` | Redes IPv4 autorizadas, separadas por vírgulas. |

`OBRA_CLIENT_NET` aceita uma ou várias redes CIDR (uma única rede continua válida). Entradas vazias, redes inválidas, com bits de host (`192.168.1.5/24`), IPv6 ou `0.0.0.0/0` fazem a app recusar arrancar. Num contentor, o par visto pela app é o gateway da rede Docker, por isso inclua a sub-rede Docker (por exemplo `10.0.1.0/24`) além da LAN dos clientes. `X-Forwarded-For` **nunca** é usado: só conta o endereço do socket.

**Healthcheck:** configure o Coolify para `GET http://127.0.0.1:3000/healthz` (resposta `200` `ok`). Existe uma exceção estreita que dispensa a verificação de rede e de origem apenas quando: o método é `GET` ou `HEAD`, o caminho é exatamente `/healthz`, o par do socket é `127.0.0.1` e o `Host` é `127.0.0.1` ou `127.0.0.1:<porta de OBRA_ORIGIN>`. Qualquer outra rota, método ou `Host` continua sujeito às regras normais (Host, rede, Origin, CSRF e modo de manutenção). A resposta não expõe detalhes internos.

## Utilizar

- **Quadro:** pesquise por nome, contacto ou telefone. No telemóvel, deslize entre colunas ou use as setas junto ao contador.
- **Mover um cartão:** arraste pelo corpo ou pelo nome. Em ecrãs táteis, mantenha premido até o cartão levantar. Aproxime-se do bordo para alcançar outras colunas. No teclado, foque o nome e use Espaço, setas e Espaço; Escape cancela. Enter abre a ficha.
- **Ficha:** abra o cartão, edite os dados e guarde. Use formato `1.234,56` para preços; deixe em branco quando ainda não existe orçamento. `0,00 €` é um valor conhecido.
- **Comparar:** selecione linhas e use **Só selecionados** com **Aplicar**. A vista cruza a seleção com os filtros. Não edita a ficha nem escolhe vencedores.

## Desenvolvimento

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements/dev.lock
export OBRA_SETTINGS=development
export OBRA_DEV_DIR="$(mktemp -d)"
.venv/bin/python manage.py migrate --noinput
.venv/bin/gunicorn --no-control-socket --bind 127.0.0.1:8080 config.wsgi:application
```

Abra `http://127.0.0.1:8080/`. Pare Gunicorn no fim. Guarde ou remova apenas o diretório temporário que criou.

```sh
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python -m pytest -m 'not browser'
.venv/bin/python -m playwright install chromium
.venv/bin/python -m pytest tests/browser
```

Playwright precisa das bibliotecas nativas Chromium. Num runner descartável, instale-as com `python -m playwright install --with-deps chromium`. Os testes levantam Gunicorn num socket de loopback já vinculado, com SQLite e assets temporários.

Para regenerar locks, use `uv 0.11.17`, Python 3.13 e reveja as versões nos `.in` antes de correr:

```sh
uv pip compile --python-version 3.13 --only-binary :all: --generate-hashes requirements/runtime.in -o requirements/runtime.lock
uv pip compile --python-version 3.13 --only-binary :all: --generate-hashes -c requirements/runtime.lock requirements/dev.in -o requirements/dev.lock
```
