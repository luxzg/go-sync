#!/usr/bin/env python3
"""Publish verified sync-lite releases and retire superseded 0.6 alphas."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import release_artifacts as artifacts

REPO = "luxzg/go-sync"
REMOTE_URLS = {f"git@github.com:{REPO}.git", f"https://github.com/{REPO}.git"}
BRANCH = "refs/heads/master"
MODES = ("check", "push-tag", "draft", "verify", "publish", "roundtrip", "notes")
ALPHA_TAG = re.compile(r"v0\.6-alpha\.([1-9][0-9]{0,5})")
ENV = dict(os.environ, GH_HOST="github.com", GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0")


def command(*args):
    return subprocess.check_output(args, cwd=artifacts.ROOT, env=ENV, text=True, timeout=600).strip()


def api(endpoint):
    return json.loads(command("gh", "api", "--hostname", "github.com", f"repos/{REPO}{endpoint}"))


def preflight():
    for opts in (("--all",), ("--push", "--all")):
        urls = command("git", "remote", "get-url", *opts, "origin").splitlines()
        if len(urls) != 1 or urls[0] not in REMOTE_URLS:
            raise ValueError(f"origin must point only to {REPO}")
    if command("git", "symbolic-ref", "HEAD") != BRANCH:
        raise ValueError("Release only from the fork's master branch")
    repo = api("")
    if (repo["full_name"], repo["default_branch"], repo["visibility"]) != (REPO, "master", "public"):
        raise ValueError("Unexpected GitHub repository, branch or visibility")


def asset_paths(directory, version):
    names = artifacts.download_names(version, signed=artifacts.requires_signing(version))
    names += ["SHA256SUMS.downloads", "release-manifest.json"]
    return {name: artifacts.regular(directory / name) for name in names}


def check_assets(remote_assets, expected, *, complete):
    present = set()
    for item in remote_assets:
        name = item["name"]
        if name in present or name not in expected:
            raise ValueError("Unexpected or duplicate GitHub release asset")
        if item["state"] != "uploaded" or item.get("digest") != f"sha256:{expected[name]}":
            raise ValueError(f"GitHub asset is incomplete or checksum differs: {name}")
        present.add(name)
    missing = expected.keys() - present
    if complete and missing:
        raise ValueError("Missing GitHub release assets: " + ", ".join(sorted(missing)))
    return missing


def remote_refs(tag_ref):
    return {ref: oid for oid, ref in (line.split() for line in command(
        "git", "ls-remote", "origin", BRANCH, tag_ref, tag_ref + "^{}"
    ).splitlines())}


def verify_refs(tag_ref, revision):
    refs = remote_refs(tag_ref)
    if refs.get(BRANCH) != revision or refs.get(tag_ref + "^{}") != revision:
        raise ValueError("Remote master and annotated release tag must identify this commit")


def find_release(tag):
    pages = json.loads(command("gh", "api", "--hostname", "github.com", "--paginate", "--slurp",
                               f"repos/{REPO}/releases"))
    matches = [release for page in pages for release in page if release["tag_name"] == tag]
    if len(matches) > 1:
        raise ValueError("Multiple GitHub releases have this tag")
    return matches[0] if matches else None


def describe_release(release):
    print(f"{'Draft' if release['draft'] else 'Published'}: {release['html_url']}")


def check_channel(release, tag, prerelease):
    if not release or release["tag_name"] != tag or release["prerelease"] != prerelease:
        raise ValueError(f"Unexpected GitHub release tag or prerelease status for {tag}")


def correct_notes(version, revision):
    tag = "v" + version
    tag_ref = "refs/tags/" + tag
    refs = remote_refs(tag_ref)
    original = command("git", "rev-parse", tag_ref + "^{commit}")
    if refs.get(BRANCH) != revision or refs.get(tag_ref + "^{}") != original:
        raise ValueError("Remote master or release tag differs from the local checkout")
    path = f":sync-lite/RELEASE_NOTES_{version}.md"
    before = command("git", "show", original + path)
    after = command("git", "show", revision + path)
    release = api(f"/releases/tags/{tag}")
    check_channel(release, tag, "-alpha." in version)
    body = (release["body"] or "").strip().replace("\r\n", "\n")
    if release["draft"] or not after or body not in (before, after):
        raise ValueError("Refusing to overwrite a draft or unexpected release description")
    if body != after:
        endpoint = f"repos/{REPO}/releases/{int(release['id'])}"
        updated = json.loads(command("gh", "api", "--hostname", "github.com", "--method",
                                     "PATCH", endpoint, "--raw-field", "body=" + after))
        if updated["id"] != release["id"] or updated["body"].strip().replace("\r\n", "\n") != after:
            raise ValueError("Check published notes; GitHub returned unexpected text")
    print(f"Verified published description for {tag}")


def publish_draft(tag, prerelease):
    stable_id = api("/releases/latest")["id"] if prerelease else None
    flags = ("--prerelease", "--latest=false") if prerelease else ("--latest",)
    command("gh", "release", "edit", tag, "--repo", REPO, "--draft=false", *flags)
    latest = api("/releases/latest")
    if prerelease and (latest["id"] != stable_id or latest["tag_name"] == tag):
        raise ValueError("Latest stable release changed during prerelease publication")
    published = api(f"/releases/tags/{tag}") if prerelease else latest
    check_channel(published, tag, prerelease)
    if published["draft"]:
        raise ValueError("Release is still a draft")
    return published


def retire_alpha(old_tag, successor_tag):
    old, successor = (ALPHA_TAG.fullmatch(tag) for tag in (old_tag, successor_tag))
    if not old or not successor or int(old[1]) >= int(successor[1]):
        raise ValueError("Retirement requires two ascending v0.6-alpha.N tags")
    current = find_release(successor_tag)
    check_channel(current, successor_tag, True)
    if current["draft"] or not any(a["state"] == "uploaded" for a in current["assets"]):
        raise ValueError("The replacement alpha must be public with uploaded assets")
    retired = find_release(old_tag)
    if retired is not None:
        check_channel(retired, old_tag, True)
        if retired["draft"]:
            raise ValueError("Refusing to retire a draft")
    stable = api("/releases/latest")
    if stable["tag_name"] in (old_tag, successor_tag) or stable["draft"] or stable["prerelease"]:
        raise ValueError("Latest must be a separate stable release")
    ref = "refs/tags/" + old_tag
    before = remote_refs(ref)
    if ref not in before or ref + "^{}" not in before:
        raise ValueError("The original annotated tag must exist on the fork")
    if retired is not None:
        # Delete only the release object and its assets, never the Git ref.
        command("gh", "api", "--hostname", "github.com", "--method", "DELETE",
                f"repos/{REPO}/releases/{int(retired['id'])}")
    after = remote_refs(ref)
    if find_release(old_tag) is not None or any(after.get(key) != before[key] for key in (ref, ref + "^{}")):
        raise ValueError("Could not verify release removal and tag preservation")
    replacement = find_release(successor_tag)
    check_channel(replacement, successor_tag, True)
    if replacement["draft"] or replacement["id"] != current["id"] or api("/releases/latest")["id"] != stable["id"]:
        raise ValueError("The replacement alpha or stable latest changed unexpectedly")
    print(f"Retired {old_tag} release; Git tag retained. {successor_tag} remains published; {stable['tag_name']} remains latest.")


def roundtrip(directory, version, revision):
    """Use the installed updater's anonymous download path, never run an asset."""
    import sync_lite_delivery as delivery
    channel = "testing" if "-alpha." in version else "stable"
    key = artifacts.pinned_public(directory / "release.pub")
    candidate = delivery.discover(channel, key)
    if (candidate["version"] != version or candidate["revision"] != revision or
            delivery.discover(channel, key, "v" + version) != candidate):
        raise ValueError("Anonymous discovery or exact tag disagrees with this release")
    with tempfile.TemporaryDirectory() as work:
        dest = Path(work)
        archive = delivery.fetch(candidate, dest)
        tree = dest / "stage"
        tree.mkdir(mode=0o700)
        delivery.unpack(candidate, archive, tree)
        if artifacts.sha(archive) != artifacts.sha(directory / archive.name):
            raise ValueError("Published archive differs from local build")
        for name in artifacts.release_signing.ASSETS:
            local = directory / name
            url = f"https://github.com/{REPO}/releases/download/v{version}/{name}"
            with (dest / name).open("xb") as out:
                delivery._download(url, local.stat().st_size, out)
            if artifacts.sha(dest / name) != artifacts.sha(local):
                raise ValueError("Published asset differs: " + name)
        artifacts.release_signing.verify(archive, version, revision, dest, key)
        # Exercise the documented curl glob in a new directory. No shell, sudo
        # or downloaded program is involved in this independent launch check.
        launch = dest / "launch"
        launch.mkdir(mode=0o700)
        url = f"https://github.com/{REPO}/releases/download/v{version}/"
        subprocess.run(["curl", "-q", "-fsSLO", "--proto", "=https", "--max-redirs", "3",
                        "--max-time", "60", "--max-filesize", "65536", "--fail-early",
                        url + "{release.pub,first-install.sh,first-install.sh.sig}"],
                       cwd=launch, env={"PATH": os.defpath}, check=True, timeout=190)
        for name in ("release.pub", "first-install.sh", "first-install.sh.sig"):
            if artifacts.sha(launch / name) != artifacts.sha(dest / name):
                raise ValueError("Launcher download mismatch: " + name)
        artifacts.release_signing.openssl("pkeyutl", "-verify", "-rawin", "-pubin",
                                          "-inkey", launch / "release.pub", "-in", launch / "first-install.sh",
                                          "-sigfile", launch / "first-install.sh.sig")
    print("PASS: public discovery, exact tag, anonymous downloads, signatures and extraction")


def main():
    args = sys.argv[1:]
    if not args:
        print("Usage: ./scripts/github-release.py {" + "|".join(MODES) + "}")
        print("Uses verified dist/ files; 0.7+ requires release-artifacts.sh sign before publication.")
        print("With explicit authorization: ./scripts/github-release.py retire-alpha OLD_TAG NEW_TAG")
        return
    if len(args) == 3 and args[0] == "retire-alpha":
        preflight()
        retire_alpha(*args[1:])
        return
    if len(args) != 1 or args[0] not in MODES:
        raise ValueError("Choose one documented release mode")
    mode = args[0]
    preflight()
    revision, version = artifacts.clean_revision(), artifacts.version()
    tag = "v" + version
    prerelease = "-alpha." in version
    if mode == "notes":
        return correct_notes(version, revision)
    if mode == "check":
        print(f"Release target: {REPO} master at {revision}; tag {tag}")
        release = find_release(tag)
        if release:
            check_channel(release, tag, prerelease)
            describe_release(release)
        else:
            print("No existing GitHub release for this tag")
        return

    directory = artifacts.LITE / "dist"
    with artifacts.release_lock(directory, shared=True):
        artifacts.verify(directory, revision, version)
        if mode == "roundtrip":
            return roundtrip(directory, version, revision)
        publish_verified(mode, directory, revision, version)


def publish_verified(mode, directory, revision, version):
    tag = "v" + version
    tag_ref = "refs/tags/" + tag
    prerelease = "-alpha." in version
    if mode == "push-tag":
        if command("git", "tag", "--list", tag) != tag:
            command("git", "tag", "-a", tag, "-m", f"sync-lite {version}", revision)
        if (command("git", "cat-file", "-t", tag_ref) != "tag"
                or command("git", "rev-parse", tag_ref + "^{}") != revision):
            raise ValueError("Existing tag is not an annotated tag for this commit")
        print(command("git", "push", "--atomic", "origin", f"{revision}:{BRANCH}", tag_ref))
        verify_refs(tag_ref, revision)
        print(f"Verified pushed master and {tag}: {revision}")
        return

    verify_refs(tag_ref, revision)
    paths = asset_paths(directory, version)
    expected = {name: artifacts.sha(path) for name, path in paths.items()}
    downloads = "".join(f"{expected[name]}  {name}\n" for name in sorted(expected)
                        if name not in {"SHA256SUMS.downloads", "release-manifest.json"})
    if paths["SHA256SUMS.downloads"].read_text() != downloads:
        raise ValueError("Download checksums do not match the fixed public asset set")
    release = find_release(tag)
    if release is not None:
        check_channel(release, tag, prerelease)
    if mode == "draft":
        if release is None:
            notes = command("git", "show", f"{revision}:sync-lite/RELEASE_NOTES_{version}.md")
            with tempfile.TemporaryDirectory(prefix="sync-lite-release-notes-") as temporary:
                path = Path(temporary) / "notes.md"
                path.write_text(notes + "\n")
                command("gh", "release", "create", tag, "--repo", REPO, "--verify-tag", "--draft",
                        *(("--prerelease", "--latest=false") if prerelease else ()),
                        "--title", f"sync-lite {version}", "--notes-file", str(path))
            release = find_release(tag)
        check_channel(release, tag, prerelease)
        if not release["draft"]:
            raise ValueError("An unpublished draft is required for asset upload")
        missing = check_assets(release["assets"], expected, complete=False)
        if missing:
            command("gh", "release", "upload", tag, "--repo", REPO, *(str(paths[name]) for name in sorted(missing)))
            release = find_release(tag)

    check_channel(release, tag, prerelease)
    check_assets(release["assets"], expected, complete=True)
    if mode == "publish" and release["draft"]:
        verify_refs(tag_ref, revision)
        release = publish_draft(tag, prerelease)
        verify_refs(tag_ref, revision)
        check_assets(release["assets"], expected, complete=True)
    print(f"Verified {len(expected)} GitHub asset checksums")
    describe_release(release)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"GitHub release failed: {error}", file=sys.stderr)
        sys.exit(1)
