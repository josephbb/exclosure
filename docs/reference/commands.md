# Commands

Run each command in the project's folder, except those that prepare your computer or create a project. To see a command's help, add `--help`.

See [What Exclosure can check](capabilities.md) for platform differences and the meaning of each verification outcome.

## Prepare your computer

| Command | What it does |
|---|---|
| `exclosure setup` | Creates your signing key, and checks that every program is ready |
| `exclosure update` | Installs the newest release, if a key that your version knows signed it. In a copy from Homebrew, it says to use `brew upgrade` |
| `exclosure network` | Shows what agents can reach on the network |
| `exclosure network open` | Lets agents reach any site |
| `exclosure network ask SITE` | Has nono ask you about each new site. Sites that you name are allowed |
| `exclosure network listed SITE` | Allows only the sites that you name |
| `exclosure network local` | Blocks outside sites. On Linux, [check how to reach a local model](../explanation/limitations.md#advanced) |
| `exclosure key add NAME SITE` | Says which site an API key is for, and how to get it |
| `exclosure key list` | Shows the keys that are set up |
| `exclosure key remove NAME` | Forgets how to get a key |

[Network limits](../how-to/limit-network-access.md) work on macOS and on Linux after the one-time setup.

Options for `setup`:

| Option | Meaning |
|---|---|
| `--name NAME` | Your name, as the signer |
| `--key FILE` | Your signing key. If it doesn't exist, Exclosure creates an Ed25519 key. An RSA key needs at least 2048 bits |
| `--new-key` | Makes a new signing key, if you [forgot your passphrase](../how-to/troubleshoot.md#you-forgot-your-passphrase). It first tells you what this changes |
| `--opencode FILE` | Where OpenCode 2 is, if Exclosure can't find it |
| `--copy-models`, `--no-copy-models` | Whether to give agents a copy of your OpenCode settings, without asking |
| `--env-file FILE` | A file of `NAME=value` lines with your models' API keys |

Options for `key add`:

| Option | Meaning |
|---|---|
| `--command COMMAND` | A command that prints the key |
| `--parameter NAME` | Where the key goes in an address, such as `api_key` |
| `--header NAME` | The header that the key goes in, such as `Authorization` |

## Create a project

| Command | What it does |
|---|---|
| `exclosure new FOLDER` | Creates a project from a template |
| `exclosure template list` | Shows the templates |
| `exclosure template show NAME` | Shows what a template contains |
| `exclosure template create NAME` | Creates a template |
| `exclosure template upload NAME REPOSITORY` | Shares a template in a Git repository |
| `exclosure template download SOURCE` | Gets templates from a file, a web address, or a Git repository |
| `exclosure template remove NAME` | Removes one of your templates |

Options for `new`:

| Option | Meaning |
|---|---|
| `--template NAME` | The type of project |
| `--defaults` | Asks nothing, and uses the defaults |
| `--answers FILE` | A TOML file of answers. Exclosure asks only what the file leaves open |

Options for `template`:

| Option | Meaning |
|---|---|
| `--from PROJECT` | With `create`, copies the structure of a project |
| `--description TEXT` | With `create`, says what the template is for |
| `--replace` | With `create` or `download`, replaces your template of the same name |
| `--yes` | With `upload` or `download`, doesn't ask first |

## Seal data

| Command | What it does |
|---|---|
| `exclosure data add PATH` | Seals files, folders, zips, or a Git repository |
| `exclosure data download SCRIPT` | Runs an approved script that fetches data, and seals what it downloads |
| `exclosure data list` | Shows what is sealed |
| `exclosure data remove NAME` | Takes a file or folder out |

| Option | Meaning |
|---|---|
| `--source TEXT` | With `add` or `download`, where the data came from |
| `--license TEXT` | With `add` or `download`, the license or terms of use |
| `--received DATE` | With `add`, when you got the data, such as `2026-06-30` |
| `--version VERSION` | With `add`, which tag, branch, or commit of a Git repository to take |
| `--all` | With `list`, shows every file inside each folder |

## Add packages

| Command | What it does |
|---|---|
| `exclosure package add NAME` | Chooses versions of a package and of what it needs, and adds them to the project once you agree. You can name several packages |

It installs nothing, and runs no code from a package without asking you. See [Add a package](../how-to/add-a-package.md).

## Work with agents

| Command | What it does |
|---|---|
| `exclosure start` | Starts a protected session with your usual model |
| `exclosure start NAME` | Starts one with a model that you named |
| `exclosure sandbox COMMAND` | Runs any command with an agent's permissions |
| `exclosure status` | Shows which running agents are protected |
| `exclosure history` | Lists the sessions. Add a number to see one of them |
| `exclosure restore` | Undoes what the last session changed in `src/` and `tests/` |
| `exclosure sign` | Signs `AGENTS.md` and the sealed data on this computer, so that agents can start |
| `exclosure agent list` | Shows the models that you can use, and the names that you gave them |
| `exclosure agent add NAME MODEL` | Gives a model a short name |
| `exclosure agent remove NAME` | Removes a name |

## Get results

| Command | What it does |
|---|---|
| `exclosure run` | Tries the code. It can write only to `scratch/` |
| `exclosure run SCRIPT` | Tries another script |
| `exclosure approve` | Signs the committed code, once you have read it |
| `exclosure build` | Asks for your approval if needed, then makes the results from the approved code |

With `approve`, `--reason TEXT` gives your reason and doesn't ask you to confirm.

## Check

| Command | What it does |
|---|---|
| `exclosure show` | Draws the project's folders, colored by who can change them |
| `exclosure verify` | Checks the data, the code, and the results |
| `exclosure audit` | Compares the project with someone else's original. Add a file to see its changes line by line |

For a published result, run `exclosure verify --strict --trusted-key FILE`. With `--strict`, the command exits with an error if evidence is missing, including Git history, a valid approval, a build record or an independent signer check. It accepts your own matching signing identity. It also rejects an unsigned build record, and an approval from Exclosure 0.1.4 or earlier, which doesn't list the hash of each file. The external backup (RAW-7) and reproduction (VER-4) are separate. Strict mode alone runs no project code.

With `verify`, `--trusted-key FILE` checks the signatures against a public key from outside the project.

### Reproduce a build

Run `exclosure verify --rebuild --trusted-key FILE` only after reviewing the project and trusting its source. The `--rebuild` option executes code. The package installer can use the network. The analysis runs in the usual nono build sandbox. Ordinary verification runs no project code.

Use a full Git checkout with the approval tags, sealed data, build record and results. Supply a public key obtained independently or use your own matching signing identity. The command runs the recorded commit in a temporary copy. It compares every output path and hash, reports environment differences and discards the new files. It leaves the published results and records alone. No private key is needed.

A mismatch exits with an error even if it is a timestamp, a plot's metadata or a rounding difference. The environment check compares the fields recorded by the original build. A match cannot establish that the two machines are identical.
