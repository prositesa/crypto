import subprocess, sys, os, pathlib
WORK = pathlib.Path(__file__).resolve().parent.parent
PY = WORK.parent.parent.parent.parent / ".venv" / "Scripts" / "python.exe"
REAL = pathlib.Path("C:/Users/NSDAA/CRYPTO/src/trader/adapters/base/transport/ws_transport.py")
FILE = WORK / "src/trader/adapters/base/transport/ws_transport.py"
orig = REAL.read_bytes().decode("utf-8")
env = dict(os.environ, PYTHONPATH=str(WORK / "src"), PYTHONUTF8="1")
M = {
 "abort(): transport abort removed": ("                self._info = CloseInfo(None, CloseInitiator.LOCAL, clean=False)\n        self._abort_transport()\n", "                self._info = CloseInfo(None, CloseInitiator.LOCAL, clean=False)\n"),
 "close(): normal path no abort after handshake": ("                if self._info is None:\n                    self._info = self._info_after_caller_end()\n                self._abort_transport()\n            await self._settle()\n            return self._info\n", "                if self._info is None:\n                    self._info = self._info_after_caller_end()\n            await self._settle()\n            return self._info\n"),
 "aclose: wait_closed loop removed": ("        for session in sessions:\n            await session.wait_closed()\n", "        pass\n"),
 "connect after-open: abort but no wait": ("            session.abort()\n            await session.wait_closed()\n            raise StreamClosedError(\"the transport is closed\")", "            session.abort()\n            raise StreamClosedError(\"the transport is closed\")"),
 "close_timeout from constant 2s not close_ms (equivalent-ish)": ("close_timeout=deadlines.close_ms / MS_PER_S,", "close_timeout=2.0,"),
 "open_timeout ignored (None)": ("open_timeout=deadlines.connect_ms / MS_PER_S,", "open_timeout=None,"),
 "ping_interval default": ("                ping_interval=None,\n", ""),
 "max_queue unbounded": ("max_queue=(MAX_QUEUE_HIGH, MAX_QUEUE_LOW),", "max_queue=None,"),
 "stamp BEFORE recv-return? (utc then mono swapped order)": ("        mono_ns = self._clock.monotonic_ns()\n        utc_ns = self._clock.now_utc_ns()\n", "        utc_ns = self._clock.now_utc_ns()\n        mono_ns = self._clock.monotonic_ns()\n"),
}
for name, (a, b) in M.items():
    if a not in orig:
        print("SKIP", name); continue
    FILE.write_bytes(orig.replace(a, b, 1).encode("utf-8"))
    try:
        r = subprocess.run([str(PY), "-m", "pytest", "tests/contract/stream", "-q", "-p", "no:cacheprovider", "-x", "--no-header", "--ignore=tests/contract/stream/test_adv_cancel_connect.py"], cwd=WORK, env=env, capture_output=True, text=True, timeout=300)
        tail = [l for l in r.stdout.splitlines() if l.startswith("FAILED") or " passed" in l or " failed" in l]
        print(("KILLED  " if r.returncode != 0 else "SURVIVED"), name, "|", [t[:150] for t in tail[:2]])
    finally:
        FILE.write_bytes(orig.encode("utf-8"))
