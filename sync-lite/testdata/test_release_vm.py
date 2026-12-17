"""Offline guardrails for the release VM helper; no guest or downloads."""

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


SPEC = importlib.util.spec_from_file_location(
    "release_vm", Path(__file__).resolve().parents[1] / "scripts/test-release-vm.py"
)
vm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vm)


class ReleaseVMTests(unittest.TestCase):
    def test_usage_and_invalid_arguments_never_prepare_or_boot(self):
        with patch.object(vm, "check") as check, patch("builtins.print"):
            vm.main([])
            for args in (["shell"], ["test", "extra"], ["prepare", "other"], ["fixtures", "override"]):
                with self.assertRaises(RuntimeError):
                    vm.main(args)
            check.assert_not_called()

    def test_build_uses_pinned_offline_static_toolchain(self):
        metadata = b"binary: go1.27.5\nbuild CGO_ENABLED=0\nbuild GOARCH=amd64\nbuild GOOS=linux\n"
        with tempfile.TemporaryDirectory() as tmp, patch.object(vm.subprocess, "run") as build, \
                patch.object(vm.subprocess, "check_output", side_effect=[metadata, b""]):
            work = Path(tmp)
            (work / "main.go").write_text(f'version = "{vm.VERSION}"\n')
            with self.assertRaises(RuntimeError):
                vm.build_binary(work, work, work / "binary", "0.6.1")
            build.assert_not_called()
            vm.build_binary(work, work, work / "binary", vm.VERSION)
            command = build.call_args.args[0]
            self.assertEqual(command[0], vm.SDK)
            for flag in ("-trimpath", "-buildvcs=false", "-mod=readonly"):
                self.assertIn(flag, command)
            env = build.call_args.kwargs["env"]
            for name, value in dict(GOPROXY="off", GOWORK="off", GOTOOLCHAIN="local",
                                    CGO_ENABLED="0", GOOS="linux", GOARCH="amd64").items():
                self.assertEqual(env[name], value)

    def test_update_requires_actual_working_tree_version(self):
        info = b"output: go1.27.5\nCGO_ENABLED=0 GOARCH=amd64 GOOS=linux"
        with tempfile.TemporaryDirectory() as tmp, patch.object(vm.subprocess, "run") as build, \
                patch.object(vm.subprocess, "check_output", side_effect=[info, b""]):
            work = Path(tmp)
            main = work / "main.go"
            main.write_text(f'version = "{vm.VERSION}"\n')
            with self.assertRaises(RuntimeError):
                vm.build_binary(work, work, work / "binary", vm.NEXT)
            build.assert_not_called()
            main.write_text(f'version = "{vm.NEXT}"\n')
            vm.build_binary(work, work, work / "binary", vm.NEXT)
            self.assertFalse(any(str(arg).startswith("-overlay") for arg in build.call_args.args[0]))
            self.assertEqual(list(work.iterdir()), [main])

    def test_archived_signer_restores_delivery_even_on_error(self):
        current = Mock()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {"sync_lite_delivery": current}):
            scripts = Path(tmp) / "scripts"
            scripts.mkdir()
            (scripts / "release_signing.py").write_text(
                "def package():\n    import sync_lite_delivery\n    return sync_lite_delivery.VERSION\n"
                "def keygen():\n    raise AssertionError\n")
            (scripts / "sync_lite_delivery.py").write_text("VERSION = 'pinned'\n")
            with self.assertRaisesRegex(RuntimeError, "stop"):
                with vm.baseline_signer(Path(tmp)) as signer:
                    self.assertEqual(signer.package(), "pinned")
                    raise RuntimeError("stop")
            self.assertIs(sys.modules["sync_lite_delivery"], current)

    def test_fixture_signing_uses_disposable_inputs_only(self):
        signer = Mock(MODULES=("sync-lite-admin.py",))
        pinned = Mock(MODULES=("sync-lite-admin.py",))
        artifacts = Mock()
        artifacts.sha.return_value = "c" * 64

        def fake_package(archive, version, revision, dest, secret, public):
            self.assertEqual(archive.name, f"sync-lite-{version}-linux-amd64.tar.gz")
            self.assertEqual(revision, vm.BASELINE_COMMIT if version == vm.VERSION else "c" * 40)
            self.assertEqual(secret, work / "test.key")
            self.assertEqual(public, work / "test.pub")
            archive.write_text(version)
            (dest / "release.pub").write_bytes(public.read_bytes())
            assets = (vm.INSTALLER, vm.INSTALLER + ".sig", vm.INSTALLER + ".url.sig") if version == vm.VERSION else vm.LAUNCH
            for name in (*assets, "release.json", "release.sig"):
                (dest / name).write_text(version)

        pinned.package.side_effect = signer.package.side_effect = fake_package
        modules = {"release_signing": signer, "release_artifacts": artifacts}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, modules), \
                patch.object(vm, "run") as commands, patch.object(vm, "build_binary") as build, \
                patch.object(vm, "archived_source") as export, patch.object(vm, "baseline_signer") as old, \
                patch.object(vm, "ROOT", Path(tmp) / "current"):
            work = Path(tmp)
            baseline = work / "baseline"
            export.return_value = baseline
            old.return_value.__enter__.return_value = pinned
            for source in (baseline, vm.ROOT):
                for name in (vm.ADMIN, vm.UNIT):
                    (source / name).parent.mkdir(parents=True)
                    (source / name).write_text(source.name)
            inputs = work / "outputs"
            inputs.mkdir()
            (work / "test.pub").write_text(vm.VERSION)
            (work / "sync-lite").write_bytes(b"binary")
            vm.installer_fixture(work, inputs)
            self.assertEqual(commands.call_args_list[0].args[1:5],
                             ("openssl", "genpkey", "-algorithm", "ED25519"))
            export.assert_called_once_with(work, vm.BASELINE_COMMIT)
            old.assert_called_once_with(baseline)
            self.assertEqual([call.args[1] for call in build.call_args_list], [baseline, vm.ROOT])
            for call, source in zip(artifacts.write_archive.call_args_list, (baseline, vm.ROOT)):
                self.assertEqual([entry[1] for entry in call.args[1][1:]], [source.name.encode()] * 2)
            for module, version in ((pinned, vm.VERSION), (signer, vm.NEXT)):
                module.keygen.assert_not_called()
                module.package.assert_called_once()
                self.assertEqual(module.package.call_args.args[1], version)
            self.assertEqual({p.name for p in inputs.iterdir()}, set(vm.FIXTURES) -
                             {"legacy", "legacy.service", "legacy-admin"})
            for path in inputs.iterdir():
                self.assertEqual(path.read_text(), vm.VERSION if path.name in vm.INITIAL else vm.NEXT)

    def test_guests_use_separate_update_flows_after_initial_validation(self):
        for adopt in (False, True):
            steps = list(vm.steps(adopt))
            scripts = [script for _, script in steps]
            self.assertIn(vm.PIN_BASELINE, scripts)
            self.assertNotIn(vm.GET_LAUNCHER, scripts)
            self.assertLess(scripts.index(vm.MIRROR), scripts.index(vm.BEFORE_UPDATE))
            self.assertEqual(vm.WEB_CONFIG in scripts, adopt)
            self.assertEqual(vm.WEB_UPDATE in scripts, adopt)
            self.assertEqual(any("sync-lite-admin update <<< y" in s for s in scripts), not adopt)
            self.assertEqual(scripts[-3], vm.WAIT_UPDATE)
            for script in scripts[-2:]:
                self.assertIn("version=" + vm.NEXT, script)
                self.assertIn("channel=" + ("testing" if adopt else "stable"), script)
                self.assertIn(vm.VERIFY_BACKUP, script)
                self.assertIn(f"tls={int(adopt)}", script)
        self.assertIn('HTTPServer(("127.0.0.1", 443)', vm.MIRROR)
        self.assertIn(vm.NEXT, vm.MIRROR)
        self.assertIn(vm.UPDATE, vm.WEB_UPDATE)

    def test_interruption_is_isolated_from_normal_upgrade(self):
        scripts = [script for _, script in vm.steps(False, interrupted=True)]
        self.assertIn(vm.BEFORE_UPDATE, scripts)
        self.assertIn(vm.INTERRUPT_BACKUP, scripts[-1])
        self.assertNotIn(vm.WAIT_UPDATE, scripts)
        self.assertFalse(any(vm.INTERRUPT_BACKUP in script for _, script in vm.steps(False)))

    def test_launcher_guests_enroll_their_own_key_and_recheck_after_restart(self):
        for adopt in (False, True):
            scripts = [script for _, script in vm.steps(adopt, bootstrap=True)]
            self.assertNotIn(vm.PIN_BASELINE, scripts)
            self.assertNotIn(vm.WAIT_UPDATE, scripts)
            self.assertLess(scripts.index(vm.MIRROR), scripts.index(vm.GET_LAUNCHER))
            self.assertLess(scripts.index(vm.GET_LAUNCHER), scripts.index(vm.CHECK_LAUNCHER))
            launch = scripts[scripts.index(vm.CHECK_LAUNCHER) + 1]
            self.assertIn(f"sudo -n bash first-install.sh v{vm.NEXT}", launch)
            self.assertIn("test ! -e /etc/sync-lite-trust", vm.CHECK_LAUNCHER)
            self.assertEqual(any(vm.LEGACY in s for s in scripts), adopt)
            self.assertIn(vm.RESTART, scripts[-1])
            for check in scripts[-2:]:
                self.assertIn("version=" + vm.NEXT, check)
                self.assertIn('cmp /mnt/release.pub "$key"', check)
                self.assertEqual(vm.VERIFY_BACKUP in check, adopt)
        self.assertIn("curl -q -fsSLO", vm.GET_LAUNCHER)
        self.assertIn("/{release.pub,first-install.sh,first-install.sh.sig}", vm.GET_LAUNCHER)
        self.assertIn("sudo -n /usr/bin/curl", vm.GET_LAUNCHER)

    def test_fixture_refresh_refuses_unrelated_files(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vm, "CACHE", Path(tmp)):
            fixtures = vm.CACHE / "vm-fixtures"
            fixtures.mkdir(mode=0o700)
            for name in vm.INITIAL:
                (fixtures / name).write_bytes(b"old")
                (fixtures / name).chmod(0o600)
            for index in range(4):
                if index == 1:  # Cache without launcher coverage.
                    for name in vm.LAUNCH:
                        (fixtures / name).unlink()
                if index == 2:  # Complete fixture set from the previous release.
                    (fixtures / vm.UPDATE).rename(fixtures / f"sync-lite-{vm.VERSION}-linux-amd64.tar.gz")
                work = vm.CACHE / str(index)
                work.mkdir()
                inputs = work / "outputs"
                inputs.mkdir(mode=0o700)
                for name in vm.FIXTURES:
                    (inputs / name).write_text(str(index))
                    (inputs / name).chmod(0o600)
                if index == 3:
                    (fixtures / "unexpected").write_bytes(b"keep")
                    with self.assertRaises(RuntimeError):
                        vm.publish_fixtures(inputs)
                    self.assertEqual((fixtures / "unexpected").read_bytes(), b"keep")
                    self.assertEqual((fixtures / "legacy").read_text(), "2")
                else:
                    vm.publish_fixtures(inputs)
                    self.assertEqual((fixtures / "legacy").read_text(), str(index))

    def test_bad_image_never_published_or_replaced(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vm, "CACHE", Path(tmp)):
            image = vm.CACHE / vm.IMAGE

            def fake_download(work, *args, **kwargs):
                path = Path(work) / vm.IMAGE
                path.write_bytes(b"invalid")
                path.chmod(0o600)

            with patch.object(vm, "run", side_effect=fake_download) as download:
                with self.assertRaisesRegex(RuntimeError, "checksum"):
                    vm.prepare()
                self.assertFalse(image.exists())
                fake_download(tmp)
                with self.assertRaisesRegex(RuntimeError, "checksum"):
                    vm.prepare()
                self.assertEqual(download.call_count, 1)
                self.assertEqual(image.read_bytes(), b"invalid")

    def test_snapshot_uses_only_regular_allowlisted_files(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vm, "CACHE", Path(tmp)):
            fixtures = vm.CACHE / "vm-fixtures"
            fixtures.mkdir(mode=0o700)
            for name in (*vm.FIXTURES, "unrelated"):
                (fixtures / name).write_bytes(b"test")
                (fixtures / name).chmod(0o600)
            with tempfile.TemporaryDirectory() as work:
                inputs = vm.snapshot(Path(work))
                self.assertEqual({p.name for p in inputs.iterdir()}, set(vm.FIXTURES))
            (fixtures / "legacy").unlink()
            (fixtures / "legacy").symlink_to("unrelated")
            with tempfile.TemporaryDirectory() as work, self.assertRaises(RuntimeError):
                vm.snapshot(Path(work))

    def test_network_and_identity_isolation(self):
        command = vm.machine("tcg", 12345)
        nic = command[command.index("-nic") + 1]
        self.assertIn("restrict=on", nic)
        self.assertIn("hostfwd=tcp:127.0.0.1:12345-:22", nic)
        self.assertEqual(command[0], "timeout")
        for forbidden in ("-virtfs", "-fsdev", "-daemonize"):
            self.assertNotIn(forbidden, command)
        client = vm.ssh(12345)
        self.assertIn("StrictHostKeyChecking=yes", client)
        self.assertIn("IdentityAgent=none", client)
        self.assertIn("UserKnownHostsFile=known_hosts", client)
        self.assertEqual(client[-1], "tester@127.0.0.1")

    def test_cleanup_when_boot_fails(self):
        with patch.object(vm, "seed"), patch.object(vm, "run"), \
                patch.object(vm.subprocess, "Popen") as launch, \
                patch.object(vm, "socket") as sockets, \
                patch.object(vm, "wait_for_boot", side_effect=KeyboardInterrupt), \
                patch.object(vm, "stop_machine") as stop:
            sockets.socket.return_value.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 12345)
            with self.assertRaises(KeyboardInterrupt):
                vm.exercise(Path("."), Path("inputs"), "tcg", False)
            stop.assert_called_once_with(launch.return_value)
