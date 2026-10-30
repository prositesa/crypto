"""TEMPORARY profiling of the SI5 bench write path (removed before the final commit)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
from tests.safebox.gate.test_si5c_system import (  # noqa
    LINUX, pytest, FakeClock, Ledger, Stops, make_gate, LatchGuard, RiskIncreasingRefused, UnstableLatch, VerbHandler, Halt, VenueStop, address, Watched, serve_sbox, Relay, CLOCK, Listener, Devices, COOKIE, WebActs, serve_web, protect, empty_journal, UnreachableVenues, SenderPool, socket, os, threading, resource, request_frame, wait_until, LedgerKind, Venue,
)

SCRIPT = r'''
import cProfile, io, pstats, socket, sqlite3, sys, tempfile, threading, time
from pathlib import Path
sys.setswitchinterval(0.001)
from trader_safebox.gate import bench, conn, relay, server, journal as jmod, admission
from trader_safebox import wire, venues
from trader_safebox.gate.bench import *  # noqa
from trader_safebox.gate.bench import _SignOnly, _Unlimited, _Load, _close, _frame, _read_reply, _percentile

MODE = sys.argv[1]
WRITES = int(sys.argv[2])
NOLOAD = len(sys.argv) > 3 and sys.argv[3] == "noload"
pc = time.perf_counter_ns
marks = {}

def wrap_exit(owner, name, label):
    original = getattr(owner, name)
    def wrapped(*a, **k):
        r = original(*a, **k)
        marks[label] = pc()
        return r
    setattr(owner, name, wrapped)

if MODE == "stages":
    wrap_exit(conn, "_read_body", "G0")
    wrap_exit(conn, "decode_write", "G1")
    wrap_exit(server.GateWrite, "_plan", "G2")
    wrap_exit(server.GateWrite, "_limits", "G3")
    wrap_exit(server.GateWrite, "_journaled_basis", "G4")
    wrap_exit(_SignOnly, "send", "G5")
    wrap_exit(server.GateWrite, "_close", "G6")
    wrap_exit(server.GateWrite, "_handle", "G7")
    wrap_exit(conn, "encode_reply", "G8")
    wrap_exit(admission.AcceptedConnection, "send", "G9")

profile = cProfile.Profile() if MODE == "cprofile" else None
if profile is not None:
    original_serve = bench.serve_sbox
    def serve_sbox(*a, **k):
        handler = original_serve(*a, **k)
        def run(lease):
            profile.enable()
            try:
                handler(lease)
            finally:
                profile.disable()
        return run
    bench.serve_sbox = serve_sbox

class NoLoad:
    documents = 0
    def __init__(self, database): pass
    def __enter__(self): return self
    def __exit__(self, *a): pass

if NOLOAD:
    bench._Load = NoLoad

rows = []
def run(directory):
    the_clock = bench.SystemClock()
    (directory / "journal").mkdir(mode=0o700, exist_ok=True)
    journal = bench.Journal(directory / "journal", boot_id=bench.BENCH_BOOT, clock=the_clock)
    ledger = bench.Ledger(directory / "sbox.db", clock=the_clock)
    state = sqlite3.connect(directory / "sbox.db", isolation_level=None)
    state.execute("PRAGMA journal_mode=WAL")
    state.execute("PRAGMA synchronous=NORMAL")
    state.execute("PRAGMA wal_autocheckpoint=0")
    state.execute("CREATE TABLE IF NOT EXISTS bench_write (n INTEGER NOT NULL)")
    clocks = bench.ExchangeClocks(the_clock, lambda _v: None)
    now_ms = the_clock.now_utc_ns() // 1_000_000
    clocks.add_sample(bench.Venue.BINANCE, server_ms=now_ms,
        sent_utc_ns=the_clock.now_utc_ns() - 1_000_000, received_utc_ns=the_clock.now_utc_ns() + 1_000_000,
        sent_mono_ns=the_clock.monotonic_ns() - 1_000_000, received_mono_ns=the_clock.monotonic_ns() + 1_000_000)
    pipeline = bench.GateWrite(journal=journal, clocks=clocks, weights=bench.WeightBook(), rates=_Unlimited(),
        guard=bench.RiskIncreasingRefused(), dispatcher=_SignOnly(), view=bench.NoView(), events=ledger, clock=the_clock)
    adm = bench.Admission("sbox.sock", peer_auth="uid")
    core_end, gate_end = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    core = next(p for p in adm.policy.peers.values() if p.role == "core")
    lease = adm._reserve(gate_end, core, 1)
    served = threading.Thread(target=bench.serve_sbox(pipeline, bench.Relay(), the_clock), args=(lease,))
    served.start()
    core_end.settimeout(10)
    try:
        for v in bench.Venue:
            venues.table(v)
        bench.settle_heap()
        with bench._Load(directory / "sbox.db") as load:
            for number in range(WRITES):
                frame = _frame(_close(number))
                marks.clear()
                c0 = pc()
                core_end.sendall(frame)
                c1 = pc()
                reply = _read_reply(core_end)
                c2 = pc()
                state.execute("INSERT INTO bench_write (n) VALUES (?)", (number,))
                c3 = pc()
                rows.append((c0, c1, dict(marks), c2, c3))
                if b'"outcome":"SENT"' not in reply:
                    raise RuntimeError("not sent")
    finally:
        core_end.close(); served.join(10); lease.close(); journal.close(); state.close(); ledger.close()

with tempfile.TemporaryDirectory(prefix="sbox-prof-") as folder:
    run(Path(folder))

out = []
totals = [(r[3] - r[0]) / 1e3 for r in rows]
out.append(f"MODE={MODE} noload={NOLOAD} writes={len(rows)} total_us p50={_percentile(totals,0.5):.0f} p90={_percentile(totals,0.9):.0f} p99={_percentile(totals,0.99):.0f} p999={_percentile(totals,0.999):.0f} max={max(totals):.0f} +sqlite p50={_percentile([(r[4]-r[0])/1e3 for r in rows],0.5):.0f} p99={_percentile([(r[4]-r[0])/1e3 for r in rows],0.99):.0f}")
if MODE == "stages":
    names = [("sendall", "C0", "C1"), ("wake", "C1", "G0"), ("decode", "G0", "G1"), ("plan", "G1", "G2"),
             ("limits", "G2", "G3"), ("intent", "G3", "G4"), ("sign", "G4", "G5"), ("close", "G5", "G6"),
             ("outcome", "G6", "G7"), ("encode", "G7", "G8"), ("reply", "G8", "G9"), ("cwake", "G9", "C2"), ("sqlite", "C2", "C3")]
    for label, a, b in names:
        vals = []
        for c0, c1, m, c2, c3 in rows:
            pts = dict(m); pts["C0"] = c0; pts["C1"] = c1; pts["C2"] = c2; pts["C3"] = c3
            if a in pts and b in pts:
                vals.append((pts[b] - pts[a]) / 1e3)
        if vals:
            out.append(f"STAGE {label:8s} p50={_percentile(vals,0.5):7.0f} p90={_percentile(vals,0.9):7.0f} p99={_percentile(vals,0.99):7.0f} max={max(vals):7.0f} us")
if profile is not None:
    for key in ("tottime", "cumulative"):
        s = io.StringIO()
        st = pstats.Stats(profile, stream=s); st.sort_stats(key).print_stats(45)
        for line in s.getvalue().splitlines():
            if line.strip() and ("/" in line or "{" in line) :
                parts = line.split()
                out.append(f"PROF-{key[:3]} " + " ".join(parts[:5]) + " " + line.split(maxsplit=5)[-1].replace("/work/", "").split("site-packages/")[-1][-90:])
print("\n".join(out))
'''


def _run(*args: str) -> str:
    done = subprocess.run(
        [sys.executable, "-I", "-c", SCRIPT, *args],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=900, check=False,
    )
    return done.stdout + done.stderr[-3000:]


def test_profile_stages() -> None:
    text = _run("stages", "3000") + "\n" + _run("stages", "3000", "noload")
    raise AssertionError(text)


def test_profile_cprofile() -> None:
    text = _run("cprofile", "1500", "noload")
    raise AssertionError(text)


@LINUX
def test_flood_without_broker(  # noqa: PLR0915
    tmp_path: Path,
) -> None:
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    stops = Stops(ledger, clock)
    gate = make_gate(
        tmp_path / "j",
        clock=clock,
        guard=LatchGuard(RiskIncreasingRefused(), stops, UnstableLatch(None, clock)),
    )
    verbs: dict[str, VerbHandler] = {"halt": Halt(stops), "venue.stop": VenueStop(stops)}
    sbox_at, web_at = address(), address()
    served = Watched(serve_sbox(gate.pipeline, Relay(), CLOCK, verbs))
    sbox_listener = Listener(
        "sbox.sock", sbox_at, handler=served, events=ledger, clock=CLOCK,
    )  # fmt: skip
    devices = Devices(tmp_path / "sbox.db")
    devices.add(COOKIE, "iphone", clock.now_utc_ns())
    acts = WebActs(stops, UnstableLatch(None, clock), pass_freeze=lambda: None)
    web_listener = Listener(
        "web.sock", web_at, handler=serve_web(acts.handlers(), devices, ledger, CLOCK),
        events=ledger, clock=CLOCK,
    )  # fmt: skip
    proof = protect(empty_journal(tmp_path / "e"), UnreachableVenues())
    sbox_listener.start(proof)
    web_listener.start(proof)
    pool = SenderPool("flood", threads=12, per_host=3, reserved=2)
    holders: list[socket.socket] = []
    try:
        # Core holds its whole quota of 6 connections, each streaming a partial frame.
        for _ in range(6):
            core_end, gate_end = socket.socketpair()
            policy = sbox_listener._admission.policy.peers[1001]
            lease = sbox_listener._admission._reserve(gate_end, policy, os.getpid())
            sbox_listener._spawn(lease)
            core_end.sendall(b"\x00\x00")
            holders.append(core_end)
        threads_before = threading.active_count()
        fds_before = len(list(Path("/proc/self/fd").iterdir()))
        rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        stop_flood = threading.Event()
        peaks = {"connections": 0, "threads": 0}

        def flood() -> None:
            for _ in range(2_000):
                client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                try:
                    client.connect(sbox_at)
                    client.sendall(b"\x00\x00\x00\x10")
                except OSError:
                    pass
                finally:
                    client.close()
                peaks["connections"] = max(peaks["connections"], sbox_listener.connection_count)
                peaks["threads"] = max(peaks["threads"], threading.active_count())
            stop_flood.set()

        flooder = threading.Thread(target=flood)
        flooder.start()
        halt_frame = request_frame("halt", {})
        stop_frame = request_frame("venue.stop", {"args": {"v": "OKX"}, "cookie": COOKIE})
        web_halt = request_frame("halt", {"args": {}, "cookie": COOKIE})
        portal_end, portal_gate = socket.socketpair()
        portal_lease = sbox_listener._admission._reserve(
            portal_gate, sbox_listener._admission.policy.peers[1002], os.getpid()
        )
        sbox_listener._spawn(portal_lease)
        web_end, web_gate = socket.socketpair()
        web_lease = web_listener._admission._reserve(
            web_gate, web_listener._admission.policy.peers[1012], os.getpid()
        )
        web_listener._spawn(web_lease)
        portal_end.sendall(halt_frame)
        web_end.sendall(stop_frame + web_halt)
        got = wait_until(lambda: len(ledger.rows(LedgerKind.HALT)) == 2, 20)
        portal_end.close()
        web_end.close()
        assert got
        backstop = pool.run("fapi.binance.com", protect=True, work=lambda: "left")
        assert backstop == "left"  # a backstop write still leaves during the flood
        flooder.join(120)
        assert stop_flood.is_set()
        assert peaks["connections"] <= 12  # sbox.sock's total quota
        assert peaks["threads"] <= threads_before + 16
        assert len(list(Path("/proc/self/fd").iterdir())) <= fds_before + 16
        rss_after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        assert rss_after - rss_before < 64 * 1024  # KiB: bounded, nothing kept per connection
        actors = sorted(str(fields["actor"]) for _, fields in ledger.rows(LedgerKind.HALT))
        assert actors == ["HUMAN", "HUMAN_SAFEBOX"]
        assert stops.switch(Venue.OKX).value == "STOPPED"
        # Not one flood connection was ever served: only core's six and the portal's halt.
        assert sorted(served.roles) == ["core"] * 6 + ["portal"]
        assert sbox_listener.refusals._windows[os.getuid()][1] > 0  # recorded at accept
    finally:
        for holder in holders:
            holder.close()
        pool.stop()
        sbox_listener.stop()
        web_listener.stop()
        devices.close()
        ledger.close()


