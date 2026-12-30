"""Write the gallery of templates, and the facts about each one, from the template files.

Quarto runs this each time it builds the site. Keep the files that it writes in Git, because
Quarto reads every page before it runs this.
"""

from html import escape
from pathlib import Path

from exclosure.adapters.languages import LANGUAGES
from exclosure.core.project import describe_writable
from exclosure.core.templates import Template, all_templates, is_built_in

PAGES = Path(__file__).parent.parent / "templates"
LEVELS = {
    "Introductory": ("analysis", "r-analysis", "tidyverse"),
    "Intermediate": ("api-data", "simulation", "bayes-pymc"),
    "Advanced": ("reproducibility-py", "reproducibility-r"),
}


# A page's heading ends with this if a person has gone through it.
TESTED = " {.human-tested}"


def heading(template: Template) -> str:
    """Return the first heading of the template's page, which a person wrote."""
    page = (PAGES / f"{template.name}.qmd").read_text()
    return next(line for line in page.splitlines() if line.startswith("# ")).removeprefix("# ")


def card(template: Template) -> str:
    title = heading(template)
    label = '<span class="human-tested">Human tested</span>' if title.endswith(TESTED) else ""
    return (
        f'<a class="card" href="{template.name}.html"><strong>{escape(title.removesuffix(TESTED))}</strong>'
        f"<span>{escape(template.description)}</span>{label}"
        f"<small>{LANGUAGES[template.language].title} · <code>{template.name}</code></small></a>"
    )


def gallery(templates: dict[str, Template]) -> str:
    sections = []
    for level, names in LEVELS.items():
        cards = "\n".join(card(templates[name]) for name in names)
        sections.append(f'## {level}\n\n```{{=html}}\n<div class="cards">\n{cards}\n</div>\n```\n')
    return "\n".join(sections)


def facts(template: Template) -> str:
    """Return what the template sets up, as Markdown."""
    packages = ", ".join(f"`{name}`" for name in template.packages)
    lines = [
        "## Start a project",
        "",
        "```bash",
        f"exclosure new ~/Projects/my-project --template {template.name}",
        "```",
        "",
        "## What you get",
        "",
        "| | |",
        "|---|--------|",
        f"| **Language** | {LANGUAGES[template.language].title} |",
        f"| **Packages** | {packages or 'None yet. You add the ones that the project needs.'} |",
        f"| **Raw data** | {'Yes, sealed in `data/raw/`' if template.raw_data else 'None'} |",
        f"| **Agents can write to** | {describe_writable(template.agents_can_write)} |",
        f"| **Agents can reach** | {template.network} |",
        *(f"| **`{folder}/`** | {use} |" for folder, use in template.folders.items()),
        "",
    ]
    if template.settings:
        lines += [
            "## What you decide",
            "",
            "A new project starts with these settings in `config.toml`. A download or a build stops until you replace each `DECIDE` with your reason.",
            "",
            "```toml",
            template.settings,
            "```",
            "",
        ]
    if template.instructions:
        lines += [
            "## What agents are told",
            "",
            "Every project gives agents the same shared instructions. This template adds:",
            "",
            template.instructions.strip(),
            "",
        ]
    return "\n".join(lines)


def parts() -> dict[Path, str]:
    """Return each file that this script writes, and what belongs in it."""
    built_in = {name: template for name, template in all_templates().items() if is_built_in(name)}
    pages = {PAGES / f"_{name}.md": facts(template) for name, template in built_in.items()}
    return {PAGES / "_gallery.md": gallery(built_in), **pages}


if __name__ == "__main__":
    for path, text in parts().items():
        # A preview builds the site again after each change, so writing every time would never end.
        if not path.exists() or path.read_text() != text:
            path.write_text(text)
