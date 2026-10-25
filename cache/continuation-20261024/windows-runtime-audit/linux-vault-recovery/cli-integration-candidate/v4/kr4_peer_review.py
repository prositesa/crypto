import ast
import copy
import hashlib
import json
import re
from pathlib import Path
b=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/cli-integration-candidate/v4')
wt=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(n): return ast.dump(n,include_attributes=False)
ready=b/'source-ready.json'
assert sha(ready)=='faf668a0b6e0bde4ae972c654d792cab3239facb9e57ab7a45db309d82480dc4'
r=json.loads(ready.read_text(encoding='utf-8'))
class Docs(ast.NodeTransformer):
    def visit_Module(self,n): return self._strip(n)
    def visit_ClassDef(self,n): return self._strip(n)
    def visit_FunctionDef(self,n): return self._strip(n)
    def _strip(self,n):
        self.generic_visit(n)
        if n.body and isinstance(n.body[0],ast.Expr) and isinstance(n.body[0].value,ast.Constant) and isinstance(n.body[0].value.value,str): n.body.pop(0)
        return n
rows=[]; counts=0; changes=0; extras=0
for row in r['files']:
    logical=row['logical_path']; before=Path(row['original']['path']); after=Path(row['candidate']['path'])
    assert sha(before)==row['original']['sha256'] and sha(after)==row['candidate']['sha256']
    assert (wt/logical).read_bytes()==before.read_bytes()
    a=ast.parse(before.read_text(encoding='utf-8')); z=ast.parse(after.read_text(encoding='utf-8'))
    oa=[dump(n) for n in ast.walk(a) if isinstance(n,ast.Assert)]
    na=[dump(n) for n in ast.walk(z) if isinstance(n,ast.Assert)]
    assert all(n in na for n in oa)
    counts+=len(oa)
    normalized=copy.deepcopy(z)
    local=0
    if logical.startswith('tests/'):
        normalized.body=[n for n in normalized.body if not (isinstance(n,ast.ImportFrom) and n.module=='trader.admin.vault.vaultkey' and [alias.name for alias in n.names]==['IntakeProblem'])]
        for n in ast.walk(normalized):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='FileKeys':
                assert len(n.args)==3 and dump(n.args[2])==dump(ast.parse('(IntakeProblem.KEY_MISSING,)',mode='eval').body)
                n.args[2]=ast.Tuple(elts=[],ctx=ast.Load()); local+=1
        if logical.endswith('/test_commands.py'):
            f=next(n for n in normalized.body if isinstance(n,ast.FunctionDef) and n.name=='test_main_without_a_terminal_stores_nothing')
            assert f.args.args[-1].arg=='capsys'
            f.args.args.pop()
            expected=[ast.parse('shown = capsys.readouterr()').body[0],ast.parse('assert "interactive console" in shown.err').body[0],ast.parse('assert "vault composition refused" not in shown.err').body[0],ast.parse('assert shown.out == ""').body[0]]
            assert [dump(n) for n in f.body[-4:]]==[dump(n) for n in expected]
            del f.body[-4:]
            extras+=3
    else:
        found=0
        for n in ast.walk(normalized):
            if isinstance(n,ast.Constant) and isinstance(n.value,str) and 'run it yourself in a terminal:' in n.value:
                n.value=n.value.replace('run it yourself in a terminal:','run it in a terminal:'); found+=1
        assert found==1
    assert local==row['missing_fact_corrections']
    changes+=local
    assert dump(Docs().visit(a))==dump(Docs().visit(normalized)),logical
    rows.append({'path':logical,'before_sha256':sha(before),'sha256':sha(after),'actual_WT_preimage_exact':True,'old_assertions_retained':len(oa),'all_other_executable_AST_exact_after_only_declared_reversals':True})
assert counts==280 and changes==4 and extras==3
plan=json.loads(Path(r['native_plan']['path']).read_text(encoding='utf-8'))
raw=Path(r['original_native_failure']['raw']['path'])
assert sha(raw)==r['original_native_failure']['raw']['sha256']
failed=set(re.findall(r'^FAILED\s+(\S+)',raw.read_text(encoding='utf-8'),re.MULTILINE))
planned=set(plan['selectors'])
assert len(failed)==12 and len(planned)==13 and failed<=planned
assert planned-failed=={'tests/unit/vault/test_commands.py::test_main_without_a_terminal_stores_nothing'}
receipt={'status':'INDEPENDENT_CLI_V4_FOUR_FILE_SOURCE_REVIEW_CLOSED','issues':[],'source_ready':{'path':str(ready),'sha256':sha(ready)},'files':rows,'proof':{'all_original_assertion_nodes_AST_exact':280,'new_console_boundary_assertions':3,'typed_missing_key_fixture_corrections':4,'all_other_executable_AST_exact_after_only_declared_reversals':True,'native_selection':'Exactly12 actual raw failed nodes plus1 approved formerly false-cause pass; no133 replay. Raw failure log hash verified, no new tests run.'},'semantics':'KEY_MISSING is an actual typed FileKeys intake diagnostic for absent current/next keys, not a relaxation of FileKeys/native vault validation. Only fake composition fixtures change. Console retains the same terminal predicate/refusal class/exit/custody behavior and Linux remedy; restores original run-it-yourself wording. New assertions ensure actual interactive-console refusal rather than unrelated composition failure. Only false-current Windows documentation/null-device prose changes; Windows development/browser encoding controls remain.','bounds':'Source peer only; native13 and actualWT typecheck remain ROOT-owned. No fullL6/L7, deployment, custody or account acceptance is claimed.','actions':{'imports_tests_native_mypy_mirrors':0,'source_Git_docs_edits':0}}
out=b/'kr4-independent-review.json'
out.write_text(json.dumps(receipt,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out),'status':receipt['status'],'old_assertions':counts,'failed_nodes':len(failed)},indent=2))
