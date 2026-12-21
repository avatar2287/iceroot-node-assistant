# Optional local node probe

The public bot sees on-chain symptoms. The optional probe runs as the existing Heartwood
node user and adds host-level checks without changing the node.

## What it checks

- `heartwood status <role> --network testnet --json`;
- `heartwood doctor --network testnet --role <role> --json --hide-identity`;
- disk usage and available memory;
- findings from Heartwood doctor, including process, sync, clock, configuration, forger
  relay link, missed slots and permission checks when available on that role;
- recovery of every previously reported finding;
- a periodic heartbeat so silent probe failure is noticeable.

It never runs `start`, `stop`, `restart`, `update`, `clear`, `rollback` or a transaction
command. The probe does not open key or signing-record files itself. Heartwood doctor may
inspect signing-record metadata as part of its read-only checks. Its JSON redacts network
addresses, and the probe additionally redacts IceRoot addresses from messages.

## Install on each node host

Install the repository and virtual environment once as an administrator:

```bash
sudo git clone https://github.com/avatar2287/iceroot-node-assistant.git /opt/iceroot-node-assistant
cd /opt/iceroot-node-assistant
sudo python3.12 -m venv .venv
sudo .venv/bin/pip install .
```

Then log in as the same Linux user that runs Heartwood (for example `iceroot`) and run:

```bash
mkdir -p ~/.config/iceroot-node-assistant ~/.local/state/iceroot-node-assistant ~/.config/systemd/user
chmod 700 ~/.config/iceroot-node-assistant ~/.local/state/iceroot-node-assistant
cp /opt/iceroot-node-assistant/.env.probe.example ~/.config/iceroot-node-assistant/probe.env
cp /opt/iceroot-node-assistant/deploy/systemd/iceroot-node-probe.service ~/.config/systemd/user/
chmod 600 ~/.config/iceroot-node-assistant/probe.env
nano ~/.config/iceroot-node-assistant/probe.env
systemctl --user daemon-reload
systemctl --user enable --now iceroot-node-probe
journalctl --user -u iceroot-node-probe -n 50 --no-pager
```

Set `BOT_TOKEN`, `OPERATOR_CHAT_ID`, `PROBE_LABEL`, `PROBE_LANGUAGE`, `HEARTWOOD_BIN` and
`HEARTWOOD_ROLE`. Use `relay` on the relay server and `forger` on a separate forger server.
Use a separate private BotFather bot for probe alerts, distinct from the public bot.
Both probes may share that private probe token because they send messages only. Start the
private bot with `/start` before expecting alerts.

To find your numeric `OPERATOR_CHAT_ID`, open your assistant in Telegram and send `/id`.

If user services must survive logout, an administrator can enable linger for the Heartwood
user:

```bash
sudo loginctl enable-linger iceroot
```

## Safe test

Run the same read-only command manually:

```bash
/opt/iceroot-node-assistant/.venv/bin/python -m iceroot_assistant.probe
```

Stop it with `Ctrl+C` after the first heartbeat. Do not stop Heartwood to test an alert on a
working validator. Use a deliberately invalid `HEARTWOOD_BIN` only on a non-production copy
of `probe.env`, or rely on unit tests.

## Remove the probe

```bash
systemctl --user disable --now iceroot-node-probe
rm ~/.config/systemd/user/iceroot-node-probe.service
systemctl --user daemon-reload
```

The command does not touch Heartwood. Delete the probe environment and state separately only
if they are no longer needed.

