# IceRoot Node Assistant

Простой Telegram-помощник оператора IceRoot. Основан на схеме персонального бота валидатора: **шесть кнопок, проверка раз в минуту и уведомления только об изменениях**.

**Сообщество, не официальный продукт IceRoot.** Бот ничего не перезапускает, не подписывает транзакции и не просит приватные ключи.

## Что показывает

- 🟢 **Статус**: синхронизация relay/API, высота, статус валидатора, ранг, вес голосов, голосующие, раунд и аттестация.
- 🔄 **Проверить сейчас**: повторная проверка.
- 🧱 **Блоки и место**: назначение в текущем раунде и позиция.
- 📋 **Что делать?**: краткие действия.
- ⚠️ **Возможные проблемы**: типовые ошибки и безопасные первые проверки.
- 📤 **Отчёт**: текстовая сводка без токена и ключей.

Автоматически сообщает о потере/восстановлении синхронизации, отставании/восстановлении аттестации, изменении ранга, статуса, попадании в топ и назначении в раунд. Запоминает предыдущий статус, чтобы не отправлять повторные сообщения каждую минуту.

**Важно:** проверка forger-соединения необязательна и работает только с relay-хоста, если оператор задал адрес forger в приватном .env. Без этого показывает «не проверяется». Публичный API видит состояние своего API-узла и данные валидатора, но **не диагностирует ваш локальный relay или forger**.

## Запуск (Docker)

Требуется Docker с Compose на Linux. Создайте Telegram-бота через [@BotFather](https://t.me/BotFather), откройте его, нажмите Start. Узнайте числовой chat ID через Telegram ID-бота, которому доверяете (или через Telegram Bot API), и не публикуйте его вместе с токеном.

~~~bash
git clone https://github.com/avatar2287/iceroot-node-assistant.git
cd iceroot-node-assistant
cp .env.example .env
nano .env
chmod 600 .env
docker compose up -d --build
docker compose logs --tail=50
~~~

В .env укажите **BOT_TOKEN, CHAT_ID, VALIDATOR_NAME**.

**Docker Compose использует host networking на Linux**: на relay-хосте это даёт доступ к локальному API \`127.0.0.1:17669\`. Если бот установлен отдельно от relay, укажите \`API_BASE=https://api-testnet.iceroot.com\` для публичного мониторинга. Никогда не открывайте relay API-порт 17669 в интернет.

**Рекомендация для владельцев relay:** для доступа к локальному API проще запускать bot.py как systemd-службу на самом relay, без Docker, из пользователя, имеющего доступ к локальному API. Python 3.12, сторонние пакеты не нужны.

**Для приватной проверки forger** переменная \`FORGER_PEER_IP\` должна быть адресом соединения, видимого с relay, а в системе должен быть установлен \`ss\` (пакет iproute2). Соединение не подтверждает корректность работы forger: проверяйте аттестацию.

## Без Docker

~~~bash
python3 bot.py
~~~

Предварительно экспортируйте переменные из .env через безопасный способ загрузки окружения (не печатайте токен в журналы). Создайте отдельную systemd-службу с \`EnvironmentFile\` и \`Restart=always\`; запускайте под непривилегированным пользователем.

## Безопасность

- Токен и chat ID хранятся только в приватном .env. Не отправляйте их в Discord или GitHub.
- Только сообщения оператору с заданным CHAT_ID.
- Никаких команд по перезапуску, правке файлов Heartwood, signing record или платежам.
- Если хост с ботом отключится целиком, бот не сможет сообщить об этом. Используйте независимый uptime-монитор.
- Для реальной ноды сначала проверьте /status и сравните с официальными средствами Heartwood.

## Тесты

~~~bash
BOT_TOKEN=123456789:abcdefghijklmnopqrstuvwxyz CHAT_ID=123456789 VALIDATOR_NAME=example python3 -m unittest discover -s tests -v
~~~

## English

Self-hosted, read-only Telegram assistant for one IceRoot validator. Six simple buttons, minute-by-minute checks and change-only alerts. Configure your own Telegram token, chat ID and validator name. Russian interface. Local relay status requires access to its loopback API; public API cannot show private host health.
