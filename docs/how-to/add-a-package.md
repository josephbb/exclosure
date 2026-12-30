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

3. Commit the change:

   ```bash
   git commit -am "Add NAME"
   ```

4. Start a new session. It has the package from the beginning.

The next time you run `exclosure build`, the list of packages is part of what you approve.
