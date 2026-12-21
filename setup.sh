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
read -r -p "Telegram numeric chat ID / Числовой ID: " CHAT_ID
[[ "$CHAT_ID" =~ ^-?[0-9]+$ ]] || { echo "Invalid chat ID"; exit 1; }
read -r -p "Validator name or tice1/ice1 address / Имя валидатора: " VALIDATOR_NAME
[[ "$VALIDATOR_NAME" =~ ^[A-Za-z0-9_-]{1,100}$ ]] || { echo "Invalid validator identifier"; exit 1; }
read -r -p "Language / Язык (ru/en) [ru]: " LANGUAGE
LANGUAGE="${LANGUAGE:-ru}"
[[ "$LANGUAGE" = ru || "$LANGUAGE" = en ]] || { echo "Choose ru or en"; exit 1; }
echo "1 = on relay server (localhost API); 2 = elsewhere (public API)"
read -r -p "API mode / Режим [1]: " MODE
MODE="${MODE:-1}"
case "$MODE" in
  1) API_BASE=http://127.0.0.1:17669;;
  2) API_BASE=https://api-testnet.iceroot.com;;
  *) echo "Choose 1 or 2"; exit 1;;
esac
FORGER_PEER_IP=""
if [ "$MODE" = 1 ]; then
  read -r -p "Optional private forger IP (blank = skip) / IP forger: " FORGER_PEER_IP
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
