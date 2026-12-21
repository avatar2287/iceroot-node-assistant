"""Audit v4 regressions against real Heartwood error shapes and delivery retries."""
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("BOT_TOKEN", "123456789:abcdefghijklmnopqrstuvwxyz")
os.environ.setdefault("CHAT_ID", "123456789")
os.environ.setdefault("VALIDATOR_NAME", "example")
import bot


def state(synced=True, seated=True, round_number=100):
    return {
        "name": "example", "synced": synced, "height": 1, "target": 1,
        "forger": None, "status": "active", "rank": 8, "seated": seated,
        "weight": "1", "voters": 1, "round": round_number,
        "attestation": round_number, "version": "0.2.0", "lag": 0,
        "in_round": seated, "blocks_known": True, "position": 3, "blocks": 0,
    }


class AuditV4Followup(unittest.TestCase):
    def setUp(self):
        bot.LANGUAGE = "en"
        indexer = patch.object(bot, "indexer_missed_slots", return_value=None)
        indexer.start()
        self.addCleanup(indexer.stop)

    def test_404_validator_not_found(self):
        error = urllib.error.HTTPError(
            "http://127.0.0.1:17669/api/validator", 404, "Not Found", {},
            io.BytesIO(b'{"code":2002,"message":"validator_not_found"}'))
        with patch.object(bot, "PUBLIC_MODE", False):
            self.assertEqual(bot.classify_error(error), "validator_missing")
            with patch.object(bot, "collect", side_effect=urllib.error.HTTPError(
                "http://127.0.0.1:17669/api/validator", 404, "Not Found", {},
                io.BytesIO(b'{"message":"name_not_found"}'))), patch.object(bot, "send") as send:
                bot.handle("/status")
                send.assert_called_once_with(bot.tr("validator_missing"))

    def test_404_other_cause_not_misdiagnosed(self):
        error = urllib.error.HTTPError("http://127.0.0.1/", 404, "Not Found", {},
                                        io.BytesIO(b'{"message":"route_not_found"}'))
        with patch.object(bot, "PUBLIC_MODE", False):
            self.assertEqual(bot.classify_error(error), "check_failed")

    def test_unknown_to_unsynced_then_recovers(self):
        old = state(None)
        first = state(None, round_number=101)
        bot.notify_changes(old, first)
        second = state(False, round_number=102)
        self.assertEqual(bot.notify_changes(first, second), [])
        third = state(False, round_number=103)
        messages = bot.notify_changes(second, third)
        self.assertTrue(any("lost synchronization" in m for m in messages), messages)
        fourth = state(True, round_number=104)
        bot.notify_changes(third, fourth)
        fifth = state(True, round_number=105)
        self.assertTrue(any("synchronized again" in m for m in bot.notify_changes(fourth, fifth)))

    def test_public_unknown_message_does_not_claim_local_relay(self):
        old = state(True)
        one = state(None)
        two = state(None)
        with patch.object(bot, "PUBLIC_MODE", True):
            bot.notify_changes(old, one)
            msg = bot.notify_changes(one, two)
        self.assertEqual(len(msg), 1)
        self.assertIn("Public API", msg[0])
        self.assertNotIn("Relay synchronization", msg[0])

    def test_ipv4_mapped_ipv6_peer_is_detected(self):
        line = "0 0 [::ffff:10.90.0.1]:17668 [::ffff:10.90.0.2]:43918"
        with patch.object(bot, "FORGER_PEER_IP", "10.90.0.2"), patch.object(
                bot.subprocess, "run",
                return_value=SimpleNamespace(returncode=0, stdout=line)):
            self.assertTrue(bot.forger_link())

    def test_partial_send_persists_only_unsent_alert(self):
        old = state(True, True)
        now = state(True, False)
        now["status"] = "resigned"  # two independent alerts in the first cycle
        with tempfile.TemporaryDirectory() as folder, patch.object(bot, "STATE_DIR", Path(folder)):
            path = Path(folder) / "status.json"
            bot.save_json(path, old)
            calls, delivered = [0], []

            def flaky(message):
                calls[0] += 1
                if calls[0] == 2:
                    raise urllib.error.HTTPError("telegram", 429, "Too Many", {},
                                                  io.BytesIO(b'{"parameters":{"retry_after":1}}'))
                delivered.append(message)

            with patch.object(bot, "collect", return_value=dict(now)), patch.object(
                    bot, "send", side_effect=flaky), patch.object(
                    bot.time, "sleep", side_effect=[None, None, KeyboardInterrupt]):
                with self.assertRaises(KeyboardInterrupt):
                    bot.monitor()
            self.assertEqual(calls[0], 3)  # second alert retried, first not resent
            self.assertEqual(len(delivered), 2)
            self.assertEqual(len(delivered), len(set(delivered)), delivered)
            self.assertEqual(bot.safe_json(path).get("_outbox"), [])

    def test_retry_after_429(self):
        error = urllib.error.HTTPError("telegram", 429, "Too Many", {},
                                        io.BytesIO(b'{"parameters":{"retry_after":120}}'))
        self.assertEqual(bot.delivery_delay(error), max(bot.CHECK_SECONDS, 120))


if __name__ == "__main__":
    unittest.main()
