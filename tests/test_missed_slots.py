"""Missed-slot monitor: warnings only after corroborated chain evidence."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("BOT_TOKEN", "123456789:fake-fake-fake")
os.environ.setdefault("CHAT_ID", "1")
os.environ.setdefault("VALIDATOR_NAME", "sample")
import bot


def slot(number, validator="sample", later_height=100, hash_="hash-a"):
    return {"slot": number, "time_ms": 1797000000000,
            "validator": {"name": validator, "address": "public"},
            "next_block_identifier": {"index": later_height, "hash": hash_}}


def update(old, slots, height=110):
    now = {"missed_history": {"records": slots, "height": height}}
    changes = bot.missed_slot_changes(old, now)
    return now, changes


class MissedSlotTests(unittest.TestCase):
    def setUp(self):
        bot.LANGUAGE = "en"
        self.name_patch = patch.object(bot, "NAME", "sample")
        self.name_patch.start()
        self.addCleanup(self.name_patch.stop)

    def test_first_poll_is_baseline_and_never_replays_history(self):
        now, alerts = update({}, [slot(7), slot(9)])
        self.assertEqual(alerts, [])
        self.assertEqual(now["missed_slot_watermark"], 9)

    def test_only_confirmed_miss_alerts_once(self):
        old, _ = update({}, [slot(7)])
        first, alerts = update(old, [slot(11), slot(7)])
        self.assertEqual(alerts, [])
        second, alerts = update(first, [slot(11), slot(7)])
        self.assertEqual(len(alerts), 1)
        self.assertIn("MISSED BLOCK", alerts[0])
        third, alerts = update(second, [slot(11), slot(7)])
        self.assertEqual(alerts, [])

    def test_no_alert_if_indexer_not_sufficiently_ahead(self):
        old, _ = update({}, [])
        first, alerts = update(old, [slot(3)], height=104)
        self.assertEqual(alerts, [])
        second, alerts = update(first, [slot(3)], height=105)
        self.assertEqual(alerts, [])
        third, alerts = update(second, [slot(3)], height=106)
        self.assertEqual(len(alerts), 1)

    def test_reorg_changes_confirmation_identity(self):
        old, _ = update({}, [])
        first, _ = update(old, [slot(1, hash_="old")])
        second, alerts = update(first, [slot(1, hash_="new")])
        self.assertEqual(alerts, [])
        third, alerts = update(second, [slot(1, hash_="new")])
        self.assertEqual(len(alerts), 1)

    def test_disappeared_gap_resets_confirmation(self):
        old, _ = update({}, [])
        first, _ = update(old, [slot(1)])
        second, _ = update(first, [])
        third, alerts = update(second, [slot(1)])
        self.assertEqual(alerts, [])
        fourth, alerts = update(third, [slot(1)])
        self.assertEqual(len(alerts), 1)

    def test_indexer_offline_does_not_claim_success_or_failure(self):
        old, _ = update({}, [])
        first, _ = update(old, [slot(1)])
        offline, alerts = update(first, None)
        self.assertEqual(alerts, [])
        self.assertEqual(offline["missed_slot_candidates"], first["missed_slot_candidates"])
        resumed, alerts = update(offline, [slot(1)])
        self.assertEqual(len(alerts), 1)

    def test_other_validator_and_invalid_records_never_alert(self):
        old, _ = update({}, [])
        first, _ = update(old, [slot(3, validator="other"), {"slot": 12}])
        second, alerts = update(first, [slot(3, validator="other"), {"slot": 12}])
        self.assertEqual(alerts, [])
        self.assertEqual(second["missed_slot_watermark"], 0)

    def test_empty_indexer_data_never_uses_zero_blocks(self):
        old, _ = update({}, [])
        first, alerts = update(old, [])
        self.assertEqual(alerts, [])
        self.assertEqual(first["missed_slot_watermark"], 0)

    def test_indexer_request_uses_filter_and_network(self):
        with patch.object(bot, "INDEXER_API_BASE", "https://example/indexer/api"), patch.object(
                bot, "json_request", return_value={"block_identifier": {"index": 200}, "missed_slots": []}) as req:
            self.assertEqual(bot.indexer_missed_slots(), {"height": 200, "records": []})
            args, kwargs = req.call_args
            self.assertEqual(args[0], "https://example/indexer/api/search/missed-slots")
            self.assertEqual(args[1]["validator_identifier"], {"name": bot.NAME})
            self.assertEqual(args[1]["limit"], 100)


if __name__ == "__main__":
    unittest.main()
