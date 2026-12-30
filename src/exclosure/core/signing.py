"""Sign files and check signatures with OpenSSH's ssh-keygen (SIG-1).

Exclosure does no cryptography of its own. Anyone can repeat these checks with
ssh-keygen alone.
"""

import subprocess
import tempfile
from pathlib import Path

from exclosure.core.errors import ExclosureError

# ssh-keygen ties each signature to a purpose. A signature made for anything else,
# such as a Git commit, is not accepted for a manifest.
NAMESPACE = "exclosure-manifest"
IDENTITY = "signer"


def ssh_keygen(*arguments: str, data: bytes | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["ssh-keygen", *arguments], input=data, capture_output=True)
    except FileNotFoundError as error:
        raise ExclosureError("ssh-keygen is not installed.", "Install OpenSSH.", "SIG-1") from error


def read_public_key(path: Path) -> str:
    """Return the type and key from a public key file, without its comment."""
    try:
        fields = path.read_text().split()
    except (OSError, UnicodeDecodeError) as error:
        raise ExclosureError(
            f"Cannot read the public key {path}.", "Check the path to the key.", "SIG-3"
        ) from error
    if len(fields) < 2 or not fields[0].startswith(("ssh-", "ecdsa-", "sk-")):
        raise ExclosureError(
            f"{path} is not an OpenSSH public key.",
            "Use the file whose name ends in .pub.",
            "SIG-3",
        )
    return f"{fields[0]} {fields[1]}"


def public_key_of(private_key: Path) -> str:
    return read_public_key(private_key.with_name(private_key.name + ".pub"))


def key_id(public_key: str) -> str:
    """Return the key's SHA-256 fingerprint, as ssh-keygen prints it."""
    result = ssh_keygen("-l", "-E", "sha256", "-f", "-", data=public_key.encode() + b"\n")
    if result.returncode != 0:
        raise ExclosureError("The public key is damaged.", "Use another copy of the key.", "SIG-2")
    return result.stdout.decode().split()[1]


def sign(content: bytes, private_key: Path, namespace: str = NAMESPACE) -> bytes:
    """Return a signature. ssh-keygen asks for the passphrase if the key has one."""
    result = ssh_keygen("-Y", "sign", "-n", namespace, "-f", str(private_key), data=content)
    if result.returncode != 0:
        raise ExclosureError(
            f"Could not sign with {private_key}: {result.stderr.decode().strip()}",
            "Check the key's path and passphrase, then try again.",
            "SIG-1",
        )
    return result.stdout


def signature_is_valid(content: bytes, signature: Path, public_key: str, namespace: str = NAMESPACE) -> bool:
    """Return whether the holder of a key signed exactly this content."""
    with tempfile.TemporaryDirectory() as folder:
        allowed = Path(folder) / "allowed_signers"
        allowed.write_text(f"{IDENTITY} {public_key}\n")
        result = ssh_keygen(
            "-Y", "verify", "-f", str(allowed), "-I", IDENTITY,
            "-n", namespace, "-s", str(signature), data=content,
        )  # fmt: skip
    return result.returncode == 0
