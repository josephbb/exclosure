# Exclosure

> [!WARNING]
> **Exclosure is experimental. Do not use it with sensitive data.** It is new, it has been tested on few computers, and its protections may have gaps. Agents can read everything in a project, and a hosted model receives what its agent reads.

Exclosure lets AI agents help with an analysis while keeping the raw data out of their reach. It seals data with signed hashes, runs agents in a sandbox, and checks that nothing has changed.

## Install

On a Mac with [Homebrew](https://brew.sh), run:

```bash
brew install git uv nono
```

```bash
brew install anomalyco/tap/opencode-v2
```

Start OpenCode once and connect it to a model. Then run this from the Exclosure folder:

```bash
./install.sh
```

```bash
exclosure setup
```

For other ways to install each program, and for R, see [Install Exclosure](docs/how-to/install.md).

## Use

| Command | What it does |
|---|---|
| `exclosure new FOLDER` | Create a project from a template |
| `exclosure data add PATH` | Seal raw data: files, folders, zips, or a Git repository |
| `exclosure show` | Draw the project's folders, colored by who can change them |
| `exclosure start` | Start a protected agent session |
| `exclosure status` | Show which running agents are protected |
| `exclosure network` | Show or limit what agents can reach on the network |
| `exclosure run` | Try the code, which can write only to `scratch/` |
| `exclosure approve` | Sign the committed code, once you have read it |
| `exclosure build` | Produce the results from approved code, and record how |
| `exclosure verify` | Check the data, the code, and the results |
| `exclosure audit` | Compare the project with someone else's original |
| `exclosure template` | Create, download, and upload templates |

## Read more

These pages are also at [exclosure.dev](https://exclosure.dev).

- **Tutorial:** [Create your first project](docs/tutorials/first-project.md)
- **How-to guides:** [Install Exclosure](docs/how-to/install.md), [Create and share a template](docs/how-to/share-a-template.md), [Limit network access](docs/how-to/limit-network-access.md), and [Check whether someone else's results reproduce](docs/how-to/check-reproducibility.md)
- **Reference:** [Project standard](docs/standard.md)
- **Explanation:** [Threat model](docs/threat-model.md) and [design decisions](docs/decisions/)

## Status

This is an early version, tested only on macOS with nono 0.68.0 and 0.84.0 and OpenCode 2.6.7. It protects sealed data from agents, and builds results from approved code. It does not yet compare results before and after a change, rebuild them to check that they repeat, or check a manuscript's numbers. It can build Python projects that use uv and R projects that use renv. Limits on network access work only on macOS.

## Develop

```bash
uv run pytest
```

To try changes to the code at once, install it with `uv tool install --editable . --force`.

The tests in `tests/adversarial/` act as an agent and try to get around the protections. They need nono.

To publish a version, see [Publish a release](RELEASING.md).

## License

Copyright (C) 2026 Joe Bak-Coleman.

| Part | License | What it means |
|---|---|---|
| Code | [GPL 3](LICENSE) | You can use, change, and share it. If you share a changed version, you must share its source under the same license. |
| Starter files, in `template/` and `src/exclosure/templates/` | [CC0 1.0](template/LICENSE) | No conditions. Exclosure copies them into your projects, and your analysis stays yours. |
| Documents, in `docs/` | [CC BY 4.0](docs/LICENSE) | You can share and adapt them if you give credit. |

The fonts in `docs/site/fonts/` have their own open licenses, which are in the same folder. Exclosure comes with no warranty.
