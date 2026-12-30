# Add a package

Use this guide if your code needs a package that the project doesn't have. An agent can try a package during a session, but only you can add it to the project.

1. End the agent's session.
2. In the project's folder, add the package.

   In a Python project:

   ```bash
   uv add NAME
   ```

   In an R project:

   ```bash
   Rscript -e 'renv::install("NAME", lock = TRUE)'
   ```

   This runs with your own permissions, not in the sandbox. Check the name first, because an agent can suggest a package that doesn't exist, or one with a similar name.

   Some packages aren't ready to install, and have to run their own code first. [Decide whether to allow that](#if-a-package-has-to-run-its-own-code).

3. Commit the change:

   ```bash
   git commit -am "Add NAME"
   ```

4. Start a new session. It has the package from the beginning.

The next time you run `exclosure build`, the list of packages is part of what you approve.

## If a package has to run its own code

When you add a package, its code would run on your computer, outside the sandbox. There it could read, change, or send any of your files. In a build or an agent's session, the same code runs in the sandbox.

**In a Python project,** uv refuses such a package, with a message that mentions `no-build`. Look for another package first. If you need this one, and trust the people who made it:

1. Remove the line `no-build = true` from `pyproject.toml`.
2. Add the package again.

From then on, uv accepts any such package in this project.

**In an R project,** nothing refuses it for you:

- **On Linux,** every package from CRAN runs its own code when you add it.
- **On a Mac,** most packages are ready to install. To refuse the others, add the package with this command instead:

  ```bash
  Rscript -e 'options(pkgType = "binary"); renv::install("NAME", lock = TRUE)'
  ```
