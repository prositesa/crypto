"""Repair only unexecuted observation DATA source; preserve initial sources/results."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
N=Path(__file__).parent
W=R/'.claude/worktrees/run-si9-transport67-87f-a'
OUT=N/'static-repair-v1'
OUT.mkdir(exist_ok=False)
HEAD='87f50ba019a0009a2b7a22f5ccf69b3fd6954cc9'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
PY=R/'.venv/Scripts/python.exe'
paths=['tests/unit/deploy/test_brain_helper_barrier.py','tests/unit/deploy/test_brain_image.py','tests/safebox/gate/test_web_pins_leaf.py']
def original(p):
    return subprocess.run(['git','show',HEAD+':'+p],cwd=R,capture_output=True,check=True).stdout.decode('utf-8')
def swap(s,old,new):
    assert s.count(old)==1
    return s.replace(old,new)
def replace_def(text,name,new):
    node=next(n for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name)
    lines=text.splitlines(True)
    return ''.join(lines[:node.lineno-1])+new+'\n'+''.join(lines[node.end_lineno:])

p=paths[0]
text=(N/(p.replace('/','__')+'.txt')).read_text(encoding='utf-8')
text=text.replace('time.monotonic_ns()', '_MARKER_DIAG_CLOCK.monotonic_ns()')
text=swap(text,'_MARKER_DIAG_SINK: Callable[[dict[str, object]], None] | None = None','_MARKER_DIAG_CLOCK = SystemClock()\n_MARKER_DIAG_SINK: Callable[[dict[str, object]], None] | None = None')
text=swap(text,'fcntl.ioctl(descriptor, termios.FIONREAD, count, True)','fcntl.ioctl(descriptor, termios.FIONREAD, count)')
text=swap(text,'        return row\n    except OSError as exc:\n        return {"fd": descriptor, "errno": exc.errno}', '    except OSError as exc:\n        return {"fd": descriptor, "errno": exc.errno}\n    else:\n        return row')
owned='''def _marker_owned_proc(child: sup.Child, start: int) -> dict[str, object]:
    # start is from the original group's retained birth, not a newly adopted PID.
    before = sup._proc_group_record(child.pid)
    if before[0] != os.getpid() or before[3] != start:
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
        writer = Path(f"/proc/{child.pid}/fd/4").stat()
        proc["writer_fd4"] = {"dev": writer.st_dev, "ino": writer.st_ino, "mode": writer.st_mode}
    except OSError as exc:
        proc["writer_fd4"] = {"errno": exc.errno}
    if sup._proc_group_record(child.pid) != before:
        raise ValueError("owned child birth changed during observation")
    return proc


'''
text=swap(text,'def _marker_observation(',owned+'def _marker_observation(')
begin=text.index('            before = sup._proc_group_record(child.pid)',text.index('def _marker_observation('))
end=text.index('            row["proc"] = proc',begin)+len('            row["proc"] = proc')
text=text[:begin]+'            row["proc"] = _marker_owned_proc(child, group.start)'+text[end:]
text=swap(text,'except (OSError, ValueError) as exc:', 'except (OSError, ValueError, sup.SupervisorError) as exc:')
texts={p:text}

p=paths[1]
text=original(p)
text=swap(text,'import subprocess\n','import subprocess\nimport sys\n')
text=swap(text,'from scripts import container_checks as checks\n','from scripts import container_checks as checks\nfrom tests.unit.deploy import test_brain_helper_barrier as marker_observer\n')
fixture='''@pytest.fixture
def marker_diagnostic_output(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def report_marker(row: dict[str, object]) -> None:
        with capsys.disabled():
            sys.stdout.write("IMAGE67_MARKER_DIAG " + json.dumps(row, sort_keys=True) + "\\n")
            sys.stdout.flush()
    monkeypatch.setattr(marker_observer, "_MARKER_DIAG_SINK", report_marker)


@pytest.mark.usefixtures("marker_diagnostic_output")
'''
text=swap(text,'def test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe(',fixture+'def test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe(')
texts[p]=text

p=paths[2]
text=original(p)
text=swap(text,'import ipaddress\n','import hashlib\nimport ipaddress\nimport json\n')
text=swap(text,'import threading\n','import threading\nimport time\n')
diagnostic='''class _DecoderObservation:
    def __init__(self, data: bytes, waits: RunQueueWait) -> None:
        self.original_raw = decoder._DECODER.raw_decode
        self.raw_spans: list[tuple[int, int | None, int, int, int, int]] = []
        self.spans_at_pause: list[int] = []
        self.cpu_at_pause: list[int] = []
        self.overhead = 0
        self.fixture_bytes = len(data)
        self.fixture_sha256 = hashlib.sha256(data).hexdigest()
        self.schedstat_available = waits._fd >= 0

    def raw_decode(self, document: str, at: int = 0) -> tuple[object, int]:
        wall_before = CLOCK.monotonic_ns()
        cpu_before = time.thread_time_ns()
        end: int | None = None
        try:
            result = self.original_raw(document, at)
            end = result[1]
            return result
        finally:
            cpu_after = time.thread_time_ns()
            wall_after = CLOCK.monotonic_ns()
            if len(self.raw_spans) >= decoder.MAX_ELEMENTS + 64:
                raise RuntimeError("decoder diagnostic DATA cap reached")
            self.raw_spans.append((at, end, wall_before, wall_after, cpu_before, cpu_after))
            self.overhead += CLOCK.monotonic_ns() - wall_after

    def pause_ended(self) -> None:
        begin = CLOCK.monotonic_ns()
        self.spans_at_pause.append(len(self.raw_spans))
        self.cpu_at_pause.append(time.thread_time_ns())
        self.overhead += CLOCK.monotonic_ns() - begin

    def worst(self, held: list[int], queued: list[int], index: int) -> dict[str, object]:
        # The original oracle excludes interval zero; CPU endpoints use that same selection.
        assert index >= 1
        left, right = self.spans_at_pause[index - 1], self.spans_at_pause[index]
        interval = self.raw_spans[left:right]
        raw_worst = max(interval, key=lambda item: item[3] - item[2]) if interval else None
        return {
            "held_ns": held[index], "queued_ns": queued[index],
            "interval_cpu_ns": self.cpu_at_pause[index] - self.cpu_at_pause[index - 1],
            "raw_call_range": [left, right], "raw_count": len(interval),
            "raw_sum_wall_ns": sum(item[3] - item[2] for item in interval),
            "raw_sum_cpu_ns": sum(item[5] - item[4] for item in interval),
            "cursor_span": [interval[0][0], interval[-1][1]] if interval else None,
            "worst_raw_span": raw_worst,
        }

    def report(self, held: list[int], queued: list[int], capsys: pytest.CaptureFixture[str]) -> None:
        longest = max(range(1, len(held)), key=held.__getitem__) if len(held) > 1 else None
        detail: dict[str, object] = {
            "kind": "DECODER_OBSERVATION_ONLY_NOT_ACCEPTANCE",
            "base_source": "87f50ba019a0009a2b7a22f5ccf69b3fd6954cc9",
            "fixture_bytes": self.fixture_bytes, "fixture_sha256": self.fixture_sha256,
            "schedstat_fd_available": self.schedstat_available, "pauses": len(held),
            "raw_calls": len(self.raw_spans), "worst_interval": longest,
            "measured_append_overhead_ns": self.overhead,
            "overhead_note": ("Clock calls, wrapper dispatch and instrumentation scheduling "
                              "effects are additional, not subtracted."),
        }
        if longest is not None:
            detail.update(self.worst(held, queued, longest))
        with capsys.disabled():
            sys.stdout.write("IMAGE67_DECODER_DIAG " + json.dumps(detail, sort_keys=True) + "\\n")
            sys.stdout.flush()


'''
target='@pytest.mark.usefixtures("earlier_garbage_collected")\ndef test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load() -> None:'
text=swap(text,target,diagnostic+'@pytest.mark.usefixtures("earlier_garbage_collected")\ndef test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load(\n    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]\n) -> None:')
text=swap(text,'    last = [waits.stamp()]\n\n    def pause() -> None:', '    observation = _DecoderObservation(data, waits)\n    last = [waits.stamp()]\n\n    def pause() -> None:')
text=swap(text,'        last[0] = (now, waited)\n\n    try:', '        last[0] = (now, waited)\n        observation.pause_ended()\n\n    try:')
text=swap(text,'    try:\n        decoder.decode_array(data, ("symbols",), frozenset({"symbol"}), pause=pause, reload=True)\n    finally:\n        waits.close()', '    try:\n        with monkeypatch.context() as observed:\n            observed.setattr(decoder._DECODER, "raw_decode", observation.raw_decode)\n            decoder.decode_array(data, ("symbols",), frozenset({"symbol"}), pause=pause, reload=True)\n    finally:\n        waits.close()\n        observation.report(held, queued, capsys)')
texts[p]=text

rows=[]
for p,text in texts.items():
    parsed=ast.parse(text)
    command=[str(PY),'-I','-m','ruff','format','--stdin-filename',p,'-']
    done=subprocess.run(command,cwd=W,input=text.encode('utf-8'),capture_output=True,timeout=60,check=True)
    (OUT/(p.replace('/','__')+'.unformatted.txt')).write_text(text,encoding='utf-8',newline='')
    formatted=done.stdout.decode('utf-8')
    assert ast.dump(parsed,include_attributes=False)==ast.dump(ast.parse(formatted),include_attributes=False)
    (OUT/(p.replace('/','__')+'.txt')).write_bytes(done.stdout)
    texts[p]=formatted
    rows.append({'path':p,'before_sha256':sha(original(p).encode()),'proposed_sha256':sha(done.stdout),'formatter_stdout_bytes':len(done.stdout),'AST_exact_after_format':True})
patch=''.join(''.join(difflib.unified_diff(original(p).splitlines(True),texts[p].splitlines(True),fromfile='a/'+p,tofile='b/'+p)) for p in paths)
(OUT/'OBSERVATION_CANDIDATE.patch').write_text(patch,encoding='utf-8',newline='')
(OUT/'SOURCE_INPUTS.json').write_text(json.dumps({'status':'SOURCE_ONLY_UNRUN','base':HEAD,'supersedes_initial_observer_only':True,'initial_statics_sha256':sha((N/'statics-r1/RESULT.json').read_bytes()),'rows':rows,'patch_sha256':sha(patch.encode())},indent=2)+'\n',encoding='utf-8')
runner=(N/'run_statics.py').read_text(encoding='utf-8')
runner=swap(runner,"S = N/'statics-r1'","S = N/'statics-r2'")
(OUT/'run_statics.py').write_text(runner,encoding='utf-8',newline='')
(OUT/'SAME_FIX_LESSON_DRAFT.txt').write_text('Observation-only tests still obey the project Clock and static rules. Use the original real Clock for wall stamps, preserve original assertions and wait budgets, forward the original operation exactly once, and keep observer results separate from original acceptance. Capture a live child only from its existing retained birth/pidfd and match that identity before and after /proc data; otherwise record unknown. Preserve initial static refusals and the original failed runtime evidence.\n',encoding='utf-8')
print(json.dumps({'rows':rows,'patch_sha256':sha(patch.encode()),'source_inputs_sha256':sha((OUT/'SOURCE_INPUTS.json').read_bytes())},indent=2))
