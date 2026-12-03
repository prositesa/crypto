"""Original immutable channel allocations for the injected BACKTEST owner."""

from dataclasses import dataclass

from trader_domain.lab_vocab import INT64_MAX


@dataclass(frozen=True, slots=True)
class ChannelBudget:
    control_max_bytes: int
    max_stderr_bytes: int
    cleanup_deadline_ns: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or not 0 < value <= INT64_MAX
            for value in (
                self.control_max_bytes,
                self.max_stderr_bytes,
                self.cleanup_deadline_ns,
            )
        ):
            raise ValueError("original channel allocations and absolute cleanup deadline required")
