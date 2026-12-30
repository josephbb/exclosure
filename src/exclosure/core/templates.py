"""Read, check and store project templates.

A template is one TOML file. It lists folders and packages, and may add instructions for
agents and settings for the user to decide. It holds no code, so a template from someone else cannot run anything or loosen
the protections (TPL-1, TPL-2).
"""

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from exclosure.adapters.languages import LANGUAGES
from exclosure.core.errors import ExclosureError
from exclosure.core.limits import Limits, parse_limits
from exclosure.core.machine import config_path
from exclosure.core.network import Network, parse_network
from exclosure.core.project import (
    AGENT_WRITABLE_BY_DEFAULT,
    OUTPUTS,
    RESTRUCTURE,
    check_agent_writable,
)

DEFAULT_TEMPLATE = "analysis"
MAXIMUM_BYTES = 50_000
MAXIMUM_TEXT = 5_000  # Characters. A person must be able to read it all first.

_BUILT_IN = Path(__file__).parents[1] / "templates"
_NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
_FOLDER_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_. -]*")
# Exclosure fills these itself, and an extra file in one would fail a check.
_RESERVED = ("data", "records", *OUTPUTS)
_SETTINGS = {
    "name", "description", "language", "folders", "packages", "raw_data", "high_security", "network", "limits",
    "instructions", "agents_can_write", "restructure", "settings",
}  # fmt: skip


@dataclass(frozen=True)
class Template:
    """The structure of one type of project."""

    name: str
    description: str
    folders: dict[str, str]
    packages: tuple[str, ...] = ()
    raw_data: bool = True
    high_security: bool = False
    network: Network = Network()
    # Added to the end of the project's AGENTS.md.
    instructions: str = ""
    language: str = "python"
    agents_can_write: tuple[str, ...] = AGENT_WRITABLE_BY_DEFAULT
    # Set only if projects of this type check someone else's work.
    restructure: str = ""
    # Added to the end of the project's config.toml, for the user to decide.
    settings: str = ""
    limits: Limits = Limits()

    def to_toml(self) -> str:
        """Return the template as a file. JSON strings are also valid TOML strings."""
        lines = [
            f"name = {json.dumps(self.name)}",
            f"description = {json.dumps(self.description, ensure_ascii=False)}",
            f"language = {json.dumps(self.language)}",
            f"raw_data = {'true' if self.raw_data else 'false'}",
            f"packages = {json.dumps(list(self.packages))}",
            f"high_security = {'true' if self.high_security else 'false'}",
            f"agents_can_write = {json.dumps(list(self.agents_can_write))}",
            *([f"restructure = {json.dumps(self.restructure)}"] if self.restructure else []),
            f"instructions = {_multiline(self.instructions)}",
            *([f"settings = {_multiline(self.settings)}"] if self.settings else []),
            "",
            *self.network.to_toml(),
            "",
            *([*self.limits.to_toml(), ""] if self.limits else []),
            "[folders]",
            *(
                f"{json.dumps(name)} = {json.dumps(use, ensure_ascii=False)}"
                for name, use in self.folders.items()
            ),
        ]
        return "\n".join(lines) + "\n"


def parse_template(content: bytes, source: str) -> Template:
    """Check a template's text, and return the template."""
    if len(content) > MAXIMUM_BYTES:
        raise _invalid(source, "it is too large")
    try:
        values = tomllib.loads(content.decode())
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise _invalid(source, f"it is not valid TOML ({error})") from error
    unknown = values.keys() - _SETTINGS
    if unknown:
        raise _invalid(source, f"it has unknown settings: {', '.join(sorted(unknown))}")
    name, folders = values.get("name"), values.get("folders", {})
    packages, raw_data = values.get("packages", []), values.get("raw_data", True)
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise _invalid(source, "its name must use only lowercase letters, digits and hyphens")
    if not _is_text(values.get("description")):
        raise _invalid(source, "its description must be one line of at most 120 characters")
    high_security = values.get("high_security", False)
    if not isinstance(raw_data, bool) or not isinstance(high_security, bool):
        raise _invalid(source, "raw_data and high_security must be true or false")
    restructure = values.get("restructure", "")
    if restructure not in ("", *RESTRUCTURE):
        raise _invalid(source, f"restructure must be one of: {', '.join(RESTRUCTURE)}")
    language = values.get("language", "python")
    if language not in tuple(LANGUAGES):
        raise _invalid(source, f"its language must be one of: {', '.join(LANGUAGES)}")
    if not isinstance(packages, list) or not all(
        isinstance(p, str) and LANGUAGES[language].package_name.fullmatch(p) for p in packages
    ):
        raise _invalid(source, f"packages must be a list of names of {LANGUAGES[language].title} packages")
    if not isinstance(folders, dict):
        raise _invalid(source, "folders must be a table")
    for folder, use in folders.items():
        check_folder(folder, source)
        if not _is_text(use):
            raise _invalid(source, f"the use of {folder} must be one line of at most 120 characters")
    return Template(
        name,
        values["description"],
        folders,
        tuple(packages),
        raw_data,
        high_security,
        parse_network(values.get("network"), source),
        _check_text(values.get("instructions", ""), "instructions", "TPL-5", source),
        language,
        check_agent_writable(values.get("agents_can_write", list(AGENT_WRITABLE_BY_DEFAULT)), source),
        restructure,
        _check_settings(values.get("settings", ""), source),
        parse_limits(values.get("limits"), source),
    )


def _check_text(text: object, name: str, requirement: str, source: str) -> str:
    """Refuse text that a person could not see in full before saving it."""
    if not isinstance(text, str) or len(text) > MAXIMUM_TEXT:
        raise _invalid(source, f"{name} must be text of at most {MAXIMUM_TEXT} characters")
    # This refuses invisible characters, and codes that make a terminal hide text.
    if not all(line.isprintable() for line in text.split("\n")):
        raise ExclosureError(
            f"{source} is not a usable template: its {name} contain characters that do not show.",
            "Ask its author for a version in plain text.",
            requirement,
        )
    return text.strip()


def _check_settings(text: object, source: str) -> str:
    """Refuse a setting that nobody would be asked to decide (TPL-6)."""
    checked = _check_text(text, "settings", "TPL-7", source)
    try:
        tomllib.loads(checked)
    except tomllib.TOMLDecodeError as error:
        raise _invalid(source, f"its settings are not valid TOML ({error})") from error
    for line in map(str.strip, checked.splitlines()):
        if line and line[0] not in "#[" and "DECIDE" not in line:
            raise ExclosureError(
                f"{source} is not a usable template: it makes a choice for the user ({line}).",
                "Put each setting on one line, with DECIDE in its comment.",
                "TPL-6",
            )
    return checked


def _multiline(text: str) -> str:
    """Write text as a TOML string that is easy to edit."""
    escaped = text.replace("\\", "\\\\").replace('""', '\\"\\"')
    return f'"""\n{escaped}\n"""' if text else '""'


def check_folder(folder: str, source: str) -> None:
    """Refuse a folder that is outside the project or that Exclosure manages (TPL-2)."""
    parts = PurePosixPath(folder).parts
    plain = parts and all(_FOLDER_PART.fullmatch(part) for part in parts)
    if not plain or str(PurePosixPath(folder)) != folder:
        raise _invalid(source, f"{folder!r} is not a plain folder inside the project")
    # Some computers treat Data and data as the same folder.
    lowered = folder.lower()
    if any(lowered == name or lowered.startswith(f"{name}/") for name in _RESERVED):
        raise _invalid(source, f"Exclosure manages {folder}, so a template cannot set it up")


def all_templates() -> dict[str, Template]:
    """Return the built-in templates, then the user's own, by name."""
    files = [*sorted(_BUILT_IN.glob("*.toml")), *sorted(templates_folder().glob("*.toml"))]
    templates = [parse_template(path.read_bytes(), str(path)) for path in files]
    return {template.name: template for template in templates}


def find_template(name: str) -> Template:
    templates = all_templates()
    if name not in templates:
        raise ExclosureError(
            f"There is no template named {name}.", f"Choose one of these: {', '.join(templates)}."
        )
    return templates[name]


def is_built_in(name: str) -> bool:
    return (_BUILT_IN / f"{name}.toml").is_file()


def template_path(name: str) -> Path:
    """Return the place of one of the user's own templates."""
    return templates_folder() / f"{name}.toml"


def templates_folder() -> Path:
    """Return the folder for the user's own templates. Agents cannot reach it."""
    return config_path().parent / "templates"


def _is_text(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 120 and value.isprintable()


def _invalid(source: str, reason: str) -> ExclosureError:
    return ExclosureError(f"{source} is not a usable template: {reason}.", "Correct the template.", "TPL-2")
