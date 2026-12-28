"""Start OpenCode safely. Only this file knows how OpenCode works."""

import json
import os
import re
import subprocess
from pathlib import Path

from exclosure.core.errors import ExclosureError

# Without this, OpenCode silently uses a free hosted model when it cannot read its
# configuration, and the project's contents leave the computer.
OPENCODE_SETTINGS = {"OPENCODE_DISABLE_FREE_MODELS": "1"}

# A plugin that shows that the session is protected. It comes with Exclosure, so the
# agent can read it but not change it.
LABEL_FOLDER = Path(__file__).parent / "opencode_label"

# The settings for a session. OpenCode's own title would replace Exclosure's.
SESSION_SETTINGS = {
    **OPENCODE_SETTINGS,
    "OPENCODE_CLI_CONFIG_CONTENT": json.dumps({"plugins": [str(LABEL_FOLDER)], "terminal": {"title": False}}),
}


def session_settings(model: str | None) -> dict[str, str]:
    """Return the settings for a session, which may name the model to use."""
    if model is None:
        return SESSION_SETTINGS
    return {**SESSION_SETTINGS, "OPENCODE_CONFIG_CONTENT": json.dumps({"model": model})}


def opencode_command(program: str, arguments: list[str]) -> list[str]:
    """Return the command that starts OpenCode inside the sandbox.

    OpenCode 2 normally hands its work to a background server. That server runs
    outside the sandbox, so its edits would be unprotected. With --standalone,
    OpenCode does the work itself, inside the sandbox.
    """
    _require_version_2(program)
    for argument in arguments:
        if argument.split("=")[0] == "--server":
            raise ExclosureError(
                "--server would let OpenCode work outside the sandbox.",
                "Leave out --server.",
                "AGT-10",
            )
    return [program, "--standalone", *arguments]


def find_opencode(saved: str) -> str:
    """Return the newest OpenCode on this computer that Exclosure can use."""
    working = []
    for program in _likely_programs(saved):
        try:
            working.append((_require_version_2(program), program))
        except ExclosureError:
            continue  # For example, an old version, or one that macOS refuses to run.
    if not working:
        raise ExclosureError(
            "No working copy of OpenCode 2 was found.",
            "Install it from https://opencode.ai, or give its path: exclosure setup --opencode PATH",
            "AGT-5",
        )
    # When versions are equal, max keeps the first, so fixed locations come first.
    return max(working, key=lambda found: found[0])[1]


def opencode_version(program: str) -> str:
    return ".".join(map(str, _require_version_2(program)))


def _likely_programs(saved: str) -> list[str]:
    """Return the places where OpenCode may be, starting with those that updates keep."""
    home = Path.home()
    folders = os.environ.get("PATH", "").split(os.pathsep)
    places = [
        *(Path(folder) / "opencode" for folder in folders if folder),
        home / ".opencode" / "bin" / "opencode",
        Path("/Applications/OpenCode.app/Contents/Resources/opencode-cli"),
        # The desktop app keeps each version in a folder of its own.
        *(home / "Library" / "Application Support").glob("*opencode*/cli/*/opencode-cli"),
        Path(saved),
    ]
    return list(dict.fromkeys(str(place) for place in places if place.is_file()))


def configuration_files(folder: Path) -> list[Path]:
    """Return the settings files in a folder that holds OpenCode's configuration."""
    return [folder / name for name in ("opencode.json", "opencode.jsonc") if (folder / name).is_file()]


def read_configuration(path: Path) -> dict:
    """Read a settings file, which is JSON that may also have // comments.

    The error does not quote the file, because it may contain an API key.
    """
    text = path.read_text()
    without_comments = _outside_strings(r"//[^\n]*|/\*.*?\*/", text)
    try:
        content = json.loads(_outside_strings(r",(?=\s*[}\]])", without_comments))
    except json.JSONDecodeError as error:
        line = text.splitlines()[error.lineno - 1 : error.lineno]
        hint = " Comments must start with //, not #." if line and line[0].lstrip().startswith("#") else ""
        raise ExclosureError(
            f"OpenCode ignores all of {path}, because line {error.lineno} is not valid.{hint}",
            f"Correct line {error.lineno}, then run 'exclosure setup' again.",
        ) from error
    return content if isinstance(content, dict) else {}


def _outside_strings(pattern: str, text: str) -> str:
    """Remove what a pattern matches, except inside quoted strings."""

    def replace(match: re.Match) -> str:
        # Keep the line breaks, so that errors give the right line number.
        return match[1] or "\n" * match[0].count("\n")

    return re.sub(rf'("(?:\\.|[^"\\])*")|{pattern}', replace, text, flags=re.DOTALL)


def _require_version_2(program: str) -> tuple[int, ...]:
    """Return the version, or stop if Exclosure cannot use this copy."""
    next_step = "Run 'exclosure setup' to look for a working copy."
    try:
        result = subprocess.run(
            [program, "--version"], capture_output=True, text=True, stdin=subprocess.DEVNULL
        )
    except OSError as error:
        raise ExclosureError(f"Cannot run OpenCode ({program}).", next_step, "AGT-5") from error
    if result.returncode != 0:
        raise ExclosureError(
            f"OpenCode ({program}) stopped with exit code {result.returncode} when asked its version.",
            next_step,
            "AGT-5",
        )
    version = re.search(r"(\d+)\.\d+\.\d+", result.stdout)
    if version is None or int(version.group(1)) < 2:
        raise ExclosureError(
            f"Exclosure supports OpenCode 2, and {program} is {result.stdout.strip() or 'unknown'}.",
            next_step,
            "AGT-5",
        )
    return tuple(map(int, version[0].split(".")))
