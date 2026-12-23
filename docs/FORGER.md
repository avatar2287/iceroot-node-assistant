# Connect your own forger

**No second Telegram bot is needed on the forger.** Install the assistant on your relay host and verify attestation freshness. Optional private TCP socket checks are available.

## Forger setup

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
