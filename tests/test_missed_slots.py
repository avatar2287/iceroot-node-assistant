"""V5 regressions: one incident rather than a Telegram message per missed block."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("BOT_TOKEN", "123456789:fake-fake-fake")
os.environ.setdefault("CHAT_ID", "1")
os.environ.setdefault("VALIDATOR_NAME", "sample")
import bot


def slot(number, validator="sample", later_height=100, hash_="hash-a", address="tice1abc"):
    return {"slot": number, "time_ms": 1797000000000 + number * 8000,
            "validator": {"name": validator, "address": address},
            "next_block_identifier": {"index": later_height, "hash": hash_}}


def update(old, slots, height=250, finalized=200, rnd=100, lag=0, status="active"):
    now = {"missed_history": None if slots is None else
           {"records": slots, "height": height},
           "finalized_height": finalized, "round": rnd,
           "lag": lag, "missed_monitor": status}
    messages = bot.missed_slot_changes(old, now)
    return now, messages


class MissedSlotTests(unittest.TestCase):
    def setUp(self):
        bot.LANGUAGE = "en"
        self.patches = [patch.object(bot, "NAME", "sample"),
                        patch.object(bot, "INDEXER_API_BASE", "https://example/indexer/api")]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def test_baseline_does_not_report_history(self):
        now, msgs = update({}, [slot(7), slot(9)])
        self.assertEqual(msgs, [])
        self.assertEqual(now["missed_slot_baseline"], 9)

    def test_one_miss_once_only(self):
        old, _ = update({}, [])
        first, msgs = update(old, [slot(11)])
        self.assertEqual(msgs, [])
        second, msgs = update(first, [slot(11)])
        self.assertEqual(len(msgs), 1)
        self.assertIn("MISSED BLOCKS", msgs[0])
        third, msgs = update(second, [slot(11)])
        self.assertEqual(msgs, [])
        self.assertIn("11", third["missed_slot_alerted"])

    def test_finalized_height_required(self):
        old, _ = update({}, [])
        first, msgs = update(old, [slot(3)], finalized=99)
        self.assertEqual(msgs, [])
        second, msgs = update(first, [slot(3)], finalized=99)
        self.assertEqual(msgs, [])
        third, msgs = update(second, [slot(3)], finalized=100)
        self.assertEqual(len(msgs), 1)

    def test_reorg_resets_confirmation(self):
        old, _ = update({}, [])
        first, _ = update(old, [slot(1, hash_="old")])
        second, msgs = update(first, [slot(1, hash_="new")])
        self.assertEqual(msgs, [])
        third, msgs = update(second, [slot(1, hash_="new")])
        self.assertEqual(len(msgs), 1)

    def test_disappeared_candidate_resets(self):
        old, _ = update({}, [])
        first, _ = update(old, [slot(1)])
        second, _ = update(first, [])
        third, msgs = update(second, [slot(1)])
        self.assertEqual(msgs, [])
        fourth, msgs = update(third, [slot(1)])
        self.assertEqual(len(msgs), 1)

    def test_unavailable_preserves_candidates_and_degraded_after_30_minutes(self):
        old, _ = update({}, [])
        first, _ = update(old, [slot(1)])
        with patch.object(bot.time, "time", return_value=1000):
            offline, msgs = update(first, None, status="unavailable")
            self.assertEqual(msgs, [])
        with patch.object(bot.time, "time", return_value=2801):
            offline2, msgs = update(offline, None, status="unavailable")
            self.assertEqual(len(msgs), 1)
            self.assertIn("UNAVAILABLE", msgs[0])
        self.assertEqual(offline2["missed_slot_candidates"], first["missed_slot_candidates"])
        with patch.object(bot.time, "time", return_value=2860):
            resumed, msgs = update(offline2, [slot(1)])
        self.assertEqual(len(msgs), 2)  # monitoring restored + confirmed miss

    def test_previous_miss_not_lost_after_newer_confirmed(self):
        old, _ = update({}, [])
        first, _ = update(old, [slot(4, hash_="a"), slot(5, hash_="old")])
        second, msgs = update(first, [slot(4, hash_="changed"), slot(5, hash_="old")])
        self.assertEqual(len(msgs), 1)
        self.assertNotIn("4", second["missed_slot_alerted"])
        third, msgs = update(second, [slot(4, hash_="changed"), slot(5, hash_="old")])
        self.assertEqual(msgs, [])  # incident open, no more alerts yet
        self.assertIn("4", third["missed_slot_alerted"])

    def test_26_misses_same_incident_one_initial_message(self):
        old, _ = update({}, [])
        for k in range(1, 27):
            first, _ = update(old, [slot(k)], rnd=100+k)
            second, msgs = update(first, [slot(k)], rnd=100+k)
            if k == 1:
                self.assertEqual(len(msgs), 1)
            else:
                self.assertEqual(msgs, [])
            old = second
        self.assertEqual(old["missed_incident"]["total"], 26)

    def test_17_misses_one_batch_one_alert(self):
        old, _ = update({}, [])
        batch = [slot(n) for n in range(1, 18)]
        first, msgs = update(old, batch)
        self.assertEqual(msgs, [])
        second, msgs = update(first, batch)
        self.assertEqual(len(msgs), 1)
        self.assertIn("17", msgs[0])

    def test_hourly_summary_once(self):
        old, _ = update({}, [])
        with patch.object(bot.time, "time", return_value=1000):
            first, _ = update(old, [slot(1)])
            second, msgs = update(first, [slot(1)])
        self.assertEqual(len(msgs), 1)
        with patch.object(bot.time, "time", return_value=1200):
            third, msgs = update(second, [slot(1), slot(2)])
            fourth, msgs = update(third, [slot(1), slot(2)])
        self.assertEqual(msgs, [])
        with patch.object(bot.time, "time", return_value=4700):
            fifth, msgs = update(fourth, [slot(1), slot(2)], rnd=101)
        self.assertEqual(len(msgs), 1)
        self.assertIn("MISSES CONTINUE", msgs[0])
        sixth, msgs = update(fifth, [slot(1), slot(2)], rnd=101)
        self.assertEqual(msgs, [])

    def test_recovery_after_three_healthy_rounds(self):
        old, _ = update({}, [])
        first, _ = update(old, [slot(1)], rnd=100)
        second, msgs = update(first, [slot(1)], rnd=100)
        third, msgs = update(second, [slot(1)], rnd=103, lag=0)
        self.assertEqual(len(msgs), 1)
        self.assertIn("recovered", msgs[0])
        fourth, msgs = update(third, [slot(1)], rnd=104, lag=0)
        self.assertEqual(msgs, [])

    def test_validator_address_matching(self):
        with patch.object(bot, "NAME", "tice1abc"):
            old, _ = update({}, [])
            first, _ = update(old, [slot(3, validator="else", address="tice1abc")])
            second, msgs = update(first, [slot(3, validator="else", address="tice1abc")])
        self.assertEqual(len(msgs), 1)

    def test_indexer_request_address_and_pages(self):
        pages = [
            {"block_identifier": {"index": 200}, "missed_slots": [slot(3)],
             "next_offset": 1},
            {"block_identifier": {"index": 200}, "missed_slots": [slot(2)],
             "next_offset": None},
        ]
        with patch.object(bot, "NAME", "tice1abc"), patch.object(
                bot, "json_request", side_effect=pages) as req:
            result = bot.indexer_missed_slots()
        self.assertEqual(len(result["records"]), 2)
        args, _ = req.call_args_list[0]
        self.assertEqual(args[1]["validator_identifier"], {"address": "tice1abc"})
        args, _ = req.call_args_list[1]
        self.assertEqual(args[1]["offset"], 1)
        self.assertEqual(args[1]["max_block"], 200)

    def test_indexer_malformed_response_is_error_not_empty(self):
        with patch.object(bot, "json_request", return_value={"oops": 1}):
            with self.assertRaises(ValueError):
                bot.indexer_missed_slots()


if __name__ == "__main__":
    unittest.main()
