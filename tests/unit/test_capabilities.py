"""Keep the platform guide discoverable and the limits of verification visible."""

from pathlib import Path


def test_capabilities_are_listed_in_the_reference():
    site = Path(__file__).parents[2] / "docs"
    page = (site / "reference/capabilities.md").read_text()
    assert "reference/capabilities.md" in (site / "_quarto.yml").read_text()
    assert "(capabilities.md)" in (site / "reference/commands.md").read_text()
    for term in ["macOS", "Linux", "Not checked", "Planned work", "cgroups", "public key"]:
        assert term in page
