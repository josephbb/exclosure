"""Find a project and name its folders."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from exclosure.core.errors import ExclosureError
from exclosure.core.limits import Limits, parse_limits
from exclosure.core.network import Network, parse_network

PROJECT_FILE = "exclosure.toml"
# What agents are told to do in a project.
INSTRUCTIONS = "AGENTS.md"
# The folder for sealed data.
RAW = "data/raw"

# The only folders that a project can let an agent write to. This list is fixed in the
# code, so a project or a downloaded template cannot open any others (AGT-9).
AGENT_WRITABLE = ("src", "tests", "scratch")
# Where an agent can write if the project does not say (AGT-18).
AGENT_WRITABLE_BY_DEFAULT = ("scratch",)

# The agent's folders that 'exclosure restore' covers. scratch/ can be very large, and holds
# notes and trials that people often want to keep when they undo changes to the code.
UNDOABLE = ("src", "tests")

# How far agents may restructure someone else's code. A project of your own has neither.
RESTRUCTURE = {
    "whole": "agents keep each file whole, and change only what stops it running",
    "reorganize": "agents may also split and merge files, once the code runs",
}

# Folders that only people and builds can write to.
PROTECTED = (
    RAW,
    "data/recorded",
    "data/derived",
    "data/simulated",
    "results",
    "manuscript",
    "records",
)

# Folders that a build fills. Everything in them can be produced again.
OUTPUTS = ("results", "data/derived", "data/simulated")

# The files that decide what a build does. A build uses only committed versions.
PROJECT_CODE = (
    "src",
    "inputs",  # Reviewed lookup tables and other versioned resources.
    "config.toml",
    PROJECT_FILE,
    # Python projects have these.
    "pyproject.toml",
    "uv.lock",
    # R projects have these. R runs or reads all of them when it starts.
    "renv.lock",
    "renv",
    ".Rprofile",
    ".Renviron",
)

# The tables that every command can read from exclosure.toml. Limits and network access have their own checks.
_TABLES = ("project", "structure", "protection", "original", "download")


@dataclass(frozen=True)
class Project:
    """A folder that contains an exclosure.toml file."""

    root: Path

    @property
    def raw(self) -> Path:
        return self.root / RAW

    @property
    def recorded(self) -> Path:
        return self.root / "data" / "recorded"

    @property
    def manifests(self) -> Path:
        return self.root / "records" / "manifests"

    @property
    def builds(self) -> Path:
        return self.root / "records" / "builds"

    @property
    def signer_file(self) -> Path:
        """The project's own copy of the signer's public key."""
        return self.root / "records" / "signer.pub"

    @property
    def high_security(self) -> bool:
        """Return whether to lock the files that people edit by hand (AGT-15)."""
        return self.description().get("protection", {}).get("high_security") is True

    @property
    def agent_writable(self) -> tuple[str, ...]:
        """Return the folders that an agent can write to in this project (AGT-18)."""
        names = (
            self.description().get("protection", {}).get("agents_can_write", list(AGENT_WRITABLE_BY_DEFAULT))
        )
        return check_agent_writable(names, PROJECT_FILE)

    @property
    def restructure(self) -> str:
        """Return how far agents may restructure someone else's code, or nothing if there is none."""
        value = self.description().get("original", {}).get("restructure", "")
        if value not in ("", *RESTRUCTURE):
            raise ExclosureError(
                f"In {PROJECT_FILE}, restructure must be one of: {', '.join(RESTRUCTURE)}.",
                "Correct the setting.",
            )
        return value

    @property
    def network(self) -> Network:
        """Return the most that this project lets an agent reach (AGT-16)."""
        return parse_network(self.description().get("network"), PROJECT_FILE)

    @property
    def limits(self) -> Limits:
        """Return how much of the computer agents and this project's code can use (LIM-1)."""
        return parse_limits(self.description().get("limits"), PROJECT_FILE)

    @property
    def download_key(self) -> str:
        """Return the name of the API key that downloads use, or nothing if they need none."""
        name = self.description().get("download", {}).get("key", "")
        if not isinstance(name, str):
            raise ExclosureError(
                f"In {PROJECT_FILE}, key must be a name from 'exclosure key list'.", "Correct the setting."
            )
        return name

    def description(self) -> dict:
        """Return the contents of exclosure.toml, which someone else may have written."""
        try:
            with (self.root / PROJECT_FILE).open("rb") as file:
                content = tomllib.load(file)
        except (ValueError, RecursionError) as error:
            raise ExclosureError(
                f"{PROJECT_FILE} is not valid TOML: {error}",
                f"Correct the syntax in {self.root / PROJECT_FILE}.",
                "PRJ-1",
            ) from error
        for name in _TABLES:
            if not isinstance(content.get(name, {}), dict):
                raise ExclosureError(
                    f"In {PROJECT_FILE}, {name} must be a table.", f"Start it with [{name}].", "PRJ-1"
                )
        return content


def check_agent_writable(names: object, source: str) -> tuple[str, ...]:
    """Check a list of the folders that agents can write to. An empty one means nothing."""
    if not isinstance(names, list) or any(name not in AGENT_WRITABLE for name in names):
        raise ExclosureError(
            f"In {source}, agents_can_write can list only: {', '.join(AGENT_WRITABLE)}.",
            "Remove anything else from the list.",
            "AGT-9",
        )
    if names and "scratch" not in names:
        raise ExclosureError(
            f"In {source}, agents_can_write leaves out scratch, where agents keep notes and output.",
            "Add scratch, or use an empty list so that agents can write nothing.",
            "AGT-18",
        )
    return tuple(name for name in AGENT_WRITABLE if name in names)


def describe_writable(names: tuple[str, ...]) -> str:
    return ", ".join(names) or "nothing in the project"


def find_project(start: Path) -> Project:
    """Return the project that contains a folder."""
    start = start.resolve()
    for folder in (start, *start.parents):
        if (folder / PROJECT_FILE).is_file():
            return Project(folder)
    raise ExclosureError(
        f"{start} is not inside an Exclosure project.",
        "Change to a project folder, or create one with 'exclosure new'.",
    )
