"""Sign files with nono, and check them. Only the files named nono*.py know how nono works."""

from collections.abc import Sequence
from pathlib import Path

from exclosure.adapters.nono import run_nono
from exclosure.core.errors import ExclosureError

# nono can sign at most this many files as one set.
_MOST_SIGNED_FILES = 1000
_SET_SIGNATURE = ".nono-trust.bundle"
_KEY_FILE = "key.pem"


def signature_of(path: Path) -> Path:
    """Return the file that holds the signature on another one, which is beside it."""
    return path.with_name(f"{path.name}.bundle")


def sign_file(path: Path, trust: Path) -> None:
    """Sign a file, and put the signature beside it."""
    _prepare_policy(trust, trust, [path.name])
    _trust(["sign", path.name, "--keyref", _key(trust)], trust, path.parent)


def is_signed(path: Path, trust: Path) -> bool:
    """Return whether a file is the version that was signed with the key in this folder."""
    return _is_trusted([path.name], trust, path.parent)


def why_unsignable(files: Sequence[str]) -> str:
    """Return why nono cannot sign these files as one set, or nothing if it can."""
    if len(files) > _MOST_SIGNED_FILES:
        return f"it can sign at most {_MOST_SIGNED_FILES:,} files, and there are {len(files):,}"
    return ""


def sign_contents(folder: Path, files: Sequence[str], trust: Path) -> None:
    """Sign the files in a folder as one set, so that nono also notices one more or one less.

    The signature goes beside the folder. It must not go in a project's main folder, because nono
    would then refuse every run there that does not use this key, including the user's own.
    """
    remove_contents_signature(folder)
    policies = _contents_policies(trust)
    # This covers everything but .DS_Store, which Finder adds to any folder that a person opens.
    # nono has no way to leave out a name, so the last two patterns cover other hidden files.
    patterns = [f"{folder.name}/**/{rest}" for rest in ("[!.]*", ".[!D]*", ".D[!S]*")]
    _prepare_policy(trust, policies, patterns)
    if files:
        names = [f"{folder.name}/{name}" for name in files]
        _trust(["sign", "--multi-subject", "--keyref", _key(trust), "--", *names], policies, folder.parent)


def remove_contents_signature(folder: Path) -> None:
    (folder.parent / _SET_SIGNATURE).unlink(missing_ok=True)


def is_contents_signed(folder: Path, trust: Path) -> bool:
    """Return whether a folder holds exactly the files that were signed with this key."""
    return _is_trusted(["--all"], _contents_policies(trust), folder.parent)


def _contents_policies(trust: Path) -> Path:
    """Return the settings for signed folders. A session would look for the files in the wrong place."""
    return trust / "contents"


def _is_trusted(files: list[str], settings: Path, folder: Path) -> bool:
    policy = _policy(settings)
    # Name the policy. Otherwise, nono also accepts the keys in a policy that a project brings.
    command = ["nono", "--silent", "trust", "verify", *files, "--policy", str(policy)]
    if not (policy.is_file() and folder.is_dir()):
        return False
    return run_nono(command, {"XDG_CONFIG_HOME": str(settings)}, folder).returncode == 0


def _prepare_policy(trust: Path, settings: Path, patterns: Sequence[str]) -> None:
    """Create the key, and the list of files that must be signed with it, unless they exist."""
    if not (trust / _KEY_FILE).is_file():
        trust.mkdir(parents=True, exist_ok=True, mode=0o700)
        _trust(["keygen", "--keyref", _key(trust)], trust, trust)
    if not _policy(settings).is_file():
        # Without this folder, nono would write to the user's own settings instead.
        _policy(settings).parent.mkdir(parents=True, exist_ok=True)
        _trust(["init", "--user", "--keyref", _key(trust), "--include", *patterns], settings, trust)
        _trust(["sign-policy", "--user", "--keyref", _key(trust)], settings, trust)


def _key(trust: Path) -> str:
    return f"file://{trust / _KEY_FILE}"


def _policy(settings: Path) -> Path:
    return settings / "nono" / "trust-policy.json"


def _trust(arguments: list[str], settings: Path, folder: Path) -> None:
    command = ["nono", "--silent", "trust", *arguments]
    result = run_nono(command, {"XDG_CONFIG_HOME": str(settings)}, folder)
    if result.returncode != 0:
        raise ExclosureError(
            f"nono could not sign: {result.stderr.strip()}",
            "If this continues, delete ~/.config/exclosure/trust, then run 'exclosure sign' in each project.",
        )
