import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ENV = {"BOT_TOKEN": "123456789:abcdefghijklmnopqrstuvwxyz",
       "CHAT_ID": "123456789", "VALIDATOR_NAME": "example", "LANGUAGE": "ru"}
with patch.dict(os.environ, ENV):
    import bot


class BotTests(unittest.TestCase):
    def setUp(self):
        bot.LANGUAGE = "ru"

    def state(self):
        return {"name": "example", "synced": True, "height": 1, "target": 1,
                "forger": None, "status": "active", "rank": 12, "seated": True,
                "weight": "100", "voters": 3, "round": 10, "attestation": 10,
                "version": "v1", "lag": 0, "in_round": False,
                "position": "—", "blocks": 0}

    def test_unknown_validator_not_reported_healthy(self):
        with patch.object(bot, "api", side_effect=[
                {"sync_status": {"synced": True}},
                {"validator": {}}, {"round": 10, "validators": []}]):
            with self.assertRaisesRegex(ValueError, "Validator not found"):
                bot.collect()

    def test_weight(self):
        self.assertEqual(bot.weight("1000000000000000000"), "1")
        self.assertEqual(bot.weight("0"), "0")
        self.assertEqual(bot.weight("1000000000000000000000"), "1000")

    def test_change_only_alerts(self):
        good = self.state()
        bad = {**good, "lag": 4}
        self.assertEqual(bot.notify_changes(good, good), [])
        for language in ("ru", "en"):
            bot.LANGUAGE = language
            self.assertTrue(bot.notify_changes(good, bad))
            self.assertTrue(bot.notify_changes(bad, good))

    def test_language_status(self):
        bot.LANGUAGE = "ru"
        self.assertIn("СОСТОЯНИЕ", bot.status_text(self.state()))
        bot.LANGUAGE = "en"
        self.assertIn("STATUS", bot.status_text(self.state()))
        self.assertIn("Vote weight", bot.status_text(self.state()))

    def test_buttons_two_languages(self):
        bot.LANGUAGE = "en"
        self.assertIn("Check now", str(bot.keyboard()))
        bot.LANGUAGE = "ru"
        self.assertIn("Проверить сейчас", str(bot.keyboard()))

    def test_switch_language_persists(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(bot, "STATE_DIR", Path(folder)), patch.object(bot, "send"):
                bot.handle("/language")
                self.assertEqual(bot.LANGUAGE, "en")
                self.assertEqual(bot.safe_json(Path(folder) / "language.json")["language"], "en")

    def test_report_does_not_embed_token(self):
        self.assertNotIn(bot.TOKEN, bot.report_text(self.state()))

    def test_forger_not_configured(self):
        with patch.object(bot, "FORGER_PEER_IP", ""):
            self.assertIsNone(bot.forger_link())


if __name__ == "__main__":
    unittest.main()
