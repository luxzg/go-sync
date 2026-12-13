"""Build and verify Linux release archives from a clean committed checkout."""

import fcntl
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

LITE = Path(__file__).resolve().parent.parent
ROOT = LITE.parent
GO_VERSION = "go1.27.5"
GO = Path.home() / "sdk" / GO_VERSION / "bin/go"
TARGETS = {
    "modernc": ("amd64", False),
    "mattn": ("amd64", True),
    **{f"modernc-{arch}": (arch, False) for arch in (
        "386", "arm", "arm64", "loong64", "ppc64le", "riscv64", "s390x"
    )},
}
DOCS = (
    "README.md", "DEVELOPMENT_SETUP.md", "MANUAL_TESTING.md", "CHANGELOG.md",
    "RELEASE_NOTES_0.6.md", "RELEASE_NOTES_0.5.md", "RELEASE_NOTES_0.4.md", "LEGACY_TOKENS.md", "AUDIT_REMEDIATION.md",
    "RELEASE_NOTES_0.6-alpha.1.md", "RELEASE_NOTES_0.6-alpha.2.md", "RELEASE_NOTES_0.6-alpha.3.md",
    "AGENTS.md", "TODO.md", "FINISHED_TASKS.md", "MAINTENANCE.md",
    "chain-review-admin.png",
)
LEGAL = re.compile(r"^(licen[cs]e|copying|notice|copyright|patents)([._-].*)?$", re.I)


def targets_for(release):
    if release.startswith("0.6-alpha."):
        return {key: spec for key, spec in TARGETS.items() if spec[0] == "amd64"}
    return TARGETS


def environment(cgo=False, arch="amd64"):
    result = {k: v for k, v in os.environ.items() if not k.startswith(("GO", "CGO_", "GIT_"))}
    result.update(
        GO=str(GO), GOENV="off", GOWORK="off", GOTOOLCHAIN="local",
        GOOS="linux", GOARCH=arch, GOAMD64="v1", GOARM="7", CGO_ENABLED="1" if cgo else "0",
        GOFLAGS="-mod=readonly", GOPROXY="off", CC="/usr/bin/gcc", CXX="/usr/bin/g++",
        PATH=f"{GO.parent}:{os.defpath}", PYTHONDONTWRITEBYTECODE="1",
        GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
    )
    return result


def run(args, *, cwd=LITE, cgo=False, arch="amd64", binary=False):
    return subprocess.check_output(
        [str(arg) for arg in args], cwd=cwd, env=environment(cgo, arch),
        text=not binary, timeout=600,
    )


def sha(path):
    with path.open("rb") as stream:
        return stream_sha(stream)


def stream_sha(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
    return digest.hexdigest()


def regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular, non-symlink file: {path.name}")
    return path


def clean_revision():
    if run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT).strip():
        raise ValueError("Commit intended changes first; release builds require a clean checkout.")
    return run(["git", "rev-parse", "HEAD"], cwd=ROOT).strip()


def version():
    text = run(["git", "show", "HEAD:sync-lite/main.go"], cwd=ROOT)
    pattern = r'[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:-alpha\.(?:0|[1-9][0-9]*))?'
    match = re.search(rf'^\s*version\s*=\s*"({pattern})"\s*$', text, re.M)
    if not match:
        raise ValueError("Cannot determine the service version")
    return match[1]


def source_snapshot(destination, revision):
    # Only committed objects enter the build, not ignored or index-hidden files.
    run(["git", "clone", "--shared", "--no-checkout", "--quiet", ROOT, destination], cwd=ROOT)
    run(["git", "checkout", "--detach", "--quiet", revision], cwd=destination)
    return destination


def safe_name(name):
    path = PurePosixPath(name)
    if not name or path.is_absolute() or ".." in path.parts or "\\" in name:
        raise ValueError("Unsafe archive member name")
    return path


def write_archive(path, entries):
    with path.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as archive:
                for name, content, mode in sorted(entries):
                    safe_name(name)
                    member = tarfile.TarInfo(name)
                    member.mode = mode
                    member.size = len(content)
                    archive.addfile(member, io.BytesIO(content))


def json_stream(text):
    decoder = json.JSONDecoder()
    while text.strip():
        text = text.lstrip()
        value, consumed = decoder.raw_decode(text)
        yield value
        text = text[consumed:]


def license_text(build_infos, source_lite):
    modules = {m["Path"]: m for m in json_stream(run([GO, "list", "-m", "-json", "all"], cwd=source_lite))}
    used = set()
    for info in build_infos:
        used.update(re.findall(r"^\s*dep\s+(\S+)\s+", info, re.M))
    sections = []
    for name in sorted(used - {"github.com/brave/go-sync"}):
        module = modules[name]
        if module.get("Replace"):
            raise ValueError(f"Unreviewed replacement module: {name}")
        directory = Path(module["Dir"])
        notices = []
        for base, dirs, files in os.walk(directory, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d != ".git" and not (Path(base) / d).is_symlink())
            for filename in sorted(files):
                if LEGAL.match(filename):
                    file = regular(Path(base) / filename)
                    if file.stat().st_size > 2 * 1024 * 1024:
                        raise ValueError(f"Unexpectedly large notice in {name}")
                    notices.append(f"--- {file.relative_to(directory)} ---\n{file.read_text(errors='replace')}")
        if not notices:
            raise ValueError(f"No license notice found for linked module {name}")
        sections.append(f"## {name} {module['Version']}\n\n" + "\n".join(notices))
    goroot = Path(run([GO, "env", "GOROOT"]).strip())
    sections.append("## Go toolchain/runtime\n\n" + regular(goroot / "LICENSE").read_text())
    for filename in ("PATENTS",):
        if (goroot / filename).is_file():
            sections.append(regular(goroot / filename).read_text())
    vendor = goroot / "src/vendor"
    for file in sorted(vendor.rglob("*")):
        if file.is_file() and LEGAL.match(file.name):
            sections.append(f"## Go standard-library vendor notice: {file.relative_to(vendor)}\n\n" + regular(file).read_text(errors="replace"))
    return ("Third-party notices for the linked modules and Go runtime.\n"
            "Module source versions are recorded in BUILD-INFO.txt and go.sum.\n"
            "The fork/upstream MPL license is provided separately as LICENSE.\n\n"
            + "\n\n".join(sections)).encode()


def verify_source_archive(path, release):
    with tarfile.open(regular(path), "r:gz") as source:
        names = set()
        for member in source.getmembers():
            member_path = safe_name(member.name)
            if not (member.isfile() or member.isdir()):
                raise ValueError("Unexpected source archive link or special file")
            if not {".agents", ".codex"}.isdisjoint(member_path.parts):
                raise ValueError("Private agent files are excluded from source archives")
            names.add(member.name)
        prefix = f"go-sync-lite-{release}-source/"
        if not {prefix + "LICENSE", prefix + "sync-lite/main.go", prefix + "command/command.go"} <= names:
            raise ValueError("Source archive is missing the fork or reused parent sources")


def verify(directory, revision, release):
    manifest = json.loads(regular(directory / "release-manifest.json").read_text())
    if manifest["revision"] != revision or manifest["version"] != release:
        raise ValueError("Artifacts do not belong to the current committed source/version")
    expected = set(manifest["files"]) | {"release-manifest.json"}
    actual = set()
    for line in regular(directory / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        if safe_name(name).name != name or name not in expected or name in actual:
            raise ValueError("Unexpected/duplicate checksum entry")
        if sha(regular(directory / name)) != digest:
            raise ValueError(f"Checksum mismatch: {name}")
        actual.add(name)
    if actual != expected:
        raise ValueError("Incomplete checksum manifest")
    targets = targets_for(release)
    if set(manifest["binaries"]) != targets.keys():
        raise ValueError("Incomplete or unexpected release target matrix")
    for target, (arch, cgo) in targets.items():
        details = manifest["binaries"][target]
        info = regular(directory / (details["file"] + ".build-info.txt")).read_text()
        if info.partition("\n")[0] != f"{details['file']}: {GO_VERSION}":
            raise ValueError("Binary was not built with the pinned Go version")
        if f"vcs.revision={revision}" not in info or "vcs.modified=false" not in info:
            raise ValueError("Binary was not built from the clean release commit")
        settings = {line.strip() for line in info.splitlines()}
        if not {"build\tGOOS=linux", f"build\tGOARCH={arch}"} <= settings:
            raise ValueError("Unexpected binary target")
        if f"build\tCGO_ENABLED={int(cgo)}" not in settings:
            raise ValueError("Wrong SQLite backend build configuration")
        with tarfile.open(regular(directory / details["archive"]), "r:gz") as archive:
            names = set()
            for member in archive.getmembers():
                safe_name(member.name)
                if not member.isfile() or member.name in names:
                    raise ValueError("Unexpected non-file/duplicate archive member")
                names.add(member.name)
            prefix = details["prefix"]
            for name in ("sync-lite", "LICENSE", "SOURCE.txt", "THIRD_PARTY_NOTICES.txt", "BUILD-INFO.txt", "README.md", "chain-review-admin.png", f"RELEASE_NOTES_{release}.md", "deploy/sync-lite.env.example", "deploy/sync-lite.service.example"):
                if prefix + name not in names:
                    raise ValueError(f"Missing packaged file: {name}")
            with archive.extractfile(prefix + "sync-lite") as stream:
                if stream_sha(stream) != sha(directory / details["file"]):
                    raise ValueError("Packaged binary differs from verified raw binary")
    verify_source_archive(directory / manifest["source_archive"], release)
    print(f"PASS: release artifacts, checksums and source identity ({release}, {revision[:12]})")


def build():
    revision, release = clean_revision(), version()
    if not GO.is_file():
        raise ValueError(f"Install the pinned {GO_VERSION} SDK under ~/sdk/ first")
    if (LITE / "dist").is_symlink():
        raise ValueError("Refusing a symlinked dist directory")
    directory = LITE / "dist"
    directory.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".release-", dir=directory) as temporary:
        stage = Path(temporary)
        source_root = source_snapshot(stage / ".source-checkout", revision)
        source_lite = source_root / "sync-lite"
        manifest = {"version": release, "revision": revision, "go": GO_VERSION, "binaries": {}}
        infos = []
        for target, (arch, cgo) in targets_for(release).items():
            backend = "mattn" if cgo else "modernc"
            label = f"linux-{arch}" + ("-cgo" if cgo else "")
            filename = f"sync-lite-{label}"
            command = [GO, "build", "-trimpath", "-o", stage / filename]
            if cgo:
                command += ["-tags", "sqlite_cgo"]
            run(command + ["."], cwd=source_lite, cgo=cgo, arch=arch)
            identity = f"sync-lite {release} (sqlite: {backend}; linux/{arch}; {GO_VERSION})"
            if arch == "amd64" and run([stage / filename, "--version"]).strip() != identity:
                raise ValueError("Wrong version/backend in built artifact")
            info = run([GO, "version", "-m", stage / filename])
            # Build metadata's first line otherwise contains the private staging path.
            info = filename + ": " + info.split(": ", 1)[1]
            (stage / (filename + ".build-info.txt")).write_text(info)
            (stage / (filename + ".sha256")).write_text(f"{sha(stage / filename)}  dist/{filename}\n")
            infos.append(info)
            native = run(["readelf", "-d", stage / filename])
            requirements = sorted(set(re.findall(r"GLIBC_[0-9.]+", run(["readelf", "--version-info", stage / filename]))))
            if backend == "modernc" and "(NEEDED)" in native:
                raise ValueError("Preferred modernc binary unexpectedly needs shared libraries")
            manifest["binaries"][target] = {
                "file": filename, "archive": f"sync-lite-{release}-{label}.tar.gz",
                "prefix": f"sync-lite-{release}-{label}/",
                "target": f"linux/{arch}", "backend": backend,
                "validation": "native smoke" if arch == "amd64" else "cross-build only",
                "glibc_versions": requirements,
            }
            status = manifest["binaries"][target]["validation"]
            (stage / (filename + ".runtime.txt")).write_text(identity + f"\nValidation: {status}\n\n" + native + "\nRequired symbol versions: " + ", ".join(requirements) + "\n")
        notices = license_text(infos, source_lite)
        source_note = (f"sync-lite {release}\nSource commit: {revision}\n"
                       f"https://github.com/luxzg/go-sync/tree/{revision}\n"
                       "Original upstream: https://github.com/brave/go-sync\n"
                       "See the accompanying source archive and LICENSE.\n").encode()
        for details in manifest["binaries"].values():
            docs = dict.fromkeys((*DOCS, f"RELEASE_NOTES_{release}.md"))
            files = [(name, regular(source_lite / name).read_bytes(), 0o644) for name in docs]
            files += [(f"deploy/{name}", regular(source_lite / "deploy" / name).read_bytes(), 0o644)
                      for name in ("sync-lite.env.example", "sync-lite.service.example")]
            files += [
                ("sync-lite", (stage / details["file"]).read_bytes(), 0o755),
                ("LICENSE", regular(source_root / "LICENSE").read_bytes(), 0o644),
                ("SOURCE.txt", source_note, 0o644), ("THIRD_PARTY_NOTICES.txt", notices, 0o644),
                ("BUILD-INFO.txt", (stage / (details["file"] + ".build-info.txt")).read_bytes(), 0o644),
                ("RUNTIME.txt", (stage / (details["file"] + ".runtime.txt")).read_bytes(), 0o644),
            ]
            write_archive(stage / details["archive"], [(details["prefix"] + name, content, mode) for name, content, mode in files])
        manifest["source_archive"] = f"go-sync-lite-{release}-source.tar.gz"
        source_tar = run(["git", "archive", "--format=tar", f"--prefix=go-sync-lite-{release}-source/", revision], cwd=ROOT, binary=True)
        with (stage / manifest["source_archive"]).open("wb") as stream:
            with gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as compressed:
                compressed.write(source_tar)
        shutil.copyfile(regular(source_lite / "scripts/stage-release.sh"), stage / "stage-release.sh")
        downloads = sorted([manifest["source_archive"], "stage-release.sh"] + [
            details["archive"] for details in manifest["binaries"].values()
        ])
        (stage / "SHA256SUMS.downloads").write_text("".join(
            f"{sha(stage / name)}  {name}\n" for name in downloads
        ))
        manifest["files"] = sorted(path.name for path in stage.iterdir() if path.is_file())
        (stage / "release-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        (stage / "SHA256SUMS").write_text("".join(f"{sha(stage / name)}  {name}\n" for name in manifest["files"] + ["release-manifest.json"]))
        verify(stage, revision, release)
        # Run the existing isolated smoke against these exact packaged binaries.
        with tempfile.TemporaryDirectory(prefix="sync-lite-release-smoke-") as smoke:
            for backend in ("modernc", "mattn"):
                details = manifest["binaries"][backend]
                with tarfile.open(stage / details["archive"], "r:gz") as archive:
                    with archive.extractfile(details["prefix"] + "sync-lite") as source:
                        target = Path(smoke) / backend
                        target.write_bytes(source.read())
                        target.chmod(0o700)
            print(run([sys.executable, source_lite / "testdata/smoke_server.py", smoke]), end="")
        if clean_revision() != revision:
            raise ValueError("Checkout changed while building; artifacts not published")
        for name in manifest["files"] + ["release-manifest.json", "SHA256SUMS"]:
            target = directory / name
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise ValueError(f"Refusing an unsafe output: {name}")
        # Publish the completion checksum file last; a partial set fails verify.
        for name in manifest["files"] + ["release-manifest.json", "SHA256SUMS"]:
            os.replace(stage / name, directory / name)
    verify(directory, revision, release)


def main():
    if len(sys.argv) == 1:
        print("Usage: ./scripts/release-artifacts.sh {build|verify|test}")
        print(f"Clean committed source; {GO_VERSION} from ~/sdk/; Linux target matrix.")
        print("Writes ignored dist/ and owned temporary fixtures; never deploys or uploads.")
        return
    if len(sys.argv) != 2 or sys.argv[1] not in {"build", "verify", "test"}:
        raise ValueError("Expected one fixed mode: build, verify or test")
    if sys.argv[1] == "test":
        subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", str(LITE / "testdata"), "-p", "test_*.py"], check=True, env=environment())
        return
    if (LITE / "dist").is_symlink():
        raise ValueError("Refusing a symlinked dist directory")
    if sys.argv[1] == "verify":
        verify(LITE / "dist", clean_revision(), version())
        return
    (LITE / "dist").mkdir(exist_ok=True)
    lock = LITE / "dist/.release.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as locked:
        fcntl.flock(locked, fcntl.LOCK_EX | fcntl.LOCK_NB)
        build()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"Release preparation failed: {error}")
