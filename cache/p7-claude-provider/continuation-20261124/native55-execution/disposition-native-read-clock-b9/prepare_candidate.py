"""CACHE source proposal only: actual native fact-read clock, unchanged stdlib host transport."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "b9f4383aabb7d1e8dd11b2e149edb893a3632bf4"
SOURCE = OUT / "source"
HELPER = "scripts/linux_cli_incident_retire.py"
GATE = "scripts/linux_gate.py"
for name in (HELPER, GATE):
    raw = subprocess.run(["git", "show", BASE + ":" + name], cwd=ROOT, capture_output=True, check=True).stdout
    for folder in ("before", "source"):
        path = OUT / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

path = SOURCE / HELPER
text = path.read_text(encoding="utf-8")
def change(old, new, count=1):
    global text
    assert text.count(old) == count, (old, text.count(old))
    text = text.replace(old, new)

change('from typing import TYPE_CHECKING, Any\n', 'from datetime import UTC, datetime\nfrom typing import TYPE_CHECKING, Any, cast\n')
change('\n    from trader_domain.clock import Clock\n', '')
change('TRANSPORT_LIMIT = 32000\n', 'TRANSPORT_LIMIT = 32000\nREAD_CLOCK_FORMAT = "linux-gate.cli-incident-native-read-clock.v1"\nREAD_CLOCK_PREFIX = "CLI-INCIDENT-READ-CLOCK "\nREAD_CLOCK_SCOPE = "NATIVE_OS_FACT_READ_METADATA_ONLY_NO_AUTHORITY_OR_HORIZON"\nREAD_CLOCK_LIMIT = 4096\n_NS_PER_SECOND = 1_000_000_000\n_NS_PER_MICROSECOND = 1000\n')
needle = '\n_NATIVE = r"""'
parser = '''
def _render_utc_ns(value: int) -> str | None:
    """Format supplied metadata only; unsupported calendar ranges never reject a clock."""
    seconds, nanoseconds = divmod(value, _NS_PER_SECOND)
    try:
        return datetime.fromtimestamp(seconds, UTC).replace(
            microsecond=nanoseconds // _NS_PER_MICROSECOND
        ).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def parse_read_clock(output: str, phase: str, *, complete: bool = True) -> dict[str, object]:
    """Closed external wire metadata; no age, ordering, freshness or permission decision."""
    if phase not in {"census", "retire"}:
        raise ValueError("READ_CLOCK")
    lines = [line.removeprefix(READ_CLOCK_PREFIX) for line in output.splitlines() if line.startswith(READ_CLOCK_PREFIX)]
    if len(lines) != 1:
        raise ValueError("READ_CLOCK")
    body = _object(lines[0].encode("ascii"), "READ_CLOCK", READ_CLOCK_LIMIT)
    reads = body.get("reads")
    maximum = 1 if phase == "census" else 2
    if (
        set(body) != {"format", "run", "target", "phase", "clock_domain", "reads"}
        or body["format"] != READ_CLOCK_FORMAT
        or body["run"] != RUN
        or body["target"] != TARGET
        or body["phase"] != phase
        or body["clock_domain"] != "NATIVE_OS_CLOCK_REALTIME_NS"
        or type(reads) is not list
        or len(reads) > maximum
        or (complete and len(reads) != maximum)
    ):
        raise ValueError("READ_CLOCK")
    rendered = []
    for row in reads:
        if (
            type(row) is not dict
            or set(row) != {"read_started_utc_ns", "read_ended_utc_ns"}
            or type(row["read_started_utc_ns"]) is not int
            or type(row["read_ended_utc_ns"]) is not int
        ):
            raise ValueError("READ_CLOCK")
        # Raw signed integers are preserved, including wall-clock movement and
        # dates outside this host's formatting range. None is formatting-only.
        rendered.append({**row, "read_started_utc": _render_utc_ns(row["read_started_utc_ns"]), "read_ended_utc": _render_utc_ns(row["read_ended_utc_ns"])})
    return {**body, "reads": rendered, "clock_scope": READ_CLOCK_SCOPE}

'''
assert text.count(needle) == 1
text = text.replace(needle, '\n' + parser + needle)
# Native owns its real CLOCK_REALTIME and already owns its independent timerfd.
change('changed = False\nprogress = ', 'changed = False\nread_clock = []\nprogress = ')
change('def capture():\n    lock_custody()', 'def capture_facts():\n    lock_custody()')
native_wrapper = '''def capture():
    started = time.time_ns()
    try:
        return capture_facts()
    finally:
        read_clock.append({"read_started_utc_ns": started, "read_ended_utc_ns": time.time_ns()})


'''
change('def capture_facts():\n', native_wrapper + 'def capture_facts():\n')
old = '''    if failures:
        raise RuntimeError("CLI_INCIDENT_FD_RETIREMENT_UNCONFIRMED") from failures[0]
"""'''
new = '''    # A separate metadata record follows every actual scope/FD retirement
    # attempt. It never enters the canonical census, state or Root ACK digest.
    try:
        print("CLI-INCIDENT-READ-CLOCK " + canonical({
            "format": "linux-gate.cli-incident-native-read-clock.v1",
            "run": RUN, "target": "test2", "phase": phase,
            "clock_domain": "NATIVE_OS_CLOCK_REALTIME_NS", "reads": read_clock,
        }).decode("ascii"), flush=True)
    finally:
        if failures:
            raise RuntimeError("CLI_INCIDENT_FD_RETIREMENT_UNCONFIRMED") from failures[0]
"""'''
change(old, new)
change('    started_utc: str | None = None\n    ended_utc: str | None = None\n', '    read_clock_metadata: dict[str, object] | None = None\n    read_clock_error: str | None = None\n    started_utc: str | None = None\n    ended_utc: str | None = None\n    started_utc_ns: int | None = None\n    ended_utc_ns: int | None = None\n')
old = '''        clock: Clock = gate.source_clock(gate.ROOT)
        started_utc = clock.now_utc().isoformat()
        try:
            code, output = link.remote(
                remote, cwd=evidence, timeout_s=20, log=evidence / (phase + ".log")
            )
        finally:
            ended_utc = clock.now_utc().isoformat()
'''
new = '''        code, output = link.remote(
            remote, cwd=evidence, timeout_s=20, log=evidence / (phase + ".log")
        )
        try:
            read_clock_metadata = parse_read_clock(output, phase, complete=code == 0)
        except ValueError:
            if code == 0:
                raise
            # Preserve the actual remote refusal; unavailable/malformed metadata
            # is recorded separately and never replaces that primary result.
            read_clock_error = "READ_CLOCK_UNAVAILABLE_OR_INVALID"
        if read_clock_metadata is not None:
            reads = cast("list[dict[str, object]]", read_clock_metadata["reads"])
            if reads:
                started_utc = cast("str | None", reads[0]["read_started_utc"])
                ended_utc = cast("str | None", reads[-1]["read_ended_utc"])
                started_utc_ns = cast("int", reads[0]["read_started_utc_ns"])
                ended_utc_ns = cast("int", reads[-1]["read_ended_utc_ns"])
'''
change(old, new)
change('                "clock_scope": "OUTSIDE_PRODUCT_HORIZON_REMOTE_READ_METADATA",\n', '                "read_started_utc_ns": started_utc_ns,\n                "read_ended_utc_ns": ended_utc_ns,\n                "native_read_clock": read_clock_metadata,\n                "native_read_clock_error": read_clock_error,\n                "clock_scope": READ_CLOCK_SCOPE,\n', 2)
path.write_text(text, encoding="utf-8", newline="\n")

path = SOURCE / GATE
text = path.read_text(encoding="utf-8")
old = '''from ``trader_domain.clock`` inside the container. The closed CLI incident
census/retire command separately uses the same central Clock for before/finally-after
remote-read development metadata; invoke that one qualified command with the existing
repository .venv interpreter. It never runs the trading product or tests on Windows.
'''
new = '''from ``trader_domain.clock`` inside the container. The closed CLI incident
probe records its own native fact-read UTC metadata, separately from canonical
census/ACK state. The ordinary host transport stays stdlib-only and formats only
the supplied timestamps; it needs no host product import or workspace interpreter.
'''
assert text.count(old) == 1
text = text.replace(old, new)
old = '''    Container statistics retain their original dependency. The closed CLI incident
    command also uses this Clock solely for development-tool read metadata; on the
    laptop that one command requires the existing repository .venv interpreter
    (including Pydantic), not the plain stdlib interpreter. It is not product runtime.
'''
new = '''    Container statistics retain their original dependency. Native CLI incident
    metadata is read by that probe on the router and needs no host Clock import.
'''
assert text.count(old) == 1
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
for name in (HELPER, GATE):
    ast.parse((SOURCE / name).read_bytes())
(OUT / "BASE.json").write_text(json.dumps({"base": BASE, "original_helper_sha256": hashlib.sha256((OUT / "before" / HELPER).read_bytes()).hexdigest(), "original_gate_sha256": hashlib.sha256((OUT / "before" / GATE).read_bytes()).hexdigest(), "scope": "CACHE_ONLY_NATIVE_FACT_READ_CLOCK_PROTOCOL_AND_NARROW_DOCS", "runtime": "UNRUN"}, indent=2) + "\n", encoding="utf-8")
print("CACHE_NATIVE_CLOCK_SOURCE_PREPARED_NO_RUNTIME")
