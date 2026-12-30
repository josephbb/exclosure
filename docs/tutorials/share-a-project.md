# Lesson 6: Share it {.human-tested}

Someone who gets your result has to trust that it belongs with your data and your code. In this lesson, you share the project, and then you play the colleague who receives it. You check the data, the signature, and the result itself. You don't need a model or an account.

You need the project from [Lesson 4](swap-a-file.md). If you don't have it, [catch up](catch-up.md).

```bash
cd ~/Projects/plants
```

## 1. Share the project

Normally, you push to a server such as [GitHub](keep-a-copy.md). Here, a folder on your own computer stands in for one:

```bash
git init --bare ~/shared.git
git remote add origin ~/shared.git
git push origin HEAD --tags
```

The last part, `--tags`, sends your signed approvals. Git doesn't push them unless you ask.

## 2. Play the colleague

Get a copy of the project, as your colleague would, and check it:

```bash
git clone ~/shared.git ~/Projects/plants-copy
cd ~/Projects/plants-copy
exclosure verify
```

```text
FAILED       RAW-2  Sealed but missing: data/raw/more-plants.csv, data/raw/plants.csv.
```

Everything else passes, but the data aren't there. Git leaves them out, because raw data are often large, or not yours to publish. You share them another way, such as through a data archive. Suppose that your colleague has downloaded them:

```bash
mkdir -p data/raw
cp ~/plants.csv ~/more-plants.csv data/raw/
exclosure verify
```

The last line says `No check failed.` These are the same files that you sealed. If one digit were different, the check would fail, as you saw in Lesson 2.

Look for lines marked `not checked` too. A colleague who gets a zip without Git history can still check whether the sealed data match the build record. To check the approval and compare the code with the build's commit, they need the Git history and approval tags.

## 3. Check who signed it

One question is left. Anyone could change the data, and seal them again with a key of their own. To rule that out, your colleague needs your public key from you, and not from the project. You could send it by email, or put it on your website:

```bash
cp ~/Projects/plants/records/signer.pub ~/author.pub
```

A public key isn't a secret. Your colleague gives it to the check:

```bash
exclosure verify --trusted-key ~/author.pub
```

The line with `SIG-3` names you as the signer, and says that the key was checked.

To see what a forgery looks like, make a stranger's key, and compare the project with that one:

```bash
ssh-keygen -q -t ed25519 -N "" -f ~/stranger
exclosure verify --trusted-key ~/stranger.pub
```

```text
FAILED       SIG-1  Manifest 0001.json was changed, or this key did not sign it.
```

The check fails, because the person who signed isn't the person whose key you have.

## 4. Run the code again

The signatures on the data manifests and the approval cover those records. A match between the result and the build record alone cannot tell you who made the result. Look for a separate build signature before attributing it to a signer. Your colleague can run the code to see whether it gives the same result.

```bash
exclosure run
diff results/mean_height.txt scratch/results/mean_height.txt && echo "The results are the same."
```

`exclosure run` lets the code write only to `scratch/`, so your colleague can try it without giving it access to other files.

## 5. Let an agent work on the copy

Suppose that your colleague wants an agent to explain the code. Try a command as an agent:

```bash
exclosure sandbox -- cat src/main.py
```

```text
[AGT-21] The agent did not start, because you have not signed this version of AGENTS.md.
```

`AGENTS.md` tells agents what to do, and this one came from someone else. Your colleague reads it first, then signs it for their own computer. Answer `yes`:

```bash
exclosure sign
```

After that, agents can start in the copy. You also use this command if you change `AGENTS.md` in a project of your own.

## What you've seen

- `exclosure verify` tells a colleague whether the data, the code, and the result belong together.
- A public key from another place lets your colleague check who signed the manifests and the approval.
- Instructions for agents from someone else don't take effect until you've signed them.

Only you can approve and build this project, because an approval is tied to your key.

You've finished the lessons. You can delete `~/Projects/plants`, `~/Projects/plants-copy`, `~/shared.git`, `~/plants.csv`, `~/more-plants.csv`, `~/more-plants-old.csv`, `~/author.pub`, `~/stranger`, and `~/stranger.pub`.

## Start on your own work

Create a project without the options that you used in Lesson 1, and Exclosure asks what kind of project it is:

```bash
exclosure new ~/Projects/my-project
```

There are [templates](../templates/index.qmd) for Python and R, for simulations, and for data from an API. For complete studies with real data, see the [examples](../examples/index.qmd).

To learn about one more feature at a time, such as limits on the network, pick a tutorial from [Go further](index.md#go-further).
