"""Original recorder coordinates shared with the bounded archive reader."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RecordedGap:
    """Recorder-host UTC interval, without an invented exchange-clock conversion."""

    from_ns: int
    to_ns: int | None
    received_ns: int
    connection: str | None
    symbols: tuple[str, ...]
    stopped_ns: int | None


