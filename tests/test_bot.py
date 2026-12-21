import os
import tempfile
import unittest
from unittest.mock import patch

ENV = {
    "BOT_TOKEN": "123456789:abcdefghijklmnopqrstuvwxyz",
    "CHAT_ID": "123456789",
    "VALIDATOR_NAME": "example",
}
with patch.dict(os.environ, ENV):
    import bot


class BotTests(unittest.TestCase):
    def test_weight(self):
        self.assertEqual(bot.weight("1000000000000000000"), "1")
        self.assertEqual(bot.weight("0"), "0")
        self.assertEqual(bot.weight("1000000000000000000000"), "1000")

    def test_forger_unconfigured_is_unknown(self):
        with patch.object(bot, "FORGER_PEER_IP", ""):
            self.assertIsNone(bot.forger_link())

    def test_no_alert_on_unchanged(self):
        state = {"synced": True, "lag": 0, "forger": None,
                 "rank": 12, "seated": True, "status": "active", "in_round": False}
        self.assertEqual(bot.notify_changes(state, state), [])

    def test_attestation_failure_and_recovery(self):
        old = {"synced": True, "lag": 1, "forger": None,
               "rank": 12, "seated": True, "status": "active", "in_round": False}
        bad = {**old, "lag": 4}
        self.assertTrue(any("Аттестация" in x for x in bot.notify_changes(old, bad)))
        self.assertTrue(any("снова свежая" in x for x in bot.notify_changes(bad, old)))

    def test_bad_api_is_not_described_as_healthy(self):
        state = {"synced": False, "forger": None, "lag": None, "in_round": False}
        self.assertIn("не синхронизирован", bot.advice(state))

    def test_state_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(bot, "STATE_DIR", __import__("pathlib").Path(folder)):
                path = bot.STATE_DIR / "state.json"
                bot.save_json(path, {"synced": True})
                self.assertEqual(bot.safe_json(path), {"synced": True})

    def test_report_no_secrets(self):
        state = dict.fromkeys(("name", "synced", "height", "target", "forger",
            "status", "rank", "weight", "voters", "round", "attestation",
            "lag", "in_round", "position", "blocks", "version"), "—")
        self.assertNotIn("BOT_TOKEN", bot.report_text(state))


if __name__ == "__main__":
    unittest.main()
