"""Independent, single-writer maintenance for signed sync-lite releases."""
from contextlib import contextmanager
import datetime
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
import zipfile

import sync_lite_delivery as delivery
import sync_lite_setup as setup

KEY = Path("/etc/sync-lite-trust/release.pub")
ADMIN = Path("/usr/local/sbin/sync-lite-admin")
HOME = Path("/var/lib/sync-lite-maintenance")
STATE = HOME / "state.json"
SOCKET = "/run/sync-lite-maintenance.sock"
LOCK = Path("/run/sync-lite-admin.lock")
SOCKET_UNIT = "sync-lite-maintenance.socket"
DEFINITIONS = {
    SOCKET_UNIT: """[Unit]
Description=Local sync-lite maintenance requests
[Socket]
ListenStream=/run/sync-lite-maintenance.sock
SocketUser=root
SocketGroup=sync-lite
SocketMode=0660
Accept=yes
MaxConnections=8
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
""",
    "sync-lite-maintenance@.service": """[Unit]
Description=One local sync-lite maintenance request
[Service]
Type=exec
ExecStart=/usr/local/sbin/sync-lite-admin worker
StandardInput=socket
StandardOutput=journal
StandardError=journal
UMask=0077
RuntimeMaxSec=35min
PrivateTmp=true
NoNewPrivileges=true
ProtectHome=true
""",
}
TERMINAL = {"succeeded", "failed", "canceled"}
MODULES = ("sync-lite-admin.py", "sync_lite_delivery.py", "sync_lite_maintenance.py", "sync_lite_setup.py")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def timestamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024**2), b""):
            h.update(block)
    return h.hexdigest()


def write(path, data, mode=0o600):
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        target = Path(temp) / "new"
        with target.open("xb") as f:
            f.write(data)
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
        os.replace(target, path)
        fd = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def save(state):
    write(STATE, json.dumps(state, sort_keys=True).encode())


def load():
    return json.loads(STATE.read_bytes())


@contextmanager
def lock():
    with os.fdopen(os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "w") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def active(state):
    return bool(state.get("job") and state["job"]["phase"] not in TERMINAL)


def phase(state, name, message):
    state["job"].update(phase=name, message=message, changed=timestamp())
    save(state)


def process_env(pid):
    data = Path(f"/proc/{pid}/environ").read_bytes()
    allowed = {"LISTEN_ADDR", "TLS_CERT_FILE", "ADMIN_WEB_UPDATES", "CHAIN_REVIEW", "ADMIN_UI"}
    return {os.fsdecode(k): os.fsdecode(v) for entry in data.split(b"\0")
            for k, sep, v in [entry.partition(b"=")] if sep and os.fsdecode(k) in allowed}


def probe(admin, receipt):
    # Match the systemd process, binary and pinned local certificate. No
    # credentials, production chain or public health endpoint are involved.
    pid = admin.running_pid()
    require(digest(admin.BIN) == receipt["binary"] and digest(ADMIN) == receipt["helper"],
            "Installed software differs from the accepted build")
    env = process_env(pid)
    host, _, port = env.get("LISTEN_ADDR", ":8295").rpartition(":")
    host = host.strip("[]")
    host = {"": "127.0.0.1", "0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
    cert = env.get("TLS_CERT_FILE")
    if cert:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
        ctx.load_verify_locations(cafile=str(admin.STATE / cert))
        conn = http.client.HTTPSConnection(host, int(port), timeout=3, context=ctx)
    else:
        conn = http.client.HTTPConnection(host, int(port), timeout=3)
    try:
        conn.request("POST", "/command/", body=b"")
        require(conn.getresponse().status == 401, "Sync route not ready")
    finally:
        conn.close()
    require(pid == admin.running_pid(), "Service restarted during verification")
    return receipt["version"]


def ready(admin, receipt):
    require(admin.installed_version("sync-lite") == receipt["version"],
            "Installed binary reports a different version")
    deadline = time.monotonic() + 45
    while True:
        try:
            pid = admin.running_pid()
            probe(admin, receipt)
            time.sleep(2)
            require(pid == admin.running_pid(), "Startup was unstable")
            return
        except (ValueError, OSError, subprocess.SubprocessError, http.client.HTTPException):
            if time.monotonic() >= deadline:
                raise ValueError("Did not verify the new service; inspect local status") from None
            time.sleep(1)


def status(admin, state):
    receipt = state.get("receipt", {})
    running = ""
    if receipt and not active(state):
        try:
            running = probe(admin, receipt)
        except (ValueError, OSError, subprocess.SubprocessError, http.client.HTTPException):
            pass
    return dict(installed=receipt.get("version", ""), running=running,
                channel=state["channel"], lastCheck=state.get("lastCheck",""),
                backup=state.get("backup",""), candidate=state.get("candidate"), job=state.get("job"))


def cli_program(root):
    import io
    buf = io.BytesIO()
    buf.write(b"#!/usr/bin/python3 -I\n")
    with zipfile.ZipFile(buf, "w") as z:
        for name in MODULES:
            z.writestr(zipfile.ZipInfo(name.replace("-", "_")), (root / "scripts" / name).read_bytes())
        z.writestr(zipfile.ZipInfo("__main__.py"), b"import sync_lite_admin as admin\nadmin.entry()\n")
    return buf.getvalue()


def check_engine(admin):
    admin.secure_root_path(ADMIN.parent)
    if os.path.lexists(ADMIN):
        admin.secure_root_path(ADMIN)
    for name, body in DEFINITIONS.items():
        path = admin.UNIT.parent / name
        if os.path.lexists(path):
            admin.secure_root_path(path)
            require(path.read_text() == body, "Unexpected maintenance unit override")


def install_engine(admin, program):
    check_engine(admin)
    for name, body in DEFINITIONS.items():
        path = admin.UNIT.parent / name
        if not os.path.lexists(path):
            write(path, body.encode(), 0o644)
    write(ADMIN, program, 0o755)
    admin.run("systemctl", "daemon-reload", timeout=60)
    admin.run("systemctl", "enable", "--now", SOCKET_UNIT, timeout=60)
    admin.run("systemctl", "is-active", "--quiet", SOCKET_UNIT)


def check_installation(admin, state):
    require(not active(state), "Pending maintenance; inspect status and recover first")
    require(digest(KEY) == state["key"], "Trusted key changed")
    admin.check_update_layout()
    return probe(admin, state["receipt"])


def install(admin, state, candidate, root, fresh=None, enable_web=False):
    check_engine(admin)
    require(digest(root / "deploy/sync-lite.service.example") == admin.UNIT_SHA256,
            "Service layout changed; manual migration required")
    binary = root / "sync-lite"
    program = cli_program(root)
    receipt = dict(version=candidate["version"], tag="v" + candidate["version"],
                   digest=candidate["digest"], binary=digest(binary),
                   helper=hashlib.sha256(program).hexdigest(), revision=candidate["revision"])
    state["pending"] = receipt
    phase(state, "preparing", "Preparing verified release")

    def progress(step, backup):
        state["backupPath"] = str(backup)
        if step == "installing":
            state["backup"] = "Verified " + timestamp()
        phase(state, step, step.replace("_"," ").capitalize())

    def activate(backup):
        if backup and ADMIN.is_file():
            admin.secure_root_path(ADMIN)
            write(backup / "previous-admin", ADMIN.read_bytes())
        if enable_web:
            config = admin.ENV_FILE.read_bytes()
            write(admin.ENV_FILE, config + b"\nADMIN_WEB_UPDATES=1\n")
        install_engine(admin, program)

    if fresh is not None:
        phase(state, "installing", "Installing service and maintenance helper")
        admin.fresh_install(binary, fresh, activate)
        if not fresh["start"]:
            phase(state, "pending_start", "Configure HTTPS and start the service, then use recover")
            return
    else:
        admin.backup_and_update(binary, receipt["version"], activate=activate, progress=progress)
    phase(state, "probing", "Verifying restarted service")
    ready(admin, receipt)
    complete(state)


def complete(state):
    state["receipt"] = state.pop("pending")
    clear_offer(state)
    phase(state, "succeeded", "Restart and running build verified")


def begin(state, version, request_id):
    state.pop("backupPath", None)
    state.pop("backup", None)
    job = dict(id=secrets.token_hex(16), version=version, requestId=request_id)
    state["job"] = job
    state.setdefault("requests", {})[request_id] = job["id"]
    phase(state, "queued", "Update accepted")


def failure(state):
    if state["job"]["phase"] in ("queued", "verifying", "downloading", "preparing"):
        state.pop("pending", None)
        phase(state, "failed", "Update stopped before replacement; check again")
    else:
        phase(state, "recovery_required", "Use sync-lite-admin status and recover on the host")



def verify_launcher(admin, args, program):
    require(len(args) == 4 and args[0] == "--release-tag" and args[2] == "--installer-key",
            "Use the signed first-install.sh launcher with one release tag")
    tag, key = args[1], Path(args[3])
    require(re.fullmatch("v" + admin.VERSION, tag) and len(tag) <= 40,
            "Invalid installer release tag")
    require(key.is_absolute() and key.parent == program.parent and key.name == "release.pub",
            "Expected the launcher's temporary public key")
    info = key.parent.lstat()
    require(key.parent.is_dir() and not key.parent.is_symlink() and info.st_uid == 0
            and not info.st_mode & 0o077 and not key.is_symlink() and key.is_file(),
            "Expected private installer staging")
    url = f"https://github.com/luxzg/go-sync/releases/download/{tag}/sync-lite-install-linux-amd64.pyz"
    record = f"{url}\n{digest(program)}\n".encode("ascii")
    delivery._signature(record, program.with_suffix(".pyz.url.sig").read_bytes(), key)
    with zipfile.ZipFile(program) as package:
        require(package.read("tag") == tag.encode("ascii"), "Wrong installer release")
    return tag, key


def trust(admin, public, *, enroll=False):
    admin.secure_root_path(KEY.parent.parent)
    if os.path.lexists(KEY.parent):
        admin.secure_root_path(KEY.parent)
        admin.secure_root_path(KEY)
        require(KEY.is_file() and KEY.read_bytes() == public, "Existing release key differs; refusing replacement")
    elif enroll:
        KEY.parent.mkdir(mode=0o755)
        with KEY.open("xb") as out:
            out.write(public)
            os.fchmod(out.fileno(), 0o644)
            os.fsync(out.fileno())


def bootstrap(admin, args):
    tag, key = verify_launcher(admin, args, Path(sys.argv[0]))
    public = key.read_bytes()
    trust(admin, public)
    print("Release:", tag, "  Signing key SHA-256:", hashlib.sha256(public).hexdigest())
    admin.secure_root_path(ADMIN.parent)
    require(not os.path.lexists(HOME), "Managed installation detected; use status, recover or update")
    for name in DEFINITIONS:
        require(not os.path.lexists(admin.UNIT.parent / name), "Unexpected maintenance unit")
    fresh = not os.path.lexists(admin.BIN)
    if fresh:
        require(not os.path.lexists(ADMIN), "Unexpected existing admin helper")
        admin.check_fresh_install()
    else:
        admin.check_update_layout()
        if os.path.lexists(ADMIN):
            admin.secure_root_path(ADMIN)
    with zipfile.ZipFile(sys.argv[0]) as z, tempfile.TemporaryDirectory() as temp:
        item = delivery.verify_manifest(z.read("release.json"), z.read("release.sig"), key, tag)
        path = Path(temp) / item["name"]
        path.write_bytes(z.read("install.tar.gz"))
        dest = Path(temp) / "stage"
        dest.mkdir(mode=0o700)
        root = delivery.unpack(item, path, dest)
        options = None
        enable_web = False
        channel = "stable"
        if fresh:
            options = setup.plan(admin, root, item["version"])
            channel = options["channel"]
        else:
            current = admin.installed_version("sync-lite")
            require(current in ("0.5", "0.6", "0.6.1") and
                    admin.version_key(current) < admin.version_key(item["version"]),
                    "Expected the standard 0.5, 0.6 or 0.6.1 deployment")
            env = process_env(admin.running_pid())
            if env.get("CHAIN_REVIEW") == "1":
                enable_web = input("Allow manually confirmed web updates? [y/N] ").strip().lower() in ("y", "yes")
            print(f"Adopt {current} -> {tag}: stop, verify backup, install maintenance helper and restart.")
            print("Manual checks: stable by default. Use 'channel testing' to include future alphas.")
            require(input("Confirm adoption? [y/N] ").strip().lower() in ("y", "yes"), "Cancelled")
        trust(admin, public, enroll=True)
        HOME.mkdir(mode=0o700)
        state = dict(channel=channel, key=digest(KEY))
        begin(state, item["version"], secrets.token_hex(16))
        try:
            install(admin, state, item, root, options, enable_web)
        except Exception:
            failure(state)
            raise
        finally:
            if "backupPath" in state:
                print("Backup directory:", state["backupPath"])
        print(state["job"]["message"])


def decision(admin, current, version):
    before, after = admin.version_key(current), admin.version_key(version)
    require(after >= before, "Refusing downgrade")
    return after > before


def clear_offer(state):
    for field in ("candidate", "verified", "plan"):
        state.pop(field, None)


def check(admin, state, tag=None):
    current = check_installation(admin, state)
    clear_offer(state)
    save(state)
    try:
        item = delivery.discover(state["channel"], KEY, tag)
    except delivery.NoSignedRelease:
        if tag:
            raise
        item = None
    if item and decision(admin, current, item["version"]):
        state["verified"] = item
        state["candidate"] = dict(id=secrets.token_hex(16), version=item["version"], notes=item["notes"])
    elif item:
        require(item["digest"] == state["receipt"]["digest"], "Installed version reissued; refusing update")
    state["lastCheck"] = timestamp()
    save(state)
    return status(admin, state)


def binding(admin, state):
    return [digest(admin.UNIT), digest(admin.ENV_FILE), state["receipt"]["digest"],
            state["verified"]["digest"], state["channel"], admin.running_pid()]


def review(admin, state, candidate_id):
    check_installation(admin, state)
    require(state.get("candidate", {}).get("id") == candidate_id, "Stale candidate")
    item = state["verified"]
    expires = int(time.time()) + 600
    plan_id = secrets.token_hex(16)
    state["plan"] = dict(id=plan_id, expires=expires, binding=binding(admin, state))
    save(state)
    return dict(planId=plan_id, version=item["version"], sha256=item["sha256"],
                expiresAt=datetime.datetime.fromtimestamp(expires, datetime.timezone.utc).isoformat(),
                notes=item["notes"])


def validate_plan(admin, state, plan, plan_id):
    require(plan and plan.get("id") == plan_id and time.time() < plan["expires"]
            and plan["binding"] == binding(admin, state), "Stale plan; check again")


def update(admin, state, plan_id, request_id, accept):
    require(request_id not in state["requests"], "Request already processed; inspect status")
    current = check_installation(admin, state)
    plan = state.get("plan")
    validate_plan(admin, state, plan, plan_id)
    item = state["verified"]
    require(decision(admin, current, item["version"]), "Already installed")
    state.pop("plan")
    state.pop("candidate")
    begin(state, item["version"], request_id)
    try:
        try:
            accept(status(admin, state))
        except OSError:
            pass  # The accepted request is durable even if the caller disconnects.
        phase(state, "verifying", "Rechecking release signature")
        require(delivery.discover(state["channel"], KEY, "v" + item["version"]) == item,
                "Release changed; check again")
        phase(state, "downloading", "Downloading and verifying package")
        with tempfile.TemporaryDirectory(dir=HOME) as temp:
            path = delivery.fetch(item, Path(temp))
            dest = Path(temp) / "stage"
            dest.mkdir(mode=0o700)
            root = delivery.unpack(item, path, dest)
            validate_plan(admin, state, plan, plan_id)
            probe(admin, state["receipt"])
            install(admin, state, item, root)
    except Exception:
        failure(state)
        raise


def recover(admin, state):
    require(active(state), "No interrupted job")
    admin.check_update_layout()
    for name in ("pending", "receipt"):
        receipt = state.get(name)
        if receipt and digest(admin.BIN) == receipt["binary"] and digest(ADMIN) == receipt["helper"]:
            ready(admin, receipt)
            clear_offer(state)
            if name == "pending":
                complete(state)
            else:
                state.pop("pending", None)
                phase(state, "canceled", "Verified previous running build; update not applied")
            return
    raise ValueError("Unrecognized build or partial update; inspect backup and repair manually")



def peer_allowed(admin, pid, uid):
    if uid == 0:
        return True
    if uid != pwd.getpwnam("sync-lite").pw_uid or str(pid) != admin.running_pid():
        return False
    admin.secure_root_path(admin.ENV_FILE)
    values = re.findall(rb"^[ \t]*ADMIN_WEB_UPDATES[ \t]*=[ \t]*(.*)$",
                        admin.ENV_FILE.read_bytes(), re.M)
    return (len(values) == 1 and values[0].strip() in (b"1", b"'1'", b'"1"')
            and process_env(pid).get("ADMIN_WEB_UPDATES") == "1")


def send(conn, data):
    conn.sendall(json.dumps(data, separators=(",", ":")).encode() + b"\n")


def receive(conn, limit):
    with conn.makefile("rb") as stream:
        raw = stream.readline(limit)
    require(raw.endswith(b"\n"), "Incomplete maintenance response")
    data = json.loads(raw)
    require(isinstance(data, dict), "Invalid message")
    return data


def dispatch(admin, msg, respond):
    require(set(msg) == {"action", "fields"}, "Invalid request")
    action, fields = msg["action"], msg["fields"]
    expected = {"status": set(), "check": set(), "review": {"candidateId"},
                "install": {"planId", "requestId"}}
    require(isinstance(action, str) and isinstance(fields, dict) and expected.get(action) == set(fields)
            and all(isinstance(v, str) and re.fullmatch("[a-f0-9]{32}", v) for v in fields.values()),
            "Invalid operation")
    if action == "status":
        return respond(status(admin, load()))
    with lock():
        state = load()
        if action == "check":
            respond(check(admin, state))
        elif action == "review":
            respond(review(admin, state, fields["candidateId"]))
        else:
            update(admin, state, fields["planId"], fields["requestId"], respond)


def worker(admin):
    with socket.socket(fileno=0) as conn:
        conn.settimeout(5)
        sent = False

        def respond(data):
            nonlocal sent
            sent = True
            send(conn, data)

        try:
            require(conn.family == socket.AF_UNIX, "Local socket required")
            pid, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            require(peer_allowed(admin, pid, uid), "Not authorized")
            dispatch(admin, receive(conn, 2048), respond)
        except Exception as error:
            if not sent:
                try:
                    respond({"error": "Maintenance unavailable"})
                except OSError:
                    pass
            # Avoid including request bodies, URLs or local configuration in the journal.
            sys.exit("Maintenance failed: " + type(error).__name__)


def submit(plan):
    request = secrets.token_hex(16)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(60)
        conn.connect(SOCKET)
        send(conn, dict(action="install", fields=dict(planId=plan["planId"], requestId=request)))
        response = receive(conn, 65536)
    require(response.get("job", {}).get("requestId") == request, "Acceptance uncertain; check status")
    deadline = time.monotonic() + 2100
    last = ""
    while time.monotonic() < deadline:
        state = load()
        job = state["job"]
        require(job["requestId"] == request, "Job changed; inspect status")
        if job["phase"] != last:
            print(job["message"], flush=True)
            last = job["phase"]
        if last == "succeeded":
            print("Backup directory:", state["backupPath"])
            return
        require(active(state) and last != "recovery_required", "Inspect status before retrying")
        time.sleep(2)
    raise ValueError("Update still pending; inspect status")


def execute(admin, args):
    if args[0] == "setup":
        with lock():
            return bootstrap(admin, args[1:])
    admin.secure_root_path(HOME)
    admin.secure_root_path(KEY)
    if args == ["worker"]:
        return worker(admin)
    if args == ["status"]:
        state = load()
        data = status(admin, state)
        data["backupPath"] = state.get("backupPath", "")
        print(json.dumps(data, separators=(",", ":")))
        return
    with lock():
        state = load()
        if args == ["recover"]:
            recover(admin, state)
            print(state["job"]["message"])
            return
        if args in (["channel", "testing"], ["channel", "stable"]):
            require(not active(state), "Pending maintenance")
            clear_offer(state)
            state["channel"] = args[1]
            state.pop("lastCheck", None)
            save(state)
            print("Manual checks:", args[1])
            return
        require(args == ["check"] or args[0] == "update", "Unknown operation")
        data = check(admin, state, args[1] if len(args) > 1 else None)
        if not data["candidate"]:
            print("No newer signed release for this selection.")
            return
        item = data["candidate"]
        print("Available:", item["version"], item["notes"])
        if args == ["check"]:
            return
        plan = review(admin, state, item["id"])
    print("Archive SHA-256:", plan["sha256"])
    require(input("Stop, back up, update and restart? [y/N] ").strip().lower() in ("y", "yes"), "Cancelled")
    submit(plan)
