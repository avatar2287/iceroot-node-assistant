# Security policy

## Scope and trust boundary

IceRoot Node Assistant is read-only. It queries the official public IceRoot API and the
GitHub releases API. It never needs a wallet seed, account key, consensus key, node key,
key passphrase or SSH credential.

The only secret used by the application is the Telegram bot token. Keep it in `.env` or
the systemd environment file with mode `0600`. Never paste it into an issue or log.

## Reporting a vulnerability

Do not open a public issue for a vulnerability that could affect users. Use GitHub's
private vulnerability reporting for this repository. Include impact, affected version,
reproduction steps and a minimal proof of concept without real credentials.

For vulnerabilities in IceRoot or Heartwood Core, follow the official IceRoot security
policy and bounty disclosure rules; do not report them in this bot repository.

