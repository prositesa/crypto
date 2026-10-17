import subprocess, sys, os, pathlib
WORK = pathlib.Path(__file__).resolve().parent.parent
PY = WORK.parent.parent.parent.parent / ".venv" / "Scripts" / "python.exe"
FILE = WORK / "src/trader/adapters/base/transport/ws_transport.py"
orig = FILE.read_text(encoding="utf-8")
env = dict(os.environ, PYTHONPATH=str(WORK / "src"), PYTHONUTF8="1")

MUTANTS = {
 "recv-then-await-sleep0 (message lost on cancel)": ("        mono_ns = self._clock.monotonic_ns()\n", "        await asyncio.sleep(0)\n        mono_ns = self._clock.monotonic_ns()\n"),
 "close(): no abort in finally": ("            finally:\n                if self._info is None:\n                    self._info = self._info_after_caller_end()\n                self._abort_transport()\n", "            finally:\n                if self._info is None:\n                    self._info = self._info_after_caller_end()\n"),
 "connect: _opening never decremented": ("        finally:\n            self._opening -= 1\n", "        finally:\n            pass\n"),
 "aclose: no abort": ("        for session in sessions:\n            session.abort()\n", "        for session in sessions:\n            pass\n"),
 "settle skipped (wait_closed no-op)": ("                await self._connection.wait_closed()\n", "                pass\n"),
 "_end_by_fault: no transport abort": ("        self._abort_transport()\n        return fault\n", "        return fault\n"),
 "is_closed check after open removed": ("        if self._is_closed():  # aclose ran while the handshake was under way\n", "        if False:\n"),
 "no_redirect override removed": ("        return exc\n", "        return super().process_redirect(exc)\n"),
 "abort(): sets nothing / only transport abort": ("        if self._info is None:\n            if self._peer_ended():\n                self._info = self._info_after_peer_end()\n            else:\n                self._closed_by_caller = True\n                self._info = CloseInfo(None, CloseInitiator.LOCAL, clean=False)\n        self._abort_transport()\n", "        self._abort_transport()\n"),
}
tests = sys.argv[1:] or ["tests/contract/stream"]
for name, (a, b) in MUTANTS.items():
    if a not in orig:
        print("SKIP (pattern not found):", name); continue
    FILE.write_text(orig.replace(a, b, 1), encoding="utf-8")
    try:
        r = subprocess.run([str(PY), "-m", "pytest", *tests, "-q", "-p", "no:cacheprovider", "-x", "--no-header"], cwd=WORK, env=env, capture_output=True, text=True, timeout=240)
        tail = [l for l in r.stdout.splitlines() if l.startswith("FAILED") or " passed" in l or " failed" in l]
        print(("KILLED  " if r.returncode != 0 else "SURVIVED"), name, "|", tail[:2])
    finally:
        FILE.write_text(orig, encoding="utf-8")
