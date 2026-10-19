from pathlib import Path
import hashlib
import ast

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
PIN = "11fcb86edca074988715b1220c178aac3abe9f1ad88d878cbeb4aa7d50a5001a"
raw = (ROOT / ".cache/recorder/xv_tops.py").read_bytes()
assert hashlib.sha256(raw).hexdigest() == PIN
baseline = HERE / "baseline-xv_tops.py"
if baseline.exists():
    assert baseline.read_bytes() == raw
else:
    baseline.write_bytes(raw)
source = raw.decode()


def replace_once(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


replace_once("class Sink:\n", (HERE / "observations_fragment.py").read_text() + "\n\nclass Sink:\n")
replace_once("class WorkerSink(Sink):", (HERE / "sink_fragment.py").read_text() + "class WorkerSink(Sink):")
replace_once('    backoff = RECONNECT_FIRST_S\n    while not stop.is_set():',
             '    backoff = RECONNECT_FIRST_S\n    observations = getattr(sink, "observations", None)\n'
             '    connect_options = dict(WS_OPTIONS)\n'
             '    if venue == "binance" and observations is not None:\n'
             '        connect_options["create_connection"] = observed_binance_connection(observations)\n'
             '    while not stop.is_set():')
replace_once('async with websockets.connect(feed.url, **WS_OPTIONS) as ws:',
             'async with websockets.connect(feed.url, **connect_options) as ws:')
replace_once('    complained = -1e9\n    while not stop.is_set():\n        try:\n            sink.flush(now_ns())',
             '    complained = -1e9\n    observations = getattr(sink, "observations", None)\n'
             '    while not stop.is_set():\n        try:\n'
             '            at_ns = now_ns()\n'
             '            started = _observation_begin(observations) if observations is not None else None\n'
             '            failed = False\n'
             '            try:\n                sink.flush(at_ns)\n'
             '            except BaseException:\n                failed = True\n                raise\n'
             '            finally:\n                if observations is not None:\n'
             '                    _observation_finish(observations, "flusher", started, failed)')
replace_once('    LAG_FRAMES[venue] = 0\n    while not stop.is_set():',
             '    LAG_FRAMES[venue] = 0\n    observations = getattr(sink, "observations", None)\n'
             '    while not stop.is_set():')
replace_once('            used = cpu_seconds()\n            symbols =',
             '            used = cpu_seconds()\n'
             '            diagnostic = _observation_snapshot(observations) if observations is not None else None\n'
             '            symbols =')
replace_once('            try:\n                sink.lag(row)',
             '            if diagnostic is not None:\n                row["diag_v1"] = diagnostic\n'
             '            try:\n                sink.lag(row)')
replace_once('    sink = WorkerSink(files, worker, guard=guard) if worker is not None else Sink(files, guard=guard)',
             '    sink = (WorkerSink(files, worker, guard=guard) if worker is not None else\n'
             '            ObservedBinanceSink(files, BinanceObservations(), guard=guard) if venue == "binance" else\n'
             '            Sink(files, guard=guard))')
anchor='        check("a venue with no top row in 10 minutes gets a gap row why silent", silent_check)'
check='''

        def observations_check():
            clock = [0]
            observed = BinanceObservations(clock_ns=lambda: clock[0])
            files = _SelftestFiles()
            sink = ObservedBinanceSink(files, observed)
            sink.top("binance", "BTCUSDT", ("1", "2", "1", "1"), None, ns0)
            sink.top("binance", "BTCUSDT", ("1", "2", "1", "1"), None, ns0 + 1)
            observed.record("callback", 0, 20_000_000, False, 65537)
            clock[0] = 30_000_000
            first = observed.take()
            sink.top("binance", "BTCUSDT", ("1", "2", "1", "1"), None, ns0 + 2)
            clock[0] = 40_000_000
            second = observed.take()
            return (first["valid"] and second["valid"] and len(first["receivedtops"]) == 13
                    and first["receivedtops"]["BTCUSDT"] == 2 and second["receivedtops"]["BTCUSDT"] == 1
                    and first["callback"]["bytes_max"] == 65537 and first["callback"]["wall_ns_max"] == 20_000_000
                    and first["callback"]["bytes_hist_counts"] == [0, 0, 0, 1, 0]
                    and second["callback"]["calls"] == 0 and len(files.lines) == 1)

        check("Binance bounded observations preserve receivedtops and two independent windows", observations_check)
'''
replace_once(anchor, anchor + check)
ast.parse(source)
out = HERE / "xv_tops.py"
out.write_text(source, encoding="utf-8", newline="\n")
print(hashlib.sha256(out.read_bytes()).hexdigest())
