# Troubleshooting the bot

## Bot does not answer

Check `docker compose logs --tail=100` or the systemd journal. Confirm the BotFather token is
correct and only one process uses that token. Never paste the token into an issue.

## Public API unavailable

Wait and retry. A public proxy or indexer outage does not prove your validator is broken. The
monitor retries bounded requests and continues on its next cycle.

## Validator not found

Use the exact registered name or full testnet `tice1…` address. Confirm it in the official
explorer. The bot intentionally rejects arbitrary URLs.

## No missed-slot alert

The alert depends on the public indexer. It can lag or be temporarily unavailable. Use
Heartwood's official local `doctor` checks for authoritative server-side diagnosis.

## Database permissions

Docker needs write access to `./data`. Systemd needs write access to
`/var/lib/iceroot-node-assistant`. Do not make the whole application directory writable.

