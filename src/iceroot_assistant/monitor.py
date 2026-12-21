from __future__ import annotations

import asyncio
import json
import logging
import time
from decimal import Decimal, InvalidOperation
from typing import Any

from aiogram import Bot

from .api import IceRootAPI, IceRootAPIError
from .db import Database
from .formatters import validator_state
from .i18n import tr

log = logging.getLogger(__name__)


def _weight_change_percent(old: str, new: str) -> Decimal:
    try:
        old_value, new_value = Decimal(old), Decimal(new)
        if old_value == 0:
            return Decimal(100) if new_value else Decimal(0)
        return abs(new_value - old_value) * 100 / old_value
    except (InvalidOperation, TypeError):
        return Decimal(0)


def changes(language: str, old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    alerts: list[str] = []
    name = new["name"]
    if old.get("cutoff") != new.get("cutoff"):
        key = "alert_cutoff_in" if new["cutoff"] else "alert_cutoff_out"
        alerts.append(tr(language, key, name=name, rank=new["rank"]))
    elif (
        old.get("rank") != new.get("rank")
        and abs(int(old.get("rank") or 0) - new["rank"]) >= 3
    ):
        alerts.append(
            tr(
                language,
                "alert_rank",
                name=name,
                old=old.get("rank", "—"),
                new=new["rank"],
            )
        )
    if abs(int(old.get("voters") or 0) - new["voters"]) >= 10:
        alerts.append(
            tr(
                language,
                "alert_voters",
                name=name,
                old=old.get("voters", "—"),
                new=new["voters"],
            )
        )
    if _weight_change_percent(str(old.get("weight_raw", "0")), new["weight_raw"]) >= 10:
        alerts.append(
            tr(
                language,
                "alert_weight",
                name=name,
                old=old.get("weight", "—"),
                new=new["weight"],
            )
        )
    if old.get("status") != new.get("status"):
        alerts.append(
            tr(
                language,
                "alert_status",
                name=name,
                old=old.get("status", "—"),
                new=new["status"],
            )
        )
    old_lag, new_lag = int(old.get("lag") or 0), int(new.get("lag") or 0)
    if new_lag >= 2 and old_lag < 2:
        alerts.append(tr(language, "alert_attestation", name=name, lag=new_lag))
    elif new_lag < 2 and old_lag >= 2:
        alerts.append(
            tr(language, "alert_recovered", name=name, round=new["attestation"])
        )
    return alerts


class Monitor:
    def __init__(self, bot: Bot, api: IceRootAPI, db: Database, interval: int) -> None:
        self.bot, self.api, self.db, self.interval = bot, api, db, interval
        self._stop = asyncio.Event()
        self._last_release_check = 0.0
        self._latest_release_tag: str | None = None

    async def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        while not self._stop.is_set():
            try:
                await self.check_once()
            except Exception:
                log.exception("monitor cycle failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.interval)
            except TimeoutError:
                pass

    async def check_once(self) -> None:
        watches = await self.db.watches()
        if not watches:
            return
        await self._check_release(watches)
        network = await self.api.network_status()
        network_round = int((network.get("metadata") or {}).get("round") or 0)
        await self._check_finality(watches)
        missed: list[dict[str, Any]] = []
        try:
            missed = (await self.api.missed_slots(100)).get("missed_slots") or []
        except IceRootAPIError:
            log.warning("missed-slot indexer unavailable")

        cache: dict[str, dict[str, Any]] = {}
        for watch in watches:
            key = str(watch["validator_key"])
            if key not in cache:
                try:
                    cache[key] = validator_state(
                        await self.api.validator(key), network_round
                    )
                except IceRootAPIError:
                    continue
            state = cache[key]
            language = await self.db.language(int(watch["telegram_id"]))
            old = json.loads(watch["last_state"]) if watch.get("last_state") else None
            if old:
                for message in changes(language, old, state):
                    await self.bot.send_message(int(watch["telegram_id"]), message)
            for item in missed:
                validator = item.get("validator") or {}
                if validator.get("name", "").lower() != state["name"].lower():
                    continue
                slot = item.get("slot")
                event_key = f"missed:{state['name'].lower()}:{slot}"
                is_new = await self.db.mark_event(int(watch["telegram_id"]), event_key)
                if old and is_new:
                    await self.bot.send_message(
                        int(watch["telegram_id"]),
                        tr(language, "alert_missed", name=state["name"], slot=slot),
                    )
            await self.db.update_state(int(watch["telegram_id"]), key, state)

    async def _check_finality(self, watches: list[dict[str, Any]]) -> None:
        try:
            stall = await self.api.finality_stall()
        except IceRootAPIError:
            return
        current = {
            "level": str(stall.get("level") or "unknown"),
            "rounds": int(stall.get("rounds_since_progress") or 0),
            "height": stall.get("last_finalized_at", "—"),
        }
        for telegram_id in {int(item["telegram_id"]) for item in watches}:
            key = f"network-finality:{telegram_id}"
            old = await self.db.app_state(key)
            if (not old and current["level"] != "ok") or (
                old and old.get("level") != current["level"]
            ):
                language = await self.db.language(telegram_id)
                if current["level"] == "ok":
                    message = tr(
                        language, "alert_finality_recovered", height=current["height"]
                    )
                else:
                    message = tr(
                        language,
                        "alert_finality_stall",
                        level=current["level"],
                        rounds=current["rounds"],
                        height=current["height"],
                    )
                await self.bot.send_message(telegram_id, message)
            await self.db.set_app_state(key, current)

    async def _check_release(self, watches: list[dict[str, Any]]) -> None:
        now = time.monotonic()
        if now - self._last_release_check < 300:
            return
        self._last_release_check = now
        try:
            release = await self.api.latest_release()
        except IceRootAPIError:
            log.warning("GitHub release check unavailable")
            return
        tag = str(release.get("tag_name") or "")
        url = str(release.get("html_url") or "")
        previous = self._latest_release_tag
        self._latest_release_tag = tag or previous
        if not tag or not previous or tag == previous:
            return
        for telegram_id in {int(item["telegram_id"]) for item in watches}:
            language = await self.db.language(telegram_id)
            await self.bot.send_message(
                telegram_id, tr(language, "alert_release", tag=tag, url=url)
            )
