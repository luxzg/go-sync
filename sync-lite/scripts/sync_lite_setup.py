"""Collect a fresh-install plan. The caller owns staging, installation and startup."""

import getpass
import hashlib
import hmac
import ipaddress
from pathlib import Path
import re
import secrets
import socket
import ssl
import stat
import unicodedata
import warnings


def _yes(question):
    answer = input(question + " [y/N]: ").strip().lower()
    if answer not in ("", "n", "no", "y", "yes"):
        raise ValueError("Expected yes or no; installation cancelled.")
    return answer in ("y", "yes")


def _port(name, default):
    value = input(f"{name} port [{default}]: ").strip() or str(default)
    if not re.fullmatch(r"[0-9]{4,5}", value) or not 1024 <= int(value) <= 65535:
        raise ValueError("Choose an unprivileged TCP port from 1024 to 65535.")
    return int(value)


def _check_bind(address, port):
    # Preflight only: never listen, and let service startup verify the final bind.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((address, port))
    except OSError:
        raise ValueError("Cannot bind the selected IPv4 address and TCP port.") from None


def _tls_file(prompt, root):
    value = input(prompt)
    path = Path(value)
    if (not path.is_absolute() or ".." in path.parts or len(value) > 4096
            or not re.fullmatch(r"/(?!/)[A-Za-z0-9_./+@-]+", value)):
        raise ValueError("Use an absolute TLS file path without spaces or shell characters.")
    try:
        resolved = path.resolve(strict=True)
        hidden = (root, "/home", "/root", "/run/user", "/tmp", "/var/tmp")
        if any(p.is_relative_to(base) for p in (path, resolved) for base in hidden):
            raise ValueError("Choose a persistent TLS path visible to the systemd service.")
        info = path.stat()
    except (OSError, RuntimeError):
        raise ValueError("Cannot access the TLS file.") from None
    if not stat.S_ISREG(info.st_mode) or not info.st_mode & 0o444 or not info.st_size:
        raise ValueError("Expected a readable, nonempty regular TLS file.")
    # Retain the configured path, not a certificate manager's current symlink target.
    return value


def _tls_pair(root):
    print("Use existing PEM files readable by the sync-lite service account.")
    cert = _tls_file("Certificate chain file: ", root)
    key = _tls_file("Private key file: ", root)

    def reject_password():
        raise ValueError("The service requires an unencrypted PEM key.")

    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key, password=reject_password)
    except OSError:
        raise ValueError("Cannot load the certificate and matching private key.") from None
    return cert, key


def _password_hash():
    # Match generateAdminHash in chain_admin.go; never put the password in argv or env.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            password = getpass.getpass("New admin password (at least 20 characters): ")
            raw = password.encode("utf-8")
            if (len(password) < 20 or len(raw) > 1024
                    or any(unicodedata.category(c) == "Cc" for c in password)):
                raise ValueError("Use at least 20 characters, at most 1024 UTF-8 bytes, without controls.")
            if not hmac.compare_digest(raw, getpass.getpass("Confirm admin password: ").encode("utf-8")):
                raise ValueError("Admin passwords do not match.")
        except (getpass.GetPassWarning, OSError, UnicodeError):
            raise ValueError("Use a terminal with hidden input and a valid UTF-8 password.") from None
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", raw, salt, 600000)
    return f"pbkdf2-sha256.600000.{salt.hex()}.{digest.hex()}"


def _admin_settings(port, web):
    print("Keep the admin port private. Use a dedicated hostname covered by the certificate.")
    address = input("Admin private IPv4 address: ").strip()
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        raise ValueError("Expected a private IPv4 address.") from None
    if not any(ip in ipaddress.IPv4Network(cidr)
               for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise ValueError("Admin requires an RFC 1918 private IPv4 address.")
    admin_port = _port("Admin", 8296)
    if admin_port == port:
        raise ValueError("Admin and sync must use different ports.")
    _check_bind(address, admin_port)
    host = input("Admin DNS hostname (no scheme or port): ").strip()
    if (len(host) > 253 or not re.search("[A-Za-z]", host)
            or not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                       for label in host.split("."))):
        raise ValueError("Enter a DNS hostname without a scheme, port or trailing dot.")
    return {
        "ADMIN_UI": "1",
        "ADMIN_WEB_UPDATES": "1" if web else "0",
        "CHAIN_ADMIN_ADDR": f"{address}:{admin_port}",
        "CHAIN_ADMIN_HOST": host.lower(),
        "CHAIN_ADMIN_PASSWORD_HASH": _password_hash(),
    }


def plan(admin, root, version):
    """Return confirmed settings for a verified fresh release; never write or start it."""
    if isinstance(version, dict):
        version = version.get("version")
    if not isinstance(version, str) or not version or not version.isascii() or not version.isprintable():
        raise ValueError("Missing or invalid candidate version.")
    try:
        return _prompt(admin, root, version)
    except (EOFError, KeyboardInterrupt):
        raise ValueError("Installation cancelled.") from None


def _prompt(admin, root, version):
    ui = _yes("Enable the LAN-only HTTPS admin UI?")
    web = ui and _yes("Allow manually confirmed web updates?")
    if ui:
        print("Admin requires HTTPS for both listeners.")
        mode = "2"
    else:
        mode = input("Sync mode: 1) local HTTP test, 2) HTTPS, 3) configure later [1]: ").strip() or "1"
        if mode not in ("1", "2", "3"):
            raise ValueError("Choose 1, 2 or 3.")
    port = _port("Sync", 8295)
    https = mode == "2"
    start = mode != "3"
    if mode == "1" and not _yes("Accept unencrypted HTTP for loopback testing only?"):
        raise ValueError("Local HTTP not acknowledged; installation cancelled.")
    if start:
        _check_bind("0.0.0.0" if https else "127.0.0.1", port)
    config = {
        "LISTEN_ADDR": f":{port}" if https else f"127.0.0.1:{port}",
        "SQLITE_PATH": str(admin.STATE / "sync-lite.db"),
    }
    if https:
        config["TLS_CERT_FILE"], config["TLS_KEY_FILE"] = _tls_pair(root)
    if ui:
        config.update(_admin_settings(port, web))
    channel = "testing" if _yes("Include prereleases in manual update checks?") else "stable"

    print(f"Fresh sync-lite {version} installation")
    if https:
        print(f"Sync: HTTPS on all interfaces, port {port}")
        print(f"Certificate: {config['TLS_CERT_FILE']}   Key file: {config['TLS_KEY_FILE']}")
        print("Chain approval is off. Restrict sync access before starting.")
    elif start:
        print(f"Sync: local test only, http://localhost:{port}/")
    else:
        print(f"Sync: stopped. After installation, edit {admin.ENV_FILE} to set LISTEN_ADDR,")
        print(f"TLS_CERT_FILE and TLS_KEY_FILE (sync port {port}), then run:")
        print("sudo systemctl enable --now sync-lite")
    if ui:
        admin_port = config["CHAIN_ADMIN_ADDR"].split(":")[1]
        print(f"Admin: https://{config['CHAIN_ADMIN_HOST']}:{admin_port}/ on {config['CHAIN_ADMIN_ADDR']}")
        print("Sign in as admin to enable chain approval.")
    else:
        print("Admin UI: disabled")
    print(f"Manual updates: {channel}, {'CLI and web' if web else 'CLI only'}")
    if not _yes("Confirm fresh installation?"):
        raise ValueError("Installation cancelled.")
    return {
        "config": "".join(f"{key}={value}\n" for key, value in config.items()).encode("ascii"),
        "start": start,
        "web": web,
        "channel": channel,
    }
