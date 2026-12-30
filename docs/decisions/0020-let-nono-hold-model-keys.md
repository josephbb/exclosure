# 20. Let nono hold the keys of agents' models

**Status:** Accepted

## Context

An agent needs its model's API key only to send requests, but until now it could read the key. `exclosure setup` copied the user's OpenCode settings into the agent's folder, with any keys in them. Keys in an environment file, and every shell variable whose name ended in `_API_KEY`, went into the agent's own variables. An agent that reads a stranger's files or web pages could be tricked into sending a key elsewhere.

nono can already add a key to requests from outside the sandbox. [Decision 18](0018-let-nono-add-api-keys.md) uses this for downloads.

We tested whether it also suits a model. On nono 0.68.0 and 0.84.0, it passed on answers that arrived in pieces, requests of 12 MB, and silences of more than 10 minutes. curl, Git, uv, Python, R, and a web server on the same computer still worked in the sandbox.

## Decision

nono holds the model's key for the whole session. The key stays in the user's own OpenCode settings, or in the environment file, which agents cannot read. nono gets it by running a command of ours outside the sandbox. OpenCode receives a local address and a stand-in for the key.

The agent's copy of the settings has no keys. Exclosure takes out any that an earlier version copied, before each session starts.

Exclosure no longer passes on keys from shell variables. On macOS, an agent can read those whatever we do.

The sandbox writes the agent's copy of the settings. An agent can leave a link in its folder that leads to one of the user's files, and a program outside the sandbox would follow it.

## Consequences

- An agent can still use its model as much as it likes, but it cannot take the key away.
- During such a session, every connection goes through nono's proxy. A program that ignores the proxy settings cannot connect.
- nono sends a key only to an `https` address, or to this computer. A model on another computer that uses plain `http` does not work with a key.
- Exclosure knows the addresses of OpenAI, Anthropic, and Google. Any other provider needs a `baseURL` in OpenCode's settings.
- A sign-in, such as with a ChatGPT account, is not covered. OpenCode renews it during the session, so it must be able to read and change it.
- This works only on macOS. On Linux, nono cannot allow the local ports that OpenCode needs. Exclosure leaves the key out there, and says so.
