from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/wf_9d669769-6a3-9'
out = root / '.cache/p6-worker-parent-death-oracle-repair1/cleanup-candidate'
out.mkdir(exist_ok=False)
name = 'tests/unit/deploy/test_brain_worker_parent_death.py'
raw = (tree / name).read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
assert hashlib.sha256(raw).hexdigest() == '4de565631c458797a850b980e2467a42e4624a72009bde5aa9a52460b5f1eba9'
before = ast.parse(text)

def change(old: str, new: str) -> None:
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)

change('_PAIR = struct.Struct("!II")', '_FAULT_CASE = "unreported-worker"\n_PAIR = struct.Struct("!II")')
change('def _helper() -> ModuleType:\n    path = Path(__file__).resolve().parents[3] / "deploy/router/brain_spawn_helper.py"\n    spec = importlib.util.spec_from_file_location("_native_parent_death_helper", path)',
'''def _helper(*, census: bool = False) -> ModuleType:
    filename = "supervisor.py" if census else "brain_spawn_helper.py"
    path = Path(__file__).resolve().parents[3] / "deploy/router" / filename
    module_name = "_native_parent_census" if census else "_native_parent_death_helper"
    spec = importlib.util.spec_from_file_location(module_name, path)''')
change('    coordinator: int, birth: int, gate: int, report: int, unused: tuple[int, ...], wrong: bool\n',
'''    coordinator: int,
    birth: int,
    gate: int,
    report: int,
    unused: tuple[int, ...],
    wrong: bool,
    *,
    unreported: bool = False,
''')
change('        os.write(birth, _PAIR.pack(child, count))',
'''        if unreported:
            assert os.waitid(os.P_PID, child, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
            os.write(birth, b"B")  # Native child exists, but its PID is never reported.
        else:
            os.write(birth, _PAIR.pack(child, count))''')
change('    assert case in _CASES', '    assert case in (*_CASES, _FAULT_CASE)')
change('    assert _subreaper() == 1\n    before_fds',
'''    assert _subreaper() == 1
    assert _helper(census=True)._native_children() == {}  # Refuse before fork without full proc.
    before_fds''')
change('                case == "wrong-parent",\n', '                case == "wrong-parent",\n                unreported=case == _FAULT_CASE,\n')
change('        worker, caller_pidfds = _PAIR.unpack(_read(birth_r, _PAIR.size))',
'''        if case == _FAULT_CASE:
            assert _read(birth_r, 1) == b"B"
            raise RuntimeError("unreported worker fixture fault")
        worker, caller_pidfds = _PAIR.unpack(_read(birth_r, _PAIR.size))''')
change('        signal.alarm(0)\n        close(gate_w)',
'''        signal.alarm(0)
        if case != _FAULT_CASE:
            close(gate_w)''')
old = '''            children: str | None
            try:
                children = Path(f"/proc/self/task/{os.getpid()}/children").read_text(
                    encoding="ascii"
                )
            except FileNotFoundError:
                children = None
            if children is not None:
                for value in children.split():
                    pid = int(value)
                    assert pid > 0
                    if pid not in owned.values():
                        owned[f"adopted-{pid}"] = pid'''
change(old, '''            # Reuse the native PPid/waitid/starttime census, never the optional task file.
            for pid in _helper(census=True)._native_children():
                assert pid > 0
                if pid not in owned.values():
                    owned[f"adopted-{pid}"] = pid''')
change('        assert fds_closed\n    return {',
'''        assert fds_closed
        if case == _FAULT_CASE:
            assert "worker" not in statuses and len(statuses) == 2
            (unknown_wait,) = [value for key, value in statuses.items() if key.startswith("adopted-")]
            assert unknown_wait == int(signal.SIGKILL)
            sys.stdout.write(json.dumps({"reaped": 2, "unknown_wait": unknown_wait, "uid": os.geteuid(), "fds_closed": fds_closed}))
    return {''')
marker = '\n\nif __name__ == "__main__":'
new_test = '''

def test_unreported_worker_failure_is_preserved_after_native_cleanup() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--coordinator", _FAULT_CASE],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=15,
        start_new_session=True,
    )
    assert result.returncode != 0
    assert "RuntimeError: unreported worker fixture fault" in result.stderr
    assert len(result.stdout) <= 1024
    assert json.loads(result.stdout) == {
        "reaped": 2, "unknown_wait": int(signal.SIGKILL), "uid": 1000, "fds_closed": True
    }
'''
change(marker, new_test + marker)
after = ast.parse(text)
unchanged = ['_read', '_pidfds', '_subreaper', '_worker', 'test_native_worker_parent_death_guard_in_isolated_coordinator']
for fn in unchanged:
    get = lambda syntax: ast.dump(next(n for n in syntax.body if isinstance(n, ast.FunctionDef) and n.name == fn))
    assert get(before) == get(after), fn
for kind, data in [('original', raw), ('candidate', text.encode('utf-8'))]:
    target = out / kind / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
(out / 'candidate-unformatted.patch').write_bytes(''.join(difflib.unified_diff(raw.decode('utf-8').splitlines(keepends=True), text.splitlines(keepends=True), fromfile='a/'+name, tofile='b/'+name)).encode('utf-8'))
plans = {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in ['.cache/brain-design/PLAN.md', '.cache/linux-design/PLAN.md', '.cache/si-design/PLAN.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md', 'AGENTS.md']}
helper = 'deploy/router/brain_spawn_helper.py'
supervisor = 'deploy/router/supervisor.py'
proof = {'lease': '9763950670dbb2d64b042b3b48e712d3496d3c4c', 'source_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=tree, text=True).strip(), 'base': 'e3de93d0d4d7e7c97c9d1146ce5f5ff06deab4d8', 'original_test_sha256': hashlib.sha256(raw).hexdigest(), 'candidate_unformatted_sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(), 'unchanged_functions_AST': unchanged, 'original_CASES_exact': True, 'production_helper_unchanged': hashlib.sha256((tree/helper).read_bytes()).hexdigest(), 'reused_supervisor_sha256': hashlib.sha256((tree/supervisor).read_bytes()).hexdigest(), 'plans': plans, 'native': 'NOT_RUN', 'full_phase_accepted': False}
(out / 'build-proof.json').write_bytes(json.dumps(proof, indent=2).encode('utf-8'))
print(json.dumps({'candidate': str(out), 'source_lines': len(text.splitlines()), 'original_325': len(raw.decode('utf-8').splitlines()), 'native': 'NOT_RUN'}))
