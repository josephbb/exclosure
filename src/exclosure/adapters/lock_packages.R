# Write renv.lock, which lists a project's packages. This installs none of them.
#
#     Rscript --vanilla lock_packages.R CRAN OTHER_CRAN PACKAGE ...
#
# In a new project, this also sets up renv. If there is a renv.lock, this adds the packages to it. The ones
# that it already lists keep their versions, unless a new package needs a newer one.
#
# The lockfile names the first address. The second is used here if the first is broken.

arguments <- commandArgs(trailingOnly = TRUE)
repositories <- c(CRAN = arguments[1])
wanted <- arguments[-(1:2)]
for (address in arguments[1:2]) {
  options(repos = c(CRAN = address))
  available <- available.packages()
  if (nrow(available) > 0) break
}

# Use a temporary copy of renv, and leave the user's own files as they are.
temporary <- tempfile("renv-")
dir.create(temporary)
Sys.setenv(RENV_PATHS_ROOT = file.path(temporary, "root"), RENV_CONFIG_CACHE_ENABLED = "FALSE")
install.packages("renv", lib = temporary, quiet = TRUE)
library(renv, lib.loc = temporary, warn.conflicts = FALSE)

is_new <- !file.exists("renv.lock")
if (is_new) {
  # "all" records every package that the user installs, so none is left out by mistake.
  invisible(capture.output(
    scaffold(".", repos = repositories, settings = list(snapshot.type = "all")),
    type = "output"
  ))
  lockfile <- structure(
    list(R = list(Version = as.character(getRversion()), Repositories = repositories), Packages = list()),
    class = "renv_lockfile"
  )
} else {
  lockfile <- lockfile_read("renv.lock")
}

kinds <- c("Depends", "Imports", "LinkingTo")
basic <- c("R", rownames(installed.packages(priority = "base")))

describe <- function(name) {
  record <- list(
    Package = name, Version = available[[name, "Version"]],
    Source = "Repository", Repository = "CRAN"
  )
  for (kind in kinds) {
    entries <- available[[name, kind]]
    # CRAN's list breaks long entries over several lines.
    entries <- gsub("[[:space:]]+", " ", entries)
    if (!is.na(entries)) record[[kind]] <- as.list(trimws(strsplit(entries, ",")[[1]]))
  }
  record
}

# Return whether the lockfile has what an entry such as "rlang (>= 1.1.0)" asks for.
is_locked <- function(entry) {
  parts <- regmatches(entry, regexec("^([[:alnum:].]+)( ?\\((.*)\\))?$", entry))[[1]]
  record <- lockfile$Packages[[parts[2]]]
  if (is.null(record)) return(FALSE)
  if (parts[4] == "") return(TRUE)
  # CRAN has only the newest version of each package. That is the one to try if another condition applies.
  grepl("^>= ?", parts[4]) && package_version(record$Version) >= sub("^>= ?", "", parts[4])
}

missing <- character()
changed <- FALSE
while (length(wanted) > 0) {
  entry <- wanted[1]
  wanted <- wanted[-1]
  name <- sub(" ?\\(.*", "", entry)
  if (name %in% c(basic, missing) || is_locked(entry)) next
  if (!name %in% rownames(available)) {
    missing <- c(missing, name)
    next
  }
  record <- describe(name)
  if (identical(lockfile$Packages[[name]]$Version, record$Version)) next
  lockfile$Packages[[name]] <- record
  changed <- TRUE
  wanted <- c(wanted, unlist(record[kinds], use.names = FALSE))
}
if (length(missing) > 0) {
  stop("CRAN has no package named ", paste(sort(missing), collapse = ", "), ", or none that works with R ",
       getRversion(), call. = FALSE)
}

if (is_new || changed) invisible(lockfile_write(lockfile, "renv.lock"))

# Each computer installs its own copies, so the project does not need this one.
if (is_new) unlink(file.path("renv", "library"), recursive = TRUE)
