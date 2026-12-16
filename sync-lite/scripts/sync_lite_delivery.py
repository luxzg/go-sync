"""Signed sync-lite app delivery. No side effects on import; no candidate execution.

Only pass candidates returned by verify_manifest/discover in a trusted process.
After a job boundary, rediscover the exact tag and compare the approved digest
before staging. A digest supplied by a client is not a signature.
"""

from contextlib import closing, nullcontext
import base64
import gzip
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
from urllib.parse import urlsplit
import zlib

_REPO = "luxzg/go-sync"
_SITE = f"https://github.com/{_REPO}/releases"
_API = f"https://api.github.com/repos/{_REPO}/releases"
_ASSET_HOSTS = {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}
_VERSION = re.compile(r"(?:0|[1-9][0-9]{0,7})\.(?:0|[1-9][0-9]{0,7})"
                      r"(?:\.(?:0|[1-9][0-9]{0,7}))?(?:-alpha\.(?:0|[1-9][0-9]{0,7}))?")
_SHA = re.compile("[0-9a-f]{64}")
_ENTRY = "scripts/sync-lite-admin.py"
_REQUIRED = {
    "sync-lite", "deploy/sync-lite.service.example", _ENTRY,
    "scripts/sync_lite_delivery.py", "scripts/sync_lite_maintenance.py",
    "scripts/sync_lite_setup.py",
}
_MAX_MANIFEST = 128 * 1024
_MAX_FILES = 256
_MAX_ARCHIVE = 64 * 1024 * 1024
_MAX_EXPANDED = 128 * 1024 * 1024
_CHUNK = 128 * 1024
_PAGE_SIZE = 50
_MAX_PAGES = 10


class NoSignedRelease(ValueError):
    """The channel still ends at a legacy, unsigned sync-lite release."""


def _require(ok, message="Invalid sync-lite release metadata"):
    if not ok:
        raise ValueError(message)


def _version_key(version):
    _require(isinstance(version, str) and _VERSION.fullmatch(version), "Invalid release version")
    core, sep, alpha = version.partition("-alpha.")
    numbers = tuple(map(int, core.split(".")))
    return (numbers + (0,))[:3] + (not sep, int(alpha) if sep else 0)


def _identity(version, revision, sha256, size):
    _version_key(version)
    _require(isinstance(revision, str) and re.fullmatch("[0-9a-f]{40}", revision))
    _require(isinstance(sha256, str) and _SHA.fullmatch(sha256))
    _require(type(size) is int and 0 < size <= _MAX_ARCHIVE)
    return {
        "version": version, "revision": revision, "size": size, "sha256": sha256,
        "name": f"sync-lite-{version}-linux-amd64.tar.gz", "notes": f"{_SITE}/tag/v{version}",
    }


def _candidate(value):
    _require(isinstance(value, dict))
    identity = _identity(value.get("version"), value.get("revision"),
                         value.get("sha256"), value.get("size"))
    digest = value.get("digest")
    _require(isinstance(digest, str) and _SHA.fullmatch(digest))
    expected = dict(identity, digest=digest)
    _require(value == expected)
    return expected


def _inventory(entries):
    _require(isinstance(entries, list) and 0 < len(entries) <= _MAX_FILES)
    paths = set()
    total = 0
    for item in entries:
        _require(isinstance(item, dict) and item.keys() == {"path", "mode", "size", "sha256"})
        path, mode, size = item["path"], item["mode"], item["size"]
        _require(isinstance(path, str) and len(path) <= 240 and path not in paths)
        parts = path.split("/")
        _require(len(parts) <= 8 and all(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.+-]*", p)
                                         for p in parts), "Unsafe package path")
        _require(type(mode) is int and mode in (0o644, 0o755), "Unexpected package mode")
        _require(path != "sync-lite" or mode == 0o755, "Expected an executable server")
        _require(type(size) is int and size >= 0 and (size or path not in _REQUIRED))
        _require(isinstance(item["sha256"], str) and _SHA.fullmatch(item["sha256"]))
        total += size
        paths.add(path)
    _require(total <= _MAX_EXPANDED and _REQUIRED <= paths, "Incomplete or oversized package")
    _require(all(str(parent) not in paths for path in paths for parent in Path(path).parents),
             "Package file conflicts with a directory")
    return sorted(entries, key=lambda item: item["path"])


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _manifest(identity, inventory_sha256):
    _require(isinstance(inventory_sha256, str) and _SHA.fullmatch(inventory_sha256))
    version = identity["version"]
    revision = identity["revision"]
    target = {
        "target": "linux-amd64", "format": "archive", "entryPoint": _ENTRY,
        "buildId": f"{revision}/linux-amd64/{version}", "probe": "sync-lite", "restart": True,
        "inventorySha256": inventory_sha256,
        "assets": [{
            "purpose": "both", "name": identity["name"],
            "size": identity["size"], "sha256": identity["sha256"],
        }],
    }
    component = {
        "id": "app", "version": version, "minUpdater": 1, "providesUpdater": 1,
        "state": {"from": [1], "to": 1, "steps": []},
        "config": {"from": [1], "to": 1, "steps": []},
        "hold": True, "rollback": "manual", "targets": [target],
    }
    data = {
        "format": 2, "product": "sync-lite", "provider": "github", "repository": _REPO,
        "track": "testing" if "-alpha." in version else "stable",
        "tag": "v" + version, "revision": revision, "components": [component],
    }
    return _canonical(data) + b"\n"


def _regular(path):
    stream = os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb")
    if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
        stream.close()
        raise ValueError("Expected a regular file")
    return stream


def _scan(source, prefix, output):
    # The release writer emits only simple file headers, no directories, links,
    # extended headers or sparse files. Parse one fixed-size header at a time
    # so extension records cannot expand before the size checks.
    entries = []
    remaining = _MAX_EXPANDED
    with gzip.GzipFile(fileobj=source, mode="rb") as stream:
        while True:
            header = stream.read(512)
            if header == bytes(512):
                # Require the second end marker and bounded, zero-only tar padding.
                padding = stream.read(10241)
                _require(512 <= len(padding) <= 10240 and len(padding) % 512 == 0
                         and not any(padding), "Invalid package trailer")
                break
            _require(len(header) == 512 and len(entries) < _MAX_FILES, "Invalid package header")
            member = tarfile.TarInfo.frombuf(header, "ascii", "strict")
            _require(member.type in (tarfile.REGTYPE, tarfile.AREGTYPE)
                     and not member.linkname and member.name.startswith(prefix)
                     and 0 <= member.size <= remaining, "Unexpected package member")
            remaining -= member.size
            path = member.name[len(prefix):]
            digest = hashlib.sha256()
            # Write to numbered private files until the entire inventory is validated.
            dest = (output / str(len(entries))).open("xb") if output else nullcontext()
            with dest as target:
                left = member.size
                while left:
                    block = stream.read(min(_CHUNK, left))
                    _require(block, "Truncated package member")
                    digest.update(block)
                    if target is not None:
                        target.write(block)
                    left -= len(block)
            padding = -member.size % 512
            _require(stream.read(padding) == bytes(padding), "Invalid member padding")
            entries.append({"path": path, "size": member.size, "mode": member.mode,
                            "sha256": digest.hexdigest()})
    return entries


def _inspect(version, revision, archive, candidate=None, output=None):
    _version_key(version)
    prefix = f"sync-lite-{version}-linux-amd64"
    _require(archive.name == prefix + ".tar.gz", "Wrong archive name")
    with _regular(archive) as source:
        size = os.fstat(source.fileno()).st_size
        _require(0 < size <= _MAX_ARCHIVE, "Invalid archive size")
        digest = hashlib.sha256()
        left = size
        while left:
            block = source.read(min(left, _CHUNK))
            _require(block, "Incomplete archive")
            digest.update(block)
            left -= len(block)
        _require(not source.read(1), "Archive changed")
        identity = _identity(version, revision, digest.hexdigest(), size)
        if candidate is not None:
            _require(dict(identity, digest=candidate["digest"]) == candidate, "Archive mismatch")
        source.seek(0)
        try:
            entries = _scan(source, prefix + "/", output)
        except (tarfile.TarError, gzip.BadGzipFile, EOFError, zlib.error, UnicodeError):
            raise ValueError("Invalid release archive") from None
        # Inventory hash covers compact, sorted-key JSON (no trailing newline)
        # of every relative path, integer mode, byte length and SHA-256, in path order.
        inventory_sha256 = hashlib.sha256(_canonical(_inventory(entries))).hexdigest()
        return _manifest(identity, inventory_sha256), entries


def make_manifest(version: str, revision: str, archive: Path) -> bytes:
    """Return canonical format-2 release.json bytes for detached Ed25519 signing."""
    return _inspect(version, revision, archive)[0]


def _signature(raw, sig, key):
    _require(isinstance(raw, bytes) and 0 < len(raw) <= _MAX_MANIFEST)
    _require(isinstance(sig, bytes) and len(sig) == 64, "Invalid signature size")
    with _regular(key) as source:
        pem = source.read(1025)
    lines = pem.splitlines()
    _require(len(pem) <= 1024 and len(lines) >= 3 and lines[0] == b"-----BEGIN PUBLIC KEY-----"
             and lines[-1] == b"-----END PUBLIC KEY-----", "Expected pinned public key")
    der = base64.b64decode(b"".join(lines[1:-1]), validate=True)
    # RFC 8410 SubjectPublicKeyInfo: id-Ed25519, absent parameters, 32 public bytes.
    _require(len(der) == 44 and der.startswith(bytes.fromhex("302a300506032b6570032100")),
             "Expected an Ed25519 public key")
    # OpenSSL 3.0's Ed25519 one-shot input must be a seekable file, not stdin.
    with tempfile.TemporaryDirectory(prefix="sync-lite-verify-") as work:
        root = Path(work)
        (root / "key").write_bytes(der)
        (root / "data").write_bytes(raw)
        (root / "signature").write_bytes(sig)
        result = subprocess.run(
            ["/usr/bin/openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-keyform", "DER",
             "-inkey", "key", "-sigfile", "signature", "-in", "data"],
            cwd=root, env={"PATH": "/usr/bin:/bin", "OPENSSL_CONF": "/dev/null"},
            timeout=10, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        _require(result.returncode == 0, "Invalid release signature")


def _json(raw):
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise ValueError("Invalid release JSON") from None


def _only(data, field):
    values = data.get(field)
    _require(isinstance(values, list) and len(values) == 1 and isinstance(values[0], dict))
    return values[0]


def verify_manifest(raw: bytes, sig: bytes, key: Path, tag: str) -> dict:
    """Authenticate exact bytes, then accept only the unique canonical encoding."""
    _signature(raw, sig, key)
    data = _json(raw)
    _require(isinstance(data, dict))
    component = _only(data, "components")
    target = _only(component, "targets")
    asset = _only(target, "assets")
    identity = _identity(component.get("version"), data.get("revision"),
                         asset.get("sha256"), asset.get("size"))
    _require(tag == "v" + identity["version"], "Release tag mismatch")
    # Rebuilding also rejects duplicate keys, type substitutions and unknown fields.
    _require(raw == _manifest(identity, target.get("inventorySha256")))
    return dict(identity, digest=hashlib.sha256(raw).hexdigest())


def _private_directory(directory):
    info = directory.lstat()
    _require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
             and not info.st_mode & 0o077, "Expected a private staging directory")


def unpack(candidate: dict, archive: Path, directory: Path) -> Path:
    """Publish the complete, verified root in a caller-owned empty private directory."""
    candidate = _candidate(candidate)
    _private_directory(directory)
    _require(not any(directory.iterdir()), "Extraction directory is not empty")
    _require(shutil.disk_usage(directory).free >= _MAX_EXPANDED, "Insufficient staging space")
    with tempfile.TemporaryDirectory(dir=directory) as work:
        staging = Path(work)
        raw, entries = _inspect(candidate["version"], candidate["revision"], archive, candidate, staging)
        _require(hashlib.sha256(raw).hexdigest() == candidate["digest"], "Signed inventory mismatch")
        tree = staging / "tree"
        tree.mkdir(mode=0o700)
        for index, entry in enumerate(entries):
            path = tree / entry["path"]
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            file = staging / str(index)
            file.chmod(entry["mode"])
            file.rename(path)
        root = directory / candidate["name"].removesuffix(".tar.gz")
        tree.rename(root)
        return root


def _download(url, limit, destination=None):
    """Fixed endpoints only. Do not follow API moves or copy headers to a CDN."""
    api = url.startswith(_API)
    _require(api or url.startswith(_SITE + "/download/"), "Unexpected release origin")
    deadline = time.monotonic() + (180 if destination else 45)
    for hop in range(4):
        _require(len(url) <= 8192 and url.isascii() and all(32 < ord(c) < 127 for c in url)
                 and "\\" not in url and "#" not in url, "Invalid release URL")
        try:
            parsed = urlsplit(url)
        except ValueError:
            raise ValueError("Invalid release redirect") from None
        allowed = _ASSET_HOSTS if hop else ({"api.github.com"} if api else {"github.com"})
        _require(parsed.scheme == "https" and parsed.netloc in allowed
                 and parsed.path.startswith("/") and not parsed.path.startswith("//"),
                 "Untrusted release redirect")
        path = parsed.path + ("?" + parsed.query if parsed.query else "")
        headers = {"User-Agent": "sync-lite-delivery", "Accept-Encoding": "identity"}
        if api:
            headers["Accept"] = "application/vnd.github+json"
        _require(time.monotonic() < deadline, "Release request timed out")
        try:
            # Direct HTTPS only: no proxy, credential, cookie or redirect handlers.
            with closing(http.client.HTTPSConnection(parsed.netloc, timeout=15)) as conn:
                conn.request("GET", path, headers=headers)
                with conn.getresponse() as response:
                    if not api and response.status in (301, 302, 303, 307, 308):
                        url = response.getheader("Location", "")
                        continue
                    _require(response.status == 200, f"GitHub request failed (HTTP {response.status})")
                    _require(response.getheader("Content-Encoding", "identity") == "identity",
                             "Unexpected release response encoding")
                    length = response.getheader("Content-Length")
                    if length is not None:
                        _require(response.getheader("Transfer-Encoding") is None
                                 and re.fullmatch("[0-9]{1,10}", length) and int(length) <= limit,
                                 "Invalid release response size")
                    size = 0
                    data = bytearray()
                    digest = hashlib.sha256()
                    while True:
                        chunk = response.read1(min(_CHUNK, limit - size + 1))
                        _require(time.monotonic() < deadline, "Release request timed out")
                        if not chunk:
                            break
                        size += len(chunk)
                        _require(size <= limit, "Release response exceeds size limit")
                        if destination is None:
                            data.extend(chunk)
                        else:
                            digest.update(chunk)
                            destination.write(chunk)
                    _require(size and (length is None or size == int(length)),
                             "Incomplete release response")
                    if destination is None:
                        return bytes(data)
                    return size, digest.hexdigest()
        except (OSError, http.client.HTTPException):
            # In particular, never report signed CDN query strings in errors.
            raise ValueError("Could not retrieve GitHub release data") from None
    raise ValueError("Too many release redirects")


def _eligible(release, channel):
    _require(isinstance(release, dict), "Invalid GitHub release")
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not tag.startswith("v") or not _VERSION.fullmatch(tag[1:]):
        return False
    # The fork can contain upstream releases with ordinary numeric version tags.
    # Either the publisher's title or the precise static asset identifies our app.
    assets = release.get("assets", [])
    _require(isinstance(assets, list) and all(isinstance(a, dict) for a in assets),
             "Invalid GitHub release assets")
    if (release.get("name") != "sync-lite " + tag[1:]
            and not any(a.get("name") == f"sync-lite-{tag[1:]}-linux-amd64.tar.gz" for a in assets)):
        return False
    alpha = "-alpha." in tag
    return (release.get("draft") is False and release.get("prerelease") is alpha
            and (channel == "testing" or not alpha))


def _page(number):
    url = f"{_API}?per_page={_PAGE_SIZE}&page={number}"
    page = _json(_download(url, 4 * 1024 * 1024))
    _require(isinstance(page, list) and len(page) <= _PAGE_SIZE
             and all(isinstance(r, dict) and isinstance(r.get("assets", []), list) for r in page),
             "Invalid GitHub release list")
    return page


def _snapshot(page):
    # Exclude volatile statistics such as asset download counts.
    return [
        (r.get("id"), r.get("tag_name"), r.get("name"), r.get("draft"), r.get("prerelease"),
         r.get("published_at"), r.get("updated_at"),
         [(a.get("id"), a.get("name"), a.get("size"), a.get("digest"))
          for a in r.get("assets", []) if isinstance(a, dict)])
        for r in page
    ]


def _select(channel):
    changed = "GitHub releases changed during discovery; check again"
    first = _page(1)
    eligible = {}
    for number in range(1, _MAX_PAGES + 1):
        page = first if number == 1 else _page(number)
        for release in page:
            if _eligible(release, channel):
                tag = release["tag_name"]
                order = _version_key(tag[1:])
                _require(order not in eligible, changed)
                eligible[order] = tag
        if len(page) < _PAGE_SIZE:
            break
    else:
        raise ValueError("Too many release pages to select a version safely")
    _require(_snapshot(first) == _snapshot(_page(1)), changed)
    _require(eligible, "No matching GitHub release")
    return eligible[max(eligible)]


def discover(channel: str, key: Path, tag: str | None = None) -> dict:
    """Explicit, anonymous release lookup. Never fall back after verification failure."""
    _require(channel in ("stable", "testing"), "Unknown update channel")
    if tag is not None:
        _require(isinstance(tag, str) and tag.startswith("v") and _VERSION.fullmatch(tag[1:])
                 and (channel == "testing" or "-alpha." not in tag), "Invalid tag for channel")
        release = _json(_download(_API + "/tags/" + tag, 4 * 1024 * 1024))
        _require(_eligible(release, channel) and release["tag_name"] == tag, "No matching GitHub release")
        selected = tag
    else:
        selected = _select(channel)
    if _version_key(selected[1:]) <= _version_key("0.6.1"):
        raise NoSignedRelease("Only legacy unsigned releases are available for this selection")
    # Never trust URLs or release text from the API, even for an explicit lookup.
    base = f"{_SITE}/download/{selected}/"
    raw = _download(base + "release.json", _MAX_MANIFEST)
    sig = _download(base + "release.sig", 64)
    return verify_manifest(raw, sig, key, selected)


def fetch(candidate: dict, directory: Path) -> Path:
    """Publish a verified compressed file only, never overwrite a prior download."""
    candidate = _candidate(candidate)
    _private_directory(directory)
    name = candidate["name"]
    path = directory / name
    _require(not path.is_symlink() and not path.exists(), "Release already staged")
    _require(shutil.disk_usage(directory).free >= candidate["size"], "Insufficient download space")
    url = f"{_SITE}/download/v{candidate['version']}/{name}"
    with tempfile.NamedTemporaryFile(dir=directory) as tmp:
        size, digest = _download(url, candidate["size"], tmp)
        _require(size == candidate["size"] and digest == candidate["sha256"],
                 "Downloaded release mismatch")
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)
    return path
