# 3. Keep settings in their own file

**Status:** Proposed

## Context

An analysis depends on choices such as cutoffs, priors, and seeds. When these choices are scattered through the code, people overlook them, and an agent can make one without anyone noticing.

## Decision

Settings live in `config.toml`, which agents can read but not change. `exclosure.toml` describes how the project is built and checked. An agent can draft a proposed configuration in `scratch/`, with each undecided value set to `"DECIDE"`.

We reserve a `sensitivity` section for alternative values. Version 1 does not run them.

## Consequences

- A reader can find the main choices in one place.
- A build cannot run until a person has replaced every `"DECIDE"`.
- We can add sensitivity analyses later without changing existing projects.
- Projects have two configuration files, so the documentation must keep their purposes distinct.
- We can flag some choices left in code, but not all of them.
