# What Exclosure can check

Exclosure is experimental. Use public test data. An agent can read the project, and a hosted model can receive what the agent reads. A limit on writes protects files against changes. It does not make the contents confidential.

## Available checks

| Task | macOS | Linux | What the check establishes |
|---|---|---|---|
| [Seal data](../how-to/add-and-remove-data.md) | Yes | Yes | The files match a signed list. Their source and license are supplied by a person. |
| [Check a signer](../tutorials/share-a-project.md#check-who-signed-it) | Yes | Yes | Use an independently obtained public key. A key bundled with a project alone cannot establish the author's identity. |
| [Check approval](commands.md#get-results) | Yes | Yes | The covered project files match the signed Git approval. Share the commit history and tags. |
| Check results with `verify` | Yes | Yes | The current output files match the newest build record. Matching hashes alone do not establish reproducibility. |
| [Repeat a build](commands.md#reproduce-a-build) | Yes | Yes | Running the approved code again gives the same files, byte for byte. |
| [Compare a paper](../how-to/check-reproducibility.md) | Yes | Yes | `audit` compares files with their stated originals. A person judges whether the differences matter. |
| [Run an agent](../how-to/work-alongside-an-agent.md) | Yes | Yes | The agent runs in nono with limited write access. A separate, ordinary terminal remains outside that session. |

## Platform limits

| Capability | macOS | Linux |
|---|---|---|
| [Limit sites](../how-to/limit-network-access.md) | Available | Needs network namespaces and sometimes [one-time setup](../explanation/limitations.md#advanced) |
| Keep a configured model API key with nono | Available | Needs the same namespace support. A sign-in given directly to an agent remains readable. |
| Reach a local model under a network limit | Host loopback available | Private loopback. See [local models](../explanation/limitations.md#advanced). |
| Record sites visited | Through the proxy | Proxy traffic only. Open sessions can connect directly. |
| [Limit memory and processes](../how-to/limit-memory-and-processes.md) | Warns and continues | Requires cgroups v2 and a systemd user session |
| Protect file permissions from changes | Available | Not available. See [Limitations](../explanation/limitations.md). |
| Install dependencies and run a build | Installation can use the network. Analysis runs offline. | Installation can use the network. Analysis runs offline. |

## Reading a verification report

- **Passed** means that particular check succeeded.
- **Failed** means a problem was found. Read the next step beside it.
- **Not checked** means evidence or a capability was missing, or the check was outside this invocation. Read these lines even when the summary says no check failed.

Use `exclosure verify --help` to see which options your installed version supports. Ordinary verification never executes project code. A full Git clone, the approval tags, the sealed files, the build record, the results and a trusted public key give a reader the most evidence.

## Planned work

Automatic effect reports, checks of numbers in a manuscript, and per-step incremental rebuilds are design goals. The current workflow runs a project as a single step. See the [command reference](commands.md) for the available operations.
