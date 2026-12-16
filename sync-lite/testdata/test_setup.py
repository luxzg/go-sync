"""Synthetic guided-install checks. Never open a socket, file credential or terminal."""

import hashlib
import importlib.util
import io
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch
import warnings


SPEC = importlib.util.spec_from_file_location(
    "sync_lite_setup", Path(__file__).resolve().parents[1] / "scripts/sync_lite_setup.py"
)
setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup)

ROOT = Path("/fixture/staging")
ADMIN = SimpleNamespace(STATE=Path("/fixture/state"), ENV_FILE=Path("/fixture/config/env"))
CERT = "/fixture/tls/fullchain.pem"
KEY = "/fixture/tls/key.pem"
UI = ["yes", "yes", "", CERT, KEY, "10.1.2.3", "", "Review.Example.Test"]


class SetupTests(unittest.TestCase):
    def setUp(self):
        def mock(target, name, **kwargs):
            change = patch.object(target, name, **kwargs)
            self.addCleanup(change.stop)
            return change.start()

        self.console = mock(setup, "input", create=True)
        self.secret = mock(setup.getpass, "getpass", side_effect=AssertionError("unexpected password prompt"))
        self.output = mock(setup, "print", create=True)
        self.log = io.StringIO()
        self.output.side_effect = lambda text: print(text, file=self.log)
        self.socket = mock(setup.socket, "socket")
        self.bind = self.socket.return_value.__enter__.return_value.bind
        self.load = mock(setup.ssl, "SSLContext").return_value.load_cert_chain
        self.resolve = mock(Path, "resolve", autospec=True, side_effect=lambda path, **kwargs: path)
        self.info = mock(Path, "stat", return_value=SimpleNamespace(st_mode=stat.S_IFREG | 0o640, st_size=512))

    def guided(self, answers):
        self.console.side_effect = answers
        return setup.plan(ADMIN, ROOT, "0.7-alpha.1")

    def test_default_local_only_flow(self):
        result = self.guided(["", "", "", "y", "", "y"])
        self.assertEqual(self.console.call_args_list, [
            call("Enable the LAN-only HTTPS admin UI? [y/N]: "),
            call("Sync mode: 1) local HTTP test, 2) HTTPS, 3) configure later [1]: "),
            call("Sync port [8295]: "),
            call("Accept unencrypted HTTP for loopback testing only? [y/N]: "),
            call("Include prereleases in manual update checks? [y/N]: "),
            call("Confirm fresh installation? [y/N]: "),
        ])
        self.assertEqual(result, {
            "config": b"LISTEN_ADDR=127.0.0.1:8295\nSQLITE_PATH=/fixture/state/sync-lite.db\n",
            "start": True, "channel": "stable", "web": False,
        })
        self.bind.assert_called_once_with(("127.0.0.1", 8295))
        self.resolve.assert_not_called()
        self.load.assert_not_called()
        self.assertIn("http://localhost:8295/", self.log.getvalue())

    def test_refusal_invalid_choice_interruption_and_missing_confirmation(self):
        for answers in (["maybe"], ["", "4"], ["", "", "", ""], ["", "", "", "y", "", ""],
                        ["", "3", "", "", "no"], ["", "3", "", "bad"], [EOFError], [KeyboardInterrupt]):
            with self.subTest(answers=answers), self.assertRaises(ValueError):
                self.guided(answers)

    def test_summary_from_verified_candidate(self):
        self.console.side_effect = ["", "3", "", "", "y"]
        setup.plan(ADMIN, ROOT, {"version": "0.7", "digest": "fixture-metadata"})
        self.assertIn("Fresh sync-lite 0.7 installation", self.log.getvalue())
        self.assertNotIn("fixture-metadata", self.log.getvalue())

    def test_deferred_install_keeps_safe_bind_and_prints_next_steps(self):
        result = self.guided(["", "3", "", "", "yes"])
        self.assertFalse(result["start"])
        self.assertFalse(result["web"])
        self.assertIn(b"LISTEN_ADDR=127.0.0.1:8295\n", result["config"])
        self.assertIn(str(ADMIN.ENV_FILE), self.log.getvalue())
        self.assertIn("systemctl enable --now sync-lite", self.log.getvalue())
        self.socket.assert_not_called()
        self.load.assert_not_called()

    def test_https_without_admin(self):
        result = self.guided(["no", "2", "9443", CERT, KEY, "yes", "yes"])
        self.assertEqual(result, {
            "config": (f"LISTEN_ADDR=:9443\nSQLITE_PATH=/fixture/state/sync-lite.db\n"
                       f"TLS_CERT_FILE={CERT}\nTLS_KEY_FILE={KEY}\n").encode(),
            "start": True, "channel": "testing", "web": False,
        })
        self.bind.assert_called_once_with(("0.0.0.0", 9443))
        self.assertEqual(self.load.call_args.args, (CERT, KEY))
        with self.assertRaises(ValueError):
            self.load.call_args.kwargs["password"]()

    def test_admin_requires_manual_approval_enablement_and_separate_web_opt_in(self):
        for choice, web in (("", False), ("yes", True)):
            with self.subTest(web=web), patch.object(setup, "_password_hash", return_value="fixture"):
                result = self.guided(["yes", choice, *UI[2:], "", "y"])
                self.assertEqual(result["web"], web)
                self.assertEqual(result["channel"], "stable")
                self.assertTrue(result["start"])
                self.assertIn(b"ADMIN_UI=1\n", result["config"])
                self.assertIn(f"ADMIN_WEB_UPDATES={int(web)}\n".encode(), result["config"])
                self.assertIn(b"CHAIN_ADMIN_ADDR=10.1.2.3:8296\n", result["config"])
                self.assertIn(b"CHAIN_ADMIN_HOST=review.example.test\n", result["config"])
                self.assertNotIn(b"CHAIN_REVIEW", result["config"])
                self.assertIn("Chain approval is off", self.log.getvalue())
                self.bind.assert_called_with(("10.1.2.3", 8296))

    def test_password_matches_go_hash_format_and_never_appears_in_summary(self):
        password = "\u00e9" * 20
        self.secret.side_effect = [password, password]
        salt = bytes(range(16))
        with patch.object(setup.secrets, "token_bytes", return_value=salt) as random_bytes:
            result = self.guided([*UI, "yes", "yes"])
        random_bytes.assert_called_once_with(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000, dklen=32)
        encoded = f"pbkdf2-sha256.600000.{salt.hex()}.{digest.hex()}"
        self.assertIn(f"CHAIN_ADMIN_PASSWORD_HASH={encoded}\n".encode(), result["config"])
        self.assertNotIn(password.encode(), result["config"])
        self.assertNotIn(encoded, self.log.getvalue())
        self.assertNotIn(password, self.log.getvalue())

    def test_invalid_password_or_echoing_terminal_refused(self):
        for prompts in (["x" * 19], ["x" * 20 + "\x7f"], ["\u00e9" * 513], ["x" * 20, "y" * 20]):
            self.secret.side_effect = prompts
            with self.assertRaises(ValueError):
                self.guided(UI)

        def echo_warning(prompt):
            warnings.warn("cannot hide input", setup.getpass.GetPassWarning)
            self.fail("echoing fallback must not execute")

        self.secret.side_effect = echo_warning
        with self.assertRaises(ValueError):
            self.guided(UI)

    def test_admin_listener_constraints(self):
        for position, invalid in (
            (5, ["127.0.0.1", "169.254.1.1", "172.32.0.1", "0.0.0.0", "::1", "192.0.2.1"]),
            (6, ["8295", "443", "99999"]),
            (7, ["", "a..b", "review.example.", "host:8296", "a\nb", "10.1.2.3", "-host", "a" * 64]),
        ):
            for value in invalid:
                answers = UI.copy()
                answers[position] = value
                with self.subTest(position=position, value=value), self.assertRaises(ValueError):
                    self.guided(answers)

    def test_invalid_or_unavailable_sync_port(self):
        for port in ("0", "1023", "65536", "1234\nADMIN_UI=1", "+1234"):
            with self.subTest(port=port), self.assertRaises(ValueError):
                self.guided(["", "1", port])
        self.bind.side_effect = OSError("address in use")
        with self.assertRaisesRegex(ValueError, "Cannot bind"):
            self.guided(["", "1", "", "yes"])

    def test_unsafe_tls_files_and_unusable_pairs(self):
        for value in ("relative.pem", CERT + "\nADMIN_UI=1", "/fixture/../key", "/tmp/key",
                      "/fixture/staging/key", "/home/key", "/root/key", "/fixture/key\\"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.guided(["", "2", "", CERT, value])
        for mode, size in ((stat.S_IFIFO | 0o600, 1), (stat.S_IFREG, 1), (stat.S_IFREG | 0o600, 0)):
            self.info.return_value = SimpleNamespace(st_mode=mode, st_size=size)
            with self.assertRaises(ValueError):
                self.guided(["", "2", "", CERT])
        self.resolve.side_effect = FileNotFoundError()
        with self.assertRaises(ValueError):
            self.guided(["", "2", "", CERT])
        self.load.assert_not_called()

    def test_certificate_pair_failure_stops_before_prompting_for_password(self):
        self.load.side_effect = setup.ssl.SSLError("synthetic mismatch")
        with self.assertRaisesRegex(ValueError, "matching private key"):
            self.guided(UI)

    def test_inaccessible_symlink_target_rejected(self):
        self.resolve.side_effect = lambda path, **kwargs: Path("/tmp/fixture")
        with self.assertRaisesRegex(ValueError, "persistent TLS path"):
            self.guided(["", "2", "", CERT])
        self.load.assert_not_called()
