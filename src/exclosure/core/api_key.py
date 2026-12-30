"""How to get an API key, and where it may go. Exclosure never keeps the key itself."""

import json
import re
from dataclasses import dataclass

from exclosure.core.errors import ExclosureError
from exclosure.core.network import is_site

# nono makes variable names from the name, so it cannot contain a hyphen.
_NAME = re.compile(r"[a-z][a-z0-9_]*")
# The name of a header, or of a value in an address.
_FIELD = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")


@dataclass(frozen=True)
class ApiKey:
    """A key that nono adds to each request to one site.

    The key goes in the address, as in ?api_key=KEY, or in a header.
    """

    name: str
    site: str
    # Prints the key. It runs outside the sandbox, so only the user can choose it.
    command: str
    parameter: str = ""
    header: str = ""

    def __post_init__(self) -> None:
        if not _NAME.fullmatch(self.name):
            raise _invalid(
                f"{self.name!r} cannot be a name", "Use lowercase letters, digits and underscores."
            )
        if not is_site(self.site):
            raise _invalid(f"{self.site!r} is not a site", "Give only its name, such as api.openalex.org.")
        if not self.command.strip():
            raise _invalid("it has no command", "Give a command that prints the key.")
        if bool(self.parameter) == bool(self.header):
            raise _invalid("it needs a parameter or a header", "Give one of them, as the site's guide says.")
        if not _FIELD.fullmatch(self.parameter or self.header):
            raise _invalid(
                f"{self.parameter or self.header!r} is not a valid name", "Check the site's guide."
            )

    @property
    def address(self) -> str:
        return f"https://{self.site}"

    def to_toml(self) -> list[str]:
        """Return the lines of a [keys.NAME] table."""
        place = ("parameter", self.parameter) if self.parameter else ("header", self.header)
        values = (("site", self.site), ("command", self.command), place)
        return [f"[keys.{self.name}]", *(f"{name} = {json.dumps(value)}" for name, value in values)]


@dataclass(frozen=True)
class ModelKey:
    """The key of an agent's model, which nono adds to each request to the model's address."""

    name: str
    provider: str
    address: str
    header: str
    # Prints the key. It runs outside the sandbox.
    command: str
    parameter: str = ""


def _invalid(reason: str, next_step: str) -> ExclosureError:
    return ExclosureError(f"The API key is not set up correctly: {reason}.", next_step)
