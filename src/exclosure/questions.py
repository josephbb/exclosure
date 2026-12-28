"""Ask the user questions in the terminal."""

from exclosure.core.errors import ExclosureError


def ask(question: str, default: str = "") -> str:
    while True:
        try:
            answer = input(f"{question}{f' [{default}]' if default else ''}: ").strip() or default
        except EOFError:
            raise ExclosureError(
                f"This command needs an answer: {question}.",
                "Run it in a terminal, or give the answer as an option (see --help).",
            ) from None
        if answer:
            return answer


def ask_yes_or_no(question: str, default: str = "yes") -> bool:
    return ask(f"{question} (yes/no)", default).lower().startswith("y")
