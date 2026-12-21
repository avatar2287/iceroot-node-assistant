#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  echo "Docker Engine + Docker Compose required / Требуется Docker + Compose."
  exit 1
fi
if [ -e .env ]; then
  echo "Existing .env kept. Edit manually, then run docker compose up -d --build."
  exit 1
fi
echo "IceRoot Node Assistant / Настройка личного бота"
read -rs -p "BotFather token / Токен: " BOT_TOKEN
echo
[[ "$BOT_TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{20,}$ ]] || { echo "Invalid token format"; exit 1; }
echo "Open your new Telegram bot and send /start. / Откройте нового бота и отправьте /start."
echo "The script can find your numeric chat ID automatically. You will confirm it."
echo "Скрипт найдёт числовой ID автоматически, но попросит его подтвердить."
read -r -p "Press Enter after /start, or type M for manual ID / Enter после /start или M вручную: " ID_MODE
CHAT_ID=""
if [[ ! "$ID_MODE" =~ ^[mM]$ ]]; then
  export BOT_TOKEN
  FOUND_CHAT_ID="$(python3 - <<'PY'
import json, os, urllib.request
token = os.environ["BOT_TOKEN"]
url = "https://api.telegram.org/bot" + token + "/getUpdates"
try:
    req = urllib.request.Request(url, data=b'{"limit":100,"timeout":0}',
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as response:
        result = json.load(response)
    messages = [x.get("message") for x in result.get("result", [])]
    chats = [m["chat"]["id"] for m in messages
             if isinstance(m, dict) and str(m.get("text", "")).startswith("/start")
             and m.get("chat", {}).get("type") == "private"]
    print(chats[-1] if chats else "")
except Exception:
    print("")
PY
)"
  if [ -n "$FOUND_CHAT_ID" ]; then
    echo "Detected chat ID / Найден ID: $FOUND_CHAT_ID"
    read -r -p "Is this YOUR chat ID? / Это ваш ID? [y/N]: " CONFIRM_ID
    if [[ "$CONFIRM_ID" =~ ^[yY]$ ]]; then
      CHAT_ID="$FOUND_CHAT_ID"
    fi
  else
    echo "Cannot find /start yet. You can type the ID manually."
  fi
fi
if [ -z "$CHAT_ID" ]; then
  read -r -p "Telegram numeric chat ID / Числовой ID: " CHAT_ID
fi
[[ "$CHAT_ID" =~ ^-?[0-9]+$ ]] || { echo "Invalid chat ID"; exit 1; }
read -r -p "Validator name or tice1/ice1 address / Имя валидатора: " VALIDATOR_NAME
[[ "$VALIDATOR_NAME" =~ ^[a-z]{1,20}$ || "$VALIDATOR_NAME" =~ ^(tice1|ice1)[a-z0-9]{20,100}$ ]] || { echo "Invalid validator identifier. Use lowercase name [a-z]{1,20} or full tice1/ice1 address."; exit 1; }
read -r -p "Language / Язык (ru/en) [ru]: " LANGUAGE
LANGUAGE="${LANGUAGE:-ru}"
[[ "$LANGUAGE" = ru || "$LANGUAGE" = en ]] || { echo "Choose ru or en"; exit 1; }
echo "Where are you installing the bot? / Где устанавливаете бота?"
echo "1 = ON YOUR RELAY SERVER — monitors its local API / На сервере relay"
echo "2 = ANOTHER SERVER — public on-chain status only / На другом сервере"
echo "The forger needs NO bot, NO Telegram token, and NO exposed API port."
echo "Forger не требует установки бота, Telegram-токена или открытия API."
read -r -p "API mode / Режим [1]: " MODE
MODE="${MODE:-1}"
case "$MODE" in
  1) API_BASE=http://127.0.0.1:17669;;
  2) API_BASE=https://api-testnet.iceroot.com;;
  *) echo "Choose 1 or 2"; exit 1;;
esac
FORGER_PEER_IP=""
if [ "$MODE" = 1 ]; then
  echo "Forger check: a fresh validator attestation is shown automatically."
  echo "Проверка forger: свежая аттестация показывается автоматически."
  echo "OPTIONAL: to also detect an established TCP socket on this relay,"
  echo "enter the forger's PRIVATE source IP (for example a WireGuard address)."
  echo "НЕОБЯЗАТЕЛЬНО: для проверки TCP введите ПРИВАТНЫЙ адрес forger."
  echo "Do not enter a key, nodeId, seed phrase or public API URL."
  read -r -p "Private forger source IP [Enter = skip] / Приватный IP forger: " FORGER_PEER_IP
  if [ -n "$FORGER_PEER_IP" ]; then
    python3 -c 'import ipaddress,sys; ipaddress.ip_address(sys.argv[1])' "$FORGER_PEER_IP"
  fi
fi
umask 077
{
  printf 'BOT_TOKEN=%s\n' "$BOT_TOKEN"
  printf 'CHAT_ID=%s\n' "$CHAT_ID"
  printf 'VALIDATOR_NAME=%s\n' "$VALIDATOR_NAME"
  printf 'LANGUAGE=%s\n' "$LANGUAGE"
  printf 'API_BASE=%s\n' "$API_BASE"
  printf 'NETWORK=testnet\nCHECK_SECONDS=60\n'
  if [ -n "$FORGER_PEER_IP" ]; then
    printf 'FORGER_PEER_IP=%s\nFORGER_PORT=17668\n' "$FORGER_PEER_IP"
  fi
} > .env
chmod 600 .env
unset BOT_TOKEN
docker compose up -d --build
docker compose ps
echo "Done! / Готово! Open your Telegram bot and send /start."
