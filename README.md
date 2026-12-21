# IceRoot Node Assistant

Self-hosted Telegram assistant for IceRoot validator operators and voters. One bot can
monitor several validators for several Telegram users. It reads public testnet data only;
it never connects to a private relay and never requests wallet or validator keys.

**Status:** community MVP for the IceRoot public testnet. Not an official IceRoot product.

## What it does

- subscribes to a validator by registered name or `tice1…` address;
- reports status, vote rank, Top-53 membership, weight, voter count and attestation age;
- alerts on material rank movement, Top-53 entry/exit, large vote changes, status changes,
  stale/recovered attestations and missed slots reported by the public indexer;
- shows network height, protocol, Heartwood release and finality lag;
- lists the current Top-53;
- explains frequent node symptoms and safe first checks in plain language;
- optionally runs a read-only local probe on relay and forger hosts for service, doctor,
  disk, memory, clock, sync and link checks;
- supports English and Russian;
- stores only Telegram numeric ID, language, subscriptions and alert deduplication state.

The bot **does not** restart services, send transactions, calculate guaranteed rewards,
access signing records, or diagnose a private server. A total host outage must be detected
by an independent uptime monitor.

## Commands

| Command | Purpose |
| --- | --- |
| `/watch <name or address>` | Add a validator (up to 10 by default) |
| `/unwatch <name or address>` | Remove a validator |
| `/list` | Show subscriptions |
| `/status [name]` | Show validator status |
| `/health` | Combined network and subscribed-validator health |
| `/network` | Show chain and finality status |
| `/top` | Show the current Top-53 |
| `/problems` | Safe troubleshooting guide |
| `/local` | Local read-only probe installation |
| `/id` | Show the private operator chat ID for probe setup |
| `/language` | Switch English/Russian |
| `/delete_me` | Delete the user's stored data |

## Quick start with Docker (recommended)

Requirements: a small Linux VPS, Docker Engine, Docker Compose plugin, and a Telegram bot
token created with [@BotFather](https://t.me/BotFather).

```bash
git clone https://github.com/avatar2287/iceroot-node-assistant.git
cd iceroot-node-assistant
cp .env.example .env
nano .env
chmod 600 .env
docker compose up -d --build
docker compose logs -f --tail=100
```

Set only `BOT_TOKEN` for a normal installation. Leave the official API URL unchanged.
Open your bot in Telegram, send `/start`, choose a language, then use
`/watch <validator-name>`.

Update safely:

```bash
git pull --ff-only
docker compose up -d --build
docker compose logs --tail=100
```

Stop and remove the container without deleting subscriptions:

```bash
docker compose down
```

The SQLite database remains in the Docker named volume `assistant-data`. To remove it
deliberately, use `docker compose down -v`; normal updates and `docker compose down` keep it.

## Install without Docker (systemd)

```bash
sudo useradd --system --home /var/lib/iceroot-node-assistant --shell /usr/sbin/nologin iceroot-assistant
sudo git clone https://github.com/avatar2287/iceroot-node-assistant.git /opt/iceroot-node-assistant
cd /opt/iceroot-node-assistant
sudo python3.12 -m venv .venv
sudo .venv/bin/pip install .
sudo install -d -o iceroot-assistant -g iceroot-assistant /var/lib/iceroot-node-assistant
sudo cp .env.example /etc/iceroot-node-assistant.env
sudo chmod 600 /etc/iceroot-node-assistant.env
sudo nano /etc/iceroot-node-assistant.env
```

In `/etc/iceroot-node-assistant.env`, set:

```dotenv
BOT_TOKEN=replace_me
DATABASE_PATH=/var/lib/iceroot-node-assistant/state.sqlite3
```

Then enable the service:

```bash
sudo cp deploy/systemd/iceroot-node-assistant.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now iceroot-node-assistant
sudo journalctl -u iceroot-node-assistant -f
```

## Security

- Never provide seed phrases, private keys, consensus keys, node keys or passphrases.
- Keep `.env` mode `0600`; rotate the BotFather token if it is exposed.
- Do not expose IceRoot port `17669` publicly for this bot. It does not need that port.
- Run only one polling instance per Telegram token.
- Review [SECURITY.md](SECURITY.md) before reporting a vulnerability.

## Full operator monitoring (optional)

Public APIs cannot see a private server's disk, RAM, process state or relay↔forger socket.
For those checks, install the optional probe on each Heartwood host using
[the local probe guide](docs/LOCAL_PROBE.md).

The probe executes only official read-only commands: `heartwood status ... --json` and
`heartwood doctor ... --json --hide-identity`. It adds disk and available-memory checks,
sends alerts only when a finding changes, sends recovery notices, and emits a periodic
heartbeat. A relay and a separate forger can use different `PROBE_LABEL` values and send to
the same private operator chat through a separate private probe bot.

Do not grant the probe root access. It must run as the existing Heartwood user. Docker is
recommended for the public bot, but the local probe should run as a systemd **user** service
so Heartwood can inspect its own user units without exposing the Docker host.

## Data sources and polling

The implementation uses documented, read-only endpoints at
`https://api-testnet.iceroot.com`:

- `POST /api/network/status`
- `POST /api/validator`
- `POST /api/validator/list`
- `POST /api/round/validators`
- `POST /api/finality/stall`
- `POST /indexer/api/search/missed-slots`

Every request includes the IceRoot `testnet` network identifier. The monitor performs one
global cycle and reuses results for all subscribers; it does not create one API poller per
user. Transient failures use bounded retries and do not tell operators to restart a node.

Official references:

- [Explorer API](https://docs.iceroot.com/developers/explorer-api/)
- [Indexer API](https://docs.iceroot.com/developers/indexer-api/)
- [Network status](https://docs.iceroot.com/network/status/)
- [Validators and voting](https://docs.iceroot.com/network/validators/)
- [Heartwood doctor](https://docs.iceroot.com/validators/doctor/)

## Development

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest
```

See [CONTRIBUTING.md](CONTRIBUTING.md). The project is licensed under the MIT License.

---

## Русский

IceRoot Node Assistant — самостоятельный Telegram-помощник для операторов валидаторов и
голосующих. Каждый желающий разворачивает своего бота и хранит токен у себя.

Бот читает официальные публичные API тестнета, не хранит ключи, ничего не перезапускает и не
отправляет транзакции. Основные функции:
подписка на несколько валидаторов, ранг и Top‑53, голоса, аттестация, пропущенные слоты,
статус сети, финальность, Top‑53 и понятные подсказки при частых проблемах. Для оператора
доступен необязательный локальный probe: он ставится отдельно на relay и forger, проверяет
сервисы, `heartwood doctor`, диск, RAM, часы и связь, но работает только на чтение.

Самый простой запуск: создайте бота через `@BotFather`, выполните раздел **Quick start with
Docker**, впишите токен в `.env`, затем отправьте боту `/start` и `/watch <имя>`.

Проект общественный и не является официальным продуктом IceRoot. Данные тестнета и правила
могут измениться; перед действиями с ключами, signing record или транзакциями всегда сверяйте
официальную документацию.

