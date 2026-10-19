# Fixed-size, per-process diagnostic counters. They observe the existing Binance
# path; no payload, transport setting, sampler threshold or durability rule changes.
OBS_BYTE_EDGES = (4096, 16384, 65536, 262144)
OBS_WALL_NS_EDGES = (100_000, 250_000, 500_000, 1_000_000, 2_000_000, 5_000_000,
                     10_000_000, 20_000_000, 50_000_000, 100_000_000)


def _observation_bucket(counts: list[int], edges: tuple[int, ...], value: int) -> None:
    for index, edge in enumerate(edges):
        if value <= edge:
            counts[index] += 1
            return
    counts[-1] += 1


class _ObservationCalls:
    def __init__(self, callback: bool) -> None:
        self.callback = callback
        self.wall_hist = [0] * (len(OBS_WALL_NS_EDGES) + 1)
        self.byte_hist = [0] * (len(OBS_BYTE_EDGES) + 1)
        self.reset()

    def reset(self) -> None:
        self.calls = self.errors = self.wall_ns_sum = self.wall_ns_max = 0
        self.bytes_sum = self.bytes_max = self.response_absent_at_entry_calls = 0
        self.slowest_start_ns = self.slowest_end_ns = None
        self.slowest_bytes = 0
        self.slowest_error = False
        self.wall_hist[:] = [0] * len(self.wall_hist)
        self.byte_hist[:] = [0] * len(self.byte_hist)

    def record(self, started: int | None, ended: int | None, failed: bool,
               size: int = 0, response_absent: bool = False) -> bool:
        self.calls += 1
        self.errors += int(failed)
        if self.callback:
            self.bytes_sum += size
            self.bytes_max = max(self.bytes_max, size)
            self.response_absent_at_entry_calls += int(response_absent)
            _observation_bucket(self.byte_hist, OBS_BYTE_EDGES, size)
        if type(started) is not int or type(ended) is not int or ended < started:
            return False
        duration = ended - started
        self.wall_ns_sum += duration
        _observation_bucket(self.wall_hist, OBS_WALL_NS_EDGES, duration)
        if self.slowest_start_ns is None or duration > self.wall_ns_max:
            self.wall_ns_max = duration
            self.slowest_start_ns, self.slowest_end_ns = started, ended
            self.slowest_bytes, self.slowest_error = size, failed
        return True

    def snapshot(self) -> dict:
        row = {"calls": self.calls, "errors": self.errors, "wall_ns_sum": self.wall_ns_sum,
               "wall_ns_max": self.wall_ns_max, "wall_ns_hist_counts": list(self.wall_hist),
               "slowest": {"start_mono_ns": self.slowest_start_ns, "end_mono_ns": self.slowest_end_ns}}
        if self.callback:
            row.update(bytes_sum=self.bytes_sum, bytes_max=self.bytes_max,
                       response_absent_at_entry_calls=self.response_absent_at_entry_calls,
                       bytes_hist_counts=list(self.byte_hist))
            row["slowest"]["bytes"] = self.slowest_bytes
        else:
            row["slowest"]["error"] = self.slowest_error
        return row


class BinanceObservations:
    """Fixed known-symbol/call histograms; all calls run on the event-loop thread.

    Counts mean received Sink.top calls before conflation, not network frames.
    Callback times start after asyncio TLS work. Flusher times cover the whole
    existing flush call, not an isolated fsync syscall. These aggregates omit
    decode/feed/Sink serialization and diagnostic JSON/write costs.
    """
    def __init__(self, clock_ns=time.perf_counter_ns) -> None:
        self.clock_ns = clock_ns
        self.callback = _ObservationCalls(True)
        self.flusher = _ObservationCalls(False)
        self.receivedtops = {row["binance"]: 0 for row in NAME_TABLE.values()}
        self.unexpected_top_symbol_calls = 0
        self.diag_errors = 0
        self.window_index = 0
        self.window_start_ns = _observation_begin(self)

    def fault(self) -> None:
        self.diag_errors += 1

    def record(self, kind: str, started: int | None, ended: int | None, failed: bool,
               size: int = 0, response_absent: bool = False) -> None:
        target = self.callback if kind == "callback" else self.flusher
        if not target.record(started, ended, failed, size, response_absent):
            self.fault()

    def top(self, symbol: str) -> None:
        if symbol in self.receivedtops:
            self.receivedtops[symbol] += 1
        else:
            self.unexpected_top_symbol_calls += 1

    def take(self) -> dict:
        ended = _observation_begin(self)
        if (type(self.window_start_ns) is not int or type(ended) is not int
                or ended < self.window_start_ns):
            self.fault()
        row = {"version": 1, "window_index": self.window_index,
               "window_start_mono_ns": self.window_start_ns, "window_end_mono_ns": ended,
               "first_window_includes_initialization_prefix": self.window_index == 0,
               "valid": self.diag_errors == 0, "diag_errors": self.diag_errors,
               "bytes_hist_upper_edges": list(OBS_BYTE_EDGES), "wall_ns_hist_upper_edges": list(OBS_WALL_NS_EDGES),
               "callback": self.callback.snapshot(), "flusher": self.flusher.snapshot(),
               "receivedtops": dict(self.receivedtops), "unexpected_top_symbol_calls": self.unexpected_top_symbol_calls}
        # Keep the object, category objects, histograms and symbol mapping alive.
        # A receiver holding any of those references must see the next window.
        self.callback.reset()
        self.flusher.reset()
        for symbol in self.receivedtops:
            self.receivedtops[symbol] = 0
        self.unexpected_top_symbol_calls = self.diag_errors = 0
        self.window_index += 1
        self.window_start_ns = ended
        return row


def _observation_begin(observations: BinanceObservations) -> int | None:
    try:
        value = observations.clock_ns()
        if type(value) is not int:
            raise TypeError("observation clock must return integer nanoseconds")
        return value
    except Exception:
        observations.fault()
        return None


def _observation_finish(observations: BinanceObservations, kind: str, started: int | None,
                        failed: bool, data: bytes | None = None, response_absent: bool = False) -> None:
    try:
        ended = observations.clock_ns()
        observations.record(kind, started, ended, failed, len(data) if data is not None else 0, response_absent)
    except Exception:
        observations.fault()


def _observation_snapshot(observations: BinanceObservations) -> dict:
    try:
        return observations.take()
    except Exception:
        observations.fault()
        # Never emit fabricated zero/accepted measurements after an observer fault.
        return {"version": 1, "valid": False, "diag_errors": observations.diag_errors,
                "window_index": observations.window_index, "snapshot_failed": True}


def observed_binance_connection(observations: BinanceObservations):
    """17.2's supported create_connection class hook; pure replay imports stay offline."""
    from websockets.asyncio.client import ClientConnection

    class ObservedBinanceConnection(ClientConnection):
        def data_received(self, data: bytes) -> None:
            started = _observation_begin(observations)
            failed = False
            response_absent = self.response is None
            try:
                return super().data_received(data)
            except BaseException:
                failed = True
                raise
            finally:
                _observation_finish(observations, "callback", started, failed, data, response_absent)

    return ObservedBinanceConnection
