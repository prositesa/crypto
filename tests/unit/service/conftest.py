"""Isolated recovery diagnostic fixture registration; never merge."""

from tests.unit.service.p5_recovery_join_probe import (
    p5_recovery_join_probe as p5_recovery_join_probe,  # noqa: PLC0414 -- pytest fixture registration
)
