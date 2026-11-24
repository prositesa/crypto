from __future__ import annotations
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-architecture-reconcile-01a20b61')
AREA=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61')
OUT=AREA/'tracked-review-repair-v3';OUT.mkdir(exist_ok=True)
PREVIOUS='30384484265aa8f89aa075b3e97053078cdeb353'
paths=['tests/architecture/rules/imports.py','tests/architecture/rules/encoding.py','tests/unit/boundary/test_type_checking_stub_rule.py','tests/unit/boundary/test_encoding_rule.py']
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.run(['git',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
static={}
for name,command in [('ruff',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check',*paths]),('format',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check',*paths]),('mypy',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--cache-dir',str(OUT/'mypy-cache'),*paths])]:
    result=subprocess.run(command,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (OUT/(name+'.txt')).write_bytes(result.stdout)
    static[name]={'command':command,'exit':result.returncode,'sha256':SHA(result.stdout)}
assert all(row['exit']==0 for row in static.values()),static
test=paths[2];old=ast.parse(git('show',f'{PREVIOUS}:{test}'));new=ast.parse((ROOT/test).read_bytes())
def params(tree: ast.Module) -> list[ast.expr]:
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef))
    decorator=fn.decorator_list[0];assert isinstance(decorator,ast.Call)
    rows=decorator.args[1];assert isinstance(rows,ast.List)
    return rows.elts
dump=lambda node:ast.dump(node,include_attributes=False)
old_rows=params(old);new_rows=params(new)
assert len(old_rows)==11 and len(new_rows)==21
old_values=[dump(n) for n in old_rows]
assert [dump(n) for n in new_rows if dump(n) in old_values]==old_values
for row in new_rows:
    assert isinstance(row,ast.Tuple)
    source=ast.literal_eval(row.elts[0]);assert isinstance(source,str)
    ast.parse(source)
encoding_test=paths[3]
def data_rows(raw: bytes,name: str) -> list[ast.expr]:
    tree=ast.parse(raw)
    assignment=next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==name)
    assert isinstance(assignment.value,ast.List)
    return assignment.value.elts
old_encoding=git('show',f'{PREVIOUS}:{encoding_test}');new_encoding=(ROOT/encoding_test).read_bytes()
old_bad=[dump(n) for n in data_rows(old_encoding,'VIOLATING')];new_bad=[dump(n) for n in data_rows(new_encoding,'VIOLATING')]
assert len(new_bad)==len(old_bad)+3 and [value for value in new_bad if value in old_bad]==old_bad
assert [dump(n) for n in data_rows(old_encoding,'CLEAN')]==[dump(n) for n in data_rows(new_encoding,'CLEAN')]
prior=json.loads((AREA/'tracked-alias-delta-v2/SOURCE-DELIVERY.json').read_bytes())
held={}
for path,digest in prior['code_paths'].items():
    if path not in paths:
        assert SHA((ROOT/path).read_bytes())==digest
        held[path]=digest
review=AREA/'tracked-alias-delta-v2/independent-review-303.json'
assert SHA(review.read_bytes())=='8265e3b23f9bb86c3a09e20b429eac61b4d39a11d6a05e9911352747c2c5fc5a'
record={'status':'ACTUAL_REVIEW_TWO_GROUP_REPAIR_STATIC_GREEN_RUNTIME_UNRUN','previous_head':PREVIOUS,'same_review_open_sha256':SHA(review.read_bytes()),'post_redelegation_sync':{'session':65384,'exit':1,'terminal_before_source_edits':True,'reason':'LOCK_HELD','lock_preserved':True},'changed_paths':{path:SHA((ROOT/path).read_bytes()) for path in paths},'static':static,'original11_typing_rows_AST_held':True,'new10_lexical_negative_rows_AST_parse_GREEN':True,'all_original_encoding_positive_and_negative_rows_AST_held':True,'new3_expanded_ASCII_error_negatives':True,'other5_code_paths_byte_held':held,'repair_scope':['Only actual visible lexical/string/type-param binding and TYPE_CHECKING attribute writes conservatively decline limited static _typeshed exemption','Only limited strictASCII exception declines unresolved star-expanded args/kwargs; original UTF8/locale/foreign-runtime checks and product OS decoder unchanged'],'source_product_P5_sharedtools_changes':False,'Windows_product_imports_or_tests':False,'runtime': 'UNRUN; no baseline/mutation result invented'}
(OUT/'SOURCE-GUARD.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
digest=SHA((OUT/'SOURCE-GUARD.json').read_bytes())
entry=f'- **P6-ARCHITECTURE-SAME-REVIEW-TWO-GROUP-REPAIR-20261124:** SAME actual303 review8265e3b2 found exactly two P2 groups and no other nine-file findings. Under Root explicit re-delegation/existing7908 claim and terminal normal sync65384 LOCK_HELD, helper fixes ONLY imports/newstubtest and encoding/encodingtest. TYPE_CHECKING string binders ExceptHandler/MatchAs/MatchStar/MatchMapping/type params and visible attribute Store/Del now decline static stub exemption; strictASCII shortcut declines unresolved star-expanded args/kwargs. Original11 typing rows and every original encoding positive/negative row remain AST-exact; ten lexical and three expanded-error negative DATA rows added. Other5 code paths exact303, Source/P5/shared workflow untouched. Actual Ruff/format/strictMypy4 GREEN, guardSHA{digest}; runtime/DIAG/native/SSH UNRUN. Original303 OPEN and all earlier proofs retained. SAME exact successor review/current qualifying Linux grant remain required; HYG/cycles P5 OPEN, no phase or deployment claim.\n\n'
path=ROOT/'docs/HANDOFF.md';raw=path.read_bytes();marker=b'# HANDOFF: current work\n';path.write_bytes(raw.replace(marker,marker+b'\n'+entry.encode(),1))
lesson='- An exception must be narrower than the actual boundary it exempts (2026-11-24): static TYPE_CHECKING analysis must include Python string-bound exception/pattern/type-parameter names and visible guard-attribute writes, not only ast.Name Store. An ASCII exception cannot infer default strict errors while star-expanded arguments may supply a lossy policy. Decline the limited exemption when policy or binding is unresolved; keep real unshadowed typing/strictASCII positives and all existing UTF8/runtime dependency checks.\n\n'
path=ROOT/'docs/spec/lessons.md';raw=path.read_bytes();index=raw.index(b'- Static TYPE_CHECKING');path.write_bytes(raw[:index]+lesson.encode()+raw[index:])
ledger='## 2026-11-24 - Static exemptions must cover string bindings and expanded error policies\n\nSAME actual303 independent review8265e3b2 retained OPEN with exactly two P2 groups. The limited _typeshed exemption missed ExceptHandler.name, pattern captures, type-parameter strings and visible TYPE_CHECKING attribute assignments; these can make a runtime guard truthy without ast.Name Store. The strictASCII exception also accepted a missing errors argument when unresolved **kwargs could pass errors=ignore. Correct only these bounded exceptions: conservatively decline visible lexical/type-parameter/attribute rebinding and unresolved star expansion, while preserving true unshadowed typing, explicit strictASCII and all prior locale/UTF8/runtime dependency checks. Eleven old typing DATA rows and all encoding rows remain AST-held; ten lexical and three expanded-policy negatives are added. Other five adopted files remain byte-exact; no product/P5/source runtime fence or decoder edit. Actual static4 GREEN, Linux/runtime/causal mutation evidence remains UNRUN until Root grant; no measured failure is invented. Initial Ruff return-count/style refusals were resolved without suppression; prior303 OPEN and all artifacts stay historical.\n\n'
path=ROOT/'docs/spec/mistakes-ledger.md';raw=path.read_bytes();index=raw.index(b'\n')+1;path.write_bytes(raw[:index]+b'\n'+ledger.encode()+raw[index:])
print(json.dumps({'guard_sha256':digest,'static':'GREEN4','typing_original':11,'typing_new':10,'ASCII_new':3,'runtime':'UNRUN'}))
