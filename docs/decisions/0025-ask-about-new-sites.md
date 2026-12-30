# 25. Ask before an agent reaches a new site

**Status:** Accepted

## Context

A list of sites has to be complete before a session starts, but a user cannot know every site that an agent will need. Many will choose open access instead. nono can ask the user about a site when a program first tries to reach it.

## Decision

Network access has a fourth choice, `ask`. An agent reaches the listed sites and this computer as before. For any other site, nono asks in the terminal where the agent runs. The user can agree or refuse, once or for the rest of the session. Without an answer in two minutes, nono refuses.

From the least strict to the strictest, the choices are `open`, `ask`, `listed`, and `local`. A project can still only tighten the computer's limit.

`open` stays the default, so that Exclosure works without more setup.

## Consequences

- The question covers the agent's window until the user answers. It worked with OpenCode 2.5.1 and 2.6.7.
- An agent can write to the same window, but our tests found no way for it to give the answer.
- An answer lasts for one session at most. To allow a site for good, the user adds it to the list.
- `exclosure run` asks as well. Where there is no terminal, nono refuses every new site.
- OpenCode looks up new models each time that it starts. Exclosure turns this off unless access is open, because it would cause a question each time.
- Agreeing to a site allows everything that the agent sends to it.
