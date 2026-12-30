"""What a sandboxed program can reach on the network.

The computer, a project and a template all describe this in the same way:

    [network]
    access = "listed"
    sites = ["pypi.org"]
"""

import json
import re
from dataclasses import dataclass

from exclosure.core.errors import ExclosureError

OPEN = "open"  # Any address.
ASK = "ask"  # Any address, but the user answers for each site that is not listed.
LISTED = "listed"  # Only the listed sites, and this computer.
LOCAL = "local"  # Only this computer.
NONE = "none"  # Nothing at all. This is for builds, because an agent could not start.

# From the least strict to the strictest.
AGENT_CHOICES = (OPEN, ASK, LISTED, LOCAL)

# The choices that a list of sites belongs to.
_WITH_SITES = (ASK, LISTED)

# A name such as pypi.org, or *.example.org for every name that ends in .example.org.
_SITE = re.compile(r"(\*\.)?([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]")


@dataclass(frozen=True)
class Network:
    """The network access of a sandboxed program."""

    access: str = OPEN
    sites: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        # nono treats an empty list as no limit at all, so it must not receive one for a limit.
        if (self.access == LISTED and not self.sites) or (self.sites and self.access not in _WITH_SITES):
            raise ExclosureError(
                f'Network access is "{self.access}", but the list of sites is '
                f"{'not ' if self.sites else ''}empty.",
                f'Use "{LISTED}" with at least one site, or remove the sites.',
                "AGT-16",
            )

    def __str__(self) -> str:
        return {
            OPEN: "any site",
            ASK: f"{' and '.join([*self.sites, 'this computer'])}, and any other site if you agree",
            LISTED: f"only {', '.join(self.sites)}, and this computer",
            LOCAL: "only this computer",
            NONE: "nothing",
        }[self.access]

    def allows(self, site: str) -> bool:
        """Return whether a program can reach this site, at least if the user agrees."""
        return self.access in (OPEN, ASK) or (self.access == LISTED and _covers(self.sites, site))

    def to_toml(self) -> list[str]:
        """Return the lines of a [network] table."""
        return ["[network]", f"access = {json.dumps(self.access)}", f"sites = {json.dumps(list(self.sites))}"]


def is_site(name: object) -> bool:
    """Return whether this names one site, and not a pattern for several."""
    return isinstance(name, str) and bool(_SITE.fullmatch(name)) and not name.startswith("*")


def parse_network(table: object, source: str) -> Network:
    """Check a [network] table. Without one, access is open."""
    values = {} if table is None else table
    if not isinstance(values, dict) or values.keys() - {"access", "sites"}:
        raise _invalid(source, "[network] can contain only access and sites")
    access, sites = values.get("access", OPEN), values.get("sites", [])
    if access not in AGENT_CHOICES:
        raise _invalid(source, f"access must be one of: {', '.join(AGENT_CHOICES)}")
    if not isinstance(sites, list):
        raise _invalid(source, "sites must be a list")
    for site in sites:
        if not isinstance(site, str) or not _SITE.fullmatch(site):
            raise _invalid(source, f"{site!r} is not the name of a site, such as pypi.org")
    return Network(access, tuple(sites))


def strictest(computer: Network, project: Network) -> Network:
    """Combine two limits, so that a project can tighten but not loosen (AGT-9)."""
    stricter = max(computer, project, key=lambda network: AGENT_CHOICES.index(network.access))
    if computer.access not in _WITH_SITES or project.access not in _WITH_SITES:
        return stricter
    both = [site for site in project.sites if _covers(computer.sites, site)]
    both += [site for site in computer.sites if _covers(project.sites, site) and site not in both]
    if stricter.access == LISTED and not both:
        raise ExclosureError(
            "This computer and this project have no site in common, so the agent could reach none.",
            "Compare 'exclosure network' with [network] in exclosure.toml.",
            "AGT-16",
        )
    return Network(stricter.access, tuple(both))


def _covers(sites: tuple[str, ...], wanted: str) -> bool:
    return any(site == wanted or (site[:2] == "*." and wanted.endswith(site[1:])) for site in sites)


def _invalid(source: str, reason: str) -> ExclosureError:
    return ExclosureError(f"{source} is not valid: {reason}.", "Correct the file.", "AGT-16")
