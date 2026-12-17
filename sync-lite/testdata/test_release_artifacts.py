"""Synthetic packaging regressions; never builds, deploys or reads user state."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "release_artifacts", Path(__file__).resolve().parent.parent / "scripts/release_artifacts.py"
)
release = importlib.util.module_from_spec(SPEC)
with patch.object(sys, "path", [str(Path(SPEC.origin).parent), *sys.path]):
    SPEC.loader.exec_module(release)
    import sync_lite_delivery as delivery
GITHUB_SPEC = importlib.util.spec_from_file_location(
    "github_release", Path(__file__).resolve().parent.parent / "scripts/github-release.py"
)
github = importlib.util.module_from_spec(GITHUB_SPEC)
with patch.dict(sys.modules, {"release_artifacts": release}):
    GITHUB_SPEC.loader.exec_module(github)


class ReleaseArtifactTests(unittest.TestCase):
    def test_description_correction_only_patches_known_published_body(self):
        refs = {github.BRANCH: "current", "refs/tags/v0.7^{}": "original"}
        release_info = dict(id=17, tag_name="v0.7", draft=False, prerelease=False)
        for body, draft, refused in (("old", False, False), ("new", False, False),
                                     ("manual", False, True), ("old", True, True)):
            replies = ["original", "old", "new", json.dumps(dict(id=17, body="new"))]
            with (self.subTest(body=body, draft=draft),
                  patch.object(github, "remote_refs", return_value=refs),
                  patch.object(github, "api", return_value=dict(release_info, body=body, draft=draft)),
                  patch.object(github, "command", side_effect=replies) as command):
                if refused:
                    with self.assertRaisesRegex(ValueError, "Refusing"):
                        github.correct_notes("0.7", "current")
                else:
                    github.correct_notes("0.7", "current")
                if not refused and body != "new":
                    command.assert_called_with("gh", "api", "--hostname", "github.com", "--method",
                                               "PATCH", "repos/luxzg/go-sync/releases/17",
                                               "--raw-field", "body=new")
                else:
                    self.assertEqual(command.call_count, 3)

    def test_build_snapshot_excludes_ignored_and_index_hidden_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repository, snapshot = root / "repository", root / "snapshot"
            repository.mkdir()
            release.run(["git", "init", "--quiet", repository], cwd=root)
            (repository / ".gitignore").write_text("local_only.go\n")
            original = b"package main\n// committed synthetic source\n"
            (repository / "main.go").write_bytes(original)
            release.run(["git", "add", "-A"], cwd=repository)
            release.run(["git", "-c", "user.name=Synthetic Test", "-c", "user.email=test@example.invalid", "-c", "core.hooksPath=/dev/null", "commit", "--quiet", "-m", "synthetic fixture"], cwd=repository)
            revision = release.run(["git", "rev-parse", "HEAD"], cwd=repository).strip()
            (repository / "local_only.go").write_text("package main\n// ignored input\n")
            release.run(["git", "update-index", "--skip-worktree", "main.go"], cwd=repository)
            (repository / "main.go").write_text("package main\n// hidden local change\n")
            self.assertEqual(release.run(["git", "status", "--porcelain"], cwd=repository), "")
            with patch.object(release, "ROOT", repository):
                release.source_snapshot(snapshot, revision)
            self.assertEqual((snapshot / "main.go").read_bytes(), original)
            self.assertFalse((snapshot / "local_only.go").exists())

    def test_unsafe_paths(self):
        for name in ("", "/absolute", "../escape", "prefix/../../escape", "prefix\\escape"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                release.safe_name(name)

    def test_regular_file_rejects_links_and_directories(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            file = root / "regular"
            file.write_bytes(b"synthetic")
            self.assertEqual(release.regular(file), file)
            link = root / "link"
            link.symlink_to(file)
            for path in (link, root, root / "absent"):
                with self.subTest(path=path.name), self.assertRaises(ValueError):
                    release.regular(path)

    def test_archive_bytes_modes_and_no_owner_information(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            entries = [("package/sync-lite", b"synthetic-binary\x00\xff", 0o755),
                       ("package/README.md", b"synthetic documentation", 0o644)]
            release.write_archive(root / "first.tar.gz", entries)
            release.write_archive(root / "second.tar.gz", list(reversed(entries)))
            self.assertEqual(release.sha(root / "first.tar.gz"), release.sha(root / "second.tar.gz"))
            with tarfile.open(root / "first.tar.gz", "r:gz") as archive:
                self.assertEqual(len(archive.getmembers()), 2)
                for name, content, mode in entries:
                    member = archive.getmember(name)
                    self.assertEqual((member.uid, member.gid, member.uname, member.gname, member.mtime), (0, 0, "", "", 0))
                    self.assertEqual(member.mode, mode)
                    with archive.extractfile(member) as stream:
                        self.assertEqual(stream.read(), content)

    def test_json_stream(self):
        self.assertEqual(list(release.json_stream(' {"Path":"first"}\n{"Path":"second"}\n')), [{"Path": "first"}, {"Path": "second"}])

    def test_source_archive_rejects_private_directories(self):
        prefix = "go-sync-lite-0.5-source/"
        entries = [(prefix + name, b"synthetic", 0o644)
                   for name in ("LICENSE", "sync-lite/main.go", "command/command.go")]
        with tempfile.TemporaryDirectory() as temporary:
            archive = Path(temporary) / "source.tar.gz"
            release.write_archive(archive, entries)
            release.verify_source_archive(archive, "0.5")
            for name in (".agents/fixture", "sync-lite/.codex/fixture"):
                with self.subTest(name=name):
                    release.write_archive(archive, entries + [(prefix + name, b"synthetic", 0o644)])
                    with self.assertRaisesRegex(ValueError, "Private agent files"):
                        release.verify_source_archive(archive, "0.5")
            for name in ("sync-lite/.release-keys/material", "release.key", "sub/release.pass",
                         "sync-lite/release.pub"):
                with self.subTest(name=name):
                    release.write_archive(archive, entries + [(prefix + name, b"synthetic", 0o644)])
                    with self.assertRaisesRegex(ValueError, "signing"):
                        release.verify_source_archive(archive, "0.5")

    def test_dirty_checkout_rejected(self):
        with patch.object(release, "run", return_value=" M sync-lite/README.md\n"):
            with self.assertRaisesRegex(ValueError, "clean checkout"):
                release.clean_revision()

    def test_github_assets_require_exact_complete_checksums(self):
        expected = {"first": "1" * 64, "second": "2" * 64}
        first = {"name": "first", "state": "uploaded", "digest": "sha256:" + expected["first"]}
        second = {"name": "second", "state": "uploaded", "digest": "sha256:" + expected["second"]}
        self.assertEqual(github.check_assets([first], expected, complete=False), {"second"})
        self.assertEqual(github.check_assets([first, second], expected, complete=True), set())
        with self.assertRaisesRegex(ValueError, "Missing"):
            github.check_assets([first], expected, complete=True)
        for item in ({**first, "state": "starter"}, {**first, "digest": second["digest"]},
                     {**first, "name": "extra"}):
            with self.subTest(item=item), self.assertRaises(ValueError):
                github.check_assets([item], expected, complete=False)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            github.check_assets([first, first], expected, complete=False)

    def test_wrong_revision_and_checksum_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = root / "release-manifest.json"
            manifest.write_text('{"revision":"synthetic-commit","version":"0.4","files":["binary"]}')
            with self.assertRaisesRegex(ValueError, "current committed"):
                release.verify(root, "another-commit", "0.4")
            (root / "binary").write_bytes(b"synthetic")
            (root / "SHA256SUMS").write_text("0" * 64 + "  binary\n")
            with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
                release.verify(root, "synthetic-commit", "0.4")


class SignedPackagingTests(unittest.TestCase):
    VERSION = "0.7-alpha.4"
    PRERELEASE = True
    ARCHIVES = 2
    REVISION = "ab" * 20

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.dist = self.root / "dist"
        self.source = self.root / "checkout"
        self.lite = self.source / "sync-lite"
        self.signing = release.release_signing
        self.archive = self.dist / f"sync-lite-{self.VERSION}-linux-amd64.tar.gz"
        for name in (*release.DOCS, f"RELEASE_NOTES_{self.VERSION}.md", "scripts/stage-release.sh",
                     "deploy/sync-lite.env.example", "deploy/sync-lite.service.example",
                     *("scripts/" + module for module in self.signing.MODULES)):
            path = self.lite / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("synthetic " + name)
        (self.source / "LICENSE").write_text("synthetic license")
        # Never inspect the maintainer's credentials; use isolated fixture paths.
        for attr, value in (
            ("PRIVATE", self.root / "test.key"), ("PUBLIC", self.root / "test.pub"),
            ("PASS", self.root / "test.pass"), ("check_private", lambda: None),
        ):
            self.replace(self.signing, attr, value)
        self.replace(release, "LITE", self.root)
        self.replace(release, "GO", Path(sys.executable))
        self.replace(release, "version", lambda: self.VERSION)
        self.replace(release, "clean_revision", lambda: self.REVISION)
        self.replace(release, "source_snapshot", lambda *args: self.source)
        self.replace(release, "license_text", lambda *args: b"synthetic notices")
        self.replace(release, "run", self.fake_run)
        release.build()

    def replace(self, module, name, value):
        replacement = patch.object(module, name, value)
        replacement.start()
        self.addCleanup(replacement.stop)

    def fake_run(self, args, *, arch="amd64", cgo=False, **kwargs):
        if args[:2] == [release.GO, "build"]:
            # The later --version probe does not receive the build environment.
            self.assertEqual(cgo, "sqlite_cgo" in args)
            driver = "mattn" if cgo else "modernc"
            identity = f"sync-lite {self.VERSION} (sqlite: {driver}; linux/{arch}; {release.GO_VERSION})"
            args[args.index("-o") + 1].write_text(identity)
        elif args[-1] == "--version":
            return args[0].read_text()
        elif args[:3] == [release.GO, "version", "-m"]:
            # The inspection command runs on the host, not the build target.
            arch = args[-1].read_text().split("linux/", 1)[1].split(";", 1)[0]
            return (f"{args[-1]}: {release.GO_VERSION}\nbuild\tGOOS=linux\nbuild\tGOARCH={arch}\n"
                    f"build\tCGO_ENABLED={int(args[-1].name.endswith('-cgo'))}\n"
                    f"build\tvcs.revision={self.REVISION}\nbuild\tvcs.modified=false\n")
        elif args[:2] == ["git", "archive"]:
            import gzip
            tar = self.root / "fixture.tar.gz"
            release.write_archive(tar, [
                (f"go-sync-lite-{self.VERSION}-source/{name}", b"source", 0o644)
                for name in ("LICENSE", "sync-lite/main.go", "command/command.go")
            ])
            return gzip.decompress(tar.read_bytes())
        elif args[:2] == ["git", "show"]:
            return (self.source / args[2].split(":", 1)[1]).read_bytes()
        elif args[0] != "readelf" and args[:2] != [sys.executable, self.lite / "testdata/smoke_server.py"]:
            raise AssertionError(f"Unexpected command: {args}")
        return ""

    def sign(self, *, pin_fixture=True):
        self.signing.PASS.write_text("disposable test fixture\n")
        password = f"file:{self.signing.PASS}"
        self.signing.openssl("genpkey", "-algorithm", "Ed25519", "-aes-256-cbc",
                             "-pass", password, "-out", self.signing.PRIVATE)
        self.signing.openssl("pkey", "-in", self.signing.PRIVATE, "-passin", password,
                             "-pubout", "-out", self.signing.PUBLIC)
        if pin_fixture:
            self.replace(release, "PUBLIC_KEY_SHA256", release.sha(self.signing.PUBLIC))
            import hashlib
            self.replace(release, "LAUNCHER_SHA256", hashlib.sha256(self.signing.launcher(self.signing.PUBLIC)).hexdigest())
        with patch.object(sys, "argv", ["release_artifacts.py", "sign"]):
            release.main()

    def test_signed_matrix_and_unsigned_publication_gate(self):
        self.assertEqual(set(release.targets_for("0.7-alpha.4")), {"modernc", "mattn"})
        self.assertEqual(release.targets_for("0.7"), release.TARGETS)
        self.assertTrue(all(release.requires_signing(v) for v in (self.VERSION, "0.7", "0.10", "1.0")))
        self.assertFalse(release.requires_signing("0.6-alpha.1"))
        for name in self.signing.ASSETS:
            self.assertFalse((self.dist / name).exists())
        for mode in ("push-tag", "draft", "publish", "verify"):
            with (self.subTest(mode=mode), patch.object(sys, "argv", ["github-release.py", mode]),
                  patch.object(github, "preflight"), patch.object(github, "command") as command,
                  self.assertRaisesRegex(ValueError, "sign")):
                github.main()
            command.assert_not_called()

    def test_signed_metadata_and_upload(self):
        self.sign()
        # Public verification and upload must work with only the published PEM.
        self.signing.PUBLIC.unlink()
        self.signing.PRIVATE.unlink()
        self.signing.PASS.unlink()
        release.verify(self.dist, self.REVISION, self.VERSION)
        paths = github.asset_paths(self.dist, self.VERSION)
        self.assertEqual(len(paths), self.ARCHIVES + 4 + len(self.signing.ASSETS))
        self.assertEqual(json.loads(paths["release.json"].read_bytes())["track"],
                         "testing" if self.PRERELEASE else "stable")
        metadata = json.loads(paths["release-manifest.json"].read_bytes())
        sums = paths["SHA256SUMS.downloads"].read_text().splitlines()
        for name in self.signing.ASSETS:
            self.assertIn(name, metadata["files"])
            self.assertEqual(metadata["signed_assets"][name], release.sha(paths[name]))
            self.assertIn(f"{release.sha(paths[name])}  {name}", sums)
        candidate = delivery.verify_manifest(paths["release.json"].read_bytes(),
                                             paths["release.sig"].read_bytes(),
                                             paths["release.pub"], "v" + self.VERSION)
        self.assertEqual(candidate["sha256"], release.sha(self.archive))
        for name, path in paths.items():
            if not name.endswith(".tar.gz") or name.endswith("-source.tar.gz"):
                continue
            with tarfile.open(path) as archive:
                members = set(archive.getnames())
                for module in self.signing.MODULES:
                    self.assertEqual(any(m.endswith("/scripts/" + module) for m in members),
                                     path == self.archive)
                self.assertFalse(any(m.endswith((".key", ".pass", ".pub")) for m in members))
        draft = {"tag_name": "v" + self.VERSION, "draft": True, "prerelease": self.PRERELEASE,
                 "assets": [], "html_url": "https://example.invalid/release"}
        assets = [dict(name=name, state="uploaded", digest="sha256:" + release.sha(path))
                  for name, path in paths.items()]
        with (patch.object(sys, "argv", ["github-release.py", "draft"]),
              patch.object(github, "preflight"), patch.object(github, "verify_refs"),
              patch.object(github, "command") as command,
              patch.object(github, "find_release", side_effect=[draft, dict(draft, assets=assets)])):
            github.main()
        command.assert_called_once()
        self.assertEqual(command.call_args.args[:3], ("gh", "release", "upload"))
        self.assertEqual(set(command.call_args.args[6:]), {str(path) for path in paths.values()})

    def test_signing_requires_maintainer_pin_before_signing(self):
        with patch.object(self.signing, "package") as package:
            with self.assertRaisesRegex(ValueError, "pinned PEM"):
                self.sign(pin_fixture=False)
            package.assert_not_called()

    def test_launcher_is_reusable_but_installer_signature_is_tag_bound(self):
        self.sign()
        launcher = self.dist / self.signing.LAUNCHER
        self.assertNotIn(self.VERSION.encode(), launcher.read_bytes())
        key = self.dist / "release.pub"
        script_sig = (self.dist / (launcher.name + ".sig")).read_bytes()
        with self.assertRaises(ValueError):
            delivery._signature(launcher.read_bytes() + b"\n", script_sig, key)
        program = (self.dist / self.signing.INSTALLER).read_bytes()
        sig = (self.dist / (self.signing.INSTALLER + ".url.sig")).read_bytes()
        for tag, data in [("v0.7-alpha.1", program), ("v" + self.VERSION, program + b"x")]:
            with self.assertRaises(ValueError):
                delivery._signature(self.signing.installer_record(tag, data), sig, key)

    def test_launcher_rejects_bad_tag_before_downloading(self):
        script = self.signing.ROOT / "scripts" / self.signing.LAUNCHER
        # An empty argument list must fail safely even under nounset.
        for args in ([], ["0.7"], ["v0.7/other"], ["v0.7", "v0.8"], ["v0.7-alpha.01"]):
            with self.subTest(args=args):
                proc = subprocess.run(["bash", script, *args], cwd=self.root, timeout=5,
                                      capture_output=True, env={"PATH":"/usr/bin:/bin"})
                self.assertEqual(proc.returncode, 2)
                self.assertIn(b"Usage:", proc.stderr)

    def test_published_key_is_not_a_trust_anchor(self):
        self.sign()
        with patch.object(release, "PUBLIC_KEY_SHA256", "0" * 64):
            with self.assertRaisesRegex(ValueError, "pinned PEM"):
                release.verify(self.dist, self.REVISION, self.VERSION)

    def test_invalid_installer_rejected_even_with_rewritten_checksums(self):
        self.sign()
        (self.dist / self.signing.INSTALLER).write_bytes(b"replacement")
        metadata = json.loads((self.dist / "release-manifest.json").read_bytes())
        release.write_metadata(self.dist, metadata, signed=True)
        with (patch.object(sys, "argv", ["github-release.py", "publish"]),
              patch.object(github, "preflight"), patch.object(github, "command") as command,
              self.assertRaises((ValueError, subprocess.CalledProcessError))):
            github.main()
        command.assert_not_called()

    def test_failed_signature_is_not_published(self):
        before = (self.dist / "SHA256SUMS").read_bytes()
        with patch.object(self.signing, "verify", side_effect=ValueError("rejected")):
            with self.assertRaisesRegex(ValueError, "rejected"):
                self.sign()
        self.assertEqual((self.dist / "SHA256SUMS").read_bytes(), before)
        self.assertFalse(any((self.dist / name).exists() for name in self.signing.ASSETS))


class StableSignedPackagingTests(SignedPackagingTests):
    VERSION = "0.7"
    PRERELEASE = False
    ARCHIVES = 9


if __name__ == "__main__":
    unittest.main()
