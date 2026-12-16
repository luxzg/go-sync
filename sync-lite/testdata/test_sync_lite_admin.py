"""Exercise the operator helper without root, a network, or a live service."""

import importlib.util
import sys
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "sync_lite_admin", Path(__file__).resolve().parent.parent / "scripts/sync-lite-admin.py"
)
admin = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(admin)
with patch.object(sys, "path", [str(Path(SPEC.origin).parent), *sys.path]):
    import sync_lite_maintenance as maintenance
UNIT_BYTES = (Path(__file__).resolve().parents[1] / "deploy/sync-lite.service.example").read_bytes()


def stopped_fixture(root, state, wal):
    # Copy a frozen test connection before closing it. The main file alone
    # lacks even the table when the committed transaction is in the WAL.
    source = root / "sync-lite.db"
    conn = sqlite3.connect(source)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
        conn.execute("CREATE TABLE sync_entities (id INTEGER PRIMARY KEY)")
        conn.execute("INSERT INTO sync_entities VALUES (17)")
        conn.commit()
        if wal:
            for path in root.glob("sync-lite.db*"):
                shutil.copy2(path, state / path.name)
    finally:
        conn.close()
    if not wal:
        shutil.copy2(source, state / source.name)


class AdminTests(unittest.TestCase):
    def test_unsigned_legacy_target_never_staged(self):
        state = {"channel": "stable", "candidate": {"id": "stale"}}
        with (patch.object(maintenance, "check_installation", return_value="0.7"),
              patch.object(maintenance, "save"),
              patch.object(maintenance.delivery, "discover", side_effect=maintenance.delivery.NoSignedRelease),
              patch.object(maintenance.delivery, "fetch") as fetch):
            with self.assertRaises(maintenance.delivery.NoSignedRelease):
                maintenance.check(admin, state, "v0.6.1")
            self.assertNotIn("candidate", state)
            fetch.assert_not_called()

    def test_update_refuses_unbacked_database_paths(self):
        db = Path("/var/lib/sync-lite/sync-lite.db")
        admin.check_database_paths(b'SQLITE_PATH="/var/lib/sync-lite/sync-lite.db"', b"SQLITE_PATH=./sync-lite.db\0", db)
        admin.check_database_paths(b"# use default", b"OTHER=value\0", db)
        for config, env in ((b"SQLITE_PATH=/other/live.db", b""), (b"", b"SQLITE_PATH=/other/live.db\0"),
                            (b"SQLITE_PATH=\\\n/other/live.db", b""), (b"SQLITE_PATH=\nSQLITE_PATH=", b"")):
            with self.subTest(config=config, env=env), self.assertRaises(ValueError):
                admin.check_database_paths(config, env, db)

    def test_guarded_update_only_publishes_verified_stopped_backups(self):
        for failure in (None, "clean", "guard ignored", "stop error", "stop", "pid", "copy", "restart",
                        "guard lost", "missing wal", "changed wal", "changed source", "corrupt", "no schema",
                        "flush", "cleanup"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                state, config, binary, backups = (root / name for name in ("state", "config", "binary", "backups"))
                runtime = root / "system"
                runtime.mkdir()
                guard = runtime / (admin.SERVICE + ".d") / "sync-lite-admin.conf"
                state.mkdir()
                config.mkdir()
                stopped_fixture(root, state, failure != "clean")
                if failure == "corrupt":
                    (state / "sync-lite.db").write_bytes(b"not a database")
                elif failure == "no schema":
                    (state / "sync-lite.db-wal").unlink()
                    (state / "sync-lite.db-shm").unlink()
                original = {p.name: p.read_bytes() for p in state.iterdir()}
                (config / "sync-lite.env").write_bytes(b"config")
                binary.write_bytes(b"old binary")
                actions = []
                properties = {"ActiveState": "active", "MainPID": "42", "DropInPaths": "",
                              "NeedDaemonReload": "no", "LoadState": "loaded"}

                def replace(_):
                    self.assertTrue(guard.exists())
                    self.assertEqual(properties["DropInPaths"], str(guard))
                    actions.append("replace")

                def command(*args, **kwargs):
                    name = args[0]
                    if name == "du":
                        return "1\tstate\n1\tconfig\n1\tbinary\n"
                    if name == "systemctl":
                        actions.append(args[1])
                        if args[1] == "daemon-reload":
                            if guard.exists():
                                directive = guard.read_text().splitlines()
                                self.assertEqual(directive[0], "[Unit]")
                                condition = directive[1].removeprefix("ConditionPathExists=!")
                                self.assertTrue(condition.startswith(f"/proc/{os.getpid()}/fd/"))
                                self.assertTrue(Path(condition).samefile(guard))
                                if failure != "guard ignored":
                                    properties["DropInPaths"] = str(guard)
                            elif failure == "cleanup":
                                raise subprocess.CalledProcessError(1, args)
                            else:
                                properties["DropInPaths"] = ""
                        elif args[1] == "stop":
                            self.assertEqual(properties["DropInPaths"], str(guard))
                            if failure == "stop error":
                                raise subprocess.CalledProcessError(1, args)
                            if failure != "stop":
                                properties["ActiveState"] = "inactive"
                            if failure != "pid":
                                properties["MainPID"] = "0"
                        elif args[1] == "start":
                            self.assertFalse(guard.exists())
                            self.assertEqual(properties["DropInPaths"], "")
                        else:
                            self.fail(f"Unexpected systemctl command: {args[1]}")
                    elif name == "sync":
                        actions.append("flush backup")
                        if failure == "flush":
                            raise subprocess.CalledProcessError(1, args)
                    elif name == "cp":
                        self.assertEqual(properties["ActiveState"], "inactive")
                        self.assertEqual(properties["MainPID"], "0")
                        self.assertEqual(properties["DropInPaths"], str(guard))
                        actions.append("copy")
                        if failure == "copy":
                            raise subprocess.CalledProcessError(1, args)
                        source, destination = map(Path, args[-2:])
                        (shutil.copytree if source.is_dir() else shutil.copy2)(source, destination)
                        if source == state:
                            wal = destination / "sync-lite.db-wal"
                            if failure == "restart":
                                properties.update(ActiveState="active", MainPID="99")
                            elif failure == "guard lost":
                                properties["DropInPaths"] = ""
                            elif failure == "missing wal":
                                wal.unlink()
                            elif failure == "changed wal":
                                wal.write_bytes(bytes(wal.stat().st_size))
                            elif failure == "changed source":
                                (state / "sync-lite.db-wal").write_bytes(b"changed")
                    else:
                        self.fail(f"Unexpected command: {name}")

                with (patch.multiple(admin, STATE=state, CONFIG=config, BIN=binary, BACKUPS=backups,
                                     RUNTIME_UNITS=runtime),
                      patch.object(admin, "check_update_layout"), patch.object(admin, "secure_root_path"),
                      patch.object(admin, "property_value", side_effect=properties.__getitem__),
                      patch.object(admin, "run", side_effect=command),
                      patch.object(admin, "install_binary", side_effect=replace)):
                    if failure not in (None, "clean"):
                        with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                            admin.backup_and_update(root / "candidate", "0.5")
                        self.assertNotIn("start", actions)
                        if failure != "cleanup":
                            self.assertNotIn("replace", actions)
                            self.assertTrue((next(backups.iterdir()) / "INCOMPLETE").exists())
                        if failure in ("guard ignored", "stop error", "stop", "pid"):
                            self.assertNotIn("copy", actions)
                        if failure in ("copy", "restart", "guard lost"):
                            self.assertEqual(actions.count("copy"), 1)
                    else:
                        backup = admin.backup_and_update(root / "candidate", "0.5")
                        self.assertEqual(actions, ["daemon-reload", "stop", "copy", "copy", "copy",
                                                   "flush backup", "replace", "daemon-reload", "start"])
                        self.assertFalse((backup / "INCOMPLETE").exists())
                        self.assertEqual((backup / "sync-lite-previous").read_bytes(), b"old binary")
                        self.assertEqual({p.name: p.read_bytes() for p in (backup / "state").iterdir()}, original)
                        self.assertEqual({p.name: p.read_bytes() for p in state.iterdir()}, original)
                        self.assertEqual((backup / "config" / "sync-lite.env").read_bytes(), b"config")
                        conn = sqlite3.connect((backup / "state/sync-lite.db").as_uri() + "?mode=ro", uri=True)
                        try:
                            self.assertEqual(conn.execute("SELECT id FROM sync_entities").fetchall(), [(17,)])
                        finally:
                            conn.close()
                    self.assertFalse(guard.exists())
                    self.assertEqual(actions.count("daemon-reload"), 2)

    def test_guard_never_overwrites_or_removes_existing_drop_in(self):
        with tempfile.TemporaryDirectory() as temporary:
            runtime = Path(temporary)
            directory = runtime / (admin.SERVICE + ".d")
            directory.mkdir()
            existing = directory / "sync-lite-admin.conf"
            existing.write_bytes(b"unrelated")
            with (patch.object(admin, "RUNTIME_UNITS", runtime), patch.object(admin, "secure_root_path"),
                  patch.object(admin, "run") as run, self.assertRaises((OSError, ValueError))):
                with admin.maintenance_guard():
                    self.fail("guard was not exclusively created")
            run.assert_not_called()
            self.assertEqual(existing.read_bytes(), b"unrelated")

    def test_fresh_install_rejects_modified_unit_before_mutations(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_unit = root / "sync-lite.service.example"
            for mutation in (UNIT_BYTES.replace(b"User=sync-lite", b"User=root"),
                             UNIT_BYTES.replace(b"Group=sync-lite", b""),
                             UNIT_BYTES.replace(b"ExecStart=/usr/local/bin/sync-lite", b"ExecStart=/bin/false"),
                             UNIT_BYTES + b"\n[Service]\nExecStartPre=/bin/true\n"):
                source_unit.write_bytes(mutation)
                with (self.subTest(unit=mutation), patch.object(admin, "check_fresh_install"),
                      patch.multiple(admin, CONFIG=root / "config", ENV_FILE=root / "config/env",
                                     STATE=root / "state", UNIT=root / "unit", BIN=root / "bin"),
                      patch.object(admin, "run") as run, patch.object(admin, "install_binary") as install):
                    with self.assertRaisesRegex(ValueError, "unit"):
                        admin.fresh_install(root / "candidate")
                    run.assert_not_called()
                    install.assert_not_called()
                    self.assertEqual(list(root.iterdir()), [source_unit])

    def test_fresh_install_is_loopback_and_does_not_replace_existing_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state, config, binary, unit = (root / name for name in ("state", "config", "binary", "unit"))
            env = config / "sync-lite.env"
            candidate = root / "candidate"
            source_unit = root / "sync-lite.service.example"
            source_unit.write_bytes(UNIT_BYTES)
            with (patch.multiple(admin, STATE=state, CONFIG=config, BIN=binary, ENV_FILE=env, UNIT=unit),
                  patch.object(admin, "property_value", return_value="not-found"),
                  patch.object(admin.subprocess, "run", return_value=subprocess.CompletedProcess([], 2)),
                  patch.object(admin, "run") as run, patch.object(admin, "install_binary") as install):
                state.mkdir()
                with self.assertRaisesRegex(ValueError, "overwrite"):
                    admin.fresh_install(candidate)
                self.assertFalse(run.called)
                state.rmdir()
                admin.fresh_install(candidate)
                self.assertEqual(unit.read_bytes(), source_unit.read_bytes())
                self.assertIn("LISTEN_ADDR=127.0.0.1:8295\n", env.read_text())
                install.assert_called_once_with(candidate)
                run.assert_called_with("systemctl", "enable", "--now", admin.SERVICE, timeout=60)
