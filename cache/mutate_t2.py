"""Scratch mutation harness for T2 (not part of the product). Restores each file from memory."""
import hashlib
import pathlib
import subprocess
import sys

PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
SEAM = "src/trader_domain/stream_seam.py"
FAKES = "tests/contract/stream/fakes.py"
TESTS = ["tests/unit/domain/test_stream_seam.py", "tests/contract/stream"]

MUTATIONS = [
    ("M1 limit 4 -> 5", SEAM, "CONTROL_FRAMES_PER_SECOND: Final = 4", "CONTROL_FRAMES_PER_SECOND: Final = 5"),
    ("M2a fake sequence starts at 0", FAKES, "StreamFrame(text, mono_ns, utc_ns, self._frames + 1, size)", "StreamFrame(text, mono_ns, utc_ns, self._frames, size)"),
    ("M2b frame validation allows sequence 0", SEAM, '_require_int(self.sequence, "sequence", 1)', '_require_int(self.sequence, "sequence", 0)'),
    ("M3 allow 51 params", SEAM, "MAX_PARAMS_PER_FRAME: Final = 50", "MAX_PARAMS_PER_FRAME: Final = 51"),
    ("M3b off-by-one on the frame size", SEAM, "if not 1 <= len(self.params) <= MAX_PARAMS_PER_FRAME:", "if not 1 <= len(self.params) <= MAX_PARAMS_PER_FRAME + 1:"),
    ("M3c off-by-one on the name length", SEAM, "if not 1 <= len(name) <= MAX_PARAM_CHARS:", "if not 1 <= len(name) <= MAX_PARAM_CHARS + 1:"),
    ("M3d name length 128 -> 129", SEAM, "MAX_PARAM_CHARS: Final = 128", "MAX_PARAM_CHARS: Final = 129"),
    ("M4 allow a space in a param", SEAM, '_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({"C", "Z"})', '_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({"C"})'),
    ("M5 allow an empty SUBSCRIBE", SEAM, "if not 1 <= len(self.params) <= MAX_PARAMS_PER_FRAME:", "if not 0 <= len(self.params) <= MAX_PARAMS_PER_FRAME:"),
    ("M6 abort raises on the second call", FAKES, "    def abort(self) -> None:\n        if self._info is not None:\n            return\n", "    def abort(self) -> None:\n        if self._info is not None:\n            raise RuntimeError('already aborted')\n"),
    ("M7 LIST gets a params key", SEAM, "    if control.method is not ControlMethod.LIST_SUBSCRIPTIONS:\n        payload[\"params\"] = list(control.params)\n", "    if True:\n        payload[\"params\"] = list(control.params)\n"),
    ("M8 StreamRoute gains a free-form member", SEAM, '    MARKET = "MARKET"\n\n    @property\n    def path', '    MARKET = "MARKET"\n    FREE = "FREE"\n\n    @property\n    def path'),
    ("M9 window reopens after 1 s + 1 ns", SEAM, "now - self._grants[0] >= NS_PER_S", "now - self._grants[0] > NS_PER_S"),
    ("M10 limiter reads the wall clock", SEAM, "        now = self._clock.monotonic_ns()\n        while self._grants", "        now = self._clock.now_utc_ns()\n        while self._grants"),
    ("M11 bool accepted as request_id", SEAM, "    if type(value) is not int:\n        raise ValueError(f\"{name} must be an int\")", "    if not isinstance(value, int):\n        raise ValueError(f\"{name} must be an int\")"),
    ("M12 encode_control escapes non-ASCII", SEAM, "json.dumps(payload, ensure_ascii=False,", "json.dumps(payload, ensure_ascii=True,"),
    ("M13 target accepts a string route", SEAM, "        if not isinstance(route, StreamRoute):\n            raise TypeError(\"route must be a StreamRoute member, never a path string\")\n", "        if False:\n            raise TypeError('x')\n"),
    ("M14 frame size not checked", SEAM, '        if len(self.text.encode("utf-8")) != self.size_bytes:\n            raise ValueError("size_bytes is not the UTF-8 length of the text")\n', ""),
    ("M15 id before params in the JSON", SEAM, "    payload: dict[str, object] = {\"method\": control.method.value}\n    if control.method is not ControlMethod.LIST_SUBSCRIPTIONS:\n        payload[\"params\"] = list(control.params)\n    payload[\"id\"] = control.request_id\n", "    payload: dict[str, object] = {\"method\": control.method.value, \"id\": control.request_id}\n    if control.method is not ControlMethod.LIST_SUBSCRIPTIONS:\n        payload[\"params\"] = list(control.params)\n"),
    ("M16 fake skips the rate limiter", FAKES, "        if not self._limiter.try_acquire():\n", "        if False:\n"),
    ("M17 fake treats a binary frame as text", FAKES, "        if item.kind is _Kind.TEXT:\n            return self._stamp(item.text)\n", "        if item.kind in (_Kind.TEXT, _Kind.BINARY):\n            return self._stamp(item.text)\n"),
    ("M18 fake swaps the two stamps", FAKES, "StreamFrame(text, mono_ns, utc_ns, self._frames + 1, size)", "StreamFrame(text, utc_ns, mono_ns, self._frames + 1, size)"),
    ("M20 fake sequence has a gap", FAKES, "self._frames + 1, size)\n        self._frames += 1", "self._frames + 1, size)\n        self._frames += 2"),
    ("M21 BAD_FRAME classed RESET", SEAM, "StreamFaultReason.BAD_FRAME: _FaultRule(\n            StreamFaultClass.PROTOCOL,", "StreamFaultReason.BAD_FRAME: _FaultRule(\n            StreamFaultClass.RESET,"),
    ("M22 fake size_bytes counts characters", FAKES, '        size = len(text.encode("utf-8"))\n', "        size = len(text)\n"),
    ("M23 aclose does not abort sessions", FAKES, "        for session in list(self._live):\n            session.abort()\n", "        for session in list(self._live):\n            pass\n"),
    ("M24 a refused origin counts as an attempt", FAKES, '        if endpoint is None:\n            raise StreamRefusedError(REFUSED_ORIGIN, "no endpoint is scripted for this target")\n', '        self.connect_attempts += 1\n        if endpoint is None:\n            raise StreamRefusedError(REFUSED_ORIGIN, "no endpoint is scripted for this target")\n'),
    ("M25 fake send_control allowed after close", FAKES, "        if self.ended:\n            raise StreamClosedError(\"the session has ended\")\n", ""),
    ("M26 fake close not idempotent", FAKES, "    async def close(self) -> CloseInfo:\n        if self._info is not None:\n            return self._info\n", "    async def close(self) -> CloseInfo:\n"),
]


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    only = sys.argv[1:]
    originals = {p: pathlib.Path(p).read_bytes() for p in {m[1] for m in MUTATIONS}}
    before = {p: hashlib.sha256(b).hexdigest() for p, b in originals.items()}
    survivors = []
    for label, rel, old, new in MUTATIONS:
        if only and not any(label.startswith(o) for o in only):
            continue
        path = pathlib.Path(rel)
        text = originals[rel].decode("utf-8")
        if old not in text:
            print(f"{label}: PATTERN NOT FOUND")
            survivors.append(label + " (pattern)")
            continue
        try:
            path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
            try:
                run = subprocess.run(
                    [PY, "-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider", "--maxfail=8", "--no-header", "-rf"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
                )
                out = run.stdout
            except subprocess.TimeoutExpired:
                out = "TIMEOUT"
        finally:
            path.write_bytes(originals[rel])
        failed = [line.split(" - ")[0][len("FAILED "):] for line in out.splitlines() if line.startswith("FAILED ")]
        if failed or out == "TIMEOUT":
            print(f"{label}: KILLED by {len(failed)} test(s); first: {failed[:2] if failed else out}")
        else:
            print(f"{label}: SURVIVED")
            survivors.append(label)
    after = {p: digest(pathlib.Path(p)) for p in originals}
    print("restored identical:", after == before)
    print("survivors:", survivors)
    return 0


sys.exit(main())
