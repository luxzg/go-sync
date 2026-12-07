#!/usr/bin/python3 -I
"""Install or update a standard Debian/Ubuntu sync-lite deployment."""

import fcntl
import hashlib
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

SERVICE = "sync-lite.service"
BIN = Path("/usr/local/bin/sync-lite")
STATE = Path("/var/lib/sync-lite")
CONFIG = Path("/etc/sync-lite")
ENV_FILE = CONFIG / "sync-lite.env"
UNIT = Path("/etc/systemd/system") / SERVICE
BACKUPS = Path("/var/backups/sync-lite")
VERSION = r"[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:-alpha\.(?:0|[1-9][0-9]*))?"
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C", "LC_ALL": "C"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args, output=subprocess.PIPE, timeout=30):
    return subprocess.run(args, env=ENV, check=True, stdout=output, text=True, timeout=timeout).stdout


def property_value(name):
    return run("systemctl", "show", "--property=" + name, "--value", SERVICE).strip()


def secure_root_path(path):
    for entry in (path, *path.parents):
        info = entry.lstat()
        require(not stat.S_ISLNK(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
                f"Expected an administrator-controlled path: {entry}")


def as_operator(operator, *args, **kwargs):
    return run("runuser", "--user", operator, "--", *args, **kwargs)


def version_key(version):
    require(re.fullmatch(VERSION, version), "Invalid release version")
    core, separator, alpha = version.partition("-alpha.")
    values = tuple(int(part) for part in core.split("."))
    # An omitted patch is zero; stable sorts above every alpha of that core.
    return (values + (0,))[:3] + (not separator, int(alpha) if separator else 0)


def installed_version(operator):
    identity = as_operator(operator, str(BIN), "--version").strip()
    match = re.fullmatch(rf"sync-lite ({VERSION}) \(sqlite: modernc; linux/amd64; go[^\s]+\)", identity)
    require(match, "Expected the existing static Linux amd64 modernc deployment")
    return match[1]


def stage(operator, temporary, version):
    prefix = f"sync-lite-{version}-linux-amd64"
    archive = temporary / (prefix + ".tar.gz")
    sums = temporary / "SHA256SUMS.downloads"
    base = f"https://github.com/luxzg/go-sync/releases/download/v{version}"
    for asset, limit in ((archive, 128 * 1024**2), (sums, 32 * 1024)):
        with asset.open("xb") as output:
            as_operator(operator, "/usr/bin/curl", "--disable", "--proto", "=https", "--proto-redir", "=https",
                        "--fail", "--silent", "--show-error", "--location", "--connect-timeout", "15",
                        "--max-time", "180", "--max-filesize", str(limit), "--", f"{base}/{asset.name}",
                        output=output, timeout=190)
    hashes = [fields[0] for line in sums.read_text(encoding="ascii").splitlines()
              if len(fields := line.split()) == 2 and fields[1] == archive.name]
    require(len(hashes) == 1 and re.fullmatch(r"[a-f0-9]{64}", hashes[0]), "Missing/invalid archive checksum")
    hasher = hashlib.sha256()
    with archive.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024**2), b""):
            hasher.update(chunk)
    require(hasher.hexdigest() == hashes[0], "Archive checksum mismatch")
    archive.chmod(0o644)
    for member in ("sync-lite", "deploy/sync-lite.service.example"):
        destination = temporary / Path(member).name
        with destination.open("xb") as output:
            as_operator(operator, "/usr/bin/tar", "-xOzf", str(archive), "--", f"{prefix}/{member}", output=output)
        require(destination.stat().st_size, f"Empty archive member: {member}")
    binary = temporary / "sync-lite"
    binary.chmod(0o755)
    identity = as_operator(operator, str(binary), "--version").strip()
    require(re.fullmatch(rf"sync-lite {re.escape(version)} \(sqlite: modernc; linux/amd64; go[^\s]+\)", identity),
            "Downloaded binary does not match the requested version and platform")
    print(f"Verified release: {identity}", flush=True)
    return binary


def running_pid():
    pid = property_value("MainPID")
    require(property_value("ActiveState") == "active" and pid.isdecimal() and int(pid) > 1,
            "sync-lite is not running")
    require(Path(f"/proc/{pid}/exe").samefile(BIN), "Running service is not using the installed binary")
    return pid


def check_database_paths(config, environment, db):
    allowed = (b"", os.fsencode(db), b"./sync-lite.db", b"sync-lite.db")
    database_env = [item.partition(b"=")[2] for item in environment.split(b"\0") if item.startswith(b"SQLITE_PATH=")]
    require(len(database_env) <= 1 and all(v in allowed for v in database_env),
            "Custom running SQLite path; use the manual upgrade guide")
    require(not re.search(rb"\\\r?\n", config), "Multiline environment file; use the manual upgrade guide")
    declarations = re.findall(rb"^[ \t]*SQLITE_PATH[ \t]*=[ \t]*(.*)$", config, re.M)
    configured = set(allowed) | {quote + value + quote for quote in (b"'", b'"') for value in allowed}
    require(len(declarations) <= 1 and all(v.strip() in configured for v in declarations),
            "Custom configured SQLite path; use the manual upgrade guide")


def check_update_layout():
    for path in (BIN, CONFIG, ENV_FILE, UNIT, STATE.parent):
        secure_root_path(path)
    expected = {"FragmentPath": str(UNIT), "DropInPaths": "", "WorkingDirectory": str(STATE),
                "User": "sync-lite", "Group": "sync-lite", "EnvironmentFiles": f"{ENV_FILE} (ignore_errors=no)",
                "NeedDaemonReload": "no"}
    for key, value in expected.items():
        require(property_value(key) == value, f"Custom systemd {key}; use the manual upgrade guide")
    require(property_value("ExecStart").startswith(f"{{ path={BIN} ; argv[]={BIN} ;"),
            "Custom ExecStart; use the manual upgrade guide")
    db = STATE / "sync-lite.db"
    require(STATE.is_dir() and not STATE.is_symlink() and db.is_file(), "Expected the standard SQLite state directory")
    require(not any(Path(str(db) + suffix).is_symlink() for suffix in ("", "-wal", "-shm", "-journal")),
            "SQLite files are symlinked; use the manual upgrade guide")
    pid = running_pid()
    check_database_paths(ENV_FILE.read_bytes(), Path(f"/proc/{pid}/environ").read_bytes(), db)


def check_fresh_install():
    require(property_value("LoadState") == "not-found", "A sync-lite unit already exists; use update or the manual guide")
    for path in (BIN, UNIT, CONFIG, STATE):
        require(not os.path.lexists(path), f"Refusing to overwrite an existing installation path: {path}")
    for database in ("passwd", "group"):
        result = subprocess.run(["getent", database, "sync-lite"], env=ENV, stdout=subprocess.DEVNULL, timeout=30)
        require(result.returncode == 2, f"The sync-lite {database} entry already exists or could not be checked")


def install_binary(candidate):
    # Keep the temporary path on the same filesystem for atomic replacement.
    with tempfile.TemporaryDirectory(prefix=".sync-lite-", dir=BIN.parent) as directory:
        replacement = Path(directory) / "sync-lite"
        run("install", "-o", "root", "-g", "root", "-m", "0755", "--", str(candidate), str(replacement))
        os.replace(replacement, BIN)


def backup_and_update(candidate, version):
    check_update_layout()
    secure_root_path(BACKUPS.parent)
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    secure_root_path(BACKUPS)
    require(not BACKUPS.stat().st_mode & 0o077, "Backup directory must be private to root")
    sizes = run("du", "-sb", "--", str(STATE), str(CONFIG), str(BIN), timeout=120).splitlines()
    require(shutil.disk_usage(BACKUPS).free > sum(int(line.split()[0]) for line in sizes) + 32 * 1024**2,
            "Not enough free space for the backup")
    backup = Path(tempfile.mkdtemp(prefix=f"pre-{version}.", dir=BACKUPS))
    print(f"Backup directory: {backup}", flush=True)
    run("systemctl", "stop", SERVICE, timeout=60)
    require(property_value("ActiveState") == "inactive" and property_value("MainPID") == "0",
            "Service did not stop; no database copy was attempted")
    for source, name in ((STATE, "state"), (CONFIG, "config"), (BIN, "sync-lite-previous")):
        run("cp", "-a", "--", str(source), str(backup / name), timeout=300)
    run("sync", "-f", str(backup), timeout=300)
    print("Backup complete", flush=True)
    install_binary(candidate)
    run("systemctl", "start", SERVICE, timeout=60)
    return backup


def fresh_install(candidate):
    check_fresh_install()
    run("useradd", "--system", "--user-group", "--home-dir", str(STATE), "--no-create-home",
        "--shell", "/usr/sbin/nologin", "sync-lite")
    run("install", "-d", "-m", "0700", "-o", "sync-lite", "-g", "sync-lite", str(STATE))
    CONFIG.mkdir(mode=0o700)
    with ENV_FILE.open("x", encoding="ascii") as config:
        config.write("LISTEN_ADDR=127.0.0.1:8295\nSQLITE_PATH=/var/lib/sync-lite/sync-lite.db\n")
    install_binary(candidate)
    with UNIT.open("xb") as unit:
        unit.write(candidate.with_name("sync-lite.service.example").read_bytes())
    UNIT.chmod(0o644)
    run("systemctl", "daemon-reload", timeout=60)
    run("systemctl", "enable", "--now", SERVICE, timeout=60)


def main(args):
    if not args or args == ["--help"]:
        print("Usage: sudo /usr/local/sbin/sync-lite-admin {install|update} vMAJOR.MINOR[.PATCH][-alpha.N]")
        print("Fresh install listens only on 127.0.0.1:8295. Updates back up state before replacing the binary.")
        return
    require(len(args) == 2 and args[0] in {"install", "update"} and len(args[1]) <= 24
            and re.fullmatch(rf"v{VERSION}", args[1]), "Specify install or update and an explicit release tag")
    require(os.geteuid() == 0 and os.environ.get("SUDO_UID", "").isdecimal() and int(os.environ["SUDO_UID"]) > 0,
            "Run using sudo from your normal administrator account, not directly as root")
    secure_root_path(Path(os.path.abspath(__file__)))
    require(sys.version_info >= (3, 10), "Python 3.10 or later is required")
    require(platform.system() == "Linux" and platform.machine() == "x86_64", "Only Linux x86-64 is supported")
    os_info = platform.freedesktop_os_release()
    require(os_info.get("ID") in {"debian", "ubuntu"}, "Only Debian/Ubuntu is supported")
    operator = pwd.getpwuid(int(os.environ["SUDO_UID"])).pw_name
    os.umask(0o077)
    for directory in (BIN.parent, UNIT.parent, CONFIG.parent, STATE.parent):
        secure_root_path(directory)
    with os.fdopen(os.open("/run/sync-lite-admin.lock", os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        mode, version = args[0], args[1][1:]
        if mode == "update":
            check_update_layout()
            current = installed_version(operator)
            if version_key(current) == version_key(version):
                print(f"sync-lite {current} is already running. No changes made.")
                return
            require(version_key(current) < version_key(version), "Refusing to downgrade")
        else:
            check_fresh_install()
        with tempfile.TemporaryDirectory(prefix="sync-lite-admin-", dir="/var/tmp") as directory:
            temporary = Path(directory)
            temporary.chmod(0o755)
            candidate = stage(operator, temporary, version)
            if mode == "update":
                backup_and_update(candidate, version)
            else:
                fresh_install(candidate)
        pid = running_pid()
        time.sleep(3)
        require(running_pid() == pid, "Service did not stay running after startup")
        print(f"sync-lite {version} is running (PID {pid}).")
        if mode == "install":
            print(f"Local URL: http://localhost:8295/ . Configure HTTPS manually before remote use.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        print(f"sync-lite admin: {error}", file=sys.stderr)
        print("If the service was stopped, check its state and any printed backup path before proceeding.", file=sys.stderr)
        sys.exit(1)
