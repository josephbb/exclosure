# Add a package

Use this guide if your code needs a package that the project doesn't have. An agent can try a package during a session, but only you can add it to the project.

1. In the project's folder, add the package:

   ```bash
   exclosure package add NAME
   ```

   Exclosure chooses the versions in the sandbox, and shows what it would add. It installs nothing.

2. Follow the link that it shows, to check that this is the package you mean. An agent can suggest a package that doesn't exist, or one whose name is almost the same as a well-known one.
3. To add the package, answer `yes`.
4. Commit the change:

   ```bash
   git commit -am "Add NAME"
   ```

5. If an agent is running, end its session, and start a new one. It has the package from the beginning.

The next time you run `exclosure build`, the list of packages is part of what you approve.

The project's other packages keep their versions, unless the new one needs a newer version of them. In a Python project, you can say which versions you want, in quotation marks:

```bash
exclosure package add 'numpy>=2'
```

## If only a pre-release is available

A pre-release, such as a beta, is a version that its authors haven't finished. A new Python project gets one only if you ask for it. If a package has nothing else, uv says `Pre-releases are available`. Ignore the option that uv suggests. Instead, add the number that it names:

```bash
exclosure package add 'NAME==1.0b1'
```

## If a package has to run its own code

Some Python packages aren't ready to install. They have to run their own code first, and Exclosure asks you before it lets them.

If you agree, the code runs only in the sandbox. There it can't reach your files, but it can use the network. Look for another package first. Answer `yes` only if you trust the people who made this one.

R packages don't have to run their code when you add them. When a build or an agent's session installs a package, any code runs in the sandbox.

## Use the packages outside the sandbox

`exclosure run`, `exclosure build`, and agents' sessions install the packages in the sandbox. To use them in RStudio, a notebook, or your own terminal too, install them yourself.

In a Python project:

```bash
uv sync
```

In an R project:

```bash
Rscript -e 'renv::restore()'
```

**This runs with your own permissions.** Code from a package could then read, change, or send any of your files. In an R project, installing can already run such code: on Linux for every package, and on a Mac for those that aren't ready to install.

### If uv refuses a package because of no-build

The package has to run its own code first, and the project's settings don't let it do that outside the sandbox. If you trust the people who made it, remove the line `no-build = true` from `pyproject.toml`. From then on, uv runs the code of any such package in this project with your permissions.

## Add an older version of an R package

`exclosure package add` takes the newest version from CRAN. For an older one, use this command:

```bash
Rscript -e 'renv::install("NAME@VERSION", lock = TRUE)'
```

**This installs the package with your own permissions, not in the sandbox.** An older version usually has to run its own code first. Use this command only if you trust the people who made the package.
