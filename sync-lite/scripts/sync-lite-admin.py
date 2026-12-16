#!/usr/bin/python3 -I
"""Install or update a standard Debian/Ubuntu sync-lite deployment."""

from contextlib import closing, contextmanager
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import sqlite3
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
RUNTIME_UNITS = Path("/run/systemd/system")
# Pin the reviewed deploy/sync-lite.service.example independently of release checksums.
UNIT_SHA256 = "46338ee27a83b135c8525e15be6a44a0a9ec3114a3f367495f15ce764003c640"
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


def check_guard(guard):
    require(property_value("LoadState") == "loaded" and property_value("DropInPaths") == str(guard)
            and property_value("NeedDaemonReload") == "no",
            "systemd did not retain the maintenance guard; check the unit before proceeding")


@contextmanager
def maintenance_guard():
    # A runtime mask cannot override a unit in /etc. A runtime drop-in can.
    # Tie the condition to this open descriptor, not to the existence of the
    # file on disk: an interrupted updater must not leave a lasting start ban.
    secure_root_path(RUNTIME_UNITS)
    directory = RUNTIME_UNITS / (SERVICE + ".d")
    guard = directory / "sync-lite-admin.conf"
    created = False
    try:
        if not directory.exists():
            directory.mkdir(mode=0o755)
            created = True
        secure_root_path(directory)
        with guard.open("x", encoding="ascii") as stream:
            try:
                marker = Path(f"/proc/{os.getpid()}/fd/{stream.fileno()}")
                require(marker.samefile(guard), "Cannot establish the maintenance marker")
                stream.write(f"[Unit]\nConditionPathExists=!{marker}\n")
                stream.flush()
                run("systemctl", "daemon-reload", timeout=60)
                check_guard(guard)
                yield guard
            finally:
                require(os.path.samestat(guard.lstat(), os.fstat(stream.fileno())),
                        "Maintenance drop-in changed; inspect it manually")
                guard.unlink()
                run("systemctl", "daemon-reload", timeout=60)
                require(property_value("DropInPaths") == "", "Check systemd drop-ins before starting")
    finally:
        if created:
            directory.rmdir()


def check_stopped(guard):
    check_guard(guard)
    require(property_value("ActiveState") == "inactive" and property_value("MainPID") == "0",
            "Service is not stopped; do not use this backup")


def backup_digests(state, config, binary):
    require(not state.is_symlink() and not config.is_symlink(), "Unexpected backup directory link")
    files = {"database": state / "sync-lite.db", "environment": config / "sync-lite.env", "binary": binary}
    for suffix in ("-wal", "-shm", "-journal"):
        path = state / ("sync-lite.db" + suffix)
        if os.path.lexists(path):
            files[suffix] = path
    result = {}
    deadline = time.monotonic() + 300
    for label, path in files.items():
        digest = hashlib.sha256()
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "Expected regular backup files")
            for block in iter(lambda: stream.read(1024**2), b""):
                require(time.monotonic() < deadline, "Backup verification timed out")
                digest.update(block)
        result[label] = digest.digest()
    return result


def verify_sqlite(backup):
    # Rebuild the WAL index in scratch space, never open the original or the
    # retained backup in SQLite. An immutable connection could ignore the WAL.
    state = backup / "state"
    # WAL page 1 can mask a truncated or damaged main file during quick_check.
    # This updater only accepts initialized sync-lite databases.
    with (state / "sync-lite.db").open("rb") as primary:
        header = primary.read(100)
        size = os.fstat(primary.fileno()).st_size
        page = int.from_bytes(header[16:18], "big")
        if page == 1:
            page = 65536
        require(header.startswith(b"SQLite format 3\0") and 512 <= page <= 65536
                and page & (page - 1) == 0 and size % page == 0,
                "Invalid SQLite main file; do not use this backup")
    with tempfile.TemporaryDirectory(prefix=".check-", dir=backup) as scratch:
        db = Path(scratch) / "sync-lite.db"
        for suffix in ("", "-wal", "-journal"):
            source = state / (db.name + suffix)
            if not suffix or source.exists():
                shutil.copyfile(source, db.with_name(source.name))
        try:
            with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
                deadline = time.monotonic() + 300
                conn.set_progress_handler(lambda: int(time.monotonic() >= deadline), 10000)
                conn.execute("PRAGMA trusted_schema=OFF")
                table = "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sync_entities'"
                require(conn.execute("PRAGMA quick_check(1)").fetchone() == ("ok",)
                        and conn.execute(table).fetchone() == (1,),
                        "Backup failed SQLite validation; do not use this backup")
        except sqlite3.Error:
            raise ValueError("Cannot verify SQLite backup; do not use this backup") from None


def backup_and_update(candidate, version, *, activate=None, progress=None):
    check_update_layout()
    secure_root_path(BACKUPS.parent)
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    secure_root_path(BACKUPS)
    require(not BACKUPS.stat().st_mode & 0o077, "Backup directory must be private to root")
    sizes = run("du", "-sb", "--", str(STATE), str(CONFIG), str(BIN), timeout=120).splitlines()
    # Allow for a disposable database verification copy in addition to the backup.
    state_bytes, config_bytes, binary_bytes = (int(line.split()[0]) for line in sizes)
    require(shutil.disk_usage(BACKUPS).free > 2 * state_bytes + config_bytes + binary_bytes + 32 * 1024**2,
            "Not enough free space for the backup")
    backup = Path(tempfile.mkdtemp(prefix=f"pre-{version}.", dir=BACKUPS))
    incomplete = backup / "INCOMPLETE"
    incomplete.touch(exist_ok=False)
    if progress:
        progress("stopping", backup)
    else:
        print(f"Backup directory: {backup}", flush=True)
    with maintenance_guard() as guard:
        run("systemctl", "stop", SERVICE, timeout=60)
        check_stopped(guard)
        if progress:
            progress("backing_up", backup)
        before = backup_digests(STATE, CONFIG, BIN)
        for source, name in ((STATE, "state"), (CONFIG, "config"), (BIN, "sync-lite-previous")):
            check_stopped(guard)
            run("cp", "-a", "--", str(source), str(backup / name), timeout=300)
        check_stopped(guard)
        require(backup_digests(backup / "state", backup / "config", backup / "sync-lite-previous") == before,
                "Incomplete or different backup contents; do not use this backup")
        verify_sqlite(backup)
        run("sync", "-f", str(backup), timeout=300)
        require(backup_digests(STATE, CONFIG, BIN) == before, "Source changed; do not use this backup")
        check_stopped(guard)
        incomplete.unlink()
        if progress:
            progress("installing", backup)
        else:
            print("Backup complete", flush=True)
        install_binary(candidate)
        if activate:
            activate(backup)
        if progress:
            progress("restarting", backup)
    run("systemctl", "start", SERVICE, timeout=60)
    return backup


def fresh_install(candidate, options=None, activate=None):
    check_fresh_install()
    template = candidate.parent / ("deploy/sync-lite.service.example" if options else "sync-lite.service.example")
    with template.open("rb") as source:
        unit_bytes = source.read(8192)
    require(hashlib.sha256(unit_bytes).hexdigest() == UNIT_SHA256,
            "Unrecognized systemd unit; review the release and operator helper")
    run("useradd", "--system", "--user-group", "--home-dir", str(STATE), "--no-create-home",
        "--shell", "/usr/sbin/nologin", "sync-lite")
    run("install", "-d", "-m", "0700", "-o", "sync-lite", "-g", "sync-lite", str(STATE))
    CONFIG.mkdir(mode=0o700)
    values = options["config"] if options else b"LISTEN_ADDR=127.0.0.1:8295\nSQLITE_PATH=/var/lib/sync-lite/sync-lite.db\n"
    with ENV_FILE.open("xb") as config:
        config.write(values)
    install_binary(candidate)
    with UNIT.open("xb") as unit:
        unit.write(unit_bytes)
    UNIT.chmod(0o644)
    run("systemctl", "daemon-reload", timeout=60)
    if activate:
        activate(None)
    if options and not options["start"]:
        return
    for line in values.decode("ascii").splitlines():
        if line.startswith(("TLS_KEY_FILE=", "TLS_CERT_FILE=")):
            as_operator("sync-lite", "/usr/bin/test", "-r", line.partition("=")[2])
    run("systemctl", "enable", "--now", SERVICE, timeout=60)


def main(args):
    if not args or args == ["--help"]:
        print("sync-lite-admin status | check | update [vVERSION] | channel stable|testing | recover")
        return
    require(__name__ != "__main__", "Use the signed installer, not the standalone source file")
    if args[0] == "update" and len(args) > 1:
        require(len(args) == 2 and len(args[1]) <= 32 and re.fullmatch("v" + VERSION, args[1]),
                "Expected an explicit release tag")
    require(os.geteuid() == 0, "Run this command with sudo")
    require(sys.version_info >= (3, 10), "Python 3.10+ required")
    require(platform.system() == "Linux" and platform.machine() == "x86_64", "Only Linux x86-64 is supported")
    require(platform.freedesktop_os_release().get("ID") in {"debian","ubuntu"}, "Only Debian/Ubuntu supported")
    os.umask(0o077)
    for directory in (BIN.parent, UNIT.parent, CONFIG.parent, STATE.parent):
        secure_root_path(directory)
    import sync_lite_maintenance
    sync_lite_maintenance.execute(sys.modules[__name__], args)


def entry(args=None):
    try:
        main(sys.argv[1:] if args is None else args)
    except (OSError, KeyError, ValueError, EOFError, subprocess.SubprocessError) as error:
        sys.exit(f"Maintenance stopped: {error}. Inspect status before retrying; no database was restored.")


if __name__ == "__main__":
    entry()
