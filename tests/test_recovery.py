import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from aiogram.exceptions import TelegramForbiddenError

from iceroot_assistant.config import ProbeSettings
from iceroot_assistant.db import Database
from iceroot_assistant.monitor import Monitor
from iceroot_assistant.probe import collect


def reply(name: str, weight: str) -> dict:
    return {
        "validator": {
            "name": name,
            "address": "tice1example",
            "status": "active",
            "ranking": {
                "rank": 8,
                "within_cutoff": True,
                "vote_weight": weight,
                "voters": 5,
            },
            "attestation": {"round": 12},
        }
    }


@pytest.mark.asyncio
async def test_blocked_subscriber_does_not_stop_others(tmp_path: Path) -> None:
    db = Database(tmp_path / "state.sqlite3")
    await db.connect()
    await db.add_watch(1, "first", "tice1first", 10)
    await db.add_watch(2, "second", "tice1second", 10)
    for user, name in [(1, "first"), (2, "second")]:
        await db.update_state(
            user,
            name,
            {
                "name": name,
                "rank": 8,
                "cutoff": True,
                "voters": 5,
                "weight_raw": "1000000000000000000",
                "weight": "1",
                "status": "active",
                "lag": 0,
            },
        )
    bot = AsyncMock()
    bot.send_message.side_effect = [
        TelegramForbiddenError(method=None, message="blocked"),
        None,
    ]
    api = AsyncMock()
    api.network_status.return_value = {"metadata": {"round": 12}}
    api.finality_stall.return_value = {"enforced": False}
    api.missed_slots.return_value = {"missed_slots": []}
    api.validator.side_effect = lambda name: reply(name, "2000000000000000000")
    api.latest_release.return_value = {}
    await Monitor(bot, api, db, 30).check_once()
    assert bot.send_message.await_count == 2
    assert await db.watches(1) == []
    assert (
        json.loads((await db.watches(2))[0]["last_state"])["weight_raw"]
        == "2000000000000000000"
    )


@pytest.mark.asyncio
async def test_stopped_role_is_failure(tmp_path: Path) -> None:
    exe = tmp_path / "heartwood"
    exe.touch()
    settings = ProbeSettings(
        bot_token="123456789:abcdefghijklmnopqrstuvwxyzABCDE",
        operator_chat_id=123,
        heartwood_bin=exe,
        heartwood_role="relay",
    )
    with patch(
        "iceroot_assistant.probe._command",
        new=AsyncMock(
            side_effect=[
                (0, '{"status":"stopped","pid":null}', ""),
                (2, '{"format":"heartwood-doctor-report/2","findings":[]}', ""),
            ]
        ),
    ):
        result = await collect(settings)
    assert result["heartwood.status"].severity == "FAIL"


@pytest.mark.asyncio
async def test_unenforced_finality_is_silent(tmp_path: Path) -> None:
    db = Database(tmp_path / "state.sqlite3")
    await db.connect()
    await db.add_watch(1, "first", "tice1first", 10)
    bot, api = AsyncMock(), AsyncMock()
    api.finality_stall.return_value = {"enforced": False}
    await Monitor(bot, api, db, 30)._check_finality(await db.watches())
    bot.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_removes_finality_state(tmp_path: Path) -> None:
    db = Database(tmp_path / "state.sqlite3")
    await db.connect()
    await db.ensure_user(1)
    await db.set_app_state("network-finality:1", {"level": "ok"})
    await db.delete_user(1)
    assert await db.app_state("network-finality:1") is None
