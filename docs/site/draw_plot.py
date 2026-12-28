"""Draw the home page's figure: a fenced plot, with grazers outside it.

To draw it again, run this from the project folder: python3 docs/site/draw_plot.py
"""

import math
import random
from pathlib import Path

WIDTH, GROUND = 1600, 240
FENCE = WIDTH // 2  # The plot is to the right. A narrow screen shows only the middle.
OUTPUT = Path(__file__).parent.parent / "_plot.md"


def blade(x: float, height: float) -> str:
    """Return a blade of grass that bends to one side."""
    lean = random.gauss(0, 0.16) * height
    return f"M{x:.0f} {GROUND}q{lean * 0.1:.0f} {-height * 0.6:.0f} {lean:.0f} {-height:.0f}"


def grass(start: int, end: int, number: int, shortest: int, tallest: int) -> str:
    return "".join(
        blade(random.uniform(start, end), random.uniform(shortest, tallest)) for _ in range(number)
    )


def flowers(number: int) -> str:
    """Return stems with a flower head each, which grow only where nothing grazes."""
    drawn = []
    for _ in range(number):
        x, height, lean = random.uniform(FENCE + 25, WIDTH), random.uniform(80, 170), random.gauss(0, 9)
        top = GROUND - height
        drawn.append(
            f'<path class="tall" d="M{x:.0f} {GROUND}Q{x:.0f} {top + 50:.0f} {x + lean:.0f} {top:.0f}"/>'
            f'<ellipse class="flower" cx="{x + lean:.0f}" cy="{top:.0f}" rx="3.2" ry="8"'
            f' transform="rotate({lean * 1.5:.0f} {x + lean:.0f} {top:.0f})"/>'
        )
    return "".join(drawn)


def sheep(x: int, size: float, facing: int) -> str:
    """Return a grazing sheep. It faces right if facing is 1, and left if it is -1."""
    bumps = 13
    edge = [
        (35 * math.cos(2 * math.pi * i / bumps), -47 + 21 * math.sin(2 * math.pi * i / bumps))
        for i in range(bumps)
    ]
    wool = f"M{edge[-1][0]:.1f} {edge[-1][1]:.1f}" + "".join(
        f"A8.5 8.5 0 0 1 {a:.1f} {b:.1f}" for a, b in edge
    )
    return (
        f'<g transform="translate({x} {GROUND}) scale({size * facing} {size})">'
        '<path class="legs" d="M-22-30V0M-13-28V0M14-28V0M23-30V0"/>'
        f'<path class="wool" d="{wool}Z"/>'
        '<path class="head" d="M30-49C40-54 48-46 51-34C54-22 55-12 49-10C42-8 38-18 35-28C33-36 27-44 30-49Z"/>'
        '<path class="head" d="M33-47C26-46 21-40 23-36C28-36 34-40 36-45Z"/></g>'
    )


def fence() -> str:
    posts = "".join(f"M{x} {GROUND}V92" for x in range(FENCE, WIDTH + 1, 160))
    wires = "".join(f"M{FENCE} {y}H{WIDTH}" for y in (104, 136, 168, 200))
    return f'<path class="wire" d="{wires}"/><path class="post" d="{posts}"/>'


random.seed(4)  # So that the figure is the same each time.
figure = (
    f'<svg class="plot" viewBox="0 0 {WIDTH} {GROUND}" preserveAspectRatio="xMidYMax slice" role="img"'
    ' aria-label="Sheep graze on short grass. Beside them, tall grass and flowers grow inside a fence.">'
    f'<path class="tall far" d="{grass(FENCE + 20, WIDTH, 420, 60, 165)}"/>'
    f'<path class="tall" d="{grass(FENCE + 20, WIDTH, 420, 35, 130)}"/>{flowers(34)}'
    f"{fence()}{sheep(655, 1.15, -1)}{sheep(330, 1.0, 1)}{sheep(150, 1.08, -1)}"
    f'<path class="short" d="{grass(0, FENCE - 5, 520, 4, 13)}{grass(FENCE + 5, WIDTH, 200, 8, 30)}"/></svg>'
)
OUTPUT.write_text(f"```{{=html}}\n{figure}\n```\n")
