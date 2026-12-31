# Troubleshooting

This page covers problems with your passphrase and your signing key. If uv refuses a package because of `no-build`, see [Add a package](add-a-package.md#if-uv-refuses-a-package-because-of-no-build). For any other problem, do what the `Next step` line below the message says. If that doesn't help, [report the problem](https://github.com/josephbb/exclosure/issues).

The commands on this page use the first key that Exclosure makes, `~/.ssh/exclosure_ed25519`. If yours has another name, use that one. To see it, run `exclosure setup`, and look for the line `Signing key`.

## You forgot your passphrase

Nobody can recover or reset a passphrase, and neither can Exclosure. So first make sure that it's really gone:

- Look in your password manager, and anywhere else that you might have saved it.
- Test a guess. This changes nothing, so you can try as often as you like:

  ```bash
  ssh-keygen -y -f ~/.ssh/exclosure_ed25519
  ```

  If the guess is right, you see a line that starts with `ssh-ed25519`.

If you can't find it, you need a new passphrase, and that means a new key.

::: {.callout-important title="Read this before you make a new key"}
A new key makes you a new signer. Nothing shows that the old key and the new one belong to the same person.

- **You start again in every project.** You seal the data, approve the code, and build the results again.
- **The new signature proves less.** It shows that the data haven't changed since you sealed them *again*, not since you first got them.
- **Your colleagues need your new public key.** With the old one, their checks of your new work fail.

From then on, Exclosure refuses to seal data or approve code in your old projects. You can still check them.
:::

### 1. Check each project

This needs no passphrase:

```bash
cd ~/Projects/plants
exclosure verify
exclosure data list
```

If no check failed, the data are still the ones that you sealed. If one failed, find out why before you go on, because your new signature would cover the change too.

The list shows the source, date, and license of each file. You need them in step 3. Commit any work that you haven't committed yet.

### 2. Make a new key

```bash
exclosure setup --new-key
```

Exclosure shows the same warning, and continues only if you answer `yes`. Then choose a new passphrase, and [save it](../tutorials/set-up-your-computer.md#save-your-passphrase) right away. Exclosure asks for it once more, to check that you have the right one.

At the end, you see the name of your new key, such as `exclosure_ed25519_2`. Back up that file, and the one that ends in `.pub`.

Your old key stays where it is. If you remember its passphrase later, go back to it with `exclosure setup --key ~/.ssh/exclosure_ed25519`.

### 3. Seal the data again, in a copy

Make a copy of the project without its old approvals, and take out the old records:

```bash
git clone --no-tags ~/Projects/plants ~/Projects/plants-new
cd ~/Projects/plants-new
git rm -r records
```

The original project stays as it was, with the records that you signed with your old key.

Seal the data from the original project. If files came from different sources, add each group with its own command:

```bash
exclosure data add ~/Projects/plants/data/raw/*
```

Give the same source, date, and license as before. In the source, also say that you sealed the data again, and why.

### 4. Approve the code and build the results

```bash
git add .
git commit -m "Seal the data again with a new key"
exclosure build
```

Compare the new results with the earlier ones:

```bash
git diff --stat results
```

If nothing appears, they are the same. Then commit:

```bash
git add .
git commit -m "Build the results again"
```

Before an agent can work in the copy, [sign `AGENTS.md`](sign-on-this-computer.md) for it.

### 5. Tell the people who check your work

- Push the copy to a new repository, and leave the old one as it is. Its records still pass their checks with your old public key.
- Send your colleagues the new `records/signer.pub`, the same way that you sent the first one. Tell them why it changed.

## You want to change your passphrase

If you still know the old one, you keep your key, and you don't have to seal anything again:

```bash
ssh-keygen -p -f ~/.ssh/exclosure_ed25519
```

Then save the new passphrase, and replace your backup of the key. The old backup still opens with the old passphrase.

## You have a new computer, or you lost the key

Copy both files from your backup, `exclosure_ed25519` and `exclosure_ed25519.pub`, to `~/.ssh/`. Then make the key private, and run the setup:

```bash
chmod 600 ~/.ssh/exclosure_ed25519
exclosure setup
```

If you have no backup, the key is gone, even if you know the passphrase. Follow [the steps for a forgotten passphrase](#you-forgot-your-passphrase), except for the test of a guess.

## Someone else may know your passphrase

The passphrase is of no use without the key file. If the other person or program can't have copied that file, [change the passphrase](#you-want-to-change-your-passphrase). If they might have, or if you aren't sure, make a new key with [the steps for a forgotten passphrase](#you-forgot-your-passphrase).
