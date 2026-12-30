"""OpenSSH signatures for portable build records (SIG-9)."""

import json
import tempfile
from pathlib import Path

from exclosure.core import signing
from exclosure.core.errors import ExclosureError
from exclosure.core.project import Project
from exclosure.core.records import record_paths

_NAMESPACE = "exclosure-build"


def _payload(record: dict) -> bytes:
    return json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def signed_build(project: Project, content: dict, name: str, key: Path) -> dict:
    """Sign before replacing any output. Store the signature with the record it covers."""
    previous = record_paths(project)
    number = int(previous[-1].stem) + 1 if previous else 1
    signer = {"name": name, "key_id": signing.key_id(signing.public_key_of(key))}
    record = {**content, "number": number, "signer": signer}
    signature = signing.sign(_payload(record), key, _NAMESPACE)
    return {**record, "signature": signature.decode("ascii")}


def check_build_signature(path: Path, public_key: str) -> bool:
    """Return False for an older unsigned build. Reject a damaged or invalid signature."""
    try:
        record = json.loads(path.read_bytes())
        if not isinstance(record, dict):
            raise ValueError
        if "signature" not in record and "signer" not in record:
            return False
        signature = record.pop("signature")
        signer = record["signer"]
        if not isinstance(signature, str) or not signer["name"] or record["number"] != int(path.stem):
            raise ValueError
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "build.sig"
            file.write_bytes(signature.encode("ascii"))
            if signer["key_id"] != signing.key_id(public_key) or not signing.signature_is_valid(
                _payload(record), file, public_key, _NAMESPACE
            ):
                raise ValueError
    except (ValueError, TypeError, KeyError, OSError, RecursionError) as error:
        raise ExclosureError(
            f"Cannot verify the signature on build record {path.name}.",
            "Check the signer's key and restore the signed record from a trusted copy.",
            "SIG-9",
        ) from error
    return True
