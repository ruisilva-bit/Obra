# Operações

Execute a partir de um checkout confiável. Todos os scripts usam um lock comum. Reserve uma janela exclusiva: não reinicie a unidade, altere a configuração ou escreva na SQLite em paralelo.

## Backup manual

```sh
sudo bash scripts/backup.sh
```

Copie o caminho `…/snapshot` indicado no resultado. Dentro estão `obra.sqlite3` e `manifest.json`: cópia SQLite consistente, SHA-256, schema e commit. Pode executar com a app ativa. Nunca copie a SQLite aberta com `cp`. Para guardar uma cópia externa, use um volume privado cifrado e preserve o diretório completo com permissões restritas. Verifique o SHA-256 depois da cópia. Não há retenção nem sincronização automáticas.

## Atualizar

```sh
git fetch origin
git switch --detach "${OBRA_NEXT_SHA:?Defina o SHA completo revisto}"
sudo bash scripts/update.sh --ref "$OBRA_NEXT_SHA"
sudo bash scripts/diagnose.sh
```

A preparação acontece antes da manutenção. A operação bloqueia escritas, para o serviço, guarda o backup, migra e ativa o novo código. Só liberta escritas após verificar a leitura. Guarde o caminho `Backup pré-migração` e confirme o SHA e a URL no resultado. Atualizar pode interromper os dois utilizadores; combine o momento.

Verifique que os dados existentes coincidem com o snapshot pré-migração. Faça a comparação localmente e não inclua dados pessoais no recibo. Se houver alterações concorrentes autorizadas após o regresso do serviço, distinga-as das alterações da migração. Não crie dados de demonstração na base de dados em uso.

Para importar dados públicos, o serviço precisa de DNS e HTTPS de saída para `www.racius.com`. Se a Racius estiver indisponível, a criação manual continua a funcionar. Não abra portas de entrada para ativar a importação.

## Restaurar

```sh
sudo bash scripts/restore.sh --file "${OBRA_BACKUP_FILE:?Defina o diretório snapshot}"
```

Use um snapshot no diretório de backups, confirme `RESTAURAR` no prompt e registe o snapshot de segurança criado pela operação. `--yes` é uma confirmação explícita, não um modo de validação. O serviço fica parado enquanto o script substitui a base de dados. Sem `--pair`, o schema tem de corresponder à release ativa. Se o schema mudou, a recuperação exige a release selada identificada no backup: use `--pair` após rever as alterações feitas desde a cópia. Verifique dados conhecidos pela app depois de recuperar.

## Se algo falhar

- Registe a fase, o texto de erro, o estado do serviço e `readlink /opt/obra/current`. Não partilhe a chave, cookies ou dados de empreiteiros.
- Uma falha após iniciar manutenção deixa `/etc/obra/maintenance` ativo. Um `503` de escrita nessas condições é intencional. Não retire o marcador para retomar sem verificar o par código/DB.
- Se falhar uma atualização, use o **backup pré-migração indicado nessa tentativa**. Antes, confirme nos registos e com os utilizadores que não houve escritas aceites depois desse snapshot. Quando puder provar isso, execute:

```sh
sudo bash scripts/restore.sh --file "${OBRA_BACKUP_FILE:?Use o backup pré-migração desta tentativa}" --pair --recover
sudo bash scripts/diagnose.sh
```

- Se não puder provar que o snapshot é o correto e não houve novas escritas, mantenha o bloqueio e pare o serviço com `sudo systemctl stop obra.service`. Preserve releases e a base de dados. Não reponha só o código por cima de um schema possivelmente alterado.
- O restauro normal recusa ficheiros SQLite auxiliares. Na recuperação emparelhada, o script guarda uma cópia privada da DB inválida e dos auxiliares antes de substituir. Se a preservação falhar, mantenha o serviço parado e não remova esses ficheiros manualmente.
- Numa instalação inicial parcial, preserve configuração e estado. Corrija a pré-condição indicada. Se a release não ficou ativa, verifique se a instalação pode ser retomada com o mesmo SHA e argumentos. Se ficou ativa mas bloqueada, diagnostique serviço e DB antes de intervir.

## Remover sem apagar dados

Só após autorização, desative a unidade: `sudo systemctl disable --now obra.service`. Confirme que deixou de servir a URL. Para retirar a unidade, faça primeiro backup e arquive o ficheiro `/etc/systemd/system/obra.service`; depois remova apenas esse ficheiro e execute `sudo systemctl daemon-reload`. Preserve `/var/lib/obra`, `/etc/obra`, `/var/backups/obra`, a conta e as releases necessárias ao restauro. Não há script de remoção que destrua dados.
