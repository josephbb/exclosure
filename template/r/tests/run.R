# Run every test. Run from the project folder:
#
#     Rscript tests/run.R

source("src/main.R")
testthat::test_dir("tests", env = globalenv(), stop_on_failure = TRUE)
