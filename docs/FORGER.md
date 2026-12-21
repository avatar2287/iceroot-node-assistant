# Connecting your own forger / Как подключить свой forger

**You do not install a second Telegram bot on the forger.** Install IceRoot Node Assistant **on your relay host**. The bot reads the local relay API and the validator's current attestation. It can optionally inspect an established TCP socket from the forger.

**Forger не требует отдельного Telegram-бота, токена, открытого API или установки программы.** Помощник ставится **на сервер relay**, откуда доступен локальный IceRoot API. Соединение forger проверяется по свежести аттестации, а при желании — дополнительно по TCP-сокету.

## Русский: два варианта

### 1. Самый простой (рекомендуется)

1. Убедитесь, что ваш **relay уже работает** и **forger уже настроен** по официальной инструкции IceRoot. Этот проект не создаёт ключи и не устанавливает Heartwood.
2. На сервере **relay** запустите `bash setup.sh` из README, выберите **1 — local relay**.
3. Укажите **своё** имя валидатора. На вопрос об IP forger просто нажмите **Enter**.
4. Откройте личного Telegram-бота и нажмите **🟢 Статус**.

Вы увидите аттестацию и раунд сети. Если они совпадают или разница не превышает два раунда, бот напишет **«аттестация свежая ✅ (TCP не проверяется)»**. Это наблюдение сети, не гарантия исправной работы forger.

Если аттестация отстаёт больше чем на два раунда — будет предупреждение и предложение повторить проверку и проверить соединение. Если сведения об аттестации неизвестны, бот так и напишет, а не покажет ложный зелёный статус.

**Если relay и forger на одном VPS:** и соединение действительно идёт через loopback, для дополнительной проверки можно указать `FORGER_PEER_IP=127.0.0.1`. Сначала проверьте реальный адрес командой `ss -Htn state established`: при связи через другой интерфейс `127.0.0.1` не подойдёт.

### 2. Дополнительная TCP-проверка (необязательно)

Если у вас relay и forger на разных VPS и вы знаете **приватный IP, с которого forger подключается к relay**, впишите его в установщике в поле `FORGER_PEER_IP`.

**Где взять адрес?** Это адрес из вашей собственной конфигурации приватной сети/WireGuard или адрес forger, который разрешён в `heartwood-p2p.options.remoteAccess` на relay. Не путайте его с IP relay, P2P `nodeId`, ключом или публичным API. Если у вас нет приватной сети или адрес неизвестен — **пропустите поле**. Ничего в firewall и Heartwood ради бота менять не требуется.

Если сеть настроена, **на relay** можно проверить существующие TCP-соединения командой только для чтения:

```bash
ss -Htn state established
```

Найдите строку, в которой **локальный порт relay** — `17668` (для тестнета; проверьте свой фактический порт), а **удалённый адрес** принадлежит forger. У удалённого адреса обычно **временный порт**, а не `17668`.

Например (вымышленные приватные IP):

```text
0 0 10.90.0.1:17668 10.90.0.2:43918
```

Здесь `10.90.0.2` — IP forger. Настройка у владельца:

```dotenv
FORGER_PEER_IP=10.90.0.2
FORGER_PORT=17668
```

**Никогда не присылайте IP, ключи, signing record или скриншоты конфигурации в публичный Discord.** Если P2P-порт нестандартный, измените `FORGER_PORT` в приватном `.env`.

После изменения `.env`:

```bash
docker compose up -d --force-recreate
```

Если соединение пропадёт, бот предупредит. Но сокет может быть виден даже при неисправности подписи — **свежесть аттестации важнее**, и при сбоях сверяйте результаты с официальным Heartwood doctor.

**Важное ограничение:** если бот запущен на другом сервере через **public API**, он не может определить локальный TCP-сокет вашего forger и не должен сообщать, что «ваш relay синхронизирован».

### Что проверять при проблеме с forger

На **сервере forger** под пользователем, от которого работает Heartwood:

```bash
heartwood forger status --network testnet
heartwood doctor --network testnet --check forger.link --check forger.link-history
```

Обе команды только читают диагностику. Они могут выдавать `UNKNOWN`, если система запрещает доступ к таблице сокетов; в этом случае сверяйте свежесть аттестации по relay.

**Не запускайте второй forger**, не изменяйте подписывающие ключи и signing record. Если команда недоступна — сверьте вашу установленную версию Heartwood и [официальную документацию](https://docs.iceroot.com/validators/start/).

## English: forger setup

### Simple mode (recommended)

1. Have your **relay and forger already configured and working** through the official validator setup. This monitoring bot does not deploy or modify Heartwood.
2. On the **relay host**, run `bash setup.sh` and choose **1 — local relay**.
3. Enter **your** validator name. At the optional forger IP question, press **Enter**.
4. Open your own Telegram bot and press **🟢 Status**.

The bot displays the current validator attestation versus the network round. If sufficiently recent (within two rounds), it displays **“attestation is fresh ✅ (TCP not checked)”**. This is an **on-chain indication**, not direct evidence that your forger process is running.

**Same-host relay + forger:** if their actual TCP connection uses loopback, set `FORGER_PEER_IP=127.0.0.1`. Verify the actual peer address with `ss -Htn state established` first; when the connection uses another interface, loopback is not the correct IP.

### Optional TCP check

If relay and forger run on different hosts, you may additionally specify the **private source IP of your forger as seen by the relay** (`FORGER_PEER_IP`). Find it in your own private network or WireGuard setup, or from the relay's `heartwood-p2p.options.remoteAccess` allow-list. If unsure, leave it blank; no keys or changes to network configuration are required.

On the **relay**, inspect current connections read-only with:

```bash
ss -Htn state established
```

Identify the row whose **local** address uses the relay P2P port `17668` (testnet default) and whose **remote** IP is the forger. The remote port will normally be ephemeral. Only the remote **IP** belongs in `FORGER_PEER_IP`. If you use a custom P2P port, set `FORGER_PORT` in your private `.env`.

After editing `.env`, restart only this assistant container with `docker compose up -d --force-recreate`; **do not restart Heartwood**.

A TCP socket check is not a guarantee of successful block signing. If the link is unavailable, compare recent attestations and, **on the forger host**, run:

```bash
heartwood forger status --network testnet
heartwood doctor --network testnet --check forger.link --check forger.link-history
```

`UNKNOWN` can indicate restricted socket permissions; use attestation freshness as a cross-check. Never run a second signer or delete/replace the signing record.

### References

- [Official validator setup](https://docs.iceroot.com/validators/start/)
- [Heartwood doctor](https://docs.iceroot.com/validators/doctor/)
- [Node roles and ports](https://docs.iceroot.com/reference/whitepaper/)
