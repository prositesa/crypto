"""Cache-only source composition; never import or execute product/test code."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = Path(__file__).parent
HEAD = '87f50ba019a0009a2b7a22f5ccf69b3fd6954cc9'
sha = lambda raw: hashlib.sha256(raw).hexdigest()

def original(path):
    return subprocess.run(['git', 'show', HEAD + ':' + path], cwd=R, capture_output=True, check=True).stdout.decode('utf-8')

def replace_once(text, old, new):
    assert text.count(old) == 1
    return text.replace(old, new)

def save(name, raw):
    data = raw.encode('utf-8') if isinstance(raw, str) else raw
    path = N / name
    assert not path.exists()
    path.write_bytes(data)
    assert path.read_bytes() == data
    return {'sha256': sha(data), 'bytes': len(data)}

paths = ['tests/unit/deploy/test_brain_helper_barrier.py', 'tests/unit/deploy/test_brain_image.py', 'tests/safebox/gate/test_web_pins_leaf.py']
base = {p: original(p) for p in paths}
candidate = dict(base)

helpers = '''
_MARKER_DIAG_SINK: Callable[[dict[str, object]], None] | None = None


def _marker_fd_data(descriptor: int | None) -> dict[str, object]:
    if descriptor is None or descriptor < 0:
        return {"fd": descriptor, "available": False}
    try:
        info = os.fstat(descriptor)
        row: dict[str, object] = {
            "fd": descriptor, "available": True, "dev": info.st_dev, "ino": info.st_ino,
            "mode": info.st_mode, "flags": fcntl.fcntl(descriptor, fcntl.F_GETFL),
        }
        if stat.S_ISFIFO(info.st_mode):
            # FIONREAD counts bytes without stealing a byte or the EOF from the owner.
            count = array.array("i", [0])
            fcntl.ioctl(descriptor, termios.FIONREAD, count, True)
            row["unread_bytes"] = count[0]
        return row
    except OSError as exc:
        return {"fd": descriptor, "errno": exc.errno}


def _marker_proc_bytes(pid: int, leaf: str) -> bytes:
    assert leaf in {"status", "schedstat"}
    descriptor = os.open(
        f"/proc/{pid}/{leaf}", os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    )
    try:
        raw = os.read(descriptor, 8193)
        if len(raw) > 8192:
            raise ValueError("owned proc observation over cap")
        return raw
    finally:
        os.close(descriptor)


def _marker_observation(owner: sup.Supervisor, child: sup.Child, phase: str) -> dict[str, object]:
    begin = time.monotonic_ns()
    row: dict[str, object] = {
        "phase": phase, "wall_ns": begin, "thread_cpu_ns": time.thread_time_ns(),
        "pid": child.pid, "ready": _marker_fd_data(child.ready_fd),
        "log": _marker_fd_data(child.log_fd), "pidfd": _marker_fd_data(child.pid_fd),
    }
    barrier = owner._helper_barrier
    if barrier is not None and barrier.child is child:
        pending = bytes(barrier.pending)
        row["barrier"] = {
            "deadline": barrier.deadline, "pending_size": len(pending),
            "pending_is_marker_prefix": _BARRIER_MARKER.startswith(pending),
            "pending_hex": pending.hex() if _BARRIER_MARKER.startswith(pending) else None,
            "endpoint_held": barrier.endpoint_fd is not None, "ready_mono_ns": barrier.ready_mono_ns,
        }
    group = owner._helper_group
    row["owned_birth"] = group is not None and group.pid == child.pid and group.start is not None
    if group is not None and group.pid == child.pid and group.start is not None and child.pid_fd is not None:
        try:
            waited = os.waitid(os.P_PIDFD, child.pid_fd, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            row["wait_nonconsuming"] = None if waited is None else {
                "pid": waited.si_pid, "code": waited.si_code, "status": waited.si_status,
            }
            before = sup._proc_group_record(child.pid)
            if before[0] != os.getpid() or before[3] != group.start:
                raise ValueError("owned child birth changed before observation")
            selected: dict[str, str] = {}
            allowed = {b"State", b"SigPnd", b"ShdPnd", b"SigBlk", b"SigIgn", b"SigCgt",
                       b"voluntary_ctxt_switches", b"nonvoluntary_ctxt_switches"}
            for line in _marker_proc_bytes(child.pid, "status").splitlines():
                key, sep, value = line.partition(b":")
                if sep and key in allowed:
                    selected[key.decode("ascii")] = value.strip().decode("ascii")
            proc: dict[str, object] = {
                "birth": list(before), "selected_status": selected,
                "schedstat": [int(x) for x in _marker_proc_bytes(child.pid, "schedstat").split()],
            }
            try:
                writer = os.stat(f"/proc/{child.pid}/fd/4")
                proc["writer_fd4"] = {"dev": writer.st_dev, "ino": writer.st_ino, "mode": writer.st_mode}
            except OSError as exc:
                proc["writer_fd4"] = {"errno": exc.errno}
            if sup._proc_group_record(child.pid) != before:
                raise ValueError("owned child birth changed during observation")
            row["proc"] = proc
        except (OSError, ValueError) as exc:
            row["proc_observation_error"] = {"type": type(exc).__name__, "errno": getattr(exc, "errno", None)}
    row["observation_wall_ns"] = time.monotonic_ns() - begin
    return row


def _marker_emit(row: dict[str, object]) -> None:
    if _MARKER_DIAG_SINK is not None:
        _MARKER_DIAG_SINK(row)


'''
p = paths[0]
text = replace_once(candidate[p], 'import fcntl\n', 'import array\nimport fcntl\n')
text = replace_once(text, 'import sys\n', 'import sys\nimport termios\nimport time\n')
text = replace_once(text, 'from collections.abc import Iterator', 'from collections.abc import Callable, Iterator')
text = replace_once(text, 'def _acknowledge(owner: sup.Supervisor, child: sup.Child) -> None:\n', helpers + 'def _acknowledge(owner: sup.Supervisor, child: sup.Child) -> None:\n')
old_ack = '''    assert _ready_descriptor(child) is not None
    os.kill(child.pid, signal.SIGUSR1)
    for _ in range(3):
        descriptor = _ready_descriptor(child)
        if descriptor is None:
            break
        assert select.select([descriptor], [], [], 5)[0], "owned marker/EOF deadline"
        owner._helper_tick(owner.clock.mono_ns())
'''
new_ack = '''    assert _ready_descriptor(child) is not None
    observations = [_marker_observation(owner, child, "before_signal")]
    try:
        signal_at = time.monotonic_ns()
        os.kill(child.pid, signal.SIGUSR1)
        for attempt in range(3):
            descriptor = _ready_descriptor(child)
            if descriptor is None:
                break
            begin = time.monotonic_ns()
            readable = select.select([descriptor], [], [], 5)[0]
            end = time.monotonic_ns()
            sample = _marker_observation(owner, child, "after_select")
            sample.update({"attempt": attempt, "signal_at_ns": signal_at,
                           "select_begin_ns": begin, "select_end_ns": end,
                           "selected_fd": descriptor, "readable": readable})
            observations.append(sample)
            assert readable, "owned marker/EOF deadline"
            owner._helper_tick(owner.clock.mono_ns())
            observations.append(_marker_observation(owner, child, "after_owner_tick"))
    finally:
        _marker_emit({"kind": "MARKER_EOF_OBSERVATION_ONLY", "samples": observations})
'''
text = replace_once(text, old_ack, new_ack)
old_retire = '    """Native own-child signals; the real Kernel remains the only consuming waiter."""\n    group = owner._helper_group\n'
new_retire = '    """Native own-child signals; the real Kernel remains the only consuming waiter."""\n    _marker_emit({"kind": "FIXTURE_CLEANUP_ENTER", "group_present": owner._helper_group is not None, "owned_child_pids": [row.child.pid for row in owner.services.values() if row.child is not None]})\n    group = owner._helper_group\n'
text = replace_once(text, old_retire, new_retire)
old_end = '    owner._helper_tick(owner.clock.mono_ns())\n\n\n@pytest.fixture\ndef barrier_owner'
new_end = '    owner._helper_tick(owner.clock.mono_ns())\n    _marker_emit({"kind": "FIXTURE_CLEANUP_RETURNED", "group_absent": owner._helper_group is None, "all_rows_without_children": all(row.child is None for row in owner.services.values()), "wall_ns": time.monotonic_ns()})\n\n\n@pytest.fixture\ndef barrier_owner'
text = replace_once(text, old_end, new_end)
candidate[p] = text

p = paths[1]
old = 'def test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe(\n    monkeypatch: pytest.MonkeyPatch,\n) -> None:\n'
new = '''def test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from tests.unit.deploy import test_brain_helper_barrier as marker_observer

    def report_marker(row: dict[str, object]) -> None:
        with capsys.disabled():
            print("IMAGE67_MARKER_DIAG " + json.dumps(row, sort_keys=True), flush=True)

    monkeypatch.setattr(marker_observer, "_MARKER_DIAG_SINK", report_marker)
'''
candidate[p] = replace_once(candidate[p], old, new)

p = paths[2]
text = replace_once(candidate[p], 'import ipaddress\n', 'import hashlib\nimport ipaddress\nimport json\n')
text = replace_once(text, 'import threading\n', 'import threading\nimport time\n')
text = replace_once(text, 'def test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load() -> None:', 'def test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load(\n    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]\n) -> None:')
start = '''    last = [waits.stamp()]

    def pause() -> None:
        now, waited = waits.stamp()
        queued.append(waited - last[0][1])
        held.append(now - last[0][0] - queued[-1])
        last[0] = (now, waited)

    try:
        decoder.decode_array(data, ("symbols",), frozenset({"symbol"}), pause=pause, reload=True)
    finally:
        waits.close()
'''
observed = '''    # Observation-only forwarder. The original raw_decode object returns unchanged.
    original_raw = decoder._DECODER.raw_decode
    raw_spans: list[tuple[int, int | None, int, int, int, int]] = []
    spans_at_pause: list[int] = []
    cpu_at_pause: list[int] = []
    overhead = [0]
    data_sha256 = hashlib.sha256(data).hexdigest()
    schedstat_available = waits._fd >= 0

    def observed_raw(document: str, at: int = 0) -> tuple[object, int]:
        wall_before = time.monotonic_ns()
        cpu_before = time.thread_time_ns()
        end: int | None = None
        try:
            result = original_raw(document, at)
            end = result[1]
            return result
        finally:
            cpu_after = time.thread_time_ns()
            wall_after = time.monotonic_ns()
            if len(raw_spans) >= decoder.MAX_ELEMENTS + 64:
                raise RuntimeError("decoder diagnostic DATA cap reached")
            raw_spans.append((at, end, wall_before, wall_after, cpu_before, cpu_after))
            overhead[0] += time.monotonic_ns() - wall_after

    initial_cpu = time.thread_time_ns()
    last = [waits.stamp()]

    def pause() -> None:
        now, waited = waits.stamp()
        queued.append(waited - last[0][1])
        held.append(now - last[0][0] - queued[-1])
        last[0] = (now, waited)
        observation_begin = time.monotonic_ns()
        spans_at_pause.append(len(raw_spans))
        cpu_at_pause.append(time.thread_time_ns())
        overhead[0] += time.monotonic_ns() - observation_begin

    try:
        with monkeypatch.context() as observation:
            observation.setattr(decoder._DECODER, "raw_decode", observed_raw)
            decoder.decode_array(data, ("symbols",), frozenset({"symbol"}), pause=pause, reload=True)
    finally:
        waits.close()
        longest_observed = max(range(1, len(held)), key=held.__getitem__) if len(held) > 1 else None
        detail: dict[str, object] = {
            "kind": "DECODER_OBSERVATION_ONLY_NOT_ACCEPTANCE", "source": "87f50ba019a0009a2b7a22f5ccf69b3fd6954cc9",
            "fixture_bytes": len(data), "fixture_sha256": data_sha256,
            "schedstat_fd_available": schedstat_available, "pauses": len(held),
            "raw_calls": len(raw_spans), "worst_interval": longest_observed,
            "measured_append_overhead_ns": overhead[0],
            "overhead_note": "Clock calls, wrapper dispatch and instrumentation scheduling effects are additional, not subtracted.",
        }
        if longest_observed is not None:
            left = spans_at_pause[longest_observed - 1]
            right = spans_at_pause[longest_observed]
            interval = raw_spans[left:right]
            raw_worst = max(interval, key=lambda item: item[3] - item[2]) if interval else None
            detail.update({
                "held_ns": held[longest_observed], "queued_ns": queued[longest_observed],
                "interval_cpu_ns": cpu_at_pause[longest_observed] - (cpu_at_pause[longest_observed - 1] if longest_observed else initial_cpu),
                "raw_call_range": [left, right], "raw_count": len(interval),
                "raw_sum_wall_ns": sum(item[3] - item[2] for item in interval),
                "raw_sum_cpu_ns": sum(item[5] - item[4] for item in interval),
                "cursor_span": [interval[0][0], interval[-1][1]] if interval else None,
                "worst_raw_span": raw_worst,
            })
        with capsys.disabled():
            print("IMAGE67_DECODER_DIAG " + json.dumps(detail, sort_keys=True), flush=True)
'''
candidate[p] = replace_once(text, start, observed)

patch = ''.join(''.join(difflib.unified_diff(base[p].splitlines(True), candidate[p].splitlines(True), fromfile='a/'+p, tofile='b/'+p)) for p in paths)
artifacts = {}
rows = []
allowed = {paths[0]: {'_acknowledge', '_retire_fixture_children'}, paths[1]: {'test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe'}, paths[2]: {'test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load'}}
for p in paths:
    old_ast, new_ast = ast.parse(base[p]), ast.parse(candidate[p])
    old_defs = {node.name: ast.dump(node, include_attributes=False) for node in old_ast.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    new_defs = {node.name: ast.dump(node, include_attributes=False) for node in new_ast.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    changed = {name for name in old_defs if old_defs[name] != new_defs.get(name)}
    assert changed == allowed[p]
    assert all(ast.literal_eval(c.args[0]) != 'request' for c in ast.walk(new_ast) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr == 'parametrize' and c.args and isinstance(c.args[0], ast.Constant))
    out = p.replace('/', '__') + '.txt'
    artifacts[out] = save(out, candidate[p])
    rows.append({'path': p, 'old_sha256': sha(base[p].encode()), 'proposed_sha256': sha(candidate[p].encode()), 'changed_existing_definitions': sorted(changed), 'unchanged_existing_definitions': len(old_defs)-len(changed), 'added_definitions': sorted(new_defs.keys()-old_defs.keys())})
artifacts['OBSERVATION_CANDIDATE.patch'] = save('OBSERVATION_CANDIDATE.patch', patch)

control = ['tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[GATE-SI5-21]', 'tests/unit/deploy/test_brain_image.py::test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe']
diagnostic = ['tests/safebox/gate/test_web_pins_leaf.py::test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load', control[1]]
for name, value in [('ORIGINAL_FAILED_SELECTORS.json', control), ('OBSERVATION_SELECTORS.json', diagnostic)]:
    artifacts[name] = save(name, json.dumps(value, indent=2)+'\n')

catalogue_path = 'tests/hardening/h5/rows/gate.json'
catalogue_raw = original(catalogue_path)
row = [item for item in json.loads(catalogue_raw) if item['id'] == 'GATE-SI5-21']
assert len(row) == 1 and row[0]['kind'] == 'RUN' and row[0]['killing'] == [diagnostic[0]]
for selector in diagnostic + [control[0].split('[',1)[0]]:
    path, name = selector.split('::')
    text = original(path)
    assert len([n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name]) == 1

proof = {'status': 'CACHE_CANDIDATE_UNAPPLIED_UNRUN', 'base': HEAD, 'paths': rows, 'artifacts': artifacts,
         'original_failed_control': control, 'observation_diagnostic_only': diagnostic,
         'catalogue': {'path': catalogue_path, 'sha256': sha(catalogue_raw.encode()), 'exact_row': row[0]},
         'product_source_changed': False, 'all_original_assertion_limits_preserved': True,
         'no_product_import_test_or_runtime_during_preparation': True,
         'requires_before_execution': ['Root source lease and isolated frozen proposal integration', 'current source static/pregate and review', 'Root actual Linux release'],
         'not_acceptance': 'Instrumented timing and scheduling are perturbed. No pass from this candidate qualifies original timing or child-lifetime acceptance.'}
save('SOURCE_CANDIDATE_PROOF.json', json.dumps(proof, indent=2)+'\n')
print(json.dumps({'proof_sha256': sha((N/'SOURCE_CANDIDATE_PROOF.json').read_bytes()), 'artifacts': artifacts, 'changed': rows}, indent=2))
