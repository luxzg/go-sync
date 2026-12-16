"""Maintenance state machine: offline, unprivileged, synthetic inputs only."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_sync_lite_admin import admin, maintenance as m


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        for obj, name, value in (
            (m, "HOME", home), (m, "STATE", home / "state.json"),
            (m, "KEY", home / "pub"), (m, "LOCK", home / "lock"),
            (m, "ADMIN", home / "helper"), (admin, "BIN", home / "bin"),
            (admin, "UNIT", home / "unit"), (admin, "ENV_FILE", home / "cfg"),
            (admin, "check_update_layout", Mock()), (admin, "running_pid", Mock(return_value="101")),
            (m, "probe", Mock(return_value="0.7-alpha.1")), (m, "ready", Mock()),
        ):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        for path in (m.KEY, admin.UNIT, admin.ENV_FILE, admin.BIN, m.ADMIN):
            path.write_bytes(b"fixture")
        self.item = dict(version="0.7", notes="notes", sha256="a"*64, digest="b"*64)
        self.receipt = dict(version="0.7-alpha.1", digest="c"*64, helper=m.digest(m.ADMIN),
                            binary=m.digest(admin.BIN))
        self.state = dict(channel="stable", key=m.digest(m.KEY), requests={}, receipt=self.receipt)
        m.save(self.state)

    def plan(self):
        with patch.object(m.delivery, "discover", return_value=self.item):
            data = m.check(admin, self.state)
        return m.review(admin, self.state, data["candidate"]["id"])["planId"]

    def test_strict_operations_and_no_contact_status(self):
        answer = Mock()
        with patch.object(m.delivery, "discover") as discover, patch.object(m.delivery, "fetch") as fetch:
            m.dispatch(admin, {"action":"status", "fields":{}}, answer)
            self.assertEqual(answer.call_args.args[0]["running"], "0.7-alpha.1")
            for action, fields in [("check", {"url":"anything"}), ("run", {}),
                                   ("review", {"candidateId":"x"}), ("install", {})]:
                with self.assertRaises(ValueError):
                    m.dispatch(admin, {"action":action,"fields":fields}, answer)
            discover.assert_not_called()
            fetch.assert_not_called()

    def test_web_requires_live_pid_service_user_and_dual_opt_in(self):
        with patch.object(m.pwd, "getpwnam", return_value=Mock(pw_uid=999)), \
             patch.object(admin, "secure_root_path"), patch.object(m, "process_env") as env:
            env.return_value = {"ADMIN_WEB_UPDATES":"1"}
            self.assertFalse(m.peer_allowed(admin, 101, 999))
            admin.ENV_FILE.write_bytes(b'ADMIN_WEB_UPDATES=1\n')
            self.assertFalse(m.peer_allowed(admin, 102, 999))
            self.assertFalse(m.peer_allowed(admin, 101, 998))
            self.assertTrue(m.peer_allowed(admin, 101, 999))
            env.return_value = {}
            self.assertFalse(m.peer_allowed(admin, 101, 999))
            self.assertTrue(m.peer_allowed(admin, 100, 0))

    def test_stale_review_never_stops_service(self):
        with patch.object(m, "install") as install, patch.object(m.delivery, "fetch") as fetch:
            for field in ("expired", "config", "changed key", "replayed"):
                plan = self.plan()
                request = "e"*32
                if field == "expired":
                    self.state["plan"]["expires"] = 0
                elif field == "config":
                    admin.ENV_FILE.write_bytes(b"changed")
                elif field == "changed key":
                    m.KEY.write_bytes(b"changed")
                else:
                    self.state["requests"][request] = "used"
                with self.assertRaises(ValueError):
                    m.update(admin, self.state, plan, request, Mock())
                m.KEY.write_bytes(b"fixture")
            install.assert_not_called()
            fetch.assert_not_called()

    def test_changed_release_after_acknowledgement(self):
        plan = self.plan()
        with patch.object(m.delivery, "discover", return_value=dict(self.item,digest="d"*64)), \
             patch.object(m.delivery, "fetch") as fetch:
            accept = Mock()
            with self.assertRaisesRegex(ValueError, "Release changed"):
                m.update(admin, self.state, plan, "f"*32, accept)
            accept.assert_called_once()
            self.assertEqual(m.load()["job"]["phase"], "failed")
            fetch.assert_not_called()

    def test_detached_install_and_lost_ack_do_not_allow_retry(self):
        plan = self.plan()
        def install(_, state, item, root):
            self.assertEqual(m.load()["job"]["phase"], "downloading")
            state["pending"] = item
            m.complete(state)
        with patch.object(m.delivery, "discover", return_value=self.item), \
             patch.object(m.delivery, "fetch") as fetch, patch.object(m.delivery, "unpack"), \
             patch.object(m, "install", side_effect=install):
            m.update(admin, self.state, plan, "e"*32, Mock(side_effect=BrokenPipeError))
            with self.assertRaises(ValueError):
                m.update(admin, self.state, plan, "e"*32, Mock())
            fetch.assert_called_once()
            self.assertEqual(m.load()["job"]["phase"], "succeeded")

    def test_recover_requires_a_matching_build_no_restore(self):
        m.begin(self.state, "0.7", "a"*32)
        m.phase(self.state, "restarting", "Restarting")
        m.failure(self.state)
        self.assertTrue(m.active(m.load()))
        m.ADMIN.write_bytes(b"mismatch")
        with self.assertRaises(ValueError):
            m.recover(admin, self.state)
        m.ADMIN.write_bytes(b"fixture")
        m.recover(admin, self.state)
        self.assertEqual(m.load()["job"]["phase"], "canceled")
        m.ready.assert_called_once_with(admin, self.receipt)

    def test_writer_lock(self):
        with m.lock(), self.assertRaises(BlockingIOError), m.lock():
            self.fail("Concurrent writer admitted")

    def test_enrollment_only_after_consent_never_replaces_trust(self):
        key = m.HOME / "trusted" / "release.pub"
        with patch.object(m, "KEY", key), patch.object(admin, "secure_root_path"):
            m.trust(admin, b"one")
            self.assertFalse(key.parent.exists())
            m.trust(admin, b"one", enroll=True)
            inode = key.stat().st_ino
            m.trust(admin, b"one", enroll=True)
            self.assertEqual(key.stat().st_ino, inode)
            with self.assertRaises(ValueError):
                m.trust(admin, b"two", enroll=True)
            self.assertEqual(key.read_bytes(), b"one")

    def test_setup_requires_unambiguous_tag_and_key(self):
        for args in ([], ["--release-tag", "v0.7"], ["--release-tag", "v0.7"]*2,
                     ["--release-tag", "v0.7", "--installer-key", "relative"]):
            with self.assertRaises(ValueError):
                m.verify_launcher(admin, args, m.HOME / "install.pyz")
