"""Offline release-channel contract tests. No Git writes, Go builds or service actions."""

import gzip
from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import call, patch

sys.dont_write_bytecode = True
from test_release_artifacts import github, release
from test_sync_lite_admin import admin

ALPHA = "0.6-alpha.1"
TAG = "v" + ALPHA
REV = "1" * 40
STAGER = release.LITE / "scripts/stage-release.sh"
STABLE = {"tag_name": "v0.5", "id": 5, "prerelease": False, "draft": False}


class VersionTests(unittest.TestCase):
    def test_numeric_precedence(self):
        ordered = ["0.5", ALPHA, "0.6-alpha.2", "0.6-alpha.10", "0.6",
                   "0.6.1-alpha.1", "0.6.1", "0.10-alpha.1"]
        keys = [admin.version_key(v) for v in ordered]
        self.assertTrue(all(left < right for left, right in zip(keys, keys[1:])))
        self.assertEqual(admin.version_key(ALPHA), admin.version_key("0.6.0-alpha.1"))
        self.assertEqual(admin.version_key("0.6"), admin.version_key("0.6.0"))

    def test_committed_and_installed_version_grammars(self):
        for value in (ALPHA, "0.6-alpha.10", "0.6.1-alpha.2", "0.6", "0.6.1",
                      "0.6-alpha", "0.6-alpha.01", "0.6-beta.1", "0.6-alpha.1/extra"):
            valid = value in (ALPHA, "0.6-alpha.10", "0.6.1-alpha.2", "0.6", "0.6.1")
            identity = f"sync-lite {value} (sqlite: modernc; linux/amd64; go1.27.4)"
            with (self.subTest(value=value), patch.object(admin, "as_operator", return_value=identity),
                  patch.object(release, "run", return_value=f'  version = "{value}"\n')):
                if valid:
                    self.assertEqual(admin.installed_version("fixture"), value)
                    self.assertEqual(release.version(), value)
                else:
                    with self.assertRaises(ValueError):
                        admin.installed_version("fixture")
                    with self.assertRaisesRegex(ValueError, "explicit release tag"):
                        admin.main(["update", "v" + value])
                    with self.assertRaises(ValueError):
                        release.version()


    def test_update_decides_before_staging(self):
        cases = [(ALPHA, ALPHA, "noop"), ("0.6-alpha.10", "0.6-alpha.2", "downgrade"),
                 ("0.6", ALPHA, "downgrade"), ("0.5", ALPHA, "stage"),
                   ("0.6-alpha.2", "0.6-alpha.10", "stage"), (ALPHA, "0.6", "stage"),
                   ("0.6", "0.6.1", "stage"), ("0.6.1", "0.6", "downgrade")]
        class AtStaging(Exception):
            pass

        for current, target, action in cases:
            with self.subTest(current=current, target=target), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                with ((root / "lock").open("wb") as lock,
                      patch.object(admin.os, "geteuid", return_value=0),
                      patch.dict(admin.os.environ, SUDO_UID="1234"), patch.object(admin.os, "umask"),
                      patch.object(admin.platform, "system", return_value="Linux"),
                      patch.object(admin.platform, "machine", return_value="x86_64"),
                      patch.object(admin.platform, "freedesktop_os_release", return_value={"ID": "debian"}),
                      patch.object(admin.pwd, "getpwuid") as account, patch.object(admin, "secure_root_path"),
                      patch.object(admin.os, "open", side_effect=lambda *args: os.dup(lock.fileno())),
                      patch.object(admin, "check_update_layout"), patch.object(admin, "installed_version", return_value=current),
                      patch.object(admin.tempfile, "TemporaryDirectory", return_value=nullcontext(work)),
                      patch.object(admin, "stage", side_effect=AtStaging) as stage):
                    account.return_value.pw_name = "fixture-user"
                    args = ["update", "v" + target]
                    if action == "stage":
                        with self.assertRaises(AtStaging):
                            admin.main(args)
                        stage.assert_called_once_with("fixture-user", root, target)
                    else:
                        if action == "downgrade":
                            with self.assertRaisesRegex(ValueError, "downgrade"):
                                admin.main(args)
                        else:
                            admin.main(args)
                        stage.assert_not_called()


class ReleasePipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        cls.dist = cls.root / "dist"
        # Only external compiler/Git/smoke inputs are simulated; archives,
        # manifests, hashes and the verification/publication gates are real.
        source = cls.root / "source"
        lite = source / "sync-lite"
        for name in (*release.DOCS, f"RELEASE_NOTES_{ALPHA}.md", "scripts/stage-release.sh",
                     "deploy/sync-lite.env.example", "deploy/sync-lite.service.example"):
            path = lite / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        (lite / "scripts/stage-release.sh").write_bytes(STAGER.read_bytes())
        (source / "LICENSE").write_text("synthetic license")
        src_tar = cls.root / "source.tar.gz"
        release.write_archive(src_tar, [(f"go-sync-lite-{ALPHA}-source/{name}", b"source", 0o644)
                                        for name in ("LICENSE", "sync-lite/main.go", "command/command.go")])

        def fake_run(args, *, arch="amd64", cgo=False, **kwargs):
            backend = "mattn" if cgo else "modernc"
            identity = f"sync-lite {ALPHA} (sqlite: {backend}; linux/{arch}; {release.GO_VERSION})"
            if args[:2] == [release.GO, "build"]:
                binary = args[args.index("-o") + 1]
                binary.write_text(f"#!/bin/sh\necho '{identity}'\n")
                binary.chmod(0o755)
                return ""
            if args[-1] == "--version":
                return subprocess.check_output(args, text=True, timeout=5)
            if args[:3] == [release.GO, "version", "-m"]:
                target = args[-1].name.removeprefix("sync-lite-linux-").split("-")
                return (f"{args[-1]}: {release.GO_VERSION}\nbuild\tGOOS=linux\nbuild\tGOARCH={target[0]}\n"
                        f"build\tCGO_ENABLED={int('cgo' in target)}\nbuild\tvcs.revision={REV}\nbuild\tvcs.modified=false\n")
            if args[0] == "readelf" or args[:2] == [sys.executable, lite / "testdata/smoke_server.py"]:
                return ""
            if args[:2] == ["git", "archive"]:
                return gzip.decompress(src_tar.read_bytes())
            raise AssertionError(f"Unexpected command: {args}")

        with (patch.object(release, "LITE", cls.root), patch.object(release, "GO", Path(sys.executable)),
              patch.object(release, "run", side_effect=fake_run), patch.object(release, "version", return_value=ALPHA),
              patch.object(release, "clean_revision", return_value=REV),
              patch.object(release, "source_snapshot", return_value=source),
              patch.object(release, "license_text", return_value=b"synthetic notices")):
            release.build()

    def test_alpha_packages_and_verification(self):
        paths = github.asset_paths(self.dist, ALPHA)
        self.assertEqual(len(paths), 6)
        for tag in (ALPHA, "0.6-alpha.2", "0.6-alpha.10"):
            self.assertEqual(set(release.targets_for(tag).values()), {("amd64", False), ("amd64", True)})
        self.assertEqual(release.targets_for("0.6"), release.TARGETS)
        self.assertEqual(release.targets_for("0.6.1"), release.TARGETS)
        for arch, cgo in release.targets_for(ALPHA).values():
            prefix = f"sync-lite-{ALPHA}-linux-{arch}" + ("-cgo" if cgo else "")
            with tarfile.open(paths[prefix + ".tar.gz"]) as archive:
                notes = f"RELEASE_NOTES_{ALPHA}.md"
                self.assertEqual(archive.extractfile(f"{prefix}/{notes}").read(), notes.encode())
        release.verify(self.dist, REV, ALPHA)
        with self.assertRaisesRegex(ValueError, "source/version"):
            release.verify(self.dist, REV, "0.6")

    @unittest.skipIf(os.geteuid() == 0, "the standalone stager refuses root")
    def test_shell_stager_uses_explicit_alpha_tag(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            # Shadow curl so even a wrong URL fails locally without a network request.
            curl = root / "curl"
            curl.write_text("""#!/bin/bash
set -eu
while [[ "$1" != --output ]]; do shift; done
file=${2##*/}
[[ "$3" == "https://github.com/luxzg/go-sync/releases/download/$TAG/$file" ]]
cp -- "$DIST/$file" "$2"
""")
            uname = root / "uname"
            uname.write_text('#!/bin/sh\ncase "$1" in -s) echo Linux;; -m) echo x86_64;; *) exit 1;; esac\n')
            for helper in (curl, uname):
                helper.chmod(0o755)
            env = {"PATH": f"{root}:{os.defpath}", "TAG": TAG, "DIST": str(self.dist)}
            def invoke(tag):
                return subprocess.run(["bash", self.dist / "stage-release.sh", tag], cwd=root, env=env, capture_output=True,
                                      text=True, timeout=10)
            result = invoke(TAG)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"sync-lite {ALPHA} (sqlite: modernc;", result.stdout)
            self.assertEqual(invoke("v0.6-alpha.01").returncode, 2)

    def github_mode(self, mode, responses):
        with (patch.object(sys, "argv", ["github-release.py", mode]),
              patch.object(github, "preflight"), patch.object(github, "verify_refs"),
              patch.object(release, "LITE", self.root), patch.object(release, "clean_revision", return_value=REV),
              patch.object(release, "version", return_value=ALPHA),
              patch.object(github, "find_release", side_effect=responses)):
            github.main()

    def record(self, **overrides):
        assets = [{"name": name, "state": "uploaded", "digest": "sha256:" + release.sha(path)}
                  for name, path in github.asset_paths(self.dist, ALPHA).items()]
        return dict({"tag_name": TAG, "draft": True, "prerelease": True, "assets": assets,
                     "html_url": "https://example.invalid/release"}, **overrides)

    def test_alpha_draft_and_upload(self):
        with patch.object(github, "command", return_value="Synthetic notes") as command:
            self.github_mode("draft", [None, self.record(assets=[]), self.record()])
            notes, create, upload = [entry.args for entry in command.call_args_list]
            self.assertEqual(notes, ("git", "show", f"{REV}:sync-lite/RELEASE_NOTES_{ALPHA}.md"))
            self.assertEqual(create[:4], ("gh", "release", "create", TAG))
            self.assertTrue({"--verify-tag", "--draft", "--prerelease", "--latest=false"} <= set(create))
            self.assertNotIn("--latest", create)
            self.assertEqual(upload[:4], ("gh", "release", "upload", TAG))

    def test_refuse_wrong_draft_channel_before_upload_or_publish(self):
        for mode in ("draft", "publish", "verify"):
            with self.subTest(mode=mode), patch.object(github, "command") as command:
                with self.assertRaisesRegex(ValueError, "prerelease status"):
                    self.github_mode(mode, [self.record(prerelease=False, assets=[])])
                command.assert_not_called()

    def test_alpha_publish_and_verify_without_changing_latest(self):
        with (patch.object(github, "command") as command,
              patch.object(github, "api", side_effect=[STABLE, STABLE, self.record(draft=False)]) as api):
            self.github_mode("publish", [self.record()])
            command.assert_called_once_with("gh", "release", "edit", TAG, "--repo", github.REPO,
                                            "--draft=false", "--prerelease", "--latest=false")
            self.assertEqual(api.call_args_list, [call("/releases/latest"), call("/releases/latest"),
                                                  call(f"/releases/tags/{TAG}")])

    def test_publish_rejects_changed_latest_or_nonpublic_alpha(self):
        for replies in ([STABLE, {**STABLE, "id": 8}], [STABLE, STABLE, self.record()],
                        [STABLE, STABLE, self.record(draft=False, prerelease=False)]):
            with (self.subTest(replies=replies), patch.object(github, "command"),
                  patch.object(github, "api", side_effect=replies), self.assertRaises(ValueError)):
                github.publish_draft(TAG, True)

    def test_stable_publish_still_marks_latest(self):
        with (patch.object(github, "command") as command, patch.object(github, "api", return_value=STABLE) as api):
            self.assertEqual(github.publish_draft("v0.5", False), STABLE)
            command.assert_called_once_with("gh", "release", "edit", "v0.5", "--repo", github.REPO,
                                            "--draft=false", "--latest")
            api.assert_called_once_with("/releases/latest")


class RetireAlphaTests(unittest.TestCase):
    def test_retirement_deletes_only_old_release_object(self):
        old = {"tag_name": TAG, "id": 13, "prerelease": True, "draft": False}
        next_tag = "v0.6-alpha.2"
        successor = {**old, "tag_name": next_tag, "id": 14, "assets": [{"state": "uploaded"}]}
        ref = "refs/tags/" + TAG
        refs = {ref: "a" * 40, ref + "^{}": "b" * 40}
        with (patch.object(github, "find_release", side_effect=[successor, old, None, successor]),
              patch.object(github, "api", return_value=STABLE),
              patch.object(github, "remote_refs", return_value=refs),
              patch.object(github, "command") as command):
            github.retire_alpha(TAG, next_tag)
            command.assert_called_once_with("gh", "api", "--hostname", "github.com", "--method", "DELETE",
                                            f"repos/{github.REPO}/releases/13")

    def test_retirement_refuses_stable_or_unpublished_successor(self):
        with patch.object(github, "command") as command:
            for old, successor in (("v0.5", TAG), ("v0.6-alpha.2", TAG), (TAG, "v0.6")):
                with self.assertRaisesRegex(ValueError, "ascending"):
                    github.retire_alpha(old, successor)
            next_tag = "v0.6-alpha.2"
            draft = {"tag_name": next_tag, "prerelease": True, "draft": True}
            with patch.object(github, "find_release", return_value=draft):
                with self.assertRaisesRegex(ValueError, "must be public"):
                    github.retire_alpha(TAG, next_tag)
            command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
