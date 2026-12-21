"""Regression tests for Claude independent audit 9f4b925."""
import os
import unittest
import urllib.error
from unittest.mock import patch

os.environ.setdefault("BOT_TOKEN", "123456789:abcdefghijklmnopqrstuvwxyz")
os.environ.setdefault("CHAT_ID", "123456789")
os.environ.setdefault("VALIDATOR_NAME", "example")
import bot


def sample(round_number, attestation, seated=True, rank=8, blocks=0, target=100):
    net = {"sync_status": {"synced": True, "current_index": 100},
           "current_block_identifier": {"index": 100}}
    if target is not None:
        net["sync_status"]["target_index"] = target
    validator = {"name": "example", "status": "active",
                 "ranking": {"rank": rank, "seated": seated}}
    if attestation is not None:
        validator["attestation"] = {"round": attestation}
    roster = {"round": round_number, "validators": (
        [{"name": "example", "forging_position": 7, "blocks_produced": blocks}]
        if seated else [])}
    with patch.object(bot, "api", side_effect=[net, {"validator": validator}, roster]):
        return bot.collect()


class AuditRegressions(unittest.TestCase):
    def setUp(self):
        bot.LANGUAGE = "en"
        indexer = patch.object(bot, "indexer_missed_slots", return_value=None)
        indexer.start()
        self.addCleanup(indexer.stop)

    def test_c1_stopped_forger_missing_attestation_two_checks(self):
        old = sample(50, 50)
        first = sample(52, None)
        self.assertNotIn("No action needed", bot.advice(first))
        self.assertIn("No current attestation", bot.advice(first))
        alerts1 = bot.notify_changes(old, first)
        self.assertFalse(any("no current attestation in two" in x for x in alerts1))
        second = sample(53, None)
        alerts2 = bot.notify_changes(first, second)
        self.assertTrue(any("no current attestation in two" in x for x in alerts2))
        third = sample(60, None)
        self.assertFalse(any("no current attestation in two" in x
                             for x in bot.notify_changes(second, third)))
        recovered = sample(61, 61)
        self.assertTrue(any("fresh again" in x for x in bot.notify_changes(third, recovered)))

    def test_h1_no_peer_target_is_unknown(self):
        s = sample(50, 50, target=None)
        self.assertIsNone(s["synced"])
        self.assertIn("unknown", bot.status_text(s))

    def test_h2_distinguishes_local_connection_and_validator(self):
        with patch.object(bot, "PUBLIC_MODE", False):
            self.assertEqual(bot.classify_error(
                urllib.error.URLError(ConnectionRefusedError())), "relay_unreachable")
            self.assertEqual(bot.classify_error(
                ValueError("Validator not found in API response")), "validator_missing")
            self.assertEqual(bot.classify_error(RuntimeError("nope")), "check_failed")

    def test_m1_seated_not_promised_block(self):
        s = sample(50, 50)
        self.assertNotIn("assigned", bot.advice(s).lower())
        self.assertNotIn("will sign", bot.status_text(s).lower())
        unseated = sample(50, None, seated=False)
        self.assertIn("no seat", bot.advice(unseated))

    def test_n1_round_transition_does_not_assume_missed_block(self):
        old = sample(50, 50, blocks=0)
        nxt = sample(51, 51, blocks=0)
        found = bot.notify_changes(old, nxt)
        self.assertFalse(any("Possible missed block" in m for m in found))
        old["blocks_known"] = False
        self.assertFalse(any("Possible missed block" in m
                             for m in bot.notify_changes(old, sample(51, 51))))

    def test_n1_late_slot_does_not_false_alarm(self):
        old = sample(100, 100, blocks=0)
        old["position"] = 52
        new = sample(101, 101, blocks=0)
        alerts = bot.notify_changes(old, new)
        self.assertFalse(any("Possible missed block" in m for m in alerts))

    def test_n2_unknown_sync_two_polls_and_recovery(self):
        old = sample(100, 100)
        first = {**sample(101, 101), "synced": None}
        self.assertFalse(any("unknown" in m.lower()
                             for m in bot.notify_changes(old, first)))
        second = {**sample(102, 102), "synced": None}
        self.assertTrue(any("unknown" in m.lower()
                            for m in bot.notify_changes(first, second)))
        third = {**sample(103, 103), "synced": None}
        self.assertFalse(any("unknown" in m.lower()
                             for m in bot.notify_changes(second, third)))
        fourth = sample(104, 104)
        self.assertFalse(any("synchronized again" in m
                             for m in bot.notify_changes(third, fourth)))
        fifth = sample(105, 105)
        self.assertTrue(any("synchronized again" in m
                            for m in bot.notify_changes(fourth, fifth)))

    def test_n3_interactive_error_uses_classifier(self):
        import urllib.error
        with patch.object(bot, "PUBLIC_MODE", False), \
             patch.object(bot, "collect", side_effect=urllib.error.URLError("down")), \
             patch.object(bot, "send") as send:
            bot.handle("/status")
            send.assert_called_once_with(bot.tr("relay_unreachable"))

    def test_m3_public_mode_never_claims_private_relay(self):
        s = sample(50, 50)
        with patch.object(bot, "PUBLIC_MODE", True):
            self.assertIn("Public network:", bot.status_text(s))
            old = {**s, "synced": False, "stable_synced": False,
                   "sync_candidate_count": 2}
            first = {**s}
            bot.notify_changes(old, first)
            second = {**s}
            alerts = bot.notify_changes(first, second)
            self.assertTrue(any("Public API" in x for x in alerts))
            self.assertFalse(any("Relay/API" in x for x in alerts))

    def test_m4_installer_rejects_bad_name_without_creating_env(self):
        import shutil
        import subprocess
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copyfile("setup.sh", root / "setup.sh")
            fakebin = root / "bin"
            fakebin.mkdir()
            docker = fakebin / "docker"
            docker.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            docker.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(fakebin) + os.pathsep + env.get("PATH", "")
            input_text = "123456789:abcdefghijklmnopqrstuvwxyz\nM\n11111111\nINVALID-2\n"
            run = subprocess.run(["bash", "setup.sh"], input=input_text,
                                 capture_output=True, text=True, cwd=root, env=env, timeout=15)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("Invalid validator identifier", run.stdout)
            self.assertFalse((root / ".env").exists())

    def test_m4_installer_accepts_valid_name_and_private_env(self):
        import shutil
        import subprocess
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copyfile("setup.sh", root / "setup.sh")
            fakebin = root / "bin"
            fakebin.mkdir()
            docker = fakebin / "docker"
            docker.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            docker.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = str(fakebin) + os.pathsep + env.get("PATH", "")
            input_text = "123456789:abcdefghijklmnopqrstuvwxyz\nM\n11111111\nexample\nen\n2\n"
            run = subprocess.run(["bash", "setup.sh"], input=input_text,
                                 capture_output=True, text=True, cwd=root, env=env, timeout=15)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("VALIDATOR_NAME=example", (root / ".env").read_text(encoding="utf-8"))
            self.assertIn("LANGUAGE=en", (root / ".env").read_text(encoding="utf-8"))
            self.assertEqual((root / ".env").stat().st_mode & 0o777, 0o600)

    def test_m4_install_validation_rejects_invalid_validator_names(self):
        from pathlib import Path
        setup = Path("setup.sh").read_text(encoding="utf-8")
        self.assertIn("^[a-z]{1,20}$", setup)
        self.assertIn("tice1|ice1", setup)

    def test_l3_blocks_button_shows_rank(self):
        self.assertIn("Rank:", bot.blocks_text(sample(50, 50)))

    def test_l5_same_host_forger_is_documented(self):
        from pathlib import Path
        text = Path("docs/FORGER.md").read_text(encoding="utf-8")
        self.assertIn("FORGER_PEER_IP=127.0.0.1", text)

    def test_l6_docker_base_is_digest_pinned(self):
        from pathlib import Path
        text = Path("Dockerfile").read_text(encoding="utf-8")
        self.assertRegex(text.splitlines()[0], r"^FROM python:3[.]12-slim@sha256:[a-f0-9]{64}$")

    def test_h1_missing_target_reports_uncertainty(self):
        s = sample(50, 50, target=None)
        self.assertIn("unknown", bot.advice(s).lower())

    def test_m5_rank_total_change_across_small_steps(self):
        old = sample(50, 50, rank=8)
        one = sample(50, 50, rank=9)
        self.assertFalse(any("Rank:" in x for x in bot.notify_changes(old, one)))
        two = sample(50, 50, rank=10)
        self.assertFalse(any("Rank:" in x for x in bot.notify_changes(one, two)))
        three = sample(50, 50, rank=11)
        self.assertFalse(any("Rank:" in x for x in bot.notify_changes(two, three)))
        four = sample(50, 50, rank=11)
        self.assertTrue(any("Rank:" in x for x in bot.notify_changes(three, four)))

    def test_m5_rank_change_requires_second_sample(self):
        old = sample(50, 50, rank=8)
        one = sample(50, 50, rank=11)
        self.assertFalse(any("Rank:" in x for x in bot.notify_changes(old, one)))
        two = sample(50, 50, rank=11)
        self.assertTrue(any("Rank:" in x for x in bot.notify_changes(one, two)))

    def test_l1_forger_link_requires_second_sample(self):
        old = sample(50, 50)
        old["forger"] = True
        one = {**old, "forger": False}
        self.assertFalse(any("Forger connection" in x
                             for x in bot.notify_changes(old, one)))
        two = {**one, "forger": False}
        self.assertTrue(any("Forger connection" in x
                            for x in bot.notify_changes(one, two)))

    def test_l1_single_sync_change_no_alert(self):
        old = sample(50, 50)
        first = {**old, "synced": False}
        self.assertFalse(any("synchron" in x.lower() and "lost" in x.lower()
                             for x in bot.notify_changes(old, first)))
        second = {**first, "synced": False}
        self.assertTrue(any("lost synchronization" in x
                            for x in bot.notify_changes(first, second)))


if __name__ == "__main__":
    unittest.main()
