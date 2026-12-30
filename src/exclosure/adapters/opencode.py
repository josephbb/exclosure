"""Start OpenCode safely. Only this file knows how OpenCode works."""

import json
import os
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from exclosure.adapters.nono import key_variables
from exclosure.core.api_key import ModelKey
from exclosure.core.errors import ExclosureError
from exclosure.core.network import OPEN, Network

# Without this, OpenCode silently uses a free hosted model when it cannot read its
# configuration, and the project's contents leave the computer.
OPENCODE_SETTINGS = {"OPENCODE_DISABLE_FREE_MODELS": "1"}

# A plugin that shows that the session is protected. It comes with Exclosure, so the
# agent can read it but not change it.
LABEL_FOLDER = Path(__file__).parent / "opencode_label"

# The settings for a session. OpenCode's own title would replace Exclosure's. OpenCode cannot
# update itself there, because it cannot write to its own program.
SESSION_SETTINGS = {
    **OPENCODE_SETTINGS,
    "OPENCODE_DISABLE_AUTOUPDATE": "1",
    "OPENCODE_CLI_CONFIG_CONTENT": json.dumps({"plugins": [str(LABEL_FOLDER)], "terminal": {"title": False}}),
}


# The providers that OpenCode can use without an address in the user's settings, and the
# variables that OpenCode looks in for their keys.
_KNOWN = {
    "openai": ("https://api.openai.com/v1", ("OPENAI_API_KEY",)),
    "anthropic": ("https://api.anthropic.com/v1", ("ANTHROPIC_API_KEY",)),
    "google": (
        "https://generativelanguage.googleapis.com/v1beta",
        ("GEMINI_API_KEY", "GOOGLE_GENERATIVE_AI_API_KEY", "GOOGLE_API_KEY"),
    ),
}
# The header that each kind of provider puts its key in. All others use Authorization.
_HEADERS = {
    "anthropic": "x-api-key",
    "anthropic-compatible": "x-api-key",
    "google": "x-goog-api-key",
    "azure": "api-key",
}
# What the agent's copy of the settings has in place of a key.
_REMOVED = "kept-by-nono"


@dataclass(frozen=True)
class Provider:
    """A source of models that needs a key."""

    name: str
    address: str
    header: str
    # Left out of printed output, so that no error message can show it.
    key: str = field(repr=False)


def session_settings(
    model: str | None, keys: Sequence[ModelKey] = (), network: Network = Network()
) -> dict[str, str]:
    """Return the settings for a session, which may name the model to use.

    They replace each key and address with nono's own. OpenCode reads those from variables
    that nono sets.
    """
    content: dict = {"model": model} if model else {}
    if keys:
        content["providers"] = {}
    for key in keys:
        address, stand_in = key_variables(key)
        provider = {"baseURL": f"{{env:{address}}}", "apiKey": f"{{env:{stand_in}}}"}
        content["providers"][key.provider] = {"settings": provider}
    settings = {"OPENCODE_CONFIG_CONTENT": json.dumps(content)} if content else {}
    if network.access != OPEN:
        # OpenCode looks up new models at every start. That would fail, or ask the user each time.
        settings["OPENCODE_DISABLE_MODELS_FETCH"] = "1"
    return {**SESSION_SETTINGS, **settings}


def providers_with_keys(folder: Path, variables: Mapping[str, str]) -> list[Provider]:
    """Return the providers in the user's settings that have a key, and any known ones in the variables."""
    providers = _read_providers(folder)
    for name, (_, names) in _KNOWN.items():
        if any(variables.get(variable) for variable in names):
            providers.setdefault(name, {})
    found = []
    for name, settings in providers.items():
        address, names = _KNOWN.get(name, ("", ()))
        written = settings.get("apiKey") or next((f"{{env:{n}}}" for n in names if variables.get(n)), "")
        if not written:
            continue  # A model on this computer may need no key.
        kind = re.sub(r"^(@opencode/ai/providers|@ai-sdk)/", "", settings.get("package") or name).split("/")[
            0
        ]
        found.append(
            Provider(
                name=name,
                address=_fill_in(settings.get("baseURL") or address, folder, variables),
                header=_HEADERS.get(kind, "Authorization"),
                key=_fill_in(written, folder, variables),
            )
        )
    return found


def unused_keys(folder: Path, variables: Mapping[str, str]) -> list[str]:
    """Return the names of API keys in the variables that no provider uses."""
    used = {name for _, names in _KNOWN.values() for name in names}
    for settings in _read_providers(folder).values():
        used |= set(re.findall(r"\{env:([^}]+)\}", settings.get("apiKey") or ""))
    return [name for name in variables if name.endswith("_API_KEY") and name not in used]


def addresses_without_keys(folder: Path) -> dict[str, str]:
    """Return the address of each provider in the user's settings that has no key, by name."""
    return {
        name: settings["baseURL"]
        for name, settings in _read_providers(folder).items()
        if settings.get("baseURL") and not settings.get("apiKey")
    }


def without_keys(text: str) -> str:
    """Return a settings file's text with each provider's key taken out."""
    cleaned = re.sub(r'("apiKey"\s*:\s*)"(?:\\.|[^"\\])*"', rf'\1"{_REMOVED}"', text)
    if any(settings.get("apiKey", _REMOVED) != _REMOVED for settings in _providers(_parse(cleaned)).values()):
        raise ExclosureError(
            "Exclosure could not take a model's key out of your OpenCode settings.",
            'Write each key on one line, as "apiKey": "KEY", then run \'exclosure setup\' again.',
            "KEY-5",
        )
    return cleaned


def _read_providers(folder: Path) -> dict[str, dict]:
    """Return the settings of each provider, by name."""
    found: dict[str, dict] = {}
    for path in configuration_files(folder):
        for name, settings in _providers(read_configuration(path)).items():
            found[name] = {**found.get(name, {}), **settings}
    return found


def _providers(content: dict) -> dict[str, dict]:
    """Return each provider's settings. OpenCode 2 also accepts the names that version 1 used."""
    found: dict[str, dict] = {}
    for table, field_name, package in (("provider", "options", "npm"), ("providers", "settings", "package")):
        for name, provider in (content.get(table) or {}).items():
            settings = {key: value for key, value in (provider.get(field_name) or {}).items() if value}
            if provider.get(package):
                settings["package"] = provider[package]
            found[name] = {**found.get(name, {}), **settings}
    return found


def _fill_in(text: str, folder: Path, variables: Mapping[str, str]) -> str:
    """Replace references such as {env:NAME} and {file:PATH}, as OpenCode does."""

    def read(match: re.Match) -> str:
        try:
            return (folder / Path(match[1]).expanduser()).read_text().strip()
        except OSError:
            return ""

    text = re.sub(r"\{env:([^}]+)\}", lambda match: variables.get(match[1], ""), text)
    return re.sub(r"\{file:([^}]+)\}", read, text)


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
    try:
        return _parse(text)
    except json.JSONDecodeError as error:
        line = text.splitlines()[error.lineno - 1 : error.lineno]
        hint = " Comments must start with //, not #." if line and line[0].lstrip().startswith("#") else ""
        raise ExclosureError(
            f"OpenCode ignores all of {path}, because line {error.lineno} is not valid.{hint}",
            f"Correct line {error.lineno}, then run 'exclosure setup' again.",
        ) from error


def _parse(text: str) -> dict:
    without_comments = _outside_strings(r"//[^\n]*|/\*.*?\*/", text)
    content = json.loads(_outside_strings(r",(?=\s*[}\]])", without_comments))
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
            [program, "--version"], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False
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
