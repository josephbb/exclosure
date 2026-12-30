"""The languages that a project can use."""

from exclosure.adapters.renv import R
from exclosure.adapters.uv import Python
from exclosure.core.errors import ExclosureError
from exclosure.core.language import Language
from exclosure.core.project import PROJECT_FILE, Project

LANGUAGES: dict[str, Language] = {language.name: language for language in (Python(), R())}


def language_of(project: Project) -> Language:
    """Return the language that exclosure.toml names, which is Python if it names none."""
    name = project.description().get("project", {}).get("language", "python")
    if not isinstance(name, str) or name not in LANGUAGES:
        raise ExclosureError(
            f"{PROJECT_FILE} names a language that Exclosure does not know: {name}.",
            f"Use one of these: {', '.join(LANGUAGES)}.",
            "PRJ-1",
        )
    return LANGUAGES[name]
