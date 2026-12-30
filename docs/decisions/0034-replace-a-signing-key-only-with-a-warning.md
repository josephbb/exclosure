# 34. Replace a signing key only with a warning

**Status:** Accepted

## Context

Nobody can recover a forgotten passphrase, so a signer who loses one needs a new key. Exclosure had no command for this. The user had to move the old key aside, and nothing said what a new key means for earlier projects.

We tried it. In a project that was signed with the old key, `exclosure data add` signed a record with the new one. Every check of the project then failed, and agents and builds no longer started. A build in someone else's project stopped too, with the advice to delete that person's valid approval.

## Decision

`exclosure setup --new-key` makes a new key. It first says what this changes, and how to change a passphrase that the user still knows. It continues only if the user agrees. The same happens in every other case where setup would replace a key, such as when the old key's file is missing.

The old key stays where it is, and the new one gets a name that is not in use. The user may have chosen a personal SSH key as the signing key, and moving that would lock them out of other computers. They may also remember the old passphrase later.

Exclosure asks for the new passphrase once more before it saves the settings. If this fails, it removes the new key, and the old one stays in use.

A project has one signing key. Exclosure refuses to seal data, remove data, or approve code with another.

We decided against sealing earlier projects again automatically. The new signature would then cover data that nobody had checked.

## Consequences

- To work on an earlier project with a new key, the user makes a copy, and seals the data and approves the code again there. The original still passes its checks.
- Checks, `exclosure run`, and agents need only the public key, so they still work in the original.
- Someone who builds another person's project now learns why they cannot, and is not told to delete anything.
- Nothing links the old key to the new one. The signer has to tell the people who check their work.
- A project cannot change to a new key in place, and cannot have two signers.
