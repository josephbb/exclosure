# 18. Let nono add API keys to requests

**Status:** Accepted

## Context

Many sources of data need an API key. A download runs code that an agent wrote. If the script holds the key, it can print it, save it with the data, or send it to another site. A person who reads the script may miss this.

A program often gets a key from a variable. We tested this on macOS, and found that a program in the sandbox can read the variables that any other program started with. The macOS sandbox does not check this, so nono cannot prevent it, even with rules that we add. A variable is therefore not a safe place for a key, even if we remove it from the script's own variables.

nono can send a program's requests through a proxy, and add a key to those that go to one site. It can get the key by running a command. The proxy and the command are outside the sandbox.

## Decision

The user sets up each key once with `exclosure key add`, which records its site, where it goes in a request, and a command that prints it. Exclosure does not keep the key. A project gives only the key's name, in `exclosure.toml`. During `exclosure data download`, nono runs the command and adds the key to each request to that site.

The site and the command are kept on the user's computer, outside the project. If a project could choose the site, a project from someone else could have the key sent anywhere.

The name is not in `config.toml`, because which key a person uses is not a scientific choice.

Agents, `exclosure run`, and `exclosure build` cannot use these keys.

## Consequences

- The script never holds the key. It sees a stand-in, which works only through nono.
- The same script works without a key in a trial, and with one in the real download. It does not mention a key.
- The command can read a file, the Mac's keychain, a password manager, or a secret from agenix. We do not need code for each.
- While a key is in use, nono refuses connections that do not go through its proxy. A script that uses its own way to connect may fail.
- An agent cannot try a source that refuses every request without a key.
- We depend on nono for this protection, so our tests try to steal a key from it.
