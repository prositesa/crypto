import pathlib, subprocess, sys
root = pathlib.Path("src/trader/adapters/base/transport")
cases = [
 ("common.py", "self._scrubber.scrub(fault.description)", "fault.description", "tests/unit/transport/test_scrubber.py"),
 ("stdlib_transport.py", "            if self.aborted.is_set():\n                return False\n            self.phase = FaultPhase.WRITE", "            self.phase = FaultPhase.WRITE", "tests/contract/transport/test_factory_and_clock.py"),
 ("stdlib_transport.py", "        with self._lock:\n            self.aborted.set()\n            phase = self.phase", "        self.aborted.set()\n        phase = FaultPhase.CONNECT", "tests/contract/transport/test_factory_and_clock.py"),
]
for name, old, new, target in cases:
    p = root / name
    orig = p.read_text(encoding="utf-8")
    if old not in orig:
        print("missing", name, repr(old[:50])); continue
    p.write_text(orig.replace(old, new, 1), encoding="utf-8")
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", target, "-p", "no:cacheprovider", "-q", "-x"], capture_output=True, text=True, timeout=600)
        lines = (r.stdout.strip().splitlines() or [r.stderr[-200:]])
        print("KILLED" if r.returncode else "SURVIVED", name, r.returncode, lines[-1])
    finally:
        p.write_text(orig, encoding="utf-8")
