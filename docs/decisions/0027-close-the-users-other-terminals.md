# 27. Close the user's other terminals

**Status:** Accepted

## Context

On macOS, a program can open a terminal window as if it were a file. nono's default rules allow this for every window of the user.

We tested nono alone, without any setting from Exclosure. A program in its sandbox read what was typed in another window, and wrote to it. At a real `ssh-keygen` prompt, it caught all but the first character of a passphrase in each of eight tries. That passphrase protects the key that signs data and approves code.

nono can block a named file, but this does not cover windows that the user opens later. Leaving out nono's rules for terminals also stops programs from opening terminals of their own, which OpenCode does for each command.

## Decision

Exclosure adds one rule to nono's, in the language of the macOS sandbox. It blocks every terminal, except those that a program opens itself. A program still reaches the window where it runs.

We write our own rule only because nono has no setting for this.

## Consequences

- An agent cannot read a passphrase that the user types in another window.
- nono passes the rule on without checking it, so our tests try to get around it by links, by other names, and through windows that open later.
- If nono adds a setting for this, we should use it instead.
- The rule works only on macOS. nono's rules for Linux allow the user's other terminals too, and we have no answer for that yet.
