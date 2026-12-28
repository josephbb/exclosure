# Test that the stages can be loaded.

testthat::test_that("every stage is a named function", {
  testthat::expect_true(all(vapply(STAGES, is.function, logical(1))))
  testthat::expect_equal(length(names(STAGES)), length(STAGES))
})
