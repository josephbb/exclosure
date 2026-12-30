# 19. Let templates ask for settings, but not choose them

**Status:** Accepted

## Context

Some types of project always need the same choices. A project that downloads data needs a source, what to get from it, and dates. A template could describe this only in its instructions for agents, so a new `config.toml` did not show the user what to decide.

A template can come from someone else. If it could fill in a value, a project could start with a scientific choice that its user never noticed.

## Decision

A template can add settings to the end of a new project's `config.toml`. Each one must be marked `DECIDE`. Exclosure refuses a template with a setting that is not.

## Consequences

- The user sees at once which choices this type of project needs.
- An approval, a build, or a download stops until the user makes each choice.
- A template cannot suggest a usual value without asking the user to confirm it.
- `exclosure template create --from` does not copy a project's settings, because they are that project's own choices.
