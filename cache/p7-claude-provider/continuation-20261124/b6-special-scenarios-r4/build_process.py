"""Construct CACHE-only special call hunks; no product imports or test execution."""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p7-claude-provider/continuation-20261124/b6-special-scenarios-r4"
R3 = HERE.parent / "b6-call-scenarios-r3"
BASE = HERE.parent / "b6-composed-acceptance"
P6 = "f6f239c02184088cefeafcc9753ea1f789212484"
assert hashlib.sha256((R3 / "MANIFEST.json").read_bytes()).hexdigest() == "0e1388397941076167835db68be3ecd2c223e5dba584616001b7e55a17dc8d4d"

def read(name):
    for packet in (R3, BASE):
        path = packet / "source" / name
        if path.exists():
            return path.read_text(encoding="utf-8")
    r = subprocess.run(["git", "show", P6 + ":" + name], cwd=ROOT, check=True, capture_output=True)
    return r.stdout.decode("utf-8")

def write(name, data):
    p = HERE / "source" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data, encoding="utf-8", newline="\n")

def once(data, old, new):
    assert data.count(old) == 1, old
    return data.replace(old, new)

# A typed spawn refusal can be minted only by READY then FAILED on the CLOEXEC
# notice descriptor. Generic pre-exec/identity/tree/preparation errors retain their codes.
name = "deploy/router/brain_spawn_helper.py"
s = read(name)
s = once(s, 'class FailureCode(StrEnum):', '''class SpawnFailedError(HelperError):
    """Actual target execve failed after READY; the original owner still reaps it.

    The child reference grants no process authority to a caller. Its wait status
    remains None until the unchanged finish-stage owner confirms retirement.
    """

    def __init__(self, child: _Child) -> None:
        super().__init__("restricted target exec failed")
        self.child = child


class FailureCode(StrEnum):''')
s = once(s, '    PROFILE_HELD = "PROFILE_HELD"\n    FAILED = "FAILED"', '    PROFILE_HELD = "PROFILE_HELD"\n    SPAWN_FAILED = "SPAWN_FAILED"\n    FAILED = "FAILED"')
s = once(s, '''        if len(data) > len(_READY):
            raise HelperError("restricted exec failed")''', '''        if data == _READY + _FAILED:
            raise SpawnFailedError(child)
        if len(data) > len(_READY):
            raise HelperError("restricted exec failed")''')
s = once(s, '''    if isinstance(error, HeldError):
        return RefusalCode.PROFILE_HELD''', '''    if isinstance(error, SpawnFailedError):
        return RefusalCode.SPAWN_FAILED
    if isinstance(error, HeldError):
        return RefusalCode.PROFILE_HELD''')
write(name, s)

name = "src/trader_safebox/attestd/helper_client.py"
s = read(name)
assert '_REFUSALS: Final = frozenset(' in s
# Preserve the original strict closed schema; add one named authenticated denial.
start = s.index('_REFUSALS: Final = frozenset(')
end = s.index('\n)', start) + 2
part = s[start:end]
assert '"PROFILE_HELD"' in part
s = s[:start] + part.replace('"PROFILE_HELD"', '"PROFILE_HELD", "SPAWN_FAILED"') + s[end:]
write(name, s)
for name in ("src/trader_safebox/attestd/reply.py", "src/trader_harness/supervisor/attest_output.py"):
    s = read(name)
    s = once(s, '    SETTINGS_REFUSED = "SETTINGS_REFUSED"', '    SETTINGS_REFUSED = "SETTINGS_REFUSED"\n    SPAWN_FAILED = "SPAWN_FAILED"')
    write(name, s)
name = "src/trader_safebox/attestd/execution.py"
s = read(name)
s = once(s, '''                "PROFILE_HELD",
            }:
                raise
            return PreSpawnRefusal''', '''                "PROFILE_HELD",
                "SPAWN_FAILED",
            }:
                raise
            return PreSpawnRefusal''')
write(name, s)
name = "src/trader_harness/supervisor/runner.py"
s = read(name)
s = once(s, '''            PreSpawnCode.PROFILE_HELD: (BrainReason.DISABLED, "profile_held"),''', '''            PreSpawnCode.PROFILE_HELD: (BrainReason.DISABLED, "profile_held"),
            PreSpawnCode.SPAWN_FAILED: (BrainReason.SPAWN_FAILED, "spawn_failed"),''')
write(name, s)

# The original generic fake gains two real process behaviours. Never replay stop.
name = "tests/unit/brain/fakecli/__init__.py"
s = read(name)
s = once(s, '        "raise_signal",\n', '        "raise_signal",\n        "rss_allocate_bytes",\n')
s = once(s, '_COUNT_KEYS: Final = frozenset({"stderr_flood_bytes", "stdout_flood_bytes"})', '_COUNT_KEYS: Final = frozenset({"stderr_flood_bytes", "stdout_flood_bytes", "rss_allocate_bytes"})\nRSS_ALLOCATION_MAX_BYTES: Final = 1537 * 1024 * 1024')
s = once(s, '''        if not valid:
            raise ValueError''', '''        if key == "rss_allocate_bytes" and type(value) is int:
            valid = valid and value <= RSS_ALLOCATION_MAX_BYTES
        if not valid:
            raise ValueError''')
s = once(s, '    ready_fd: int | None = None,\n', '    ready_fd: int | None = None,\n    ready_path: Path | None = None,\n')
s = once(s, '                "ready_fd": ready_fd,\n', '                "ready_fd": ready_fd,\n                "ready_path": None if ready_path is None else str(ready_path),\n')
write(name, s)
name = "tests/unit/brain/fakecli/fake_cli.py"
s = read(name)
s = once(s, '    {"format", "fixture", "observe", "behaviour", "env_allow", "ready_fd"}', '    {"format", "fixture", "observe", "behaviour", "env_allow", "ready_fd", "ready_path"}')
s = once(s, '        "raise_signal",\n', '        "raise_signal",\n        "rss_allocate_bytes",\n')
s = once(s, '_FLOOD_BYTE: Final = b"x"', '_FLOOD_BYTE: Final = b"x"\nRSS_ALLOCATION_MAX_BYTES: Final = 1537 * 1024 * 1024')
s = once(s, '    ready_fd: int | None\n', '    ready_fd: int | None\n    ready_path: str | None\n')
s = once(s, '''    if ready_fd is not None and (type(ready_fd) is not int or ready_fd <= STDERR_FD):''', '''    ready_path = config["ready_path"]
    if ready_path is not None and (type(ready_path) is not str or not Path(ready_path).is_absolute()):
        raise FakeConfigError("ready_path must be an absolute public test notice or null")
    if ready_fd is not None and (type(ready_fd) is not int or ready_fd <= STDERR_FD):''')
s = once(s, '    return _Plan(fixture, given, argv[3:], behaviour, frozenset(env_allow), observe, ready_fd)', '    return _Plan(fixture, given, argv[3:], behaviour, frozenset(env_allow), observe, ready_fd, ready_path)')
s = once(s, '''    _pause(sleep_s)
    if isinstance(raise_signal, int):''', '''    if plan.ready_path is not None:
        # S19 schedules Core's real CallCancel only after the original stdin EOF
        # and output writes. This public PID-only notice carries no authority.
        target = Path(plan.ready_path)
        partial = target.with_name(target.name + ".partial")
        with partial.open("xb") as stream:
            stream.write(str(os.getpid()).encode("ascii"))
        partial.chmod(0o644)
        partial.replace(target)
    allocation = _count(behaviour, "rss_allocate_bytes")
    if allocation > RSS_ALLOCATION_MAX_BYTES:
        raise FakeConfigError("RSS fixture exceeds its declared allocation bound")
    resident = bytearray(allocation)
    # Touch every page rather than reserve virtual address space as pretend RSS.
    for offset in range(0, allocation, 4096):
        resident[offset] = 1
    _pause(sleep_s)
    if isinstance(raise_signal, int):''')
write(name, s)
name = "tests/unit/brain/fakecli/behaviours.json"
raw = json.loads(read(name))
raw["claude_cli"]["S20"] = {"sleep_s": 60, "ignore_sigterm": True, "rss_allocate_bytes": 1537 * 1024 * 1024}
write(name, json.dumps(raw, indent=1) + "\n")

# Root adds one literal synthetic Core peer role, never a UID/command parameter.
name = "scripts/linux_si9_root_control.py"
s = read(name)
assert s.count('"brain-runner": (1131, 1131),') == 2
s = s.replace('"brain-runner": (1131, 1131),', '"brain-runner": (1131, 1131),\n        "brain-core-cancel": (1001, 1001),')
s = once(s, 'require(purpose in {"build", "observe", "brain-attestd", "brain-runner"})', 'require(purpose in {"build", "observe", "brain-attestd", "brain-runner", "brain-core-cancel"})')
s = once(s, 'require(role in {"attestd", "runner"})', 'require(role in {"attestd", "runner", "core-cancel"})')
s = once(s, 'B6_UIDS = frozenset({1000, 1101, 1120, 1131})', 'B6_UIDS = frozenset({1000, 1001, 1101, 1120, 1131})')
s = once(s, 'for scenario in B6_SCENARIOS:', 'for scenario in B6_SCENARIOS:')
special = ("S11", "S16", "S18", "S19", "S20", "S21", "S22", "S25")
scenarios = tuple(f"S{n:02d}" for n in range(1, 27))
start = s.index('B6_SCENARIOS = ')
end = s.index('\nB6_PREFIXES', start)
s = s[:start] + 'B6_SCENARIOS = ' + repr(scenarios) + s[end:]
s = once(s, '"linux-gate.root-control.brain-b6-composed.v2"', '"linux-gate.root-control.brain-b6-composed.v3"')
s = once(s, 'frozenset({1101, 1120, 1131})', 'frozenset({1001, 1101, 1120, 1131})')
for scenario in special:
    found = list((ROOT / "tests/fixtures/brain/claude_cli").glob(scenario.lower() + "-*.json"))
    assert len(found) == 1
    source_path = found[0].relative_to(ROOT).as_posix()
    anchor = '        "tests/unit/deploy/brain_call_scenarios.py",'
    s = once(s, anchor, '        ' + repr(source_path) + ',\n' + anchor)
s = once(s, '        "tests/unit/deploy/brain_call_scenarios.py",', '''        "tests/unit/deploy/brain_call_scenarios.py",
        "tests/unit/deploy/brain_special_process.py",
        "tests/unit/deploy/brain_special_status.py",''')
write(name, s)
print("Constructed process/Root/source delta only; fixture and Gate integration follows")
