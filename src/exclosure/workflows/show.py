"""Draw a project's folders, and say who can change each one."""

from collections.abc import Collection, Iterator
from dataclasses import dataclass
from pathlib import Path

from exclosure.adapters.nono_trust import signature_of
from exclosure.colors import BLUE, BOLD, DIM, GREEN, MAGENTA, RED, colored, visible
from exclosure.core.project import INSTRUCTIONS, OUTPUTS, Project

_NAME_WIDTH = 28


@dataclass(frozen=True)
class Access:
    """Who can change something, and how to show it."""

    label: str
    color: str
    meaning: str


AGENTS = Access("agents", GREEN, "Agents and you can change these.")
YOU = Access("you", BLUE, "Only you can change these. Agents can read them.")
BUILD = Access("build", MAGENTA, "Only 'exclosure build' fills these. Agents can read them.")
SEALED = Access("sealed", RED, "Nobody edits these. Exclosure adds to them and checks for changes.")

_BY_FOLDER = {
    **dict.fromkeys(OUTPUTS, BUILD),
    **dict.fromkeys(("data/raw", "data/recorded", "records"), SEALED),
}


def access_to(name: str, agent_writable: Collection[str]) -> Access:
    """Return who can change a path, which is relative to the project."""
    for folder, access in {**_BY_FOLDER, **dict.fromkeys(agent_writable, AGENTS)}.items():
        if name == folder or name.startswith(f"{folder}/"):
            return access
    return YOU  # The sandbox blocks an agent from everything that it does not allow.


def draw_project(project: Project) -> str:
    """Return the drawing, followed by what its colors and labels mean."""
    lines = [colored(visible(project.root.name), BOLD), *_draw_folder(project, project.root, "")]
    key = [
        f"  {colored(f'{access.label:<8}', access.color)} {access.meaning}"
        for access in (AGENTS, YOU, BUILD, SEALED)
    ]
    return "\n".join([*lines, "", *key])


def _draw_folder(project: Project, folder: Path, indent: str) -> Iterator[str]:
    root, uses = project.root, project.description().get("structure", {})
    shown = [path for path in sorted(folder.iterdir()) if _is_shown(root, path, uses)]
    for path in sorted(shown, key=lambda path: path.is_dir()):
        last = path == max(shown, key=lambda path: (path.is_dir(), path))
        name = str(path.relative_to(root))
        access = access_to(name, project.agent_writable)
        # Pad before coloring, because color codes would count towards the width.
        branch = f"{indent}{'└── ' if last else '├── '}"
        # An agent can choose a name, and someone else can write a note.
        text = visible(f"{path.name}/" if path.is_dir() else path.name)
        padding = " " * max(1, _NAME_WIDTH - len(branch) - len(text))
        # A folder such as data/ holds folders that differ, so it has no label itself.
        mixed = any(inner.startswith(f"{name}/") for inner in _BY_FOLDER)
        label = " " * 8 if mixed else colored(f"{access.label:<8}", access.color)
        note = uses.get(name) or (_count_files(path) if path.is_dir() and not mixed else "")
        yield f"{branch}{colored(text, '' if mixed else access.color)}{padding}{label} {colored(visible(str(note)), DIM)}".rstrip()
        if path.is_dir() and not path.is_symlink():
            yield from _draw_folder(project, path, indent + ("    " if last else "│   "))


def _is_shown(root: Path, path: Path, uses: dict) -> bool:
    """Show the top level, and below it only folders that have a rule or a described use."""
    if path.name.startswith(".") or path == signature_of(root / INSTRUCTIONS):
        return False  # Nobody edits these by hand.
    name = str(path.relative_to(root))
    described = (*_BY_FOLDER, *uses)
    return path.parent == root or any(other == name or other.startswith(f"{name}/") for other in described)


def _count_files(folder: Path) -> str:
    count = sum(
        path.is_file() and not any(part.startswith(".") for part in path.relative_to(folder).parts)
        for path in folder.rglob("*")
    )
    return f"{count or 'no'} file{'' if count == 1 else 's'}"
