"""Test-owned deterministic clock, independent of Core and of credential state."""


class ManualClock:
    def __init__(self, start_utc_ns: int, start_monotonic_ns: int = 0) -> None:
        """Create a clock showing ``start_utc_ns`` and the monotonic reading given."""
        self._utc_ns = start_utc_ns
        self._monotonic_ns = start_monotonic_ns

    def now_utc_ns(self) -> int:
        """The manually controlled UTC time in nanoseconds."""
        return self._utc_ns

    def monotonic_ns(self) -> int:
        """The manually controlled monotonic reading."""
        return self._monotonic_ns

    def advance_ns(self, delta_ns: int) -> None:
        """Move both readings forward by ``delta_ns`` nanoseconds.

        Raises:
            ValueError: ``delta_ns`` is negative (monotonic readings never go backwards).
        """
        if delta_ns < 0:
            raise ValueError("a clock cannot be advanced by a negative amount")
        self._utc_ns += delta_ns
        self._monotonic_ns += delta_ns

    def step_utc_ns(self, delta_ns: int) -> None:
        """Jump the wall clock by ``delta_ns`` (either sign); the monotonic reading is untouched.

        This is what an operator fixing the Windows Time service, or a bad NTP step, does to a
        real host: ``now_utc_ns`` jumps, ``monotonic_ns`` does not. It exists so that tests and
        ``SimExchange`` (EXECUTION 11, fault "clock jump") can reproduce it deterministically.
        """
        self._utc_ns += delta_ns
