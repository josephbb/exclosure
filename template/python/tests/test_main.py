"""Test that the stages can be loaded."""

import main


def test_every_stage_can_be_called():
    assert all(callable(stage) for stage in main.STAGES)
