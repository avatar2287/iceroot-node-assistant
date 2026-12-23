"""Seat Guard safety and 24-hour history regressions."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("BOT_TOKEN", "123456789:abcdefghijklmnopqrstuvwxyz")
os.environ.setdefault("CHAT_ID", "123456789")
os.environ.setdefault("VALIDATOR_NAME", "example")
import bot
import seat_guard as sg

UNIT = 10**18


def directory(boundary=500 * UNIT):
    return {"validators": [
        {"name": "validator", "ranking": {
            "rank": i, "vote_weight": str(boundary + (53 - i) * UNIT)}}
        for i in range(1, 54)
    ]}


class SeatGuardTests(unittest.TestCase):
    def setUp(self):
        bot.LANGUAGE = "en"

    def test_rank_53_verified_from_complete_list(self):
        self.assertEqual(sg.cutoff_from_directory(directory()), 500 * UNIT)

    def test_no_cutoff_from_missing_pages_or_incomplete_data(self):
        self.assertIsNone(sg.cutoff_from_directory({"validators": directory()["validators"][:20]}))
        self.assertIsNone(sg.cutoff_from_directory({"validators": []}))
        self.assertIsNone(sg.cutoff_from_directory({"unexpected": []}))
        broken = directory()
        broken["validators"][52]["ranking"]["vote_weight"] = "invalid"
        self.assertIsNone(sg.cutoff_from_directory(broken))

    def test_duplicate_conflicting_rank_is_rejected(self):
        data = directory()
        data["validators"].append({"ranking": {"rank": 53, "vote_weight": "10"}})
        self.assertIsNone(sg.cutoff_from_directory(data))

    def test_buffer_is_exact_not_float(self):
        state = sg.summary(16, 850 * UNIT + 1, 550 * UNIT, [], 1000000)
        self.assertEqual(state["margin"], 300 * UNIT + 1)
        self.assertIn("300.000000000000000001", sg.message(state))

    def test_24h_not_fabricated_on_first_sample(self):
        now = 3 * sg.DAY
        history = sg.keep_history([], 800 * UNIT, now)
        result = sg.summary(16, 800 * UNIT, 500 * UNIT, history, now)
        self.assertIsNone(result["trend_24h"])
        self.assertIn("not enough history", sg.message(result))

    def test_24h_uses_actual_historical_sample(self):
        now = 3 * sg.DAY
        history = [{"ts": now - sg.DAY - 10, "own": 850 * UNIT}]
        result = sg.summary(16, 810 * UNIT, 500 * UNIT, history, now)
        self.assertEqual(result["trend_24h"], -40 * UNIT)
        self.assertIn("-40 tROOT", sg.message(result))

    def test_does_not_claim_seat_lost_based_only_on_margin(self):
        data = sg.summary(54, 490 * UNIT, 500 * UNIT, [], 1000000)
        self.assertIn("Vote deficit", sg.message(data))
        self.assertIn("does not guarantee", sg.message(data))

    def test_unverifiable_directory_is_silent(self):
        state = {"rank": 16, "weight_base": str(800 * UNIT)}
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(bot, "STATE_DIR", Path(folder)), \
                 patch.object(bot, "api", return_value={"validators": []}):
                out, alert = bot.seat_guard_update(state, force=True)
                self.assertIsNone(out)
                self.assertIsNone(alert)
                self.assertFalse(bot.safe_json(Path(folder) / "seat_history.json")["cutoff_verified"])

    def test_crossing_boundary_needs_two_confirmations(self):
        state = {"rank": 53, "weight_base": str(510 * UNIT)}
        now = 1000000
        values = [500, 520, 520]
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(bot, "STATE_DIR", Path(folder)), \
                 patch.object(bot.time, "time", return_value=now), \
                 patch.object(bot, "api", side_effect=[
                     directory(values[0] * UNIT),
                     directory(values[1] * UNIT),
                     directory(values[2] * UNIT)]):
                _, a0 = bot.seat_guard_update(state, force=True)
                _, a1 = bot.seat_guard_update(state, force=True)
                _, a2 = bot.seat_guard_update(state, force=True)
                self.assertIsNone(a0)
                self.assertIsNone(a1)
                self.assertIn("Seat Guard", a2)


if __name__ == "__main__":
    unittest.main()
