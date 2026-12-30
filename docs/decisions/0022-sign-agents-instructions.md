# 22. Sign the instructions that agents follow

**Status:** Accepted

## Context

Agents follow `AGENTS.md`. An agent in the sandbox cannot change it, but an agent outside the sandbox, another program, or an update from a collaborator can. The user might not notice, and every later session would follow the new text.

nono can sign such a file, and refuse to start a program if the file does not match its signature.

## Decision

The user signs `AGENTS.md` with `exclosure sign`, which shows what changed since the last commit and asks first. `exclosure new` signs the file that it creates. nono makes and checks the signatures.

The key is in a file that agents cannot read, in Exclosure's own settings folder. It is not the user's signing key, because nono cannot use an SSH key. It has no password, so that sessions can start without a question.

Exclosure asks nono to check the file before each session, and names its own list of trusted keys. nono checks again as it starts the agent. Our tests showed that the second check alone is not enough, because it also accepts keys from a list in the project. Someone who shares a project could include one.

The signature is next to the file, and Git ignores it.

## Consequences

- Any change to `AGENTS.md` stops the next session until the user signs again. This includes the user's own changes.
- Each person signs for themselves, on each computer.
- Projects from before this decision must be signed once.
- This finds changes that nobody noticed. It does not stop a program outside the sandbox that sets out to deceive the user, because such a program could use the key too.
- Only the `AGENTS.md` in the project's main folder is covered.
