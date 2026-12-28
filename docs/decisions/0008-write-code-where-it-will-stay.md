# 8. Write code where it will stay

**Status:** Proposed

## Context

Agents first explored in `scratch/`, then moved the code to `src/` when the user wanted to keep it. The code was written twice. The second version had a different form, so it needed testing again, and it could give different results. Settings had the same problem: a value of `"DECIDE"` could not be used to run the code, so agents wrote their choices in the code and took them out later.

The move did not protect anything. A signed approval already decides which code can produce results.

## Decision

Agents write analysis code in `src/` from the start, as stages of `src/main.py`. `scratch/` holds output, notes, and quick checks.

Agents try settings in `scratch/config.toml`, with working values, and mark each open choice `DECIDE` in a comment. `exclosure run` uses that file if it exists. `exclosure build` uses only `config.toml`, and stops if the word `DECIDE` is in it. This changes how [decision 3](0003-keep-settings-in-their-own-file.md) marks open choices.

## Consequences

- The code that the user reviews is the code that produced the exploratory results.
- `src/` can hold work that the user has not accepted. The user must take it out before approving the rest.
- A person who copies a setting must also replace its note, which asks them for a reason.
- `exclosure run` and `exclosure build` can give different results while the two settings files differ. `exclosure run` says which file it used.
