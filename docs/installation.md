# Instalação da Obra

## Pré-requisitos

- Debian 13 amd64 com systemd de sistema; rede e DNS operacionais.
- Pacotes `git`, `sudo`, `curl`, `iproute2`, `ca-certificates`, `python3`, `python3-venv` e `tzdata`. Instale-os segundo a política do servidor. O instalador não instala pacotes do sistema.
- Clone do repositório público pertencente a um operador não-root. A instalação e as operações do serviço exigem autorização administrativa. O serviço não usa a identidade do operador.
- Saída HTTPS para GitHub durante o clone e para o índice PyPI durante a preparação das releases. O serviço instalado não exige conexão externa.
- Espaço local para código selado, SQLite e backups. Não coloque SQLite num volume de rede.

## Da release ao serviço

1. Clone como operador: `gh repo clone ruisilva-bit/Obra` e `cd Obra`. Use `git fetch origin` para obter commits em falta.
2. Defina `OBRA_RELEASE_SHA` com o SHA completo de uma versão revista. Use `git switch --detach "$OBRA_RELEASE_SHA"`. Reveja o código e os scripts antes de lhes dar privilégios. Nunca execute scripts de um checkout de origem incerta.
3. Verifique o endereço e a porta com `ip -4 address show` e `ss -ltn`. Use `127.0.0.1` por defeito. Para acesso pela LAN, escolha um IPv4 RFC 1918 atribuído ao servidor. Não use `0.0.0.0`. Portas válidas: 1024–65535. A Obra só aceita clientes na sub-rede da interface escolhida, sem confiar em cabeçalhos de proxy.
4. Execute `sudo bash scripts/install.sh --ref "$OBRA_RELEASE_SHA" --bind 127.0.0.1 --port 8080`, ajustando bind e porta de acordo com o passo anterior.
5. Confirme `systemctl is-active obra.service` (`active`) e `systemctl is-enabled obra.service` (`enabled`). Consulte `sudo bash scripts/diagnose.sh`. Faça `curl -fsS http://127.0.0.1:8080/healthz` (resposta `ok`) com a URL efetiva. Noutro dispositivo autorizado, abra exatamente essa origem LAN.

A aplicação não confia em cabeçalhos de proxy. Não use nomes ou portas alternativos para chegar ao mesmo listener. Uma reserva DHCP ou IP fixo evita alterações da origem. HTTP é adequado apenas à rede de confiança aprovada; não abra firewall, encaminhamento de router ou WAN para compensar problemas de acesso.

## O que muda no sistema

| Local | Dados |
|---|---|
| `/opt/obra/releases/<sha>` e `/opt/obra/current` | Código, ambiente Python e assets por versão, selados para root. |
| `/etc/obra/obra.env` | Endereço, porta, origem e chave. Root `0600`; não publique nem cole em logs. |
| `/var/lib/obra` | Estado SQLite privado do utilizador de sistema `obra`. |
| `/var/backups/obra` | Snapshots manuais privados de root. |
| `/etc/systemd/system/obra.service` | Serviço autoarrancável e reinício em falha. Não há timers. |

A compilação e instalação Python executam como operador, e as migrações como `obra`. Root trata do layout e da gestão do serviço. As releases vêm de `git archive` do commit, não das alterações locais do checkout.

Repetir o comando com o mesmo SHA, origem e instalação saudável só verifica estado. Configuração e dados não são substituídos. Um listener em conflito faz falhar a instalação antes de criar a conta. Não apague diretórios para ultrapassar uma falha parcial.

## Diagnóstico inicial

```sh
sudo systemd-analyze verify /etc/systemd/system/obra.service
systemctl status obra.service --no-pager
sudo journalctl -u obra.service -n 50 --no-pager
sudo bash scripts/diagnose.sh
```

Em `manage.py check --deploy`, podem surgir avisos de TLS e cookies seguros. O servidor aprovado usa HTTP na LAN; não esconda os avisos nem considere a configuração adequada à Internet.
