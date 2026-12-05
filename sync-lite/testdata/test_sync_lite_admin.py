"""Exercise the operator helper without root, a network, or a live service."""

import hashlib
import importlib.util
import io
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "sync_lite_admin", Path(__file__).resolve().parent.parent / "scripts/sync-lite-admin.py"
)
admin = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(admin)


class AdminTests(unittest.TestCase):
    def test_artifact_must_match_checksum_and_exact_target(self):
        buffer = io.BytesIO()
        package = "sync-lite-0.5-linux-amd64"
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            for name in ("sync-lite", "deploy/sync-lite.service.example"):
                member = tarfile.TarInfo(f"{package}/{name}")
                member.size = len(name)
                archive.addfile(member, io.BytesIO(name.encode()))
        payload = buffer.getvalue()
        identity = "sync-lite 0.5 (sqlite: modernc; linux/amd64; go1.27.4)"

        for error in (None, "checksum", "identity"):
            with self.subTest(error=error), tempfile.TemporaryDirectory() as temporary:
                path = Path(temporary)

                def operator(user, executable, *args, **kwargs):
                    self.assertEqual(user, "fixture-user")
                    if executable == "/usr/bin/curl":
                        digest = "0" * 64 if error == "checksum" else hashlib.sha256(payload).hexdigest()
                        contents = payload if args[-1].endswith(".tar.gz") else f"{digest}  {package}.tar.gz\n".encode()
                        kwargs["output"].write(contents)
                    elif executable == "/usr/bin/tar":
                        self.assertNotEqual(error, "checksum", "must verify before unpacking")
                        self.assertEqual((path / (package + ".tar.gz")).stat().st_mode & 0o777, 0o644)
                        subprocess.run([executable, *args], stdout=kwargs["output"], check=True)
                    else:
                        self.assertEqual((executable, args), (str(path / "sync-lite"), ("--version",)))
                        return identity.replace("amd64", "arm64") if error == "identity" else identity

                with patch.object(admin, "as_operator", side_effect=operator):
                    if error:
                        with self.assertRaises(ValueError):
                            admin.stage("fixture-user", path, "0.5")
                    else:
                        self.assertEqual(admin.stage("fixture-user", path, "0.5").read_bytes(), b"sync-lite")

    def test_update_refuses_unbacked_database_paths(self):
        db = Path("/var/lib/sync-lite/sync-lite.db")
        admin.check_database_paths(b'SQLITE_PATH="/var/lib/sync-lite/sync-lite.db"', b"SQLITE_PATH=./sync-lite.db\0", db)
        admin.check_database_paths(b"# use default", b"OTHER=value\0", db)
        for config, env in ((b"SQLITE_PATH=/other/live.db", b""), (b"", b"SQLITE_PATH=/other/live.db\0"),
                            (b"SQLITE_PATH=\\\n/other/live.db", b""), (b"SQLITE_PATH=\nSQLITE_PATH=", b"")):
            with self.subTest(config=config, env=env), self.assertRaises(ValueError):
                admin.check_database_paths(config, env, db)

    def test_update_stops_and_backs_up_before_replacing_binary(self):
        for failure in (None, "stop", "copy"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                state, config, binary, backups = (root / name for name in ("state", "config", "binary", "backups"))
                state.mkdir()
                config.mkdir()
                for path, content in ((state / "sync-lite.db", b"database"), (state / "sync-lite.db-wal", b"wal"),
                                      (config / "sync-lite.env", b"config"), (binary, b"old binary")):
                    path.write_bytes(content)
                actions = []

                def command(*args, **kwargs):
                    name = args[0]
                    if name == "du":
                        return "1\tstate\n1\tconfig\n1\tbinary\n"
                    if name == "systemctl":
                        actions.append(args[1])
                    elif name == "sync":
                        actions.append("flush backup")
                    elif name == "cp":
                        actions.append("copy")
                        if failure == "copy":
                            raise subprocess.CalledProcessError(1, args)
                        source, destination = map(Path, args[-2:])
                        (shutil.copytree if source.is_dir() else shutil.copy2)(source, destination)
                    else:
                        self.fail(f"Unexpected command: {name}")

                properties = {"ActiveState": "active" if failure == "stop" else "inactive", "MainPID": "0"}
                with (patch.multiple(admin, STATE=state, CONFIG=config, BIN=binary, BACKUPS=backups),
                      patch.object(admin, "check_update_layout"), patch.object(admin, "secure_root_path"),
                      patch.object(admin, "property_value", side_effect=properties.__getitem__),
                      patch.object(admin, "run", side_effect=command),
                      patch.object(admin, "install_binary", side_effect=lambda _: actions.append("replace"))):
                    if failure:
                        with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                            admin.backup_and_update(root / "candidate", "0.5")
                        self.assertEqual(actions, ["stop", "copy"] if failure == "copy" else ["stop"])
                    else:
                        backup = admin.backup_and_update(root / "candidate", "0.5")
                        self.assertEqual(actions, ["stop", "copy", "copy", "copy", "flush backup", "replace", "start"])
                        self.assertEqual((backup / "sync-lite-previous").read_bytes(), b"old binary")
                        self.assertEqual((backup / "state" / "sync-lite.db-wal").read_bytes(), b"wal")
                        self.assertEqual((backup / "config" / "sync-lite.env").read_bytes(), b"config")

    def test_fresh_install_is_loopback_and_does_not_replace_existing_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state, config, binary, unit = (root / name for name in ("state", "config", "binary", "unit"))
            env = config / "sync-lite.env"
            candidate = root / "candidate"
            source_unit = root / "sync-lite.service.example"
            source_unit.write_bytes(b"synthetic unit")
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
