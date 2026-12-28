# Exclosure threat model

**Status:** Draft 0.1. [What the first release covers](#what-the-first-release-covers) lists the protections that exist.

## Plain-language summary

When you ask an agent to help with an analysis, you expect it to make mistakes, and you expect to notice them. But some mistakes look like good work. An agent may drop awkward rows, fill in missing values, or type plausible numbers into a table, and then report that the job is done. People slip in quieter ways: they save over a raw file, or they forget which version of the code made a figure. When nobody catches the mistake, it ends up in the paper.

We assume that agents and people mean well but can be careless or overconfident. We guard against their mistakes in three ways. We prevent the ones we can, by keeping agents away from data and results. We detect many of the others, by checking signatures and rebuilding results from the start. The rest we leave to a person, because no program can decide whether an analysis is honest or wise.

We do not try to stop people who set out to deceive, since they control their own computers and their own signatures. This document explains what can go wrong, what we do about it, and what still depends on you.

## About this document

This document explains the reasons behind the [project standard](standard.md). It is organized around [Shostack's four questions](https://github.com/adamshostack/4QuestionFrame). IDs such as `RAW-2` refer to requirements in the standard, and terms have the meanings given in its glossary.

## 1. What are we working on?

Exclosure helps one scientist work with agents on a computational project without losing track of where the evidence came from.

### What we protect

| Asset | Why it matters |
|---|---|
| Raw data | Every result depends on it, and it may be impossible to replace |
| Recorded steps | Nothing can regenerate them |
| Derived data and results | They are what the paper reports |
| Project code | It determines the results |
| Settings | They hold the scientific choices that a person must make |
| Manuscript | It speaks for the author, and it is where readers meet the results |
| Signing key | It is how the signer approves data and code |
| Manifests, approvals, and build records | They connect results to their sources |

### Who acts on the project

| Actor | What we assume |
|---|---|
| Agent | Means well, but may be careless, overconfident, or misled by something it reads |
| Signer | Means well, but makes mistakes |
| Project code | May do something its author did not intend, especially if an agent wrote it |
| Reader or reviewer | Has the project, but may not trust its author |

### Where trust changes

1. **Between the agent and the project.** A sandbox lets the agent write to a few folders and nowhere else.
2. **Between project code and the project.** Code runs in its own sandbox, even when a person starts it.
3. **Between the project and the signer.** Only the signer can use the signing key.
4. **Between the signer's machine and the outside copy.** The agent holds no credentials that could change the copy.

We trust the operating system, the sandbox program, Git, OpenSSH, and the machine on which the signer works.

## 2. What can go wrong?

| ID | Threat | Example |
|---|---|---|
| T1 | An agent changes protected files | It "fixes" a value in a raw CSV |
| T2 | A person changes sealed data by accident | A spreadsheet program reformats dates on save |
| T3 | Code invents or removes data | A script fills missing values with the mean and does not say so |
| T4 | An invented result passes as a real one | A table contains numbers that no code produced |
| T5 | A result no longer matches its code or data | The code changed after the figure was made |
| T6 | A recorded step cannot be traced | Nobody knows which instructions the labelers followed |
| T7 | An agent works around its limits | It starts another program to make a change that it was refused |
| T8 | Someone runs an agent's code without protection | A person clicks Run on a script that writes to `data/raw/` |
| T9 | Someone starts an agent without protection | An editor extension runs with the user's full access |
| T10 | A project weakens its own protections | A cloned project asks for write access to everything |
| T11 | An agent approves its own work | It finds the signing key and signs a manifest |
| T12 | Records are replaced by others that look valid | An older signed manifest is put back |
| T13 | A loose comparison hides a real difference | A tolerance is widened until the rebuild passes |
| T14 | The data were wrong when they were sealed | The signer downloads the wrong release |
| T15 | A number in the manuscript is wrong or out of date | The author types a sample size, and the data later change |
| T16 | A draft is mistaken for the final paper | A coauthor circulates a PDF built from exploratory results |
| T17 | The prose does not match the result | A sentence says "increased" after a rebuild turns the effect negative |
| T18 | An agent makes a scientific choice that nobody notices | It picks an age cutoff and writes it into a script |
| T19 | A build reuses an output that it should have replaced | A step reads a file that it did not declare, and that file changes |
| T20 | Simulated data are mistaken for real data | A test dataset ends up in the main analysis |
| T21 | A model that does not work is used on real data | It cannot recover a known answer, but nobody checked |
| T22 | A downloaded archive writes where it should not | A zip holds a file named `../../config.toml` |
| T23 | An agent sends the project's data elsewhere | It uploads a table to a website to convert it |
| T24 | A stranger's code misbehaves | A paper's script deletes files, uploads what it can read, or tells the agent to ignore its instructions |
| T25 | An agent hides what it changed in someone else's code | It rewrites a filter and says that it only corrected a path |

## 3. What are we going to do about it?

| Threat | Protection | What remains |
|---|---|---|
| T1 | Prevent: AGT-1. Detect: RAW-2, RAW-3, AGT-7 | A flaw in the sandbox, though the later check would still find changes to sealed files |
| T2 | Detect: RAW-2, AGT-6, BLD-1 | We detect the change but do not restore the file |
| T3 | Detect: BLD-8, EFF-1 to EFF-4, APR-4 | Altered values in tables whose rows cannot be matched, and changes that the reviewer sees but does not question |
| T4 | Prevent: AGT-1, MAN-8. Detect: VER-5, VER-6, MAN-4 | A typed number, which T15 covers |
| T5 | Detect: BLD-3, BLD-6, APR-3, VER-5, VER-10 | None known |
| T6 | Detect: REC-1 to REC-5 | We cannot check whether the record is true |
| T7 | Prevent: AGT-2, AGT-5, AGT-10 | A flaw in the sandbox |
| T8 | Prevent: RUN-1, BLD-4, BLD-5. Detect: RAW-2, VER-5 | Code that a person runs without `exclosure run` or `exclosure build` |
| T9 | Make less likely: AGT-12, AGT-14, and AGT-15 if the project turns it on. Detect: AGT-13, RAW-2, APR-3, VER-6 | An agent that edits the manuscript or settings of a project without `high_security`, that removes the read-only setting, that `exclosure status` does not recognize, or that ran and ended before anyone looked |
| T10 | Prevent: AGT-9 | A user who agrees without reading |
| T11 | Prevent: AGT-3, SIG-5 | A key that the signer leaves unlocked outside the sandbox |
| T12 | Detect: RAW-6, RAW-7, SIG-3, AGT-4 | A project that has no outside copy |
| T13 | Prevent: AGT-1. Detect: CMP-2, APR-3 | A reviewer who accepts a poor reason |
| T14 | Detect: RAW-4, RAW-5 | Data that were wrong at their source |
| T15 | Detect: MAN-4 to MAN-6 | We list typed numbers but cannot tell whether they are right |
| T16 | Prevent: MAN-8, MAN-10 | A PDF that someone compiles without `exclosure paper` |
| T17 | Detect: MAN-7, in part | We report the changed number, but only a person can judge the sentence |
| T18 | Prevent: AGT-1, CFG-3, CFG-6. Make less likely: CFG-12. Detect: EFF-5, EFF-9 | An agent that does not ask, and writes a choice into code that no flag recognizes |
| T19 | Prevent: BLD-9, BLD-10. Detect: VER-9 | A difference that nobody finds until the next rebuild |
| T20 | Prevent: SIM-1 to SIM-3. Detect: SIM-4, SIM-5 | A simulated file that someone seals as raw data, or a simulation that nobody declares |
| T21 | Prevent: SIM-6 to SIM-8 | A gate that is too easy to pass, or that tests the wrong thing |
| T22 | Prevent: RAW-9 | An archive that the user unzips with another program |
| T23 | Prevent: AGT-16 and AGT-17, if the user limits network access | The gaps listed under [Limits on network access](#limits-on-network-access) |
| T24 | Prevent: AGT-1 and AGT-2. Make less likely: AGT-16, if the user limits network access | Code that sends out what the agent can read, or text that misleads the agent |
| T25 | Detect: AUD-1 to AUD-3 | A change that the user does not read. If files were split or merged, a change to the order of the lines |

Five choices follow from this table:

- **Rebuilding matters more than the sandbox.** The sandbox works only when people use it. A rebuild finds a result that its code does not produce, however that result got there.
- **Review matters most where programs help least.** No check can reliably tell a sound exclusion from a convenient one. Exclosure can show the reviewer how a change affected the data and results, but the reviewer must decide whether it should have.
- **People make the scientific choices.** Agents are told to ask about any that could change the conclusions, and to mark `DECIDE` on any that they were asked to make, so that a guess does not pass as a decision. They make smaller choices themselves and list them. An agent can ignore this, or think that an important choice is small, so read the code for choices that nobody mentioned.
- **The manuscript takes its numbers from the build.** Agents can change the code that produces a number, but not the sentence that reports it, unless the user grants access to the manuscript (AGT-8). We flag typed numbers without failing them, because many are legitimate, such as years and confidence levels.
- **A pass is a narrow claim.** It means that the sealed data have not changed, the code was approved, and, after a rebuild, the results were reproduced. It does not mean that the results are correct.

### What the first release covers

The first release implements only part of the standard, so it protects against only some of these threats:

| Coverage | Threats |
|---|---|
| Prevented or detected | T1, T2, T5, T7, T8, T10, T11, T12, T22, T25 |
| Partly covered | T4, except for typed numbers; T9, by labels, read-only data, and `exclosure status`; T14, by recording the source; T18, because agents cannot change `config.toml` and a build stops at `DECIDE`; T19, because every build runs all of the code in a clean copy; T23 and T24, on macOS and only if the user limits network access |
| Not covered | T3, T6, T13, T15, T16, T17, T20, T21 |

The first release protects the data that go into an analysis, and ties the results to the code and data that made them. Three limits matter:

- **Build records are not signed.** A program outside the sandbox could change both a result and its record. Rebuilding would show this, but `exclosure verify --rebuild` does not exist yet.
- **On macOS, code in a build can still look up internet addresses.** It cannot connect to them, but a lookup can carry a little information out.
- **A typed number in the manuscript is not checked.**

### Limits on network access

By default, an agent can reach any site. `exclosure network` can limit it to listed sites or to this computer. Data can still leave in these ways:

- **Through the model.** A hosted model receives what the agent reads. Its provider must be on the list, or the agent cannot work.
- **Through a listed site.** The limit controls which sites an agent can reach, not what it sends to them.
- **Through another program on this computer.** An agent can reach every local server, because OpenCode needs one that changes its port. Some local servers pass requests on to the internet.
- **Through an address lookup.** On macOS, a program can look up any address, and the name that it looks up can carry a little information.
- **Through another project.** All agents share one folder of settings. An agent in a project with open access could send what a limited agent left there. To avoid this, limit the computer, not only one project.

### Out of scope for version 1

- A dishonest signer.
- An attacker who controls the signer's machine.
- Flaws in the operating system or the sandbox program.
- Confidentiality. An agent can read all of the project's data. A [limit on network access](#limits-on-network-access) makes a leak less likely, but does not rule one out. Do not use version 1 with data that must stay private.
- Independent proof of when a file existed.
- Projects with more than one signer.

## 4. Did we do a good job?

We do not know yet. Before each release, we will need to show that the following are true for the parts it includes:

1. Every MUST and MUST NOT included in the release has a test.
2. Every prevention in section 3 has a test that tries to defeat it, on both macOS and Linux.
3. Every detection in section 3 has a test that plants the problem and confirms that `exclosure` finds it.
4. Protected files survive a real session with each supported agent.
5. Someone who did not build the project can verify it on a machine without a sandbox.

We will review this document whenever we support a new agent, project type, or platform, and whenever a protection fails.
