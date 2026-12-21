# IceRoot Node Assistant

A small, self-hosted Telegram bot for monitoring **your own IceRoot validator**. Inspired by a field-tested personal monitoring workflow. This community project is **not official IceRoot software**.

**Language:** Russian or English in the bot and in alerts. Change any time with `/language`.

## Русский

### Возможности
Шесть кнопок, как в персональном помощнике:
- 🟢 **Статус:** синхронизация relay/API, высота, статус валидатора, ранг, голоса, аттестация, версия и назначение в раунд.
- 🔄 **Проверить сейчас:** повторная проверка.
- 🧱 **Блоки и место:** назначение и позиция.
- 📋 **Что делать?:** короткая безопасная подсказка.
- ⚠️ **Возможные проблемы:** частые неисправности и действия.
- 📤 **Отчёт:** диагностика без ключей и токена.

Автоматическая проверка каждые **60 секунд**. Сообщения только при изменении синхронизации, аттестации, ранга, места, статуса, назначения в раунд и (если настроено) видимого TCP-соединения relay↔forger. Есть сообщения о восстановлении.

### Подключение forger — без дополнительных ботов

**Forger подключается автоматически по свежести аттестации.** Для этого владельцу достаточно указать своё имя валидатора и выбрать локальный relay в установщике. Приватный IP forger не обязателен; он нужен только для дополнительной проверки TCP-соединения. Подробности с примерами команд на обоих языках: **[Как подключить forger / Forger guide](docs/FORGER.md)**.

### Установка Docker на Ubuntu 24.04

Если Docker ещё не установлен, сначала установите его по [официальной инструкции Docker для Ubuntu](https://docs.docker.com/engine/install/ubuntu/), включая Compose plugin. После установки для запуска без `sudo` (потребуется повторный вход в SSH):

```bash
sudo usermod -aG docker $USER
newgrp docker
```

**Важно:** членство в группе `docker` фактически даёт права администратора. Используйте только доверенный VPS и свою учётную запись. Не добавляйте посторонних пользователей в эту группу.

### Установка для каждого владельца

На Linux VPS нужны **Git**, **Docker Engine** и **Docker Compose**. Создайте **своего** Telegram-бота в [@BotFather](https://t.me/BotFather), откройте его в Telegram и нажмите **Start**. Найдите свой числовой Telegram chat ID.

```bash
git clone https://github.com/avatar2287/iceroot-node-assistant.git
cd iceroot-node-assistant
bash setup.sh
```

Установщик попросит Telegram-токен, chat ID, имя вашего валидатора, язык `ru`/`en`, режим API и (необязательно) приватный IP forger. Создаст защищённый `.env` и запустит бот. В Telegram отправьте `/start`.

**Режимы:** `local relay` — для установки на том же Linux-хосте, где доступен `127.0.0.1:17669` (Docker использует host network). `public API` — для наблюдения за публичным состоянием валидатора из другого места; он **не знает состояния вашего личного relay**. Не открывайте порт 17669 в интернет.

Если сеть relay↔forger проверяется через `ss`, это только индикатор TCP-соединения, **не доказательство успешной подписи блоков**.

Обновление:
```bash
git pull --ff-only
docker compose up -d --build
```

Просмотр: `docker compose logs --tail=50`. Остановка без удаления данных: `docker compose down`.

Ручная настройка: `cp .env.example .env`, заполните `BOT_TOKEN`, `CHAT_ID`, `VALIDATOR_NAME`, `LANGUAGE=ru` или `en`, затем `chmod 600 .env && docker compose up -d --build`.

### Сохранение выбранного языка

Команда `/language` сохраняет язык в `language.json` внутри Docker-тома. При перезапуске этот выбор имеет приоритет над `LANGUAGE` из `.env`. Чтобы изменить язык, лучше нажмите `/language` в Telegram. Не удаляйте весь том ради смены языка.

### Ограничения BETA

- Автоматический контроль пропущенных слотов использует индексер IceRoot (`/search/missed-slots`) и **подтверждённую высоту финализации** из `/network/status`. Бот требует два одинаковых наблюдения, не сообщает об успешных блоках и **объединяет пропуски в один инцидент**: первое предупреждение, затем максимум одна сводка в час и сообщение о восстановлении после трёх здоровых раундов. При первом запуске старые события не рассылаются. Статус/отчёт показывают, доступен ли индексер; после 30 минут недоступности приходит отдельное предупреждение. Полнота истории при длительном простое всё ещё ограничена пагинацией (до 500 записей).
- Аттестация forger и видимое TCP-соединение **не доказывают**, что блоки успешно создаются; при подозрении сверяйте официальный индексер и логи.
- Фоновый мониторинг использует сохраняемую очередь уведомлений: при частичном отказе Telegram успешно подтверждённые сообщения не отправляются повторно. Но при сбое **между получением Telegram и фиксацией подтверждения** возможен дубль. Ошибки самого опроса API пока доставляются отдельно, без этой очереди.
- Не подтверждены полноценная сборка Docker на чистой Ubuntu 24.04 и полнота аттестаций в публичном API; публичный режим не диагностирует ваш собственный relay.
- Не используйте проект как единственный источник контроля состояния валидатора.

Для тестнета по умолчанию используется `https://api-testnet.iceroot.com/indexer/api`. Для собственного индексера укажите `INDEXER_API_BASE=http://127.0.0.1:17670/api` (локальный порт должен оставаться закрытым для интернета); пустое значение отключает контроль пропущенных слотов. Проверка индексера не требует приватных ключей.\n\n### Безопасность
- Каждый оператор использует собственный токен и chat ID. Бот принимает команды только от указанного чата.
- Бот **не перезапускает Heartwood, не отправляет транзакции, не читает ключи**.
- Токен в `.env` — никогда не публикуйте файл, журналы с токеном или приватные IP.
- Если сервер с ботом выключен, он не сможет сообщить о себе. Для этого нужен внешний мониторинг.
- Старый бот другого оператора/валидатора не меняется при установке этой копии.
- Этот отдельный код ещё требует проверки запуска на других реальных узлах; прохождение CI само по себе не является подтверждением работы на всех серверах.

Команды: `/start`, `/status`, `/check`, `/blocks`, `/help`, `/problems`, `/report`, `/language`.

---

## English

A **simple read-only Telegram assistant for one validator**, with **six buttons**, 60-second polling, and notifications only when something changes. Alerts include safe next steps. Each operator runs their own copy with their own token, Telegram chat ID and validator name. Choose `LANGUAGE=en` or switch inside Telegram with `/language`.

### Features
- 🟢 Status: sync, height, validator rank/status, voting weight, voters, attestation, software release, round assignment.
- 🔄 Check now: refresh.
- 🧱 Blocks & rank: current-round assignment, position and reported blocks.
- 📋 What to do?: short advice.
- ⚠️ Common issues: basic troubleshooting.
- 📤 Report: shareable report without secrets.
- Automatic change/recovery alerts; optional local relay-to-forger TCP connection hint.

### Connect your forger

**You do not need a second bot or to install anything on the forger.** The assistant sees attestation freshness from the local relay; optional private IP enables an extra TCP connection check. See **[Forger guide (RU + EN)](docs/FORGER.md)** for both setups and safe troubleshooting.

### Install Docker on Ubuntu 24.04

Follow the [official Docker Engine installation guide](https://docs.docker.com/engine/install/ubuntu/) including the Compose plugin. Optionally allow your own account to use Docker without sudo:

```bash
sudo usermod -aG docker $USER
newgrp docker
```

**Security:** membership in the docker group effectively grants root-level privileges. Only add trusted accounts. `/language` stores the chosen language in the persistent state volume; that setting takes priority over `LANGUAGE` in `.env` after a restart.

### Quick install (Linux + Docker)
Install Git, Docker Engine, Docker Compose. Create your own bot via [@BotFather](https://t.me/BotFather), open a chat with it and press Start. Obtain your numeric Telegram chat ID.

```bash
git clone https://github.com/avatar2287/iceroot-node-assistant.git
cd iceroot-node-assistant
bash setup.sh
```

The installer asks for your token, chat ID, validator identifier, language and whether you are running **on the relay host** (local API) or **on another machine** (public API). It creates a private `.env` (mode 0600) and starts Docker.

For a manual setup, copy `.env.example` to `.env`, fill it in, and run `chmod 600 .env && docker compose up -d --build`.

Logs: `docker compose logs --tail=50`. Update: `git pull --ff-only && docker compose up -d --build`.

### BETA limitations

- Automatic missed-slot alerts use the read-only indexer (`/search/missed-slots`) and the **finalized height** from `/network/status`. Two identical observations are required. Successful blocks are silent. Repeated misses are **grouped into an incident**: one initial warning, at most one hourly summary, and a recovery notice after three healthy rounds. Historic misses are ignored on initial startup. Status/report reflect indexer availability; after 30 minutes of monitoring failure, one warning is sent. Backfill is bounded to five pages (up to 500 records), so extended outages may still conceal older events.
- Forger attestation and a visible TCP link **do not prove successful block production**; use the official indexer and logs for confirmation.
- A persisted notification outbox avoids resending already acknowledged messages after partial failures. However, a crash **after Telegram receives a message but before local acknowledgement** may still duplicate it. API-collection failure alerts currently use a separate delivery path.
- Live Docker deployment on a clean Ubuntu 24.04 host and completeness of public-API attestation data remain unverified. Public mode cannot diagnose your private relay.
- Do not rely on this assistant as your only monitoring system.

Testnet uses `https://api-testnet.iceroot.com/indexer/api` by default. Set `INDEXER_API_BASE=http://127.0.0.1:17670/api` for a locally hosted indexer (do not expose its port), or leave it empty to disable missed-slot alerts. No private keys are needed.\n\n### Security and scope
- Local relay mode requires running on the Linux relay host with API reachable at `127.0.0.1:17669` via Docker host networking. **Never expose this port to the internet**.
- Public API reports public proxy/network state, **not your private node health**.
- Forger TCP link observation is optional and is not proof of successful block signing.
- No private keys, signing operations, service restarts or transactions. An entirely failed host cannot send its own alert: use an external uptime monitor.
- This is a community project, not an official IceRoot release. Verify against your Heartwood version.

Tests: `python3 -m unittest discover -s tests -v`.

MIT License.
