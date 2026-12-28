"""Check that the website keeps up with the templates."""

import csv
import runpy
from pathlib import Path
from statistics import mean

from exclosure.core.templates import all_templates, is_built_in

SITE = Path(__file__).parents[2] / "docs"
SCRIPT = runpy.run_path(str(SITE / "site" / "describe_templates.py"))


def test_every_built_in_template_has_a_page_and_a_level():
    built_in = sorted(name for name in all_templates() if is_built_in(name))
    assert sorted(page.stem for page in (SITE / "templates").glob("*.qmd")) == sorted([*built_in, "index"])
    assert sorted(name for names in SCRIPT["LEVELS"].values() for name in names) == built_in


def test_the_pages_match_the_templates():
    for path, text in SCRIPT["parts"]().items():
        assert path.read_text() == text, "Run: uv run python docs/site/describe_templates.py"


def test_the_regression_example_states_the_slopes_in_its_data():
    example = SITE / "examples" / "linear-regression"
    with open(example / "penguins.csv", newline="") as file:
        penguins = [penguin for penguin in csv.DictReader(file) if penguin["bill_len"]]
    species = sorted({penguin["species"] for penguin in penguins})
    by_species = [[penguin for penguin in penguins if penguin["species"] == name] for name in species]
    page = (example / "index.qmd").read_text()
    assert f"| All penguins together | {_slope([penguins]):.3f} mm |".replace("-", "−") in page
    assert f"| Within a species | {_slope(by_species):.3f} mm |" in page


def test_the_regression_example_downloads_its_own_data():
    page = (SITE / "examples" / "linear-regression" / "index.qmd").read_text()
    address = "https://raw.githubusercontent.com/josephbb/exclosure/main/"
    path = page.split(address)[1].split()[0]
    assert (SITE.parent / path).is_file()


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
