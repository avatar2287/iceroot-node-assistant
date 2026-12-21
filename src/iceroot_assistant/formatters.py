from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from .i18n import tr


def troot(value: Any) -> str:
    try:
        amount = Decimal(str(value)) / Decimal(10**18)
        return f"{amount:,.4f}".rstrip("0").rstrip(".")
    except (InvalidOperation, TypeError, ValueError):
        return "—"


def validator_state(
    reply: dict[str, Any], network_round: int | None = None
) -> dict[str, Any]:
    validator = reply.get("validator") or {}
    ranking = validator.get("ranking") or {}
    attestation = validator.get("attestation") or {}
    round_value = int(
        network_round if network_round is not None else ranking.get("round") or 0
    )
    attestation_round = int(attestation.get("round") or 0)
    return {
        "name": str(validator.get("name") or "—"),
        "address": str(validator.get("address") or "—"),
        "status": str(validator.get("status") or "unknown"),
        "rank": int(ranking.get("rank") or 0),
        "cutoff": bool(ranking.get("within_cutoff", ranking.get("seated", False))),
        "weight_raw": str(ranking.get("vote_weight") or "0"),
        "weight": troot(ranking.get("vote_weight")),
        "voters": int(ranking.get("voters") or 0),
        "attestation": attestation_round,
        "release": str(
            attestation.get("release") or attestation.get("software_version") or "—"
        ),
        "round": round_value,
        "lag": max(0, round_value - attestation_round)
        if attestation_round
        else round_value,
    }


def format_validator(language: str, state: dict[str, Any]) -> str:
    return tr(language, "validator", **state)


def format_network(language: str, reply: dict[str, Any]) -> str:
    current = reply.get("current_block_identifier") or {}
    sync = reply.get("sync_status") or {}
    metadata = reply.get("metadata") or {}
    height = int(current.get("index") or sync.get("current_index") or 0)
    finalized = int(metadata.get("finalized_height") or 0)
    return tr(
        language,
        "network",
        network=metadata.get("network") or "testnet",
        height=height,
        target=sync.get("target_index", "—"),
        synced="✅" if sync.get("synced") else "❌",
        protocol=metadata.get("protocol_version", "—"),
        release=metadata.get("release") or metadata.get("software_version") or "—",
        round=metadata.get("round", "—"),
        finalized=finalized or "—",
        finality_lag=max(0, height - finalized) if finalized else "—",
    )
