# IceRoot Node Assistant 🌲

**A free, read-only Telegram assistant for individual IceRoot testnet validator operators.**  
Community Beta. Not official IceRoot software. **English-only** interface, alerts and instructions.

## Features

Six simple Telegram buttons:
- **🟢 Status:** local relay/public API sync, height, validator status, rank, voting weight, voters and attestation.
- **🔄 Check now:** refresh data.
- **🧱 Blocks & rank:** seat roster, rank and **Seat Guard** (verified vote margin to rank 53 and 24-hour own-vote change).
- **📋 What to do?:** basic safe actions.
- **⚠️ Common issues:** diagnostics guide.
- **📤 Report:** shareable report without tokens or private keys.

Background checks every 60 seconds. Changes and significant problems trigger alerts, with protection from repeated notifications. **Missed-slot alerts** require corroboration from the official indexer, and will show no result when the indexer is unavailable.

### 🛡️ Seat Guard

The voting system ranks validators by vote weight; the **53-seat boundary is not the same as an active seat**. Elections can replace at most one seat at a time. The bot requests **all validator rankings** through the read-only `/api/validator/list` route.

The Seat Guard number is displayed **only when the returned directory contains a complete, consistent rank 1–53 snapshot**. If the listing is incomplete, pagination is unsupported or the API is unavailable, it displays **unavailable** rather than guessing.

The 24-hour trend of **your own validator's votes** uses locally saved data and starts showing only after 24 hours of actual observation. It is *not* a forecast. Two matching verified checks are required before warning that the voting cushion crossed zero. A vote-margin warning **does not claim the validator has already lost its seat**. Historical counts of missed blocks are only shown from verified indexer data, not guessed from a round with zero blocks.

## Quick setup (Ubuntu Linux VPS)

Requirements: Git, Python 3, Docker Engine and Docker Compose plugin. To install Docker, follow the [official Ubuntu instructions](https://docs.docker.com/engine/install/ubuntu/).

If you choose to run Docker without sudo (the Docker group grants root-equivalent access):

```bash
sudo usermod -aG docker $USER
newgrp docker
```

Create **your own Telegram bot** with [@BotFather](https://t.me/BotFather) and send it `/start`. Each operator needs their **own** bot token and private chat ID.

On the **relay host** (recommended):

```bash
git clone https://github.com/avatar2287/iceroot-node-assistant.git
cd iceroot-node-assistant
bash setup.sh
```

The guided installer asks for your BotFather token, Telegram chat ID (can be discovered automatically), validator name and API mode. Set it up on the **relay host** to read its localhost API, or choose the **public API** to watch public chain data only. It creates a private `.env` with file mode 0600, starts Docker and does not modify Heartwood.

Forger check is based on on-chain attestation freshness. Optionally provide the forger's private TCP source IP to inspect a relay-side socket. You **do not** install another bot on the forger. See [Forger setup](docs/FORGER.md).

On Telegram, open your bot and press `/start`. All buttons and all alerts are in **English**. The old `/language` command only explains that English is the supported language.

View diagnostics:

```bash
docker compose ps
docker compose logs --tail=50
```

Update the **assistant only**:

```bash
git pull --ff-only
docker compose up -d --build
```

Stop only the assistant: `docker compose down`.

## Privacy and limitations

- The bot accepts messages only from its operator's configured `CHAT_ID`.
- Keep `.env`, Telegram tokens, private IPs and signing records private. **Never publish keys.**
- A *public* API cannot tell you whether your own relay host is alive or synchronized. A host outage can prevent the bot from reporting itself; use independent uptime monitoring.
- No transaction signing, private-key access or Heartwood restarts.
- **Seat Guard requires a verified complete ranking list**. Missing or incomplete data is displayed as unavailable.
- Rank 53 vote weight indicates the **ranking cutoff**, not an immediate eviction threshold or guaranteed election result.
- The 24h delta tracks **your own voting weight**, not the relative margin trend; that latter metric would require separate historical cutoff snapshots.
- You can test this without touching a live node; no real Telegram token is needed for CI.

## Tests

```bash
BOT_TOKEN=123456789:abcdefghijklmnopqrstuvwxyz CHAT_ID=123456789 VALIDATOR_NAME=example python3 -m unittest discover -s tests -v
```

MIT licensed. Feedback and issue reports welcome.
