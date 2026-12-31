# Exclosure project standard

**Status:** Draft 0.1. The requirements marked *(First release)* are implemented.

## Plain-language summary

Scientists tend to trust a result when they can run the code again and get the same answer. But code can repeat a mistake as faithfully as it repeats a finding. If an agent fills in missing values, or a person saves over a raw data file, the code will still run, and it will return the same wrong answer every time. Neither the author nor the reader may ever notice.

Exclosure makes such mistakes harder to commit and easier to find. It treats each step of a project in one of two ways. If code can repeat the step, Exclosure runs the code again and compares the results. If nothing can repeat the step exactly, as when a person checks labels by hand, Exclosure keeps a signed record of what the step produced, who or what did the work, and when.

Agents can still do useful work. They can write analysis code, test it, and try it with different settings. They can read the data and the results, but they cannot change either one. They can suggest which choices an analysis needs, such as a cutoff or a prior, but a person makes each choice and writes it in one settings file. Before a result counts as evidence, a person must approve the code, and the code must produce the result without an agent's help.

Exclosure cannot tell you whether the data were right to begin with or whether the analysis makes sense. It can show you where a result came from, so that you can judge the result for yourself. This document sets out the rules that make that possible: how a project seals its data, limits its agents, approves its code, rebuilds its results, and carries those results into the paper.

## About this document

This reference defines what an Exclosure project contains and what `exclosure` must do to protect, build, and verify it. For the reasons behind the main choices, see the design decisions, starting with [the first](decisions/0001-approve-code-with-signed-git-tags.md).

The key words MUST, MUST NOT, SHOULD, SHOULD NOT, and MAY are to be interpreted as described in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) when, and only when, they appear in all capitals.

## Scope

Version 1 covers projects with one signer, on macOS and Linux. Manuscripts are optional and are written in TeX. Version 1 covers these project types:

| Type | Steps |
|---|---|
| Deposited data | Sealed raw data, then recomputed steps |
| Validated data | Sealed raw data, then a mix of recomputed and recorded steps |
| Simulation | Recomputed steps only, with no raw data |

A project uses one language: Python, with its packages listed in `uv.lock`, or R, with its packages listed in `renv.lock`.

## Glossary

| Term                      | Meaning                                                                                            |
| ------------------------- | -------------------------------------------------------------------------------------------------- |
| **Agent**                 | An AI program that can read files, write files, or run commands                                    |
| **Approval**              | A signed Git tag that lists the hash of each project code file, which the signer has reviewed      |
| **Build**                 | An official run of the recomputed steps, without an agent                                          |
| **Build record**          | A file that lists the code, inputs, environment, and outputs of a build                            |
| **Effect report**         | A comparison of the data and results before and after a change                                     |
| **Export**                | A figure, table, or number that project code writes for use in a manuscript                        |
| **Gate**                  | A check on simulated data that must pass before later steps can run                                |
| **Local signature**       | A signature that nono checks before an agent starts. It works only on the computer that made it    |
| **Local socket**          | A place where a running program takes requests from others on the same computer                    |
| **Manifest**              | A list of sealed files and their SHA-256 hashes                                                    |
| **Original**               | Someone else's code and data, sealed as received, that a project checks                            |
| **Project code**          | The files in `src/`, `inputs/`, `config.toml`, `exclosure.toml`, `pyproject.toml`, lockfiles, `renv/`, `.Rprofile` and `.Renviron`              |
| **Proposed configuration** | Settings to try, in `scratch/config.toml`, usually written by an agent                             |
| **Protected path**        | A path that an agent cannot change                                                                 |
| **Rebuild**               | A repeat of a build in a clean copy, for comparison with the original                              |
| **Recomputed step**       | A step that is verified by running its code again                                                  |
| **Recorded step**         | A step that cannot be reliably repeated, such as manual validation or labeling by a language model |
| **Reference environment** | The one machine setup on which a rebuild is expected to match exactly                              |
| **Seal**                  | To add files to a manifest and sign it                                                             |
| **Session record**        | What nono noted about one session: when it ran, and which sites the agent tried to reach           |
| **Setting**               | A value in `config.toml` that a person chooses and that can change a result                        |
| **Signer**                | The person who holds the project's signing key                                                     |
| **Simulated data**        | Data that code generates, as opposed to data that someone observed or measured                     |
| **Snapshot**              | A copy of `src/` and `tests/` from before a session, which `exclosure restore` returns to           |
| **Template**               | A file that lists the folders and packages for one type of project                                 |
| **Typed number**          | A number written directly in a manuscript's TeX files, not taken from an export                    |

## Project layout

| Path | Contents | Agent access |
|---|---|---|
| `src/` | Analysis code | Write, if the project allows it |
| `inputs/` | Optional versioned resources reviewed with the code | Read |
| `tests/` | Tests of the analysis code | Write, if the project allows it |
| `scratch/` | Output, notes, and settings from trying things out, never evidence | Write, unless the project blocks it |
| `data/raw/` | Data as received | Read |
| `data/recorded/` | Outputs of recorded steps | Read |
| `data/derived/` | Data produced by builds | Read |
| `data/simulated/` | Simulated data produced by builds, never evidence about the world | Read |
| `results/` | Results produced by builds, including exports in `results/artifacts/` | Read |
| `manuscript/` | Text written by people | Read by default |
| `records/` | Manifests, signatures, build records, and reviews of typed numbers | Read |
| `config.toml` | Settings: the choices that shape the analysis | Read |
| `exclosure.toml` | Project type, limits on agents, steps, and comparison rules | Read |
| Everything else | Agent rules, local signatures, lockfiles, and Git data | Read |

## Requirements

### First release

The first release covers 113 of the requirements below, each marked *(First release)*. The others come later. This release lets a scientist seal raw data, start an agent that cannot change protected paths, approve code, build results from it, and check all of these at any time.

A build in the first release runs the whole project as one step, and records which code, data, and packages it used. The first release does not cover separate steps, recorded steps, effect reports, simulations, or manuscripts. Rebuilds compare whole outputs byte for byte. `exclosure verify` reports the checks that it does not yet perform as not checked (VER-2).

### Project

- **PRJ-1.** *(First release)* `exclosure.toml` MUST name the version of this standard that the project follows.
- **PRJ-2.** `exclosure.toml` MUST declare every step as either recomputed or recorded.
- **PRJ-3.** Each step MUST declare its code, inputs, and outputs.
- **PRJ-4.** *(First release)* A project MUST be buildable with documented commands that do not require `exclosure`.
- **PRJ-5.** Each table that has a column identifying its rows SHOULD name that column in `exclosure.toml`.
- **PRJ-6.** `exclosure new` MUST NOT run code from a package that the template names.
- **PRJ-7.** A new Python project MUST have uv refuse each package that cannot be installed without running its code.
- **PRJ-8.** `exclosure package add` MUST NOT run code from any package outside the sandbox.
- **PRJ-9.** `exclosure package add` MUST NOT run code from a package that it would add until the user agrees.
- **PRJ-10.** After code from a package runs, `exclosure package add` MUST take nothing from the sandbox except the new lockfile, and only if that is an ordinary file.
- **PRJ-11.** A new Python project MUST have uv use a pre-release of a package, such as a beta, only if the project asks for one.

### Settings

- **CFG-1.** *(First release)* Each value that a person chooses and that can change a result SHOULD be in `config.toml`.
- **CFG-2.** *(First release)* Each setting SHOULD have a comment that gives the reason for its value.
- **CFG-3.** *(First release)* `exclosure build` MUST take its settings only from the approved `config.toml`.
- **CFG-4.** *(First release)* `exclosure run` MUST be able to use a proposed configuration without changing `config.toml`.
- **CFG-5.** *(First release)* An agent SHOULD mark a setting `DECIDE` if it could change the conclusions and the user did not choose its value. The comment SHOULD describe the choice and the other options.
- **CFG-6.** *(First release)* `exclosure build` MUST refuse to run while `config.toml` contains the word `DECIDE`.
- **CFG-7.** Each step MUST declare the sections of `config.toml` that it uses.
- **CFG-8.** `exclosure build` MUST give each step only the sections that it declares.
- **CFG-9.** The build record MUST state the settings that each step used.
- **CFG-10.** The section name `sensitivity` is reserved, and a step MUST NOT declare it.
- **CFG-11.** If `config.toml` has a `sensitivity` section, `exclosure build` MUST say that version 1 did not run the alternatives.
- **CFG-12.** *(First release)* The instructions in a new project MUST tell agents to ask the user about each missing choice that could change the conclusions. A template MAY add an instruction that lets agents make more choices themselves.

An agent records the user's answers in a proposed configuration like this one:

```toml
# scratch/config.toml

[cleaning]
max_age = 90       # The codebook flags higher values as errors.

[model]
prior_sd = 0.5     # DECIDE: width of the prior on the log-odds scale. You asked me to choose. 1.0 is weaker.
seed = 1           # Chosen by the agent. Fixes the random draws.
```

The values let the agent and `exclosure run` try the code. The user chose the first one, and asked the agent to choose the second. The third is a smaller choice, which the agent made and listed for the user to check. The signer copies the settings to `config.toml`, and replaces each `DECIDE` note with a reason.

### Sealed data

- **RAW-1.** *(First release)* Every file in `data/raw/` MUST appear in the signed manifest.
- **RAW-2.** *(First release)* `exclosure verify` MUST fail if a sealed file is missing or changed.
- **RAW-3.** *(First release)* `exclosure verify` MUST fail if `data/raw/` or `data/recorded/` contains a file that is not in the manifest. It MAY ignore a file named `.DS_Store`, which macOS creates when a person opens a folder.
- **RAW-4.** *(First release)* The manifest MUST state the source, date received, and license or terms of each raw file.
- **RAW-5.** When a source publishes a checksum, `exclosure data add` MUST accept it and refuse a file that does not match.
- **RAW-6.** *(First release)* Each new manifest MUST include the hash of the manifest it replaces.
- **RAW-7.** *(First release)* The signer SHOULD keep a copy of each signed manifest where agents cannot change it, such as a remote Git server.
- **RAW-8.** *(First release)* When `exclosure data add` unzips an archive, the manifest MUST state the archive's name and hash for each file that came from it.
- **RAW-9.** *(First release)* `exclosure data add` MUST refuse an archive if a file in it is a link, is encrypted, or would be written outside the archive's own folder.
- **RAW-10.** *(First release)* When `exclosure data add` takes files from a Git address, the manifest MUST state the address and the commit for each file.
- **RAW-11.** *(First release)* `exclosure data add` MUST NOT seal a link from a Git repository. It MAY seal a copy of the file that the link leads to, if that file is in the repository.
- **RAW-12.** *(First release)* `exclosure data download` MUST run only a script in `src/` that belongs to the most recently approved version of the project code.
- **RAW-13.** *(First release)* When `exclosure data download` seals a file, the manifest MUST state the script that wrote it, and that script's commit and approval.
- **RAW-14.** *(First release)* A script started with `exclosure data download` MUST NOT be able to change the project.
- **RAW-15.** *(First release)* Agents MUST NOT be able to change what the script wrote before `exclosure data download` seals it.
- **RAW-16.** *(First release)* If the script fails, `exclosure data download` MUST NOT seal anything.
- **RAW-17.** *(First release)* A script started with `exclosure data download` MUST have no more network access than an agent in the same project.
- **RAW-18.** *(First release)* `exclosure data download` MUST refuse to run while `config.toml` contains the word `DECIDE`.
- **RAW-19.** A failed `exclosure data remove` MUST restore the original files and manifest history when the filesystem allows recovery.

### Recorded steps

- **REC-1.** Every file in `data/recorded/` MUST appear in the signed manifest.
- **REC-2.** The record of a manual step MUST state who did the work, when, and with what instructions.
- **REC-3.** The record of a step done by a language model MUST state the model identifier, settings, prompt, and date.
- **REC-4.** The record of every recorded step MUST list the hashes of its inputs.
- **REC-5.** `exclosure verify` MUST fail if an input to a recorded step has changed since the step was sealed.

### Signatures

- **SIG-1.** *(First release)* Signatures on manifests and approvals MUST be verifiable with OpenSSH's `ssh-keygen`.
- **SIG-2.** *(First release)* Every signed record MUST state the signer's name and key ID.
- **SIG-3.** *(First release)* `exclosure verify` MUST accept the trusted public key from outside the project.
- **SIG-4.** *(First release)* If `exclosure verify` uses a public key stored in the project, it MUST say that the signer's identity was not independently checked.
- **SIG-5.** *(First release)* The signing key MUST NOT be stored in the project.
- **SIG-6.** *(First release)* `exclosure` MUST NOT sign a manifest or an approval in a project that was signed with another key.
- **SIG-7.** *(First release)* If a computer already has a signing key in its settings, `exclosure setup` MUST say what a new key changes before it makes one, and stop unless the user agrees.
- **SIG-8.** *(First release)* `exclosure` MUST NOT change, move, or delete a signing key that the user already has.
- **SIG-9.** A new build MUST carry an OpenSSH signature over its numbered record.
- **SIG-10.** Verification MUST report the signature status of the newest readable build record.
- **SIG-11.** `exclosure` MUST NOT sign or check a signature with a DSA key, or with an RSA key of fewer than 2048 bits.

### Agent sessions

- **AGT-1.** *(First release)* An agent MUST NOT be able to create, change, rename, or delete anything in a protected path.
- **AGT-2.** *(First release)* AGT-1 MUST also hold for every program the agent starts.
- **AGT-3.** *(First release)* An agent MUST NOT be able to read or use the signing key.
- **AGT-4.** *(First release)* An agent MUST NOT be able to use credentials that can change the outside copy of the manifest.
- **AGT-5.** *(First release)* `exclosure start` MUST refuse to start the agent if it cannot apply these protections.
- **AGT-6.** *(First release)* `exclosure start` MUST check sealed files before a session and refuse to start if the check fails.
- **AGT-7.** *(First release)* `exclosure start` MUST check sealed files after a session and report any failure.
- **AGT-8.** An agent MAY write to `manuscript/` only when the user grants access for that session.
- **AGT-9.** *(First release)* A project MUST NOT be able to loosen the agent protections without the user's confirmation.
- **AGT-10.** *(First release)* `exclosure start` MUST NOT start an agent in a mode that hands its work to a program outside the sandbox.
- **AGT-11.** *(First release)* `exclosure start` MUST NOT let the agent switch to a hosted model that the user did not set up.
- **AGT-12.** *(First release)* A session that `exclosure start` begins MUST show that it is protected, in the agent's own window, for as long as it runs.
- **AGT-13.** *(First release)* `exclosure status` MUST list the protected sessions, and the agents it recognizes that are running without protection.
- **AGT-14.** *(First release)* `exclosure start` MUST make sealed files and records read-only. This prevents accidents only. A program outside the sandbox can undo it.
- **AGT-15.** *(First release)* If `exclosure.toml` turns on `high_security`, `exclosure start` MUST also make `exclosure.toml`, `config.toml`, `AGENTS.md`, and the manuscript's `.tex` and `.bib` files read-only.
- **AGT-16.** *(First release)* If the user or the project limits network access, an agent MUST NOT be able to connect to any address that the limit does not allow. The strictest of the two limits applies.
- **AGT-17.** *(First release)* Code started with `exclosure run` MUST have no more network access than an agent in the same project.
- **AGT-18.** *(First release)* An agent MUST NOT be able to write to a project folder that `agents_can_write` in `exclosure.toml` leaves out. Without that setting, an agent can write only to `scratch/`.
- **AGT-19.** *(First release)* On macOS, an agent MUST NOT be able to read the secrets that agenix or sops-nix decrypts to the temporary folder or `/run`.
- **AGT-20.** *(First release)* When Exclosure updates the agent's copy of the OpenCode settings, it MUST NOT follow a link out of the agent's own folder.
- **AGT-21.** *(First release)* `exclosure start` MUST refuse to start the agent if `AGENTS.md` is not the version that the user signed on this computer.
- **AGT-22.** *(First release)* An agent MUST NOT be able to make or change a local signature.
- **AGT-23.** *(First release)* `exclosure start` MUST refuse to start the agent if nono finds that the files in `data/raw/` are not the ones that have a local signature.
- **AGT-24.** *(First release)* Exclosure MUST warn the user if nono cannot check the files in `data/raw/`.
- **AGT-25.** *(First release)* If network access is `ask`, an agent MUST NOT be able to reach a site that is not listed until the user agrees.
- **AGT-26.** *(First release)* An agent MUST NOT be able to agree for the user.
- **AGT-27.** *(First release)* An agent MUST NOT be able to read what the user types in another terminal, or write to it.
- **AGT-28.** *(First release)* A program in the sandbox MUST NOT be able to use the local sockets of programs outside it.
- **AGT-29.** *(First release)* On Linux, a program in the sandbox MUST NOT be able to read or change the shared memory of programs outside it.

On macOS, AGT-4 does not hold for a credential that another running program received in a variable, because agents can read those variables. Do not put one in a variable, such as with `export`, while agents run.

### Undoing a session

- **UND-1.** *(First release)* `exclosure start` MUST save the state of `src/` and `tests/` before a session that can change them, or say that the session cannot be undone.
- **UND-2.** *(First release)* An agent MUST NOT be able to read or change a snapshot.
- **UND-3.** *(First release)* `exclosure restore` MUST NOT change anything outside `src/` and `tests/`.
- **UND-4.** *(First release)* A snapshot MUST NOT contain a file that a link in the project leads to.
- **UND-5.** *(First release)* Before it changes anything, `exclosure restore` MUST list the files that it will change, mark those that changed after the session, and ask.
- **UND-6.** *(First release)* `exclosure restore` MUST name any file that it could not restore.
- **UND-7.** *(First release)* `exclosure restore` MUST refuse to start during a protected session in the project.

### Session records

- **HIS-1.** *(First release)* Exclosure MUST keep a session record of every agent session.
- **HIS-2.** *(First release)* An agent MUST NOT be able to read or change a session record.
- **HIS-3.** *(First release)* `exclosure history` MUST say if a session record does not match the log that nono kept during the session.

### Resource limits

- **LIM-1.** *(First release)* On Linux, a program in the sandbox MUST NOT be able to use more memory or processes than `exclosure.toml` allows.
- **LIM-2.** *(First release)* If this computer cannot apply a limit, Exclosure MUST say so.
- **LIM-3.** *(First release)* Exclosure MUST NOT read a mistake in a limit as no limit.

LIM-1 has been tested on Ubuntu 26.04.

### API keys

- **KEY-1.** *(First release)* A script that uses an API key MUST NOT be able to read the key.
- **KEY-2.** *(First release)* Exclosure MUST send an API key only to the site that the user set it up for.
- **KEY-3.** *(First release)* Agents, `exclosure run`, and `exclosure build` MUST NOT be able to use a key that was set up with `exclosure key`.
- **KEY-4.** *(First release)* Exclosure MUST NOT write an API key to a file.
- **KEY-5.** *(First release)* An agent MUST NOT be able to read a model's API key that the user keeps in OpenCode's settings or in the environment file.
- **KEY-6.** *(First release)* Exclosure MUST NOT give an agent an API key from the user's variables.

### Audits of someone else's work

- **AUD-1.** *(First release)* `exclosure audit` MUST compare only with sealed files, and MUST refuse to start if they fail a check.
- **AUD-2.** *(First release)* `exclosure audit` MUST list every file in `src/` that has no stated original.
- **AUD-3.** *(First release)* `exclosure audit` MUST list every original script that no file in `src/` came from.
- **AUD-4.** *(First release)* `exclosure audit` MUST NOT change any file.

### Templates

- **TPL-1.** *(First release)* A template MUST NOT contain code or commands.
- **TPL-2.** *(First release)* A template MUST NOT set up a folder outside the project, a hidden folder, or anything in `data/`, `results/`, or `records/`.
- **TPL-3.** *(First release)* A template MUST NOT let an agent write to any project folder except `src/`, `tests/`, and `scratch/`.
- **TPL-4.** *(First release)* `exclosure template download` MUST show each template before it saves it, unless the user passes `--yes`.
- **TPL-5.** *(First release)* A template's instructions for agents MUST NOT contain characters that do not show.
- **TPL-6.** *(First release)* Each setting that a template adds to `config.toml` MUST be marked `DECIDE`.
- **TPL-7.** *(First release)* The settings in a template MUST NOT contain characters that do not show.

### Exploratory runs

- **RUN-1.** *(First release)* Code started with `exclosure run` MUST NOT be able to write outside `scratch/`.

### Approvals

- **APR-1.** *(First release)* An approval MUST be a Git tag on a commit that contains all the project code it covers.
- **APR-2.** *(First release)* An approval MUST be signed with the signer's key.
- **APR-3.** *(First release)* `exclosure verify` MUST fail if any project code file differs from the most recently approved version.
- **APR-4.** Before asking for approval, `exclosure build` MUST show the effect report and list the commits since the last approval.
- **APR-5.** *(First release)* The message of an approval SHOULD give the reason for each change that affects a result.
- **APR-6.** *(First release)* `exclosure` MUST remind the signer to push an approval tag that is not on the remote Git server.
- **APR-7.** *(First release)* If the project's Git history is missing, `exclosure verify` MUST report approvals as not checked.
- **APR-8.** An approval MUST list the SHA-256 hash of each project code file.
- **APR-9.** Before a build, a rebuild, or a download runs project code, `exclosure` MUST check each file against the hashes that the signer approved.
- **APR-10.** `exclosure verify` MUST report an approval that does not list these hashes as not checked.

`exclosure` does not display code changes. The signer reads them with any Git tool.

### Effect reports

- **EFF-1.** `exclosure effect` MUST compare the outputs of the current project code with those of the last approved build, if there is one.
- **EFF-2.** `exclosure effect` MUST compare the tables that go into each step with the tables that come out.
- **EFF-3.** When two tables share a declared identifying column, the report MUST state the rows added, the rows removed, and the number of cells changed in each column.
- **EFF-4.** When two tables cannot be matched by row, the report MUST compare row counts and column summaries, and say that cells were not compared.
- **EFF-5.** The report MUST show the old and new value of each changed setting.
- **EFF-6.** `exclosure effect` MUST NOT write outside `scratch/`.
- **EFF-7.** The report MUST name each step that it did not run.
- **EFF-8.** A report made for sharing MUST NOT show values from the data unless the user asks for them.
- **EFF-9.** The report SHOULD flag code that removes rows, fills in missing values, or contains a value that may belong in `config.toml`.
- **EFF-10.** The report MUST say that code without flags may still contain problems.

### Builds

- **BLD-1.** *(First release)* `exclosure build` MUST refuse to run if sealed files fail their check.
- **BLD-2.** *(First release)* If project code is not approved, `exclosure build` MUST ask the signer to approve it and stop if the signer declines.
- **BLD-3.** *(First release)* `exclosure build` MUST refuse to run if project code has uncommitted changes.
- **BLD-4.** *(First release)* Code run by a build MUST NOT have network access.
- **BLD-5.** *(First release)* Code run by a build MUST NOT be able to write outside `data/derived/`, `data/simulated/`, `results/`, and temporary storage.
- **BLD-6.** *(First release)* The build record MUST state the Git commit, code and input hashes, output hashes, environment, and thread count.
- **BLD-7.** Each step that uses random numbers MUST take its seed from `config.toml`.
- **BLD-8.** `exclosure build` MUST report the number of rows in each tabular input and output of a step.
- **BLD-9.** `exclosure build` MAY skip a step only if its code, inputs, settings, and environment have not changed since the build that produced its outputs.
- **BLD-10.** A step MUST NOT be able to read project files that it does not declare.
- **BLD-11.** The build record MUST name each skipped step and the build that produced its outputs.
- **BLD-12.** *(First release)* Code in a build MUST be able to use only the packages in the project's lockfile and those that come with the language.
- **BLD-13.** *(First release)* Installing packages MUST NOT be able to change the code that a build runs.
- **BLD-14.** A clean copy MUST include only ordinary files from the project code and links to the sealed data folders as project inputs.
- **BLD-15.** If publishing a build fails before its record is installed, Exclosure MUST restore the previous outputs when the filesystem permits recovery.

### Simulations

- **SIM-1.** Each step that generates simulated data MUST be declared as a simulation in `exclosure.toml`.
- **SIM-2.** During a build, a simulation MUST NOT write simulated data outside `data/simulated/`.
- **SIM-3.** `exclosure build` MUST refuse to run a step that reads both simulated and real data, unless `exclosure.toml` allows it for that step.
- **SIM-4.** The build record MUST mark every output that depends on simulated data, whether directly or through earlier steps.
- **SIM-5.** `exclosure verify` MUST list each export in a manuscript that depends on simulated data.
- **SIM-6.** If a gate fails, `exclosure build` MUST stop before it runs any step that depends on the gate.
- **SIM-7.** The build record MUST state the result of each gate.
- **SIM-8.** The criterion for passing each gate MUST be in `config.toml`.

A typical Bayesian analysis uses simulations in this order:

| Stage | Question |
|---|---|
| Simulate from the priors | Do the priors imply plausible data? |
| Fit the model to simulated data with known answers | Does the model recover the answers? |
| Repeat with many simulated datasets | Do the intervals contain the true value as often as they should? |
| Fit the model to the real data | What is the answer? |
| Simulate from the fitted model | Does the model produce data that resemble the real data? |

The second and third stages can be gates. The last stage compares simulated data with real data, so it needs the permission described in SIM-3.

### Comparison

- **CMP-1.** A rebuilt output MUST be identical to the original unless `exclosure.toml` declares another rule for it.
- **CMP-2.** A numerical rule MUST state its tolerance and the reason for it.
- **CMP-3.** A figure that is not compared exactly MUST have its plotted values saved and compared.
- **CMP-4.** In the reference environment, only outputs declared as exceptions MAY differ from the original.

### Manuscripts

- **MAN-1.** Each export MUST have a data file that holds its underlying values.
- **MAN-2.** The data file for an exported number MUST hold the unrounded value.
- **MAN-3.** The same project code MUST be able to write its exports to `scratch/` during `exclosure run` and to `results/artifacts/` during `exclosure build`.
- **MAN-4.** `exclosure verify` MUST fail if a manuscript uses an export that does not match a build record.
- **MAN-5.** `exclosure verify` MUST list each typed number that the signer has not reviewed, and report it as not checked.
- **MAN-6.** The review of a typed number MUST lapse when the line that contains it changes.
- **MAN-7.** `exclosure verify --rebuild` MUST report each exported number that would appear differently in the manuscript, even if the change is within tolerance.
- **MAN-8.** `exclosure paper` MUST refuse to compile a manuscript that fails MAN-4.
- **MAN-9.** `exclosure paper --draft` MAY use exports from `scratch/`.
- **MAN-10.** Every page of a PDF compiled with `--draft` MUST be visibly marked as unverified.

These requirements apply to files, so any language can produce exports. The default for Python is [texport](https://github.com/josephbb/texport), which writes TeX for the manuscript and saves the underlying values as JSON or CSV. As of version 0.1.0, texport does not save the data behind a figure (MAN-1), and project code must choose its output folder (MAN-3).

### Verification

- **VER-1.** *(First release)* `exclosure verify` without `--rebuild` MUST NOT require an agent, a sandbox, Nix, or the signing key.
- **VER-2.** *(First release)* `exclosure verify` MUST report each check as passed, failed, or not checked.
- **VER-3.** *(First release)* `exclosure verify` MUST exit with an error if any check fails.
- **VER-4.** *(First release)* Without `--rebuild`, `exclosure verify` MUST say that results were not reproduced.
- **VER-5.** *(First release)* `exclosure verify` MUST fail if a file in `data/derived/`, `data/simulated/`, or `results/` does not match the newest build record. If the project has no build record, it MUST report these files as not checked.
- **VER-6.** `exclosure verify --rebuild` MUST run in a clean copy that contains no earlier outputs.
- **VER-7.** `exclosure verify --rebuild` MUST say whether it ran in the reference environment.
- **VER-8.** *(First release)* Every failure message MUST include the requirement ID and a next step.
- **VER-9.** `exclosure verify --rebuild` MUST run every recomputed step and skip none.
- **VER-10.** *(First release)* `exclosure verify` MUST fail if project code or sealed data have changed since the newest build.
- **VER-11.** `exclosure verify --strict` MUST exit with an error if the checks of a published result are incomplete, excluding external backups and optional reproduction.
- **VER-12.** `exclosure verify` MUST NOT change any file, whatever the project contains.
- **VER-13.** Without `--rebuild`, `exclosure verify` MUST NOT start a program that the project names, including in its Git settings.
- **VER-14.** When Exclosure shows text from a project, such as a file name or a note, it MUST write out hidden characters.

### Installing Exclosure

These protect the person who installs Exclosure from harmful code, in the packages that it uses or in a release that someone else made.

- **SUP-1.** `install.sh` MUST install the versions of other packages that `uv.lock` names.
- **SUP-2.** `install.sh` MUST stop if the hash of a package differs from the one in `uv.lock`.
- **SUP-3.** Every command except `exclosure new` MUST work without code from other packages.
- **SUP-4.** `exclosure update` MUST NOT install a release unless its tag is signed with a release key that came with the installed version.
- **SUP-5.** `exclosure update` MUST NOT install a release whose version is not newer than the installed one.
- **SUP-6.** `release.sh` MUST NOT publish a release unless its tag is signed with a release key that the last release names. The first signed release names its own.
- **SUP-7.** The Homebrew formula MUST install the versions of other packages that `uv.lock` names, and stop if the hash of one differs.
- **SUP-8.** `install.sh` and `exclosure update` MUST NOT keep files that they use later where an agent can write.

## Planned extensions

### Sensitivity analyses

A later version will rerun an analysis with alternative settings. Version 1 reserves a place for them, so that adding the feature will not change how projects write or read their main settings:

```toml
[model]
prior_sd = 0.5                              # the main choice

[sensitivity]
"model.prior_sd" = [0.25, 1.0]              # alternatives to try
```

The main choice stays in its usual section, so analysis code does not need to know that alternatives exist. Each alternative will be a separate run with its own build record, and its outputs will stay apart from the main results.

### Checking someone else's work

The templates `reproducibility-r` and `reproducibility-py` seal someone else's code and data, have an agent run and restructure a copy, and compare the two with `exclosure audit`. A later version could add projects that mix languages, and numbers that appear only in the paper. How close a result must be to count as reproduced still needs a decision. Until then, the audit reports each difference, and a person judges it.

### Installing with a package manager

Exclosure installs from its source, or with Homebrew. An `apt` package could follow once installation has been tested on more Linux distributions.

## Open questions

1. Which machine is the reference environment?
2. How should a project handle a step that is too slow to rebuild?
3. Which table formats do BLD-8 and the effect report cover in version 1?
4. Should texport meet MAN-1 and MAN-3 itself, or should the template add what is missing?
5. Should a sensitivity analysis change one setting at a time, or also try combinations?
6. Which existing tool should compare tables: `daff`, `datacompy`, or another?
