# Agent instructions

## Technical writing

Use these conventions for all documentation in this repository.

### Requirements

- In the project standard, use MUST, MUST NOT, SHOULD, SHOULD NOT, and MAY as defined in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174). They carry those meanings only in capitals.
- Give each requirement a stable ID, such as `RAW-1`. Never reuse or renumber an ID.
- State one testable requirement per ID.
- Use the ID in the tests for that requirement and in the error shown when it fails.
- Give every MUST and MUST NOT at least one test. If the requirement protects something, include a test that tries to break it.

### Threat model

Organize the threat model around [Shostack's four questions](https://github.com/adamshostack/4QuestionFrame):

1. What are we working on?
2. What can go wrong?
3. What are we going to do about it?
4. Did we do a good job?

State what is out of scope. Link each protection to its requirement IDs.

### Documentation types

Follow [Diátaxis](https://diataxis.fr/). Give each page one purpose:

- **Tutorial:** teaches a newcomer by working through an example.
- **How-to guide:** gives the steps for one task.
- **Reference:** describes commands, files, and requirements.
- **Explanation:** gives background and reasons.

### Style

- Follow the [Google developer documentation style guide](https://developers.google.com/style).
- Write for a scientist who knows Git and a terminal but not this project.
- Use one term for each concept. Define project terms in the standard's glossary and use them exactly.
- Give one instruction per sentence.

### Decisions

- Record each major design choice as a short [architecture decision record](https://adr.github.io/) in `docs/decisions/`.
- Include its status, context, decision, and consequences.
- Do not rewrite an accepted decision. Add a new record that supersedes it.

## Security

- Make Exclosure easy to use. Users should use its protections correctly as a matter of routine, without having to think about them.
- Make the protected way the default, and the easiest one.
- Before you ask the user to remember a step, look for a way to make it automatic. If there is none, make Exclosure say when the step is due, and how to do it.
- Use nono's own features for security, such as limits on files, networks, and credentials. Do not write our own.
- Before you add a protection, read what nono offers: `nono profile guide` and `nono profile schema`.
- Write our own only if nono has nothing that fits. Record the reason in a decision record.
- Test each protection by trying to break it, on the oldest nono version that Exclosure supports and on the newest.

## Code

Write code that a scientist can read from top to bottom and explain to someone else.

- **One job each:** give each module and function one purpose that its name states.
- **One home for each rule:** keep shared logic, such as hashing or signature checks, in a single place and call it from there.
- **Hide the details:** keep knowledge of an outside tool, such as nono or OpenCode, inside its own file in `adapters/`. Begin private names with an underscore.
- **Plain names:** use the glossary's terms and full words.
- **Comments say why:** let the code say what it does. Comment on reasons, limits, and surprises.
- **Simple first:** write no option, layer, or helper until something needs it.
- **Clear failures:** raise `ExclosureError` with a requirement ID, when one applies, and a next step.
- **Few dependencies:** use the standard library unless a package clearly saves work or risk.
