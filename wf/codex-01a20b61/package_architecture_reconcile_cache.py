from __future__ import annotations
import ast
import copy
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61')
AREA = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61')
OUT = AREA / 'candidate-v1'
HEAD = '4c2399027f0b965601146b8a547e6bbeddbb40fd'
D72 = 'd72a8f297b1639d0d4831e1684824c49d9ff7349'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.run(['git', *args], cwd=ROOT, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
def raw(path: str, head: str=HEAD) -> bytes:
    return git('show', f'{head}:{path}')
def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)
def write(name: str, value: object) -> None:
    (OUT / name).write_bytes((json.dumps(value, indent=2, sort_keys=True)+'\n').encode())

# Exact legacy debt: only the canceled defining-module receiver/method tuple was removed.
client = 'src/trader/adapters/binance/client.py'
old_head = '273a420a9cd798df60cdcd9d523bd6e359e9f011'
before = raw(client, old_head)
after = raw(client)
tree = ast.parse(before)
deleted = [n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_PAPER_FUNDING_READ_METHODS' for t in n.targets)]
assert len(deleted) == 1
tree.body.remove(deleted[0])
assert dump(tree) == dump(ast.parse(after))
def definitions(source: bytes) -> dict[str, bytes]:
    text = source.decode(); lines = text.splitlines(True)
    return {f'{type(node).__name__}:{node.name}': ''.join(lines[node.lineno-1:node.end_lineno]).encode() for node in ast.parse(text).body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
assert definitions(before) == definitions(after)
signer = {'status': 'ONE_CANCELED_TAIL_INVERSE_EXACT_WHOLE_AST', 'old_head': old_head, 'current_head': HEAD, 'current_last_change': git('log','-1','--format=%H',HEAD,'--',client).decode().strip(), 'path': client, 'old_blob': git('rev-parse',f'{old_head}:{client}').decode().strip(), 'current_blob': git('rev-parse',f'{HEAD}:{client}').decode().strip(), 'old_ast_sha256': SHA(dump(ast.parse(before)).encode()), 'current_ast_sha256': SHA(dump(ast.parse(after)).encode()), 'deleted_node': ast.unparse(deleted[0]), 'all_top_level_function_and_class_source_bytes_held': True, 'definitions_held': sorted(definitions(before)), 'signing_header_secret_detection_copy_and_mutation_negative_tests_held': True, 'production_changed': False}
write('SIGNER-PROVENANCE-INVERSE.json', signer)

# Real protected P5 dependencies: classify exact import statements, no ignore or product edit.
paths = ['src/trader/config/native_runtime.py', 'src/trader/risk/paper_config.py', 'src/trader/risk/paper_prepared.py']
def edges(head: str) -> list[dict[str, object]]:
    found = []
    for path in paths:
        source = raw(path, head); tree = ast.parse(source)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or not node.module:
                continue
            wanted = path == paths[0] and node.module.startswith(('trader.risk.', 'trader.store.')) or path != paths[0] and node.module.startswith('trader.config.')
            if wanted:
                found.append({'path': path, 'line': node.lineno, 'end_line': node.end_lineno, 'module': node.module, 'names': [a.name for a in node.names], 'statement': ast.get_source_segment(source.decode(), node), 'blob': git('rev-parse',f'{head}:{path}').decode().strip(), 'source_sha256': SHA(source)})
    return sorted(found, key=lambda row: (str(row['path']), int(row['line'])))
current = edges(HEAD); previous = edges(D72)
signature = lambda rows: [(row['path'], row['module'], row['names']) for row in rows]
assert len(current) == 7 and signature(current) == signature(previous)
proposal = Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/risk-config-cycle-repair/candidate-d72/MANIFEST.json')
dependency = {'status': 'REAL_PROTECTED_P5_DEPENDENCY_NOT_WAIVED_NOT_ADOPTED', 'source_head': HEAD, 'actual_import_linter': {'files':856, 'dependencies':9110, 'kept':30, 'broken':2}, 'current_seven_import_statements':current, 'known_d72_seven_import_statements':previous, 'same_exact_edge_names_as_known_proposal':True, 'reported_five_import_items': 'two config->risk statements grouped, two config->store statements grouped, plus three reverse imports', 'known_proposal_manifest':str(proposal), 'known_manifest_sha256':SHA(proposal.read_bytes()), 'known_patch_sha256':'b0b8e059e7ac35d62d4d30c44364b327b570dfae884a428f6b4a1e1e693ce9db', 'context_only_no_wholecopy_or_runtime_claim':True, 'owner_required': 'P5 contextual composition adoption/review/actual Linux + PAPER acceptance', 'proposed_category':'move NativeConfigurationOwner byte-exact to admin composition; inject actual selected registry Key through read-only settings port; preserve Risk/Store/clock/task/deadlines; review Callable[...,object] typing limitation'}
write('P5-DEPENDENCY-FACTS.json',dependency)

# Two canceled DATA/own-receiver variants only. All unrelated AST and assertions are unchanged.
path = 'tests/unit/service/test_binance_capabilities.py'
old = ast.parse(raw(path)); new = ast.parse((OUT/'source'/path).read_bytes())
fn_name = 'test_plan_original_held_result_cannot_be_borrowed_by_equal_or_replaced_data'
fn = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == fn_name)
for decorator in fn.decorator_list:
    if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
        values=decorator.args[1]
        assert isinstance(values, ast.List)
        values.elts=[n for n in values.elts if not (isinstance(n, ast.Constant) and n.value in {'risk-owner','risk-method'})]
class RemoveCanceled(ast.NodeTransformer):
    def visit_If(self, node: ast.If) -> ast.If:
        self.generic_visit(node)
        if node.orelse and isinstance(node.orelse[0],ast.If):
            candidate=node.orelse[0]
            if isinstance(candidate.test,ast.Compare) and any(isinstance(v,ast.Constant) and v.value in {'risk-owner','risk-method'} for v in candidate.test.comparators):
                node.orelse=candidate.orelse
        return node
RemoveCanceled().visit(fn)
assert dump(old)==dump(new)
write('CANCELED-RISK-VARIANTS-INVERSE.json',{'source_head':HEAD,'path':path,'status':'EXACT_AST_INVERSE_TWO_PARAMS_TWO_BRANCHES_ONLY','removed':['risk-owner','risk-method'],'retained':['approval-copy','result-after-await'],'all_other_functions_parameters_assertions_and_producer_source_held':True,'runtime_UNRUN':True})

hyg = [
 {'path':'src/trader/admin/ctl/paper_clock_binding.py','lines':[53,59,65,69,73,79],'classification':'mixed composition registration and legacy concrete-type selection; actual bundle lifetime/reader remain live','purpose':'global kind/values/reader adapters break admin/service import cycle; is_native routes class; actual value functions invoke _require_open in paper_clock479+','minimal_owner_proposal':'P5 replace module-mutable registration with explicit typed adapter/composition; do not erase bundle/reader lifetime or add HYG grant'},
 {'path':'src/trader/risk/native_paper.py','lines':[1209,1212,1222,4355,4383,4714,4730,4737],'classification':'mixed legacy defining-module operation selection with genuine Task/lease/physical-journal call chain','purpose':'operations call actual _journal_request/_journal_capture_current, owner.runtime, _task and lease; dictionary itself has no task state','minimal_owner_proposal':'P5 ordinary explicit immutable operation composition or dependency inversion; remove canceled issuer-origin assumptions separately while preserving Task/loan/Store checks; no table deletion/blanket exception'},
 {'path':'src/trader/risk/native_paper.py','lines':[4834,4840],'classification':'delete of lexical local factory name, not global object-item deletion','purpose':'factory creates system execution closures; after calling factory its name is deleted; hygiene facts were invalidated by arbitrary earlier eager calls','minimal_owner_proposal':'P5 remove unnecessary factory-name deletion or simplify canceled execution-original machinery contextually; do not broadly allow arbitrary module Delete'},
 {'path':'src/trader/risk/paper_protection.py','lines':[36,39,40,63,70,82,97],'classification':'mixed legacy concrete actor route with genuine retained protection operations','purpose':'_ACTOR holds class plus operations; _owned/_task/_source_stage/_system_capture_current preserve actual runtime/task/stage ownership','minimal_owner_proposal':'P5 explicit immutable operation composition; separate class-origin selection from actual retained owner state; no deletion of real lifetime/Task checks or HYG whitelist'},
 {'path':'src/trader/sys/service/paper_clock.py','lines':[479,494,503],'classification':'actual eager registration work, not merely an immutable definition','purpose':'registers own bundle class and actual value/reader functions with admin adapter; _require_open guards before values/reader use','minimal_owner_proposal':'P5 explicit composition initialization instead module import call; retain same reader and lifetime; no static import-work exception'},
 {'path':'src/trader/sys/service/paper_financial_source.py','lines':[240],'classification':'read-only compatibility operation table, no observed mutation','purpose':'_FUNDING=dict(_OWNER_METHODS) indexes source capture and refresh functions','minimal_owner_proposal':'CACHE category only: MappingProxyType(_OWNER_METHODS), retain exact callable values and all caller boundaries; P5 release/review/runtime first'},
 {'path':'src/trader/sys/service/paper_protection_source.py','lines':[1315],'classification':'actual invocation/loan concurrency registry, not canceled donor registry','purpose':'_RECEIVER_QUERIES stores one active receiver query with engine/source/task/loan and finally removal','minimal_owner_proposal':'P5 move same registry state into existing concrete owner if architecture needs it; preserve exact uniqueness/task/lifetime checks; NEVER delete or blanket grant'},
]
for row in hyg:
    row['blob']=git('rev-parse',f"{HEAD}:{row['path']}").decode().strip()
    row['source_sha256']=SHA(raw(str(row['path'])))
write('HYG-PROTECTED-CLASSIFICATION.json',{'source_head':HEAD,'status':'SEVEN_REAL_OR_MIXED_PRODUCER_CONCERNS_NO_RULE_WAIVER','rows':hyg,'actual_task_witnesses':['src/trader/sys/service/paper_order_records.py:637-647','src/trader/sys/service/paper_protection_records.py:492-506','src/trader/risk/native_paper.py:4730-4737'],'protected_source_writes':False})

# Final file manifest and real Git apply check against an isolated index, never the Source index.
files=sorted((OUT/'source').rglob('*.py')); patch=[]; rows={}
for path in files:
    rel=path.relative_to(OUT/'source').as_posix(); new=path.read_bytes(); ast.parse(new,filename=rel)
    result=subprocess.run(['git','show',f'{HEAD}:{rel}'],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    old=result.stdout if result.returncode==0 else None
    patch.append(''.join(difflib.unified_diff((old or b'').decode().splitlines(True),new.decode().splitlines(True),fromfile='a/'+rel if old is not None else '/dev/null',tofile='b/'+rel)))
    rows[rel]={'before_sha256':SHA(old) if old is not None else None,'after_sha256':SHA(new),'bytes':len(new)}
(OUT/'CANDIDATE.patch').write_bytes(''.join(patch).encode())
environment=os.environ.copy();environment['GIT_INDEX_FILE']=str(OUT/'apply-check.index')
subprocess.run(['git','read-tree',HEAD],cwd=ROOT,env=environment,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
result=subprocess.run(['git','apply','--cached','--check',str(OUT/'CANDIDATE.patch')],cwd=ROOT,env=environment,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(OUT/'apply-check.txt').write_bytes(result.stdout)
assert result.returncode==0,result.stdout
static=json.loads((OUT/'STATIC.json').read_bytes());assert static['mypy']['exit']==0 and all(r['exit']==0 for r in static['ruff'])
manifest=json.loads((OUT/'MANIFEST.json').read_bytes());manifest.update({'status':'CACHE_REVIEWABLE_STATIC_GREEN_RUNTIME_UNRUN_NOT_ADOPTED','files':rows,'patch_sha256':SHA((OUT/'CANDIDATE.patch').read_bytes()),'static_ast_ruff_format_mypy':'GREEN_9_FILES','git_apply_check_exact_4c_isolated_index':'GREEN','proofs':{name:SHA((OUT/name).read_bytes()) for name in ['SIGNER-PROVENANCE-INVERSE.json','CANCELED-RISK-VARIANTS-INVERSE.json','P5-DEPENDENCY-FACTS.json','HYG-PROTECTED-CLASSIFICATION.json','STATIC.json']},'remaining':['SAME integrated guard review after owner claim/adoption','Official affected Linux controls after current fullB terminal and Root grant','Protected P5 import/HYG producer dependencies remain OPEN']})
write('MANIFEST.json',manifest)
print(json.dumps({'manifest_sha256':SHA((OUT/'MANIFEST.json').read_bytes()),'patch_sha256':manifest['patch_sha256'],'files':len(files),'proofs':manifest['proofs']}))
