from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import subprocess
R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.cache/p5-workers/guard-inner-current-20261125'
D = C / '.cache/integration/p5-continuity-20261124/current-guard-inner-diagnostic-20261125'
FILE = 'tests/unit/service/test_native_paper_fill_protection.py'
BASE = 'c1af5771692a2ef5ea03490a730bac4b40369749'
def mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj
g = mod('inner_finish_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = mod('inner_finish_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(W, 'rev-parse', 'HEAD') == BASE and not g.git(W, 'status', '--porcelain')
s = (D / 'check.stdout.txt').read_text(encoding='utf-8')
tree = ast.parse(s)
fixture, = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'protection_cause']
names = {'capture_fault', 'captured_guard', 'emit_guard_result', 'captured_engine', 'captured_economic'}
methods = [n for n in fixture.body if isinstance(n, (ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names]
assert {n.name for n in methods} == names
mapping = {'diagnostic':'rows', 'capture_fault':'capture_fault', 'original_guard':'original_guard', 'original_engine':'original_engine', 'original_economic':'original_economic', 'economic_fault_seen':'economic_fault_seen'}
class Convert(ast.NodeTransformer):
    def visit_Name(self, node):
        if node.id in mapping:
            return ast.copy_location(ast.Attribute(value=ast.Name(id='self',ctx=ast.Load()), attr=mapping[node.id], ctx=node.ctx), node)
        return node
    def visit_Nonlocal(self, node):
        assert node.names == ['economic_fault_seen']
        return None
for node in methods:
    node.args.args.insert(0, ast.arg(arg='self'))
    Convert().visit(node)
init = ast.parse('''
def __init__(self) -> None:
    self.rows: list[dict[str, object]] = []
    self.original_guard = Guard._run
    self.original_engine = ExecEngine.submit_system
    self.original_economic = financial_module._economic_operation_current
    self.economic_fault_seen = False
''').body[0]
observer = ast.ClassDef(name='_InnerDiagnostic', bases=[], keywords=[], body=[init,*methods], decorator_list=[],type_params=[])
ast.fix_missing_locations(observer)
class_text = ast.unparse(observer).replace('        print(', '        print(  # noqa: T201 -- Bounded diagnostic metadata without messages or locals.\n', 1)
start = s.index('    diagnostic: list[dict[str, object]] = []\n')
end = s.index('    plan = plan_protection\n', start)
s = s[:start] + '''    diagnostic = _InnerDiagnostic()
    async def guard_call(owner: Guard, job: GuardJob) -> GuardResult:
        return await diagnostic.captured_guard(owner, job)

    async def engine_call(owner: Any, *args: Any, **kwargs: Any) -> Any:
        return await diagnostic.captured_engine(owner, *args, **kwargs)

    def economic_call(source: Any, venue: Any) -> Any:
        return diagnostic.captured_economic(source, venue)

    monkeypatch.setattr(Guard, "_run", guard_call)
    monkeypatch.setattr(
        ExecEngine, "submit_system", engine_call,
    )
    monkeypatch.setattr(
        financial_module, "_economic_operation_current",
        economic_call,
    )
''' + s[end:]
s = s.replace('        emit_guard_result()\n', '        diagnostic.emit_guard_result()\n', 1)
anchor = '\n\n@pytest.fixture\ndef protection_cause('
assert s.count(anchor) == 1
s = s.replace(anchor, '\n\n' + class_text + anchor, 1)
def subjects(raw):
    return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name != 'protection_cause'}
original = (R / FILE).read_text(encoding='utf-8')
assert subjects(s) == subjects(original)
ruff = str(C / '.venv/Scripts/ruff.exe')
for action in ('format', 'check'):
    p = subprocess.run([ruff, action, '--no-cache', '--stdin-filename',FILE,'-'], input=s.encode(), capture_output=True,cwd=W,timeout=30)
    (D / ('03-' + action + '.stdout.txt')).write_bytes(p.stdout)
    (D / ('03-' + action + '.stderr.txt')).write_bytes(p.stderr)
    assert p.returncode == 0
    if action == 'format':
        s = p.stdout.decode()
        assert subjects(s) == subjects(original)
(W / FILE).write_text(s,encoding='utf-8',newline='\n')
proof = {'base':BASE,'source':str(W),'product_changed':False,'all_original_subjects_AST_held':True,'actual_original_calls_return_raise_held':True,'row_cap':12,'frame_cap':18,'chain_cap':3,'no_error_messages_or_locals':True,'review_status':'ROOT_DIRECT_DIAGNOSTIC_ONLY','phase_acceptance':False}
for name in ('docs/HANDOFF.md','docs/evidence/phase-5/report.md'):
    p = W / name
    p.write_text(p.read_text(encoding='utf-8') + '\n\nCurrentc1af isolated guard-inner diagnostic observes actual SystemReport before finish and the first synchronous economic exception with bounded frame metadata; original product, errors, returned objects, test subjects and5s/6s deadlines remain. Initial diagnostic fixture Ruff complexity refusal is preserved; bounded observer helpers now own that instrumentation without exemptions. No qualifying/phase result.\n',encoding='utf-8',newline='\n')
c.pipeline(W,'test: observe inner SYSTEM report before protection finish',[FILE,'docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:codex/p5-guard-inner-current-20261125',g.runner,expected_head=BASE)
head = g.git(W,'rev-parse','HEAD')
assert not g.git(W,'diff','--name-only',BASE,head,'--','src','scripts')
proof.update(head=head,clean=not g.git(W,'status','--porcelain'),test_sha256=hashlib.sha256((W / FILE).read_bytes()).hexdigest())
(D / 'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
