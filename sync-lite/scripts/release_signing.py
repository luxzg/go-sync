"""Ed25519 release signing. Only bounded maintainer commands access signing files."""
import hashlib
import io
import os
from pathlib import Path
import stat
import subprocess
import secrets
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
KEYS = ROOT / ".release-keys"
PRIVATE = KEYS / "release.key"
PUBLIC = KEYS / "release.pub"
CREDENTIALS = Path.home() / ".local/share/sync-lite-signing"
PASS = CREDENTIALS / "release.pass"
INSTALLER = "sync-lite-install-linux-amd64.pyz"
LAUNCHER = "first-install.sh"
LAUNCHER_SHA256 = "eabbd3e8106efaf466ad4cc930e121ee4db88c5af2ad5b7dea42b0b5252d8cf2"
ASSETS = ("release.json", "release.sig", "release.pub", INSTALLER, INSTALLER + ".sig",
          INSTALLER + ".url.sig", LAUNCHER, LAUNCHER + ".sig")
MODULES = ("sync-lite-admin.py", "sync_lite_setup.py", "sync_lite_maintenance.py", "sync_lite_delivery.py")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def protect(path, directory=False):
    st = path.lstat()
    require((stat.S_ISDIR if directory else stat.S_ISREG)(st.st_mode)
            and st.st_uid == os.getuid() and not st.st_mode & 0o077
            and (directory or st.st_nlink == 1), "Unsafe signing key path or permissions")


def check_private():
    protect(KEYS, True)
    protect(PRIVATE)
    protect(PUBLIC)
    protect(CREDENTIALS, True)
    protect(PASS)
    require(subprocess.run(["git", "check-ignore", "-q", ".release-keys/release.key"],
                           cwd=ROOT, timeout=10).returncode == 0, "Signing directory must be ignored")
    require(not subprocess.check_output(["git", "ls-files", "--", ".release-keys"], cwd=ROOT,
                                        timeout=10), "Refusing tracked signing files")


def openssl(*args):
    subprocess.run(["/usr/bin/openssl", *args], check=True, timeout=180,
                   env={"PATH": os.defpath, "LANG": "C"})


def keygen():
    require(subprocess.run(["git", "check-ignore", "-q", ".release-keys/release.key"],
                           cwd=ROOT, timeout=10).returncode == 0, "Signing directory must be ignored")
    os.umask(0o077)
    KEYS.mkdir(mode=0o700, exist_ok=True)
    protect(KEYS, True)
    require(not any(KEYS.iterdir()), "Signing directory not empty; existing keys are never replaced")
    CREDENTIALS.mkdir(mode=0o700, parents=True, exist_ok=True)
    protect(CREDENTIALS, True)
    with PASS.open("x", encoding="ascii") as output:
        output.write(secrets.token_hex(48) + "\n")
        output.flush()
        os.fsync(output.fileno())
    with tempfile.TemporaryDirectory(dir=KEYS) as tmp:
        secret = Path(tmp) / PRIVATE.name
        public = Path(tmp) / PUBLIC.name
        openssl("genpkey", "-algorithm", "ED25519", "-aes-256-cbc", "-pass", f"file:{PASS}", "-out", secret)
        openssl("pkey", "-in", secret, "-passin", f"file:{PASS}", "-pubout", "-out", public)
        os.link(secret, PRIVATE)
        os.link(public, PUBLIC)
    check_private()
    print("Public PEM SHA-256:", hashlib.sha256(PUBLIC.read_bytes()).hexdigest())
    print("Back up the encrypted release.key separately. Never distribute it or share the passphrase.")


def launcher(public):
    source = (ROOT / "scripts" / LAUNCHER).read_bytes()
    require(hashlib.sha256(source).hexdigest() == LAUNCHER_SHA256, "Review launcher changes before signing")
    start = source.index(b"-----BEGIN PUBLIC KEY-----")
    end = source.index(b"\nPEM\n", start)
    # Synthetic VM and packaging tests use the same launcher with a disposable key.
    return source[:start] + public.read_bytes().rstrip(b"\n") + source[end:]


def installer_record(tag, program):
    url = f"https://github.com/luxzg/go-sync/releases/download/{tag}/{INSTALLER}"
    return f"{url}\n{hashlib.sha256(program).hexdigest()}\n".encode("ascii")


def installer(archive, manifest, signature, tag):
    # The outer signature authenticates the installer before launch. The
    # embedded signed release binds the exact same archive used by updates.
    import tarfile
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as z, tarfile.open(archive, "r:gz") as tar:
        def add(name, data):
            z.writestr(zipfile.ZipInfo(name), data)
        add("install.tar.gz", archive.read_bytes())
        add("release.json", manifest)
        add("release.sig", signature)
        add("tag", tag.encode("ascii"))
        for name in MODULES:
            member = f"{archive.name.removesuffix('.tar.gz')}/scripts/{name}"
            add(name.replace("-", "_"), tar.extractfile(member).read())
        add("__main__.py", b"import sys, sync_lite_admin as admin\nadmin.entry(['setup', *sys.argv[1:]])\n")
    return output.getvalue()


def sign_file(secret, path, sig):
    unlock = ("-passin", f"file:{PASS}") if secret == PRIVATE else ()
    openssl("pkeyutl", "-sign", "-rawin", "-inkey", secret, *unlock, "-in", path, "-out", sig)


def package(archive, version, revision, dest, secret, public):
    import sync_lite_delivery as delivery
    tag = "v" + version
    data = delivery.make_manifest(version, revision, archive)
    (dest / "release.json").write_bytes(data)
    (dest / "release.pub").write_bytes(public.read_bytes())
    sign_file(secret, dest / "release.json", dest / "release.sig")
    program = installer(archive, data, (dest / "release.sig").read_bytes(), tag)
    (dest / INSTALLER).write_bytes(program)
    sign_file(secret, dest / INSTALLER, dest / (INSTALLER + ".sig"))
    (dest / LAUNCHER).write_bytes(launcher(public))
    sign_file(secret, dest / LAUNCHER, dest / (LAUNCHER + ".sig"))
    with tempfile.TemporaryDirectory() as work:
        record = Path(work) / "record"
        record.write_bytes(installer_record(tag, program))
        sign_file(secret, record, dest / (INSTALLER + ".url.sig"))
    verify(archive, version, revision, dest, public)


def verify(archive, version, revision, dest, public):
    import sync_lite_delivery as delivery
    tag = "v" + version
    for name in ASSETS:
        path = dest / name
        require(not path.is_symlink() and path.is_file(), "Missing or unsafe signed assets; run sign")
    require((dest / "release.pub").read_bytes() == public.read_bytes(), "Unexpected verification key")
    data = (dest / "release.json").read_bytes()
    signature = (dest / "release.sig").read_bytes()
    candidate = delivery.verify_manifest(data, signature, public, tag)
    require(candidate["revision"] == revision and candidate["version"] == version
            and data == delivery.make_manifest(version, revision, archive), "Release manifest mismatch")
    openssl("pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", public, "-in", dest / INSTALLER,
            "-sigfile", dest / (INSTALLER + ".sig"))
    program = (dest / INSTALLER).read_bytes()
    require(program == installer(archive, data, signature, tag),
            "Signed installer contents differ from the release")
    require((dest / LAUNCHER).read_bytes() == launcher(public), "Unexpected first-install launcher")
    delivery._signature((dest / LAUNCHER).read_bytes(), (dest / (LAUNCHER + ".sig")).read_bytes(), public)
    delivery._signature(installer_record(tag, program), (dest / (INSTALLER + ".url.sig")).read_bytes(), public)
