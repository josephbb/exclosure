# 4. Skip unchanged steps during a build

**Status:** Proposed

## Context

Some steps, such as fitting a Bayesian model, may take hours. Rerunning them after every small change would discourage people from building often.

## Decision

`exclosure build` may skip a step when its code, inputs, settings, and environment have not changed. `exclosure verify --rebuild` runs every step.

## Consequences

- Small changes are quick to build.
- Each step must declare everything it uses. A sandbox enforces this by hiding undeclared project files.
- A full rebuild is still slow, and we have not decided how to handle steps that are too slow to rebuild.
