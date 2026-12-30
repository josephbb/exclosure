"""Color text in a terminal that can show it."""

import os
import sys

RED, GREEN, BLUE, MAGENTA = "31", "32", "34", "35"
BOLD, DIM = "1", "2"


def colored(text: str, color: str) -> str:
    """Return the text in a color, or unchanged if colors would not show."""
    return f"\033[{color}m{text}\033[0m" if text and color and _shows_colors() else text


def visible(text: str) -> str:
    r"""Return text from someone else with hidden characters written out, such as \x1b.

    A terminal obeys some of these characters, and could then hide part of the text.
    """
    return "".join(
        letter if letter.isprintable() or letter == "\t" else letter.encode("unicode_escape").decode()
        for letter in text
    )


def _shows_colors() -> bool:
    # NO_COLOR is a convention for turning colors off: https://no-color.org
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"
