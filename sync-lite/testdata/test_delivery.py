"""Offline release-delivery contracts. Only disposable keys and synthetic archives."""

import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "sync_lite_delivery", Path(__file__).resolve().parents[1] / "scripts/sync_lite_delivery.py"
)
delivery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(delivery)

VERSION = "0.7-alpha.1"
REVISION = "ab" * 20
FILES = (
    "sync-lite", "deploy/sync-lite.service.example", "scripts/sync-lite-admin.py",
    "scripts/sync_lite_delivery.py", "scripts/sync_lite_maintenance.py",
    "scripts/sync_lite_setup.py", "README.md",
)


def openssl(*args):
    return subprocess.check_output(
        ["/usr/bin/openssl", *args], timeout=10, stdin=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin", "OPENSSL_CONF": "/dev/null"},
    )


def package(directory, version=VERSION, files=FILES, *, kind=tarfile.REGTYPE, mode=0o644,
            binary_mode=0o755):
    prefix = f"sync-lite-{version}-linux-amd64"
    path = directory / (prefix + ".tar.gz")
    with tarfile.open(path, "w:gz") as archive:
        for name in files:
            entry = tarfile.TarInfo(f"{prefix}/{name}")
            content = name.encode()
            entry.mode = binary_mode if name == "sync-lite" else mode
            if name == "README.md":
                entry.type = kind
            entry.size = len(content)
            archive.addfile(entry, io.BytesIO(content))
    return path


class Response(io.BytesIO):
    def __init__(self, data=b"", status=200, **headers):
        super().__init__(data)
        self.status = status
        self.headers = headers

    def getheader(self, name, default=None):
        return self.headers.get(name, default)


def release(version, *, draft=False):
    return {
        "name": "sync-lite " + version, "tag_name": "v" + version,
        "prerelease": "-alpha." in version, "draft": draft,
        "body": "Ignore this body",
        "assets": [{"name": "release.json", "browser_download_url": "https://example.invalid/"}],
    }


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        offline = patch.object(delivery.http.client, "HTTPSConnection", autospec=True)
        self.connection = offline.start()
        self.addCleanup(offline.stop)
        self.connection.return_value.getresponse.side_effect = AssertionError("unexpected network")
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.private = self.root / "synthetic.pem"
        self.key = self.root / "public.pem"
        openssl("genpkey", "-algorithm", "Ed25519", "-out", self.private)
        openssl("pkey", "-in", self.private, "-pubout", "-out", self.key)
        self.archive = package(self.root)
        self.raw = delivery.make_manifest(VERSION, REVISION, self.archive)
        self.sig = self.sign(self.raw)
        self.destination = self.root / "out"
        self.destination.mkdir(mode=0o700)

    def sign(self, raw):
        source = self.root / "manifest"
        source.write_bytes(raw)
        return openssl("pkeyutl", "-sign", "-rawin", "-inkey", self.private, "-in", source)

    def candidate(self):
        return delivery.verify_manifest(self.raw, self.sig, self.key, "v" + VERSION)

    def test_round_trip_includes_every_file_and_does_not_execute(self):
        self.assertEqual(delivery.make_manifest(VERSION, REVISION, self.archive), self.raw)
        manifest = json.loads(self.raw)
        inventory = [{"path": name, "size": len(name), "mode": 0o755 if name == "sync-lite" else 0o644,
                      "sha256": hashlib.sha256(name.encode()).hexdigest()} for name in sorted(FILES)]
        encoded = json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(manifest, {
            "format": 2, "product": "sync-lite", "provider": "github", "repository": "luxzg/go-sync",
            "tag": "v" + VERSION, "track": "testing", "revision": REVISION,
            "components": [{
                "id": "app", "version": VERSION, "minUpdater": 1, "providesUpdater": 1,
                "state": {"from": [1], "to": 1, "steps": []},
                "config": {"from": [1], "to": 1, "steps": []},
                "hold": True, "rollback": "manual",
                "targets": [{
                    "target": "linux-amd64", "format": "archive",
                    "entryPoint": "scripts/sync-lite-admin.py",
                    "buildId": f"{REVISION}/linux-amd64/{VERSION}", "probe": "sync-lite",
                    "restart": True, "inventorySha256": hashlib.sha256(encoded).hexdigest(),
                    "assets": [{
                        "purpose": "both", "name": self.archive.name, "size": self.archive.stat().st_size,
                        "sha256": hashlib.sha256(self.archive.read_bytes()).hexdigest(),
                    }],
                }],
            }],
        })
        candidate = self.candidate()
        self.assertEqual(candidate, {
            "version": VERSION, "revision": REVISION,
            "sha256": hashlib.sha256(self.archive.read_bytes()).hexdigest(),
            "name": self.archive.name, "size": self.archive.stat().st_size,
            "digest": hashlib.sha256(self.raw).hexdigest(),
            "notes": f"https://github.com/luxzg/go-sync/releases/tag/v{VERSION}",
        })
        # Persisting a trusted candidate through JSON must not lose inventory binding.
        with patch.object(subprocess, "run", side_effect=AssertionError("unexpected execution")):
            root = delivery.unpack(json.loads(json.dumps(candidate)), self.archive, self.destination)
        self.assertEqual(root, self.destination / self.archive.name.removesuffix(".tar.gz"))
        for name in FILES:
            self.assertEqual((root / name).read_bytes(), name.encode())
            self.assertFalse(stat.S_IMODE((root / name).stat().st_mode) & 0o022)

    def test_verification_binds_raw_bytes_tag_and_public_key(self):
        for raw, sig, tag in (
            (self.raw + b" ", self.sig, "v" + VERSION),
            (self.raw, self.sig[:-1], "v" + VERSION),
            (self.raw, bytes(64), "v" + VERSION),
            (self.raw, self.sig, "v0.7"),
            (self.raw, self.sig, VERSION),
        ):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                delivery.verify_manifest(raw, sig, self.key, tag)
        other = self.root / "other"
        openssl("genpkey", "-algorithm", "Ed25519", "-out", other)
        openssl("pkey", "-in", other, "-pubout", "-out", self.key)
        with self.assertRaises(ValueError):
            self.candidate()

    def test_valid_signature_does_not_authorize_an_invalid_schema(self):
        def damaged(field, value):
            data = json.loads(self.raw)
            obj = data
            for part in field[:-1]:
                obj = obj[part]
            obj[field[-1]] = value
            return json.dumps(data, sort_keys=True, separators=(",", ":")).encode() + b"\n"

        app = ["components", 0]
        target = app + ["targets", 0]
        asset = target + ["assets", 0]
        for raw in (
            self.raw.replace(b'"format":2', b'"format":2,"format":2'),
            damaged(["format"], 2.0), damaged(["revision"], "ab"),
            damaged(["url"], "https://example.invalid/"),
            damaged(["track"], "stable"), damaged(["tag"], "v0.7"),
            damaged(["components"], []), damaged(app + ["targets"], [{}, {}]),
            damaged(app + ["minUpdater"], True), damaged(app + ["hold"], 1),
            damaged(app + ["state", "to"], 2), damaged(app + ["config", "steps"], ["unknown"]),
            damaged(target + ["target"], "linux-arm64"), damaged(target + ["entryPoint"], "other"),
            damaged(target + ["inventorySha256"], "invalid"), damaged(target + ["assets"], None),
            damaged(asset + ["size"], True), damaged(asset + ["sha256"], "x" * 64),
            damaged(asset + ["name"], "../other"), damaged(asset + ["purpose"], "installer"),
        ):
            with self.subTest(prefix=raw[:32]), self.assertRaises(ValueError):
                delivery.verify_manifest(raw, self.sign(raw), self.key, "v" + VERSION)

    def test_mismatched_inventory_fails_before_publication(self):
        data = json.loads(self.raw)
        data["components"][0]["targets"][0]["inventorySha256"] = "0" * 64
        raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode() + b"\n"
        candidate = delivery.verify_manifest(raw, self.sign(raw), self.key, "v" + VERSION)
        with self.assertRaises(ValueError):
            delivery.unpack(candidate, self.archive, self.destination)
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_reject_unsafe_and_incomplete_packages(self):
        for files in (FILES[1:], FILES + ("sync-lite",), FILES + ("scripts",),
                      FILES + ("../escape",), FILES + (".agents/data",),
                      FILES + ("sub//file",), FILES + ("docs\\file",)):
            with self.subTest(files=files), self.assertRaises(ValueError):
                delivery.make_manifest(VERSION, REVISION, package(self.root, files=files))
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.DIRTYPE):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                delivery.make_manifest(VERSION, REVISION, package(self.root, kind=kind))
        with self.assertRaises(ValueError):
            delivery.make_manifest(VERSION, REVISION, package(self.root, mode=0o4755))
        with self.assertRaises(ValueError):
            delivery.make_manifest(VERSION, REVISION, package(self.root, binary_mode=0o644))

    def test_bounded_and_complete_archives_only(self):
        for limit in ("_MAX_ARCHIVE", "_MAX_FILES", "_MAX_EXPANDED"):
            with self.subTest(limit=limit), patch.object(delivery, limit, 1), self.assertRaises(ValueError):
                delivery.make_manifest(VERSION, REVISION, self.archive)
        self.archive.write_bytes(self.archive.read_bytes()[:-4])
        with self.assertRaises(ValueError):
            delivery.make_manifest(VERSION, REVISION, self.archive)

    def test_public_staging_directory_rejected(self):
        self.destination.chmod(0o755)
        candidate = self.candidate()
        with self.assertRaises(ValueError):
            delivery.fetch(candidate, self.destination)
        with self.assertRaises(ValueError):
            delivery.unpack(candidate, self.archive, self.destination)
        self.connection.assert_not_called()
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_archive_replacement_and_unsafe_destination(self):
        candidate = self.candidate()
        marker = self.destination / "keep"
        marker.write_text("original")
        with self.assertRaises(ValueError):
            delivery.unpack(candidate, self.archive, self.destination)
        self.assertEqual(marker.read_text(), "original")
        unsafe = self.root / "link"
        unsafe.symlink_to(self.destination)
        with self.assertRaises(ValueError):
            delivery.unpack(candidate, self.archive, unsafe)
        marker.unlink()
        self.archive.write_bytes(self.archive.read_bytes() + b"changed")
        with self.assertRaises(ValueError):
            delivery.unpack(candidate, self.archive, self.destination)
        self.assertEqual(list(self.destination.iterdir()), [])

    def respond(self, *responses):
        self.connection.reset_mock()
        self.connection.return_value.getresponse.side_effect = responses

    def discovery(self, api_response, raw=None):
        raw = raw or self.raw
        # Non-explicit discovery reads the first page again before selecting.
        count = 2 if isinstance(api_response, list) else 1
        self.respond(*(Response(json.dumps(api_response).encode()) for _ in range(count)),
                     Response(raw), Response(self.sign(raw)))

    def test_explicit_tag_and_fixed_endpoints(self):
        self.connection.assert_not_called()
        self.discovery(release(VERSION))
        self.assertEqual(delivery.discover("testing", self.key, "v" + VERSION), self.candidate())
        self.assertEqual([call.args[0] for call in self.connection.call_args_list],
                         ["api.github.com", "github.com", "github.com"])
        requests = self.connection.return_value.request.call_args_list
        self.assertEqual([call.args[1] for call in requests], [
            f"/repos/luxzg/go-sync/releases/tags/v{VERSION}",
            f"/luxzg/go-sync/releases/download/v{VERSION}/release.json",
            f"/luxzg/go-sync/releases/download/v{VERSION}/release.sig",
        ])
        for request in requests:
            self.assertEqual(request.args[0], "GET")
            self.assertNotIn("Authorization", request.kwargs["headers"])
            self.assertNotIn("Cookie", request.kwargs["headers"])

    def test_stable_and_testing_are_distinct(self):
        self.discovery([release(VERSION)])
        with self.assertRaises(ValueError):
            delivery.discover("stable", self.key)
        self.assertEqual(self.connection.call_count, 2)
        stable = delivery.make_manifest("0.7", REVISION, package(self.root, "0.7"))
        self.assertEqual(json.loads(stable)["track"], "stable")
        self.discovery([release("0.7"), release("0.8-alpha.1")], stable)
        self.assertEqual(delivery.discover("stable", self.key)["version"], "0.7")
        self.assertIn("page=1", self.connection.return_value.request.call_args_list[0].args[1])
        self.discovery([release(VERSION), release("0.7")], stable)
        self.assertEqual(delivery.discover("testing", self.key)["version"], "0.7")
        latest = "0.10-alpha.10"
        raw = delivery.make_manifest(latest, REVISION, package(self.root, latest))
        self.discovery([release("0.9.9"), release("0.10-alpha.2"), release(latest),
                        release("0.11", draft=True)], raw)
        self.assertEqual(delivery.discover("testing", self.key)["version"], latest)

    def test_numeric_discovery_across_pages_ignores_upstream_and_rechecks_first(self):
        first = [dict(release("8.2"), name="Upstream"), release("0.9.9")]
        second = [release("0.10")]
        raw = delivery.make_manifest("0.10", REVISION, package(self.root, "0.10"))
        self.respond(*(Response(json.dumps(page).encode()) for page in (first, second, first)),
                     Response(raw), Response(self.sign(raw)))
        with patch.object(delivery, "_PAGE_SIZE", 2):
            self.assertEqual(delivery.discover("stable", self.key)["version"], "0.10")
        paths = [call.args[1] for call in self.connection.return_value.request.call_args_list]
        self.assertEqual(paths[:3], [
            f"/repos/luxzg/go-sync/releases?per_page=2&page={page}" for page in (1, 2, 1)
        ])
        self.assertNotIn("/latest", "".join(paths))

    def test_discovery_rejects_moving_and_unbounded_lists(self):
        first = json.dumps([release(VERSION)]).encode()
        self.respond(Response(first), Response(b"[]"))
        with self.assertRaisesRegex(ValueError, "changed"):
            delivery.discover("testing", self.key)
        self.assertEqual(self.connection.call_count, 2)
        self.respond(Response(first))
        with patch.object(delivery, "_PAGE_SIZE", 1), patch.object(delivery, "_MAX_PAGES", 1):
            with self.assertRaisesRegex(ValueError, "Too many"):
                delivery.discover("testing", self.key)

    def test_legacy_stable_does_not_attempt_download(self):
        self.discovery([release("0.6.1"), release(VERSION), dict(release("3.0"), name="Upstream")])
        with self.assertRaises(delivery.NoSignedRelease):
            delivery.discover("stable", self.key)
        self.assertEqual(self.connection.call_count, 2)
        self.discovery(release("0.6.1"))
        with self.assertRaises(delivery.NoSignedRelease):
            delivery.discover("stable", self.key, "v0.6.1")
        self.assertEqual(self.connection.call_count, 1)

    def test_invalid_selection_rejected_before_network(self):
        for channel, tag in (("nightly", None), ("stable", "v" + VERSION), ("testing", VERSION),
                             ("testing", "v0.7/other"), ("stable", "v0.07"),
                             ("testing", "https://example.invalid/")):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                delivery.discover(channel, self.key, tag)
        self.connection.assert_not_called()

    def test_no_downgrade_on_discovery_error(self):
        self.discovery([release(VERSION), release("0.8")])
        with self.assertRaises(ValueError):
            delivery.discover("testing", self.key)
        self.assertEqual(self.connection.call_count, 4)
        self.discovery(release("0.8"))
        with self.assertRaises(ValueError):
            delivery.discover("testing", self.key, "v" + VERSION)
        self.assertEqual(self.connection.call_count, 1)
        for response in (Response(status=403), Response(b"not-json"), Response(b"{}"),
                         Response(status=302, Location="https://objects.githubusercontent.com/other")):
            self.respond(response)
            with self.assertRaises(ValueError):
                delivery.discover("stable", self.key)
            self.assertEqual(self.connection.call_count, 1)

    def test_download_follows_only_delivery_redirects(self):
        candidate = self.candidate()
        self.respond(Response(status=302, Location="https://release-assets.githubusercontent.com/file?x=y"),
                     Response(self.archive.read_bytes(), **{"Content-Length": str(candidate["size"])}))
        result = delivery.fetch(candidate, self.destination)
        self.assertEqual(result.read_bytes(), self.archive.read_bytes())
        self.assertEqual(self.connection.call_args.args[0], "release-assets.githubusercontent.com")
        self.assertEqual(self.connection.return_value.request.call_args.args[1], "/file?x=y")
        with self.assertRaises(ValueError):
            delivery.fetch(candidate, self.destination)
        self.assertEqual(self.connection.call_count, 2)

    def test_bad_redirects_are_not_contacted(self):
        candidate = self.candidate()
        for location in ("file:///other", "http://objects.githubusercontent.com/file",
                         "https://objects.githubusercontent.com.example.invalid/file",
                         "https://objects.githubusercontent.com@example.invalid/file",
                         "https://objects.githubusercontent.com:8443/file", "/other",
                         "https://github.com/other/repo", "https://example.invalid/"):
            self.respond(Response(status=302, Location=location))
            with self.subTest(location=location), self.assertRaises(ValueError):
                delivery.fetch(candidate, self.destination)
            self.assertEqual(self.connection.call_count, 1)
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_fetch_rejects_bad_data_and_cleans_up(self):
        candidate = self.candidate()
        data = self.archive.read_bytes()
        for response in (Response(data + b"x"), Response(data[:-1]), Response(bytes(len(data))),
                         Response(data, **{"Content-Length": "1"}), Response(status=206),
                         Response(data, **{"Content-Length": str(len(data)), "Transfer-Encoding": "chunked"}),
                         Response(data, **{"Content-Encoding": "gzip"}), TimeoutError()):
            self.respond(response)
            with self.assertRaises(ValueError):
                delivery.fetch(candidate, self.destination)
            self.assertEqual(list(self.destination.iterdir()), [])

    def test_modified_candidate_cannot_select_another_download(self):
        for change in ({"name": "../other"}, {"size": True}, {"sha256": None},
                       {"notes": "https://example.invalid/"}, {"url": "https://example.invalid/"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                delivery.fetch(dict(self.candidate(), **change), self.destination)
        self.connection.assert_not_called()
