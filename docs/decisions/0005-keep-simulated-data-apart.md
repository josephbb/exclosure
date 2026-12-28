# 5. Keep simulated data apart from real data

**Status:** Proposed

## Context

Agents must not create data, but a sound analysis often needs simulated data to test a model before it meets real data. Simulated data can look exactly like real data, so a mix-up may go unnoticed.

## Decision

Simulated data are the output of a recomputed step and live in `data/simulated/`. Exclosure marks everything that depends on them. A project can make a simulation check a gate, which stops the build if the check fails.

## Consequences

- Agents can write simulation code, but only a build can produce official simulated data.
- A project can consist entirely of simulations, with no raw data to seal.
- Steps that compare simulated data with real data need explicit permission.
- A gate is only as good as its criterion, which a person must choose.
- Repeated simulations can be slow, but a build skips them when nothing they use has changed.
