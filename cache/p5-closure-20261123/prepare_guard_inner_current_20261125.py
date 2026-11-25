from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import subprocess

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.cache/p5-workers/guard-inner-current-20261125'
B = 'codex/p5-guard-inner-current-20261125'
BASE = 'c1af5771692a2ef5ea03490a730bac4b40369749'
FILE = 'tests/unit/service/test_native_paper_fill_protection.py'
def mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj
g = mod('inner_diag_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = mod('inner_diag_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BASE and not g.git(R, 'status', '--porcelain')
assert not W.exists()
g.runner(['git', '-C', str(R), 'worktree', 'add', '-b', B, str(W), BASE])
original = (R / FILE).read_text(encoding='utf-8')
s = (R / '.cache/p5-workers/guard-result-current-20261125' / FILE).read_text(encoding='utf-8')
s = s.replace('from trader.execution.guard import Guard, GuardJob, GuardResult\n', 'from trader.execution.guard import Guard, GuardJob, GuardResult\nfrom trader.execution.engine import ExecEngine\n', 1)
s = s.replace('from trader.sys.service import paper_protection_records as records_module\n', 'from trader.sys.service import paper_protection_records as records_module\nfrom trader.sys.service import paper_financial_source as financial_module\n', 1)
s = s.replace('    def capture_fault(error: BaseException) -> None:\n', '    def capture_fault(error: BaseException, stage: str = "guard") -> None:\n', 1)
s = s.replace('{"kind": "fault", "depth": depth, "type": type(cause).__name__, "frames": frames}', '{"kind": "fault", "stage": stage, "depth": depth, "type": type(cause).__name__, "frames": frames}', 1)
anchor = '    monkeypatch.setattr(Guard, "_run", captured_guard)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '''
    original_engine = ExecEngine.submit_system
    original_economic = financial_module._economic_operation_current
    economic_fault_seen = False

    async def captured_engine(owner: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            result = await original_engine(owner, *args, **kwargs)
        except Exception as error:
            capture_fault(error, "engine_before_finish")
            raise
        if len(diagnostic) < 12:
            diagnostic.append({
                "kind": "system_report_before_finish", "status": result.status.value,
                "code": None if result.code is None else result.code.value,
                "has_result": result.result is not None,
            })
        return result

    def captured_economic(source: Any, venue: Any) -> Any:
        nonlocal economic_fault_seen
        try:
            return original_economic(source, venue)
        except Exception as error:
            if not economic_fault_seen:
                economic_fault_seen = True
                capture_fault(error, "first_economic_refusal")
            raise

    monkeypatch.setattr(ExecEngine, "submit_system", captured_engine)
    monkeypatch.setattr(financial_module, "_economic_operation_current", captured_economic)
''', 1)
def bodies(raw):
    return {n.name:ast.dump(n, include_attributes=False) for n in ast.parse(raw).body if isinstance(n, (ast.FunctionDef,ast.AsyncFunctionDef)) and n.name != 'protection_cause'}
assert bodies(s) == bodies(original)
D = C / '.cache/integration/p5-continuity-20261124/current-guard-inner-diagnostic-20261125'
D.mkdir(exist_ok=False)
ruff = C / '.venv/Scripts/ruff.exe'
for action in ('check', 'format'):
    args = [str(ruff), action, '--no-cache', '--stdin-filename', FILE, '-']
    if action == 'check':
        args.insert(2, '--fix')
    result = subprocess.run(args, input=s.encode(), capture_output=True, cwd=W, timeout=30)
    (D / (action + '.stderr.txt')).write_bytes(result.stderr)
    (D / (action + '.stdout.txt')).write_bytes(result.stdout)
    assert result.returncode == 0
    new = result.stdout.decode()
    assert bodies(new) == bodies(original)
    s = new
(W / FILE).write_text(s, encoding='utf-8', newline='\n')
proof = {'base':BASE, 'worktree':str(W), 'branch':B, 'product_changed':False, 'diagnostic_only':True, 'all_other_function_AST_held':True, 'actual_engine_result_returned_before_finish':True, 'actual_first_economic_error_reraised':True, 'error_messages_or_values':False, 'row_cap':12, 'chain_cap':3, 'frame_cap':18, 'test_sha256':hashlib.sha256(s.encode()).hexdigest(), 'phase_acceptance':False}
(D / 'preparation.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
for name in ('docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'):
    p = W / name
    old = p.read_text(encoding='utf-8')
    p.write_text(old + '\n\nGuard-inner diagnostic fixture only on currentc1af: original engine result/status/RiskCode is observed before finish_dispatch, and the first original synchronous economic refusal retains bounded traceback metadata without message/locals. Original calls/results/errors/deadlines/test subjects are preserved; no product change, qualifying result or phase acceptance.\n', encoding='utf-8', newline='\n')
c.pipeline(W, 'test: observe inner SYSTEM report before protection finish', [FILE, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:' + B, g.runner, expected_head=BASE)
head = g.git(W, 'rev-parse', 'HEAD')
assert g.git(W, 'diff', '--name-only', BASE, head, '--', 'src', 'scripts') == ''
proof.update(head=head, clean=not g.git(W, 'status', '--porcelain'), review_status='ROOT_DIRECT_DIAGNOSTIC_ONLY_INTEGRATED_REVIEW_PENDING')
(D / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head':head, 'source':str(W), 'proof':str(D / 'source-proof.json'), 'test_sha256':proof['test_sha256']}))
