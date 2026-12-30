"""Check that the website keeps up with the templates."""

import argparse
import csv
import runpy
from pathlib import Path
from statistics import mean

from exclosure.cli import _parser
from exclosure.core.templates import all_templates, is_built_in
from exclosure.workflows.signer import NEW_KEY_GUIDE

SITE = Path(__file__).parents[2] / "docs"
SCRIPT = runpy.run_path(str(SITE / "site" / "describe_templates.py"))


def test_every_built_in_template_has_a_page_and_a_level():
    built_in = sorted(name for name in all_templates() if is_built_in(name))
    assert sorted(page.stem for page in (SITE / "templates").glob("*.qmd")) == sorted([*built_in, "index"])
    assert sorted(name for names in SCRIPT["LEVELS"].values() for name in names) == built_in


def test_the_pages_match_the_templates():
    for path, text in SCRIPT["parts"]().items():
        assert path.read_text() == text, "Run: uv run python docs/site/describe_templates.py"


def test_the_command_list_has_every_command_and_option():
    page = (SITE / "reference" / "commands.md").read_text()
    for command, options in _commands(_parser(), "exclosure"):
        assert f"`{command}`" in page or f"`{command} " in page, command
        for option in options:
            assert f"`{option}`" in page or f"`{option} " in page, f"{command} {option}"


def test_every_lesson_and_tutorial_is_on_the_overview_and_in_the_menu():
    overview = (SITE / "tutorials" / "index.md").read_text()
    menu = (SITE / "_quarto.yml").read_text()
    for page in (SITE / "tutorials").glob("*.md"):
        assert f"tutorials/{page.name}" in menu
        assert page.name == "index.md" or f"({page.name})" in overview


def test_the_page_that_exclosure_names_for_a_new_key_exists():
    page = NEW_KEY_GUIDE.removeprefix("https://exclosure.dev/").replace(".html", ".md")
    assert "--new-key" in (SITE / page).read_text()


def test_the_regression_example_states_the_slopes_in_its_data():
    example = SITE / "examples" / "linear-regression"
    with (example / "penguins.csv").open(newline="") as file:
        penguins = [penguin for penguin in csv.DictReader(file) if penguin["bill_len"]]
    species = sorted({penguin["species"] for penguin in penguins})
    by_species = [[penguin for penguin in penguins if penguin["species"] == name] for name in species]
    page = (example / "index.qmd").read_text()
    assert f"| All penguins together | {_slope([penguins]):.3f} mm |".replace("-", "\N{MINUS SIGN}") in page
    assert f"| Within a species | {_slope(by_species):.3f} mm |" in page


def test_the_regression_example_downloads_its_own_data():
    page = (SITE / "examples" / "linear-regression" / "index.qmd").read_text()
    address = "https://raw.githubusercontent.com/josephbb/exclosure/main/"
    path = page.split(address)[1].split()[0]
    assert (SITE.parent / path).is_file()


def _commands(parser: argparse.ArgumentParser, name: str) -> list[tuple[str, list[str]]]:
    """Return each command that does something, with its own options."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return [
                found for word, sub in action.choices.items() for found in _commands(sub, f"{name} {word}")
            ]
    options = [option for action in parser._actions for option in action.option_strings]
    return [(name, [option for option in options if option not in ("-h", "--help")])]


def _slope(groups: list[list[dict]]) -> float:
    """Return the least-squares slope of bill depth on bill length, with a height for each group."""
    together = spread = 0.0
    for group in groups:
        lengths = [float(penguin["bill_len"]) for penguin in group]
        depths = [float(penguin["bill_dep"]) for penguin in group]
        middle = mean(lengths)
        together += sum((x - middle) * y for x, y in zip(lengths, depths, strict=True))
        spread += sum((x - middle) ** 2 for x in lengths)
    return together / spread
