#!/usr/bin/python3 -I
"""Disposable Debian 12 amd64 tests. No host sudo, mounts or SSH configuration.

check    Inspect local prerequisites only. KVM optional; TCG is slower.
prepare  Cache one checksum-pinned Debian cloud image in .release-vm/.
fixtures Offline: build pinned 0.6.1 and alpha.4, plus working-tree 0.7.
         Sign with a disposable Ed25519 key. Needs cached Go modules.
test     Offline: alpha.4 CLI/web updates, 0.7 launcher fresh/adoption and
         interrupted backup/recovery in five guests. TLS, DNS, service and
         trust changes are guest-only. Requires guest curl.

Supply only synthetic inputs in .release-vm/vm-fixtures (see FIXTURES).
Directories must be owned by the caller; no group/world-writable inputs.
The fixture public key authenticates a test build, not a production release.
No guest output is forwarded. Each guest expires after 15 minutes.
"""

from contextlib import contextmanager
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".release-vm"
LEGACY_COMMIT = "615e79e4eca69e4069c26e604f0e2b269d5406df"
BASELINE_COMMIT = "f95e23e29a9fa87651f75df530ebec2a56e2ebbe"
VERSION = "0.7-alpha.4"
NEXT = "0.7"
UPDATE = f"sync-lite-{NEXT}-linux-amd64.tar.gz"
SDK = Path.home() / "sdk/go1.27.5/bin/go"
UNIT = "deploy/sync-lite.service.example"
ADMIN = "scripts/sync-lite-admin.py"
BUILD = "20260722-2547"
IMAGE = f"debian-12-genericcloud-amd64-{BUILD}.qcow2"
URL = f"https://cloud.debian.org/images/cloud/bookworm/{BUILD}/{IMAGE}"
# https://cdimage.debian.org/cdimage/cloud/bookworm/20260722-2547/SHA512SUMS
SHA512 = (
    "ddc98e22b1c0e6647369fba51e285af155f3f19438f372577fb148817e586eed"
    "10526240aa71abc44a836679bf6f8c70ba3d092d945989905abc0c81907b97b0"
)
MIB = 1024**2
INITIAL = {
    "installer.pyz": 128 * MIB,
    "installer.pyz.sig": 64,
    "installer.pyz.url.sig": 64,
    "release.pub": 4096,
    "legacy": 128 * MIB,
    "legacy.service": 16384,
    "legacy-admin": MIB,
}
PREVIOUS = {**INITIAL, UPDATE: 64 * MIB, "release.json": 128 * 1024, "release.sig": 64}
INSTALLER = "sync-lite-install-linux-amd64.pyz"
LAUNCH = {"first-install.sh": MIB, "first-install.sh.sig": 64, INSTALLER: 64 * MIB,
          INSTALLER + ".sig": 64, INSTALLER + ".url.sig": 64}
FIXTURES = {**PREVIOUS, **LAUNCH}
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": "/nonexistent"}
TOOLS = ("qemu-system-x86_64", "qemu-img", "ssh", "ssh-keygen", "genisoimage",
         "curl", "timeout", "git", "openssl", "readelf")
QUIET = dict(env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check():
    missing = [tool for tool in TOOLS if not shutil.which(tool, path=ENV["PATH"])]
    require(not missing, "Missing commands: " + ", ".join(missing))
    require(sys.platform == "linux" and os.uname().machine == "x86_64", "Requires Linux x86-64")
    accel = "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg"
    print(f"Host tools present; selected acceleration: {accel}.", flush=True)
    return accel


def directory(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and not info.st_mode & 0o022, "Expected an owned, non-writable-by-others directory")


def regular(path, limit):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit
            and not info.st_mode & 0o022, f"Unsafe or invalid input: {path.name}")


def verify_image(path):
    regular(path, 512 * MIB)
    digest = hashlib.sha512()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(MIB), b""):
            digest.update(chunk)
    require(digest.hexdigest() == SHA512, "Debian image checksum mismatch; refusing to boot")


def run(work, *args, timeout=30):
    subprocess.run(args, cwd=work, stdin=subprocess.DEVNULL, timeout=timeout, check=True, **QUIET)


def prepare():
    target = CACHE / IMAGE
    if not os.path.lexists(target):
        require(shutil.disk_usage(CACHE).free >= 600 * MIB, "Need 600 MiB free for preparation")
        print("Downloading pinned Bookworm cloud image...", flush=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            run(tmp, "curl", "-q", "--fail", "--silent", "--proto", "=https",
                "--proto-redir", "=https", "--location", "--max-redirs", "3",
                "--connect-timeout", "20", "--max-time", "600", "--max-filesize",
                str(512 * MIB), "--output", IMAGE, URL, timeout=610)
            source = Path(tmp) / IMAGE
            verify_image(source)
            source.chmod(0o400)
            os.link(source, target)  # Atomic, no clobber on concurrent prepare.
    verify_image(target)
    print("Debian image SHA-512 verified.")


def archived_source(work, revision):
    """Export only pinned public build and packaging inputs, never a checkout."""
    require(revision in (LEGACY_COMMIT, BASELINE_COMMIT), "Unexpected baseline")
    src = work / revision
    src.mkdir()
    paths = ["go.mod", "go.sum", "sync-lite/go.mod", "sync-lite/go.sum",
             "sync-lite/" + UNIT, "sync-lite/" + ADMIN]
    if revision == BASELINE_COMMIT:
        paths.extend("sync-lite/scripts/" + name for name in (
            "release_signing.py", "sync_lite_delivery.py", "sync_lite_setup.py",
            "sync_lite_maintenance.py", "first-install.sh"))
    paths.extend(f":(glob){name}/*.go" for name in (
        "auth", "cache", "command", "datastore", "schema/protobuf/sync_pb", "sync-lite"))
    archive = work / (revision + ".tar")
    subprocess.run(["git", "archive", "--format=tar", f"--output={archive}",
                    revision, "--", *paths, ":(exclude,glob)**/*_test.go"],
                   cwd=ROOT.parent, env=dict(ENV, GIT_CONFIG_NOSYSTEM="1", GIT_OPTIONAL_LOCKS="0",
                                            GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0"),
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=60, check=True)
    with tarfile.open(archive, "r:") as tar:
        for item in tar:
            if item.isdir():
                continue
            name = Path(item.name)
            require(item.isfile() and not name.is_absolute() and ".." not in name.parts,
                    "Unsafe baseline archive member")
            path = src / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(item) as source, path.open("xb") as dest:
                shutil.copyfileobj(source, dest)
    return src / "sync-lite"


def build_binary(work, source, output, version):
    main = source / "main.go"
    content = main.read_text()
    match = re.search(r'^\s*version\s*=\s*"([^"]+)"\s*$', content, re.M)
    require(match and match[1] == version, f"Expected sync-lite {version} sources")
    env = dict(ENV, GOENV="off", GOWORK="off", GOTOOLCHAIN="local", GOOS="linux",
               GOARCH="amd64", GOAMD64="v1", CGO_ENABLED="0", GOPROXY="off",
               GOMODCACHE=str(Path.home() / "go/pkg/mod"), GOCACHE=str(work / "go-cache"),
               GOPATH=str(work / "go"), GOTMPDIR=str(work), GOTELEMETRY="off")
    # Avoid VCS discovery in the working tree. These are never publishable artifacts.
    subprocess.run([SDK, "build", "-trimpath", "-buildvcs=false", "-mod=readonly",
                    "-o", output, "."], cwd=source, env=env, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600, check=True)
    info = subprocess.check_output([SDK, "version", "-m", output], env=env,
                                   stderr=subprocess.DEVNULL, timeout=30)
    require(info and info.splitlines()[0].endswith(b": go1.27.5") and b"CGO_ENABLED=0" in info
            and b"GOARCH=amd64" in info and b"GOOS=linux" in info, "Unexpected VM build identity")
    linkage = subprocess.check_output(["readelf", "-d", output], env=ENV,
                                      stderr=subprocess.DEVNULL, timeout=30)
    require(b"(NEEDED)" not in linkage, "VM binary has dynamic dependencies")


@contextmanager
def baseline_signer(source):
    # The pinned package() and verify() import delivery by its unqualified name.
    # Never put the archive on sys.path or leave its modules in the current build.
    def load(name):
        spec = importlib.util.spec_from_file_location(
            "_vm_baseline_" + name, source / "scripts" / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    previous = sys.modules.get("sync_lite_delivery")
    sys.modules["sync_lite_delivery"] = load("sync_lite_delivery")
    try:
        yield load("release_signing")
    finally:
        if previous is None:
            sys.modules.pop("sync_lite_delivery", None)
        else:
            sys.modules["sync_lite_delivery"] = previous


def signed_build(work, source, signer, version, secret, public):
    import release_artifacts

    binary = work / "sync-lite"
    build_binary(work, source, binary, version)
    prefix = f"sync-lite-{version}-linux-amd64"
    archive = work / (prefix + ".tar.gz")
    entries = [(prefix + "/sync-lite", binary.read_bytes(), 0o755)]
    for name in [UNIT, *("scripts/" + module for module in signer.MODULES)]:
        path = source / name
        require(not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= MIB,
                f"Missing or invalid installer input: {name}")
        entries.append((prefix + "/" + name, path.read_bytes(), 0o755 if name == ADMIN else 0o644))
    release_artifacts.write_archive(archive, entries)
    # Use a content-derived synthetic revision, not the commit of a different tree.
    revision = BASELINE_COMMIT if version == VERSION else release_artifacts.sha(archive)[:40]
    signed = work / version
    signed.mkdir()
    signer.package(archive, version, revision, signed, secret, public)
    require((signed / "release.pub").read_bytes() == public.read_bytes(), "VM key mismatch")
    return signed


def installer_fixture(work, inputs):
    import release_signing

    public = work / "test.pub"
    secret = work / "test.key"
    run(work, "openssl", "genpkey", "-algorithm", "ED25519", "-out", secret)
    run(work, "openssl", "pkey", "-in", secret, "-pubout", "-out", public)
    baseline = archived_source(work, BASELINE_COMMIT)
    with baseline_signer(baseline) as signer:
        signed = signed_build(work, baseline, signer, VERSION, secret, public)
    for suffix in ("", ".sig", ".url.sig"):
        (signed / (INSTALLER + suffix)).rename(inputs / ("installer.pyz" + suffix))
    (signed / "release.pub").rename(inputs / "release.pub")
    print(f"Building and signing working-tree {NEXT} update and launcher...", flush=True)
    update = signed_build(work, ROOT, release_signing, NEXT, secret, public)
    for name in ("release.json", "release.sig", *LAUNCH):
        (update / name).rename(inputs / name)
    (work / UPDATE).rename(inputs / UPDATE)


def publish_fixtures(inputs):
    # Only replace an existing, complete set in the reserved cache directory.
    dest = CACHE / "vm-fixtures"
    require({p.name for p in inputs.iterdir()} == set(FIXTURES), "Unexpected generated files")
    for name, limit in FIXTURES.items():
        regular(inputs / name, limit)
        (inputs / name).chmod(0o600)
    if not os.path.lexists(dest):
        inputs.rename(dest)
        return
    directory(dest)
    prior = f"sync-lite-{VERSION}-linux-amd64.tar.gz"
    prior_files = (set(FIXTURES) - {UPDATE}) | {prior}
    require({p.name for p in dest.iterdir()} in (set(), set(INITIAL), set(PREVIOUS), set(FIXTURES), prior_files),
            "Refusing to overwrite an unexpected fixture directory")
    for path in dest.iterdir():
        regular(path, FIXTURES[UPDATE if path.name == prior else path.name])
    previous = inputs.parent / "previous"
    dest.rename(previous)
    try:
        inputs.rename(dest)
    except BaseException:
        previous.rename(dest)
        raise


def fixtures():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "scripts"))
    require(os.access(SDK, os.X_OK), "Missing SDK: ~/sdk/go1.27.5/bin/go")
    require(shutil.disk_usage(CACHE).free >= 3 * 1024 * MIB, "Need 3 GiB free to build fixtures")
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        work = Path(tmp)
        inputs = work / "outputs"
        inputs.mkdir(mode=0o700)
        print("Building static 0.6.1 from the pinned archive...", flush=True)
        legacy = archived_source(work, LEGACY_COMMIT)
        build_binary(work, legacy, inputs / "legacy", "0.6.1")
        shutil.copyfile(legacy / UNIT, inputs / "legacy.service")
        shutil.copyfile(legacy / ADMIN, inputs / "legacy-admin")
        print(f"Building and signing the {VERSION} VM installer...", flush=True)
        installer_fixture(work, inputs)
        publish_fixtures(inputs)
    print("Synthetic VM fixtures ready; disposable signing key removed.")


def snapshot(work):
    fixtures = CACHE / "vm-fixtures"
    directory(fixtures)
    inputs = work / "inputs"
    inputs.mkdir()
    for name, limit in FIXTURES.items():
        src = fixtures / name
        regular(src, limit)
        shutil.copyfile(src, inputs / name)
        (inputs / name).chmod(0o600)
        regular(inputs / name, limit)
    return inputs


def seed(work, inputs, port):
    for key in ("client", "host"):
        run(work, "ssh-keygen", "-q", "-t", "ed25519", "-C", "vm", "-N", "", "-f", key)
    host_pub = (work / "host.pub").read_text().strip()
    (work / "known_hosts").write_text(f"[127.0.0.1]:{port} {host_pub}\n")
    config = {
        "users": [{"name": "tester", "shell": "/bin/bash", "lock_passwd": True,
                   "sudo": "ALL=(ALL) NOPASSWD:ALL",
                   "ssh_authorized_keys": [(work / "client.pub").read_text().strip()]}],
        "ssh_pwauth": False,
        "disable_root": True,
        "ssh_keys": {"ed25519_private": (work / "host").read_text(), "ed25519_public": host_pub},
        "package_update": False,
        "package_upgrade": False,
    }
    (work / "user-data").write_text("#cloud-config\n" + json.dumps(config) + "\n")
    (work / "meta-data").write_text("instance-id: release-vm\nlocal-hostname: release-vm\n")
    # NoCloud seed and the fixed test inputs share one read-only virtio disk.
    run(work, "genisoimage", "-quiet", "-output", "seed.iso", "-volid", "cidata",
        "-r", "-J", "user-data", "meta-data", str(inputs))


def machine(accel, port):
    return [
        "timeout", "--kill-after=5s", "900s", "qemu-system-x86_64",
        "-accel", accel, "-cpu", "host" if accel == "kvm" else "max",
        "-smp", "2", "-m", "1536", "-nodefaults", "-no-user-config",
        "-display", "none", "-serial", "null", "-monitor", "none", "-no-reboot",
        "-drive", "if=virtio,format=qcow2,file=overlay.qcow2",
        "-drive", "if=virtio,format=raw,readonly=on,file=seed.iso",
        "-nic", f"user,model=virtio-net-pci,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{port}-:22",
    ]


def ssh(port):
    return [
        "ssh", "-T", "-F", "/dev/null", "-i", "client", "-p", str(port),
        "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
        "-o", "StrictHostKeyChecking=yes", "-o", "UserKnownHostsFile=known_hosts",
        "-o", "GlobalKnownHostsFile=/dev/null", "-o", "HostKeyAlgorithms=ssh-ed25519",
        "-o", "ClearAllForwardings=yes", "-o", "ConnectTimeout=5", "tester@127.0.0.1",
    ]


def wait_for_boot(vm, work, client):
    deadline = time.monotonic() + 420
    while time.monotonic() < deadline:
        require(vm.poll() is None, "QEMU exited during boot")
        try:
            if subprocess.run([*client, "true"], cwd=work, stdin=subprocess.DEVNULL,
                              timeout=10, **QUIET).returncode == 0:
                return
        except subprocess.TimeoutExpired:
            pass
        time.sleep(2)
    raise RuntimeError("Timed out waiting for authenticated guest SSH")


def stop_machine(vm):
    if vm.poll() is not None:
        return
    # Only the timeout supervisor and its QEMU child share this process group.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(vm.pid, sig)
        except ProcessLookupError:
            pass
        try:
            vm.wait(timeout=8)
            return
        except subprocess.TimeoutExpired:
            continue
    raise RuntimeError("Guest supervisor did not exit")


# Executed only by the unprivileged user in the disposable guest. No fixture
# content is interpolated into commands. Stage names are the only diagnostics.
STAGE = r"""
test "$(id -u)" != 0
sudo -n cloud-init status --wait
sudo -n mount -o ro,nosuid,nodev,noexec /dev/vdb /mnt
sudo -n install -d -m 0755 /tmp/release-vm
"""

PIN_BASELINE = r"""
sudo -n install -d -m 0755 /etc/sync-lite-trust
cd /tmp/release-vm
sudo -n install -m 0644 /mnt/installer.pyz /mnt/installer.pyz.sig /mnt/installer.pyz.url.sig /mnt/release.pub .
sudo -n install -m 0644 release.pub /etc/sync-lite-trust/release.pub
test "$(stat -c %u /etc/sync-lite-trust/release.pub)" = 0
openssl pkeyutl -verify -rawin -pubin -inkey release.pub -in installer.pyz -sigfile installer.pyz.sig
sudo -n install -d -m 0700 /tmp/release-vm/baseline
sudo -n cp installer.pyz installer.pyz.url.sig release.pub baseline/
"""

LEGACY = r"""
sudo -n useradd --system --user-group --home-dir /var/lib/sync-lite --no-create-home \
    --shell /usr/sbin/nologin sync-lite
sudo -n install -d -m 0700 -o sync-lite -g sync-lite /var/lib/sync-lite
sudo -n install -d -m 0700 /etc/sync-lite
sudo -n tee /tmp/release-vm/original.env >/dev/null <<'ENV'
LISTEN_ADDR=127.0.0.1:8295
SQLITE_PATH=/var/lib/sync-lite/sync-lite.db
ENV
sudo -n install -m 0600 /tmp/release-vm/original.env /etc/sync-lite/sync-lite.env
sudo -n install -m 0755 /mnt/legacy /usr/local/bin/sync-lite
sudo -n install -m 0755 /mnt/legacy-admin /usr/local/sbin/sync-lite-admin
sudo -n install -m 0644 /mnt/legacy.service /etc/systemd/system/sync-lite.service
sudo -n systemctl daemon-reload
sudo -n systemctl enable --now sync-lite.service
"""

PROBE = r"""
tls=0
probe() {
    /usr/bin/python3 -I - "$tls" <<'PY'
import http.client
import sys
import time
client = http.client.HTTPSConnection if sys.argv[1] == "1" else http.client.HTTPConnection
for alias in ("/command/", "/v2/command/"):
    for attempt in range(30):
        conn = client("127.0.0.1", 8295, timeout=3)
        try:
            conn.request("POST", alias, body=b"")
            if conn.getresponse().status != 401:
                raise SystemExit(1)
            break
        except ConnectionRefusedError:
            time.sleep(1)
        finally:
            conn.close()
    else:
        raise SystemExit(1)
PY
    systemctl is-active --quiet sync-lite.service
    pid=$(systemctl show sync-lite.service -p MainPID --value)
    test "$pid" -gt 1
    sudo -n /usr/bin/test "/proc/$pid/exe" -ef /usr/local/bin/sync-lite
    identity=$(/usr/local/bin/sync-lite --version)
    [[ $identity == "sync-lite $1 (sqlite: modernc; linux/amd64; go"* ]]
}
"""

SEED_ROW = r"""
probe "$version"
sudo -n systemctl stop sync-lite.service
sudo -n -u sync-lite /usr/bin/python3 -I - <<'PY'
import sqlite3
with sqlite3.connect("file:/var/lib/sync-lite/sync-lite.db?mode=rw", uri=True) as db:
    db.execute("INSERT INTO sync_entities(client_id,id,version,data_type,specifics) "
               "VALUES('fixture','sentinel',1,32904,X'010203')")
PY
sudo -n systemctl start sync-lite.service
probe "$version"
"""

VERIFY = r"""
probe "$version"
systemctl is-active --quiet sync-lite-maintenance.socket
key=/etc/sync-lite-trust/release.pub
sudo -n test ! -L "$key"
test "$(sudo -n stat -c '%u:%a' "$key")" = 0:644
sudo -n cmp /mnt/release.pub "$key"
sudo -n /usr/local/sbin/sync-lite-admin status | /usr/bin/python3 -I -c '
import json, sys
status = json.load(sys.stdin)
if not (status["running"] == status["installed"] == sys.argv[2] and
        status["channel"] == sys.argv[1] and status["job"]["phase"] == "succeeded"):
    raise SystemExit(1)
' "$channel" "$version"
sudo -n -u sync-lite /usr/bin/python3 -I - <<'PY'
import sqlite3
with sqlite3.connect("file:/var/lib/sync-lite/sync-lite.db?mode=ro", uri=True) as db:
    if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise SystemExit(1)
    db.execute("SELECT id FROM sync_entities LIMIT 1")
PY
"""

VERIFY_BACKUP = r"""
sudo -n cmp /tmp/release-vm/original.env /etc/sync-lite/sync-lite.env
sudo -n /usr/bin/python3 -I - "$version" <<'PY'
from pathlib import Path
import filecmp
import shutil
import sqlite3
import sys
import tempfile

before = Path("/tmp/release-vm")
backup, = Path("/var/backups/sync-lite").glob("pre-" + sys.argv[1] + ".*")
if (backup / "INCOMPLETE").exists():
    raise SystemExit(1)
if not (before / "binary").exists():
    binary, admin = "/mnt/legacy", "/mnt/legacy-admin"
else:
    binary, admin = before / "binary", before / "admin"
for original, saved in [(binary, "sync-lite-previous"), (admin, "previous-admin"),
                        (before / "original.env", "config/sync-lite.env")]:
    if not filecmp.cmp(original, backup / saved, shallow=False):
        raise SystemExit(1)

# Open the backup only on scratch storage, retaining any WAL.
with tempfile.TemporaryDirectory() as tmp:
    copy = shutil.copytree(backup / "state", Path(tmp) / "state")
    for directory in (copy, Path("/var/lib/sync-lite")):
        with sqlite3.connect((directory / "sync-lite.db").as_uri() + "?mode=ro", uri=True) as db:
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise SystemExit(1)
            rows = db.execute("SELECT version,data_type,specifics FROM sync_entities "
                              "WHERE client_id='fixture' AND id='sentinel'").fetchall()
            if rows != [(1, 32904, bytes.fromhex("010203"))]:
                raise SystemExit(1)
PY
"""

RESTART = r"""
before=$(systemctl show sync-lite.service -p InvocationID --value)
test -n "$before"
sudo -n systemctl restart sync-lite.service
test "$before" != "$(systemctl show sync-lite.service -p InvocationID --value)"
"""


# Only sent over the pinned SSH connection. No host listener or trust changes.
MIRROR = r"""
cd /tmp/release-vm
test -r /mnt/release.sig
printf '127.0.0.1 github.com api.github.com\n' | sudo -n tee -a /etc/hosts >/dev/null
sudo -n openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=vm-mirror \
    -addext 'subjectAltName=DNS:github.com,DNS:api.github.com' -keyout mirror.key -out mirror.crt
sudo -n install -m 0644 mirror.crt /usr/local/share/ca-certificates/vm-mirror.crt
sudo -n tee mirror.py >/dev/null <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
import ssl

version = "0.7"
archive = f"sync-lite-{version}-linux-amd64.tar.gz"
release = dict(id=2, name="sync-lite " + version, tag_name="v" + version,
               draft=False, prerelease=False, assets=[dict(name=archive)])
api = "/repos/luxzg/go-sync/releases"
routes = {
    ("api.github.com", api + "?per_page=50&page=1"): json.dumps([release]).encode(),
    ("api.github.com", api + "/tags/v" + version): json.dumps(release).encode(),
}
installer = "sync-lite-install-linux-amd64.pyz"
for name in ("release.json", "release.sig", archive, "release.pub", "first-install.sh",
             "first-install.sh.sig", installer, installer + ".url.sig", installer + ".sig"):
    routes["github.com", "/luxzg/go-sync/releases/download/v" + version + "/" + name] = (
        Path("/mnt") / name).read_bytes()

class Mirror(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        data = routes.get((self.headers.get("Host"), self.path))
        if data is None:
            return self.send_error(404)
        if self.path.endswith("/" + installer):
            Path("served-installer").touch()
        if self.path.endswith("/" + installer + ".url.sig"):
            Path("served-url-signature").touch()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain("mirror.crt", "mirror.key")
with HTTPServer(("127.0.0.1", 443), Mirror) as server:
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    server.serve_forever()
PY
sudo -n update-ca-certificates
sudo -n systemd-run --unit=vm-mirror --property=RuntimeMaxSec=900 \
    --working-directory=/tmp/release-vm /usr/bin/python3 -I /tmp/release-vm/mirror.py
/usr/bin/python3 -I - <<'PY'
import socket, ssl, time
for host in ("api.github.com", "github.com"):
    assert socket.gethostbyname(host) == "127.0.0.1"
    for attempt in range(20):
        try:
            with socket.create_connection(("127.0.0.1", 443), timeout=3) as sock:
                ssl.create_default_context().wrap_socket(sock, server_hostname=host).close()
            break
        except ConnectionRefusedError:
            time.sleep(1)
    else:
        raise SystemExit(1)
PY
"""

GET_LAUNCHER = r"""
cd /tmp/release-vm
tag=v0.7
sudo -n /usr/bin/curl -q -fsSLO --proto "=https" --max-redirs 3 --max-time 60 \
        --max-filesize 65536 --fail-early \
        "https://github.com/luxzg/go-sync/releases/download/$tag/{release.pub,first-install.sh,first-install.sh.sig}" || exit 1
"""

CHECK_LAUNCHER = r"""
cd /tmp/release-vm
for asset in release.pub first-install.sh first-install.sh.sig; do
    sudo -n cmp "/mnt/$asset" "$asset"
done
sudo -n openssl pkeyutl -verify -rawin -pubin -inkey release.pub \
    -in first-install.sh -sigfile first-install.sh.sig
test ! -e /etc/sync-lite-trust
test ! -L /etc/sync-lite-trust
"""

WEB_CONFIG = r"""
cd /tmp/release-vm
sudo -n openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=vm-admin \
    -addext 'subjectAltName=IP:127.0.0.1,IP:10.0.2.15' -keyout admin.key -out admin.crt
sudo -n install -m 0644 admin.crt /usr/local/share/ca-certificates/vm-admin.crt
sudo -n update-ca-certificates
sudo -n install -o sync-lite -g sync-lite -m 0600 admin.key admin.crt /var/lib/sync-lite/
sudo -n /usr/bin/python3 -I - <<'PY'
from pathlib import Path
import os, secrets, subprocess
os.umask(0o077)
password = secrets.token_urlsafe(32)
Path("login").write_text(password)
encoded = subprocess.check_output(["runuser", "-u", "sync-lite", "--",
    "/usr/local/bin/sync-lite", "--hash-admin-password"], input=password, text=True).strip()
with Path("/etc/sync-lite/sync-lite.env").open("a") as f:
    f.write("TLS_CERT_FILE=/var/lib/sync-lite/admin.crt\nTLS_KEY_FILE=/var/lib/sync-lite/admin.key\n"
            "ADMIN_UI=1\nADMIN_WEB_UPDATES=1\nCHAIN_ADMIN_ADDR=10.0.2.15:8296\n"
            "CHAIN_ADMIN_PASSWORD_HASH=" + encoded + "\n")
PY
sudo -n systemctl restart sync-lite.service
tls=1
probe 0.7-alpha.4
"""

BEFORE_UPDATE = r"""
cd /tmp/release-vm
sudo -n install -m 0600 /usr/local/bin/sync-lite binary
sudo -n install -m 0600 /usr/local/sbin/sync-lite-admin admin
sudo -n install -m 0600 /etc/sync-lite/sync-lite.env original.env
systemctl show sync-lite.service -p InvocationID --value | sudo -n tee invocation >/dev/null
test -s invocation
"""

WEB_UPDATE = r"""
cd /tmp/release-vm
sudo -n /usr/bin/python3 -I - <<'PY'
from html.parser import HTMLParser
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlencode
import hashlib
import sys

class Forms(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.forms = {}
        self.current = None
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form" and attrs.get("method") == "post":
            self.current = self.forms[attrs["action"]] = {}
        if tag == "input" and self.current is not None and attrs.get("type") == "hidden":
            self.current[attrs["name"]] = attrs["value"]

    def handle_endtag(self, tag):
        if tag == "form":
            self.current = None

headers = {"Origin": "https://10.0.2.15:8296", "Content-Type": "application/x-www-form-urlencoded"}

def request(path, fields=None, expected=200):
    conn = HTTPSConnection("10.0.2.15", 8296, timeout=60)
    try:
        body = urlencode(fields) if fields else None
        conn.request("POST" if fields else "GET", path, body, headers)
        response = conn.getresponse()
        assert response.status == expected
        if expected == 303:
            assert response.getheader("Location") == "/about"
        if path == "/login":
            headers["Cookie"] = response.getheader("Set-Cookie").split(";", 1)[0]
        return response.read(262144).decode()
    finally:
        conn.close()

stage = 71
try:
    password = Path("login").read_text()
    Path("login").unlink()
    request("/login", {"username":"admin", "password":password, "return":"about"}, 303)
    page = request("/about")
    for stage, action in enumerate(("check", "review", "install"), 72):
        path = "/updates/" + action
        fields = Forms(page).forms[path]
        assert fields["csrf"]
        if action == "install":
            archive = Path("/mnt/sync-lite-0.7-linux-amd64.tar.gz")
            assert "0.7" in page and hashlib.sha256(archive.read_bytes()).hexdigest() in page
            Path("request").write_text(fields["requestId"])
        page = request(path, fields, 303 if action == "install" else 200)
except Exception:
    sys.exit(stage)
PY
"""

WAIT_UPDATE = r"""
cd /tmp/release-vm
sudo -n /usr/bin/python3 -I - <<'PY'
from pathlib import Path
import json, subprocess, tarfile, time
deadline = time.monotonic() + 180
while time.monotonic() < deadline:
    status = json.loads(subprocess.check_output(["/usr/local/sbin/sync-lite-admin", "status"], timeout=15))
    job = status["job"]
    assert job["version"] == "0.7"
    if Path("request").exists():
        assert job["requestId"] == Path("request").read_text()
    if job["phase"] == "succeeded":
        break
    if job["phase"] in ("failed", "canceled", "recovery_required"):
        raise SystemExit(75)
    time.sleep(2)
else:
    raise SystemExit(1)
name = "sync-lite-0.7-linux-amd64"
with tarfile.open("/mnt/" + name + ".tar.gz", "r:gz") as archive:
    assert archive.extractfile(name + "/sync-lite").read() == Path("/usr/local/bin/sync-lite").read_bytes()
PY
test "$(cat invocation)" != "$(systemctl show sync-lite.service -p InvocationID --value)"
"""


# Guest-only fault injection at the exact boundary before SQLite verification.
INTERRUPT_BACKUP = r"""
sudo -n /usr/bin/python3 -I - <<'PY'
import os, secrets, sys
from pathlib import Path
os.umask(0o077)
sys.path.insert(0, "/usr/local/sbin/sync-lite-admin")
import sync_lite_admin as admin
import sync_lite_maintenance as m

def interrupt(backup):
    assert (backup / "INCOMPLETE").is_file()
    assert m.load()["job"]["phase"] == "backing_up"
    admin.run("systemctl", "restart", admin.SERVICE, timeout=30)
    assert admin.property_value("ConditionResult") == "no"
    assert admin.property_value("ActiveState") == "inactive"
    assert admin.property_value("MainPID") == "0"
    raise KeyboardInterrupt

with m.lock():
    state = m.load()
    offer = m.check(admin, state)["candidate"]
    plan = m.review(admin, state, offer["id"])
    admin.verify_sqlite = interrupt
    try:
        m.update(admin, state, plan["planId"], secrets.token_hex(16), lambda result: None)
    except KeyboardInterrupt:
        assert m.load()["job"]["phase"] == "backing_up"
        assert (Path(state["backupPath"]) / "INCOMPLETE").is_file()
        assert admin.property_value("DropInPaths") == ""
    else:
        raise AssertionError("Expected interrupted backup")
PY
sudo -n cmp /tmp/release-vm/binary /usr/local/bin/sync-lite
sudo -n cmp /tmp/release-vm/admin /usr/local/sbin/sync-lite-admin
if sudo -n /usr/local/sbin/sync-lite-admin recover; then exit 1; fi
sudo -n systemctl start sync-lite.service
probe "$version"
sudo -n /usr/local/sbin/sync-lite-admin recover
sudo -n /usr/local/sbin/sync-lite-admin status | /usr/bin/python3 -I -c '
import json, sys
s = json.load(sys.stdin)
assert s["job"]["phase"] == "canceled" and not s["backup"]
assert s["running"] == s["installed"] == sys.argv[1]
' "$version"
sudo -n -u sync-lite /usr/bin/python3 -I - <<'PY'
import sqlite3
with sqlite3.connect("file:/var/lib/sync-lite/sync-lite.db?mode=ro", uri=True) as db:
    assert db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
    assert db.execute("SELECT hex(specifics) FROM sync_entities WHERE id='sentinel'").fetchall() == [("010203",)]
PY
"""


def steps(adopt, bootstrap=False, interrupted=False):
    yield "guest preparation", STAGE
    if not bootstrap:
        yield "pin key and verify alpha.4 installer", PIN_BASELINE
    if adopt:
        yield "legacy service and synthetic database", "version=0.6.1\n" + LEGACY + SEED_ROW
        answers = "y\n"  # No CHAIN_REVIEW, just confirm adoption.
    else:
        # Admin off, default mode and port, acknowledge HTTP, stable, confirm.
        answers = "\n\n\ny\n\ny\n"
    if bootstrap:
        yield "guest-only TLS release mirror", MIRROR
        yield "download launcher, signature and key", GET_LAUNCHER
        yield "check downloads, launcher signature and absent trust", CHECK_LAUNCHER
        command = f"bash first-install.sh v{NEXT}"
    else:
        command = (f"/usr/bin/python3 -I /tmp/release-vm/baseline/installer.pyz --release-tag v{VERSION} "
                   "--installer-key /tmp/release-vm/baseline/release.pub")
    yield "signed installer", (
        f"cd /tmp/release-vm\nsudo -n {command} <<'ANSWERS'\n" + answers + "ANSWERS\n")
    if bootstrap:
        yield "confirm both launcher downloads", (
            "test -f /tmp/release-vm/served-installer\ntest -f /tmp/release-vm/served-url-signature")
    channel = "stable"
    version = NEXT if bootstrap else VERSION
    checks = f"version={version}\nchannel={channel}\n" + VERIFY + (VERIFY_BACKUP if adopt else "")
    yield "status, identity, persisted key and data", checks
    yield "restart and recheck", RESTART + checks
    if bootstrap:
        return
    yield "guest-only TLS release mirror", MIRROR
    if adopt:
        channel = "testing"
        yield "select testing channel", "sudo -n /usr/local/sbin/sync-lite-admin channel testing"
        yield "enable HTTPS LAN admin and web updates", WEB_CONFIG
    else:
        yield "seed synthetic database", f"version={VERSION}\n" + SEED_ROW
    yield "capture pre-update identity", BEFORE_UPDATE
    if interrupted:
        yield "blocked restart, interrupted backup and manual recovery", f"version={VERSION}\n" + INTERRUPT_BACKUP
        return
    if adopt:
        yield "web login, check, review and confirm", WEB_UPDATE
    else:
        yield "CLI check", f"sudo -n /usr/local/sbin/sync-lite-admin check | grep -F 'Available: {NEXT} '"
        yield "CLI confirm update", "sudo -n /usr/local/sbin/sync-lite-admin update <<< y"
    yield "wait for successful job and verify replacement", WAIT_UPDATE
    checks = f"version={NEXT}\nchannel={channel}\ntls={int(adopt)}\n" + VERIFY + VERIFY_BACKUP
    yield "verify update, backup and preserved row", checks
    yield "restart updated service and recheck", RESTART + checks


def exercise(work, inputs, accel, adopt, bootstrap=False, interrupted=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        seed(work, inputs, port)
        run(work, "qemu-img", "create", "-f", "qcow2", "-F", "qcow2",
            "-b", str(CACHE / IMAGE), "overlay.qcow2", "6G")
    client = ssh(port)
    vm = subprocess.Popen(machine(accel, port), cwd=work, stdin=subprocess.DEVNULL,
                          start_new_session=True, **QUIET)
    try:
        wait_for_boot(vm, work, client)
        for stage, script in steps(adopt, bootstrap, interrupted):
            print(f"  {stage}", flush=True)
            result = subprocess.run([*client, "/bin/bash -seu -o pipefail"], cwd=work,
                                    input=(PROBE + script).encode("ascii"), timeout=240, **QUIET)
            if result.returncode:
                # Only expose fixed stage names and process status, not guest output.
                if script == WEB_UPDATE:
                    stage = {71: "admin login/about", 72: "web check", 73: "web review",
                             74: "web install confirmation"}.get(result.returncode, stage)
                elif script == WAIT_UPDATE and result.returncode == 75:
                    stage = "maintenance job did not complete successfully"
                raise RuntimeError(f"Guest failure: {stage} (exit {result.returncode})")
    finally:
        stop_machine(vm)


def test(accel):
    require(shutil.disk_usage(CACHE).free >= 7 * 1024 * MIB, "Need 7 GiB free for disposable VM")
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        inputs = snapshot(Path(tmp))
        for scenario, options in (
                ("interrupted-backup", dict(adopt=False, interrupted=True)),
                ("fresh-cli", dict(adopt=False)), ("adoption-web", dict(adopt=True)),
                ("launcher-fresh", dict(adopt=False, bootstrap=True)),
                ("launcher-adoption", dict(adopt=True, bootstrap=True))):
            verify_image(CACHE / IMAGE)
            print(f"Booting {scenario} guest...", flush=True)
            work = Path(tmp) / scenario
            work.mkdir()
            exercise(work, inputs, accel, **options)
            shutil.rmtree(work)
            print(f"{scenario}: passed", flush=True)


def interrupt(signum, frame):
    raise KeyboardInterrupt


def main(args):
    if not args:
        print(__doc__)
        return
    require(args in (["check"], ["prepare"], ["fixtures"], ["test"]),
            "Expected check, prepare, fixtures or test")
    accel = check()
    if args == ["check"]:
        return
    require(os.geteuid() != 0, "Use an unprivileged host account")
    os.umask(0o077)
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
    if args != ["test"]:
        CACHE.mkdir(mode=0o700, exist_ok=True)
    directory(CACHE)
    lock = os.open(CACHE, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args == ["prepare"]:
            prepare()
        elif args == ["fixtures"]:
            fixtures()
        else:
            test(accel)
    finally:
        os.close(lock)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (RuntimeError, ValueError) as error:
        sys.exit(str(error))
    except subprocess.CalledProcessError as error:
        sys.exit(f"{Path(error.cmd[0]).name} failed with status {error.returncode}; see last stage above")
    except subprocess.TimeoutExpired:
        sys.exit("VM validation step timed out")
    except OSError as error:
        sys.exit(f"VM input or host operation failed ({error.strerror}); check cache and fixture files")
    except KeyboardInterrupt:
        sys.exit("VM validation interrupted")
