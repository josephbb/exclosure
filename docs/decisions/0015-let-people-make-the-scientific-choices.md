# 15. Let people make the scientific choices

**Status:** Proposed

## Context

Our instructions told agents to make reasonable choices themselves, to mark each one `DECIDE`, and not to stop to ask. The user reviewed the choices at the end.

This let agents work alone for longer, but it put the user in the wrong role. An agent framed the question, picked a starting value, and showed results before the user had decided anything. A person who sees the results first can be drawn to the choice that gives the best one. It is also easier to accept a value that is already there than to think of a better one.

## Decision

The user makes the scientific choices, before the agent writes code that depends on them. The instructions tell agents to follow those choices exactly, to ask about any that are missing, and to stop if they find a problem with the data or the plan that could change the conclusions. When agents ask, they suggest an answer and give a reason, because a person can judge a suggestion faster than an open question. Agents still fix their own coding mistakes without asking. They also make smaller choices, which are unlikely to change the conclusions, and list them for the user to check with the code.

The user can ask for a choice to be made more than one way. The agent then reports every result together, as a sensitivity check.

Agents record the user's answers and reasons in `scratch/config.toml`. They mark a value `DECIDE` only if it could change the conclusions and the user asked them to choose it. This changes how [decision 8](0008-write-code-where-it-will-stay.md) uses the mark.

A template can loosen this, by saying in its own instructions what agents may decide. None of the templates that come with Exclosure does, because people copy them. For everything else, the shared instructions still come first, as in [decision 6](0006-limit-templates-to-structure.md).

Checks of someone else's work are different, because the authors already made the choices. There, agents record problems and carry on.

## Consequences

- Agents stop more often, so the user cannot always leave one to finish alone. Settling more choices first means fewer questions.
- Agents decide which choices are small, and they can be wrong. We accept this, because an agent that asks about everything teaches people to stop reading the questions.
- People can accept a suggestion without thinking about it. Asking for the user's own reason makes that less likely.
- `config.toml` holds reasons that a person gave, not reasons that an agent wrote.
- This is an instruction, and an agent can ignore it. The sandbox cannot tell a scientific choice from any other code, so the user must still look for choices when reading it.
- Projects that already exist keep their old instructions.
