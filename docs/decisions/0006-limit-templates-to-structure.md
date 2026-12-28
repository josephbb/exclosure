# 6. Limit templates to structure

**Status:** Proposed

## Context

Projects of one type, such as Bayesian analyses, tend to have the same folders and packages. Scientists want to reuse these and share them. Many template tools copy any file and can run commands, so using a stranger's template means trusting the stranger.

## Decision

A template is one TOML file. It lists folders, what each is for, and packages. It can add instructions for agents, because each type of project has its own good practice. It can tighten the protections, and choose which of three folders agents can write to ([record 12](0012-let-each-project-choose-where-agents-write.md)). It cannot hold code or loosen any other protection. Exclosure checks every template before use and shows a downloaded one before saving it. People share templates in ordinary Git repositories, in a folder named `templates`.

## Consequences

- Downloading a template cannot run code. Installing a package that it lists can, so the user sees the list first.
- A template cannot open the data, results, settings, or anything outside the project.
- Exclosure needs no server of its own, and a repository's own permissions decide who can see and change its templates.
- A template cannot supply example code. A project that needs some must get it another way.
- The instructions and descriptions reach agents, so a hostile template could mislead them. The user sees all of the text before saving it, the shared instructions take priority, and the sandbox still applies.
