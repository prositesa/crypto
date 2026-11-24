from __future__ import annotations
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-architecture-reconcile-01a20b61')
AREA=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61')
OUT=AREA/'tracked-alias-delta-v2';OUT.mkdir(exist_ok=True)
PREVIOUS='9f119725633b293ee89768c25d425167fa100a10'
paths=['tests/architecture/rules/imports.py','tests/unit/boundary/test_type_checking_stub_rule.py']
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.run(['git',*args],cwd=ROOT,check=True,stdout=subprocess.PIPE).stdout
static={}
for name,command in [('ruff',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check',*paths]),('format',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check',*paths]),('mypy',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--cache-dir',str(OUT/'mypy-cache'),*paths])]:
    result=subprocess.run(command,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (OUT/(name+'.txt')).write_bytes(result.stdout)
    static[name]={'command':command,'exit':result.returncode,'sha256':SHA(result.stdout)}
assert all(row['exit']==0 for row in static.values()),static
manifest=json.loads((AREA/'candidate-v1/MANIFEST.json').read_bytes())
held={}
for path,row in manifest['files'].items():
    if path not in paths:
        assert SHA((ROOT/path).read_bytes())==row['after_sha256']
        held[path]=row['after_sha256']
test=paths[1];old=ast.parse(git('show',f'{PREVIOUS}:{test}'));new=ast.parse((ROOT/test).read_bytes())
old_fn=next(n for n in old.body if isinstance(n,ast.FunctionDef));new_fn=next(n for n in new.body if isinstance(n,ast.FunctionDef))
old_rows=old_fn.decorator_list[0];new_rows=new_fn.decorator_list[0]
assert isinstance(old_rows,ast.Call) and isinstance(new_rows,ast.Call)
old_values=old_rows.args[1];new_values=new_rows.args[1]
assert isinstance(old_values,ast.List) and isinstance(new_values,ast.List)
assert len(old_values.elts)==8 and len(new_values.elts)==11
old_dumps=[ast.dump(n,include_attributes=False) for n in old_values.elts]
new_dumps=[ast.dump(n,include_attributes=False) for n in new_values.elts]
assert [value for value in new_dumps if value in old_dumps]==old_dumps
examples=["import foreign as t\nif t.TYPE_CHECKING:\n    import _typeshed\ndef f():\n    import typing as t\n", "from foreign import TYPE_CHECKING\nif TYPE_CHECKING:\n    import _typeshed\ndef f():\n    from typing import TYPE_CHECKING\n"]
facts=[]
for example in examples:
    tree=ast.parse(example)
    imports=[{'line':node.lineno,'text':ast.unparse(node)} for node in ast.walk(tree) if isinstance(node,ast.Import|ast.ImportFrom)]
    facts.append({'source':example,'ast_walk_import_order':imports})
record={'kind':'AUTHOR_SOURCE_REVIEW_FINDING_STATIC_ONLY_NOT_MEASURED_RUNTIME','previous_head':PREVIOUS,'source_witness':'tests/architecture/rules/sources.py Resolver.__init__107-115 uses one alias map populated by ast.walk across every scope. It cannot independently establish a module guard binding.','witness_AST_metadata':facts,'repair':'Before the limited _typeshed skip, require a single canonical module-level typing binding, with no conflicting import alias/wildcard; retain existing Store/arg/definition shadow checks. No product/runtime authenticity fence.','new_negative_cases':3,'original_eight_case_ASTs_held':True,'foreign_library_explicitly_installed_in_fixture_closure':True,'unaffected_other_seven_files_exact':held,'static':static,'runtime_UNRUN':True,'changed_paths':{path:SHA((ROOT/path).read_bytes()) for path in paths},'prior_delivery_retained':str(AREA/'tracked-adoption-v1/SOURCE-DELIVERY.json')}
(OUT/'SOURCE-REVIEW-FINDING.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
digest=SHA((OUT/'SOURCE-REVIEW-FINDING.json').read_bytes())
entry=f'- **P6-ARCHITECTURE-TYPING-ALIAS-SOURCE-DELTA-20261124:** Author actual-source read after9f found Resolver107-115 flattens import aliases across every scope. Narrow _typeshed exemption now requires single canonical module-level typing binding and refuses wildcard/local alias overlap; all prior eight fixtures held, three new negative DATA fixtures include installed foreign dependency so unrelated IMP3 cannot mask the intended refusal. Only imports.py and new stub-rule test changed; other seven adopted paths remain byte-exactc81/2ca. Static Ruff/format/strictMypy2 GREEN; SOURCE-REVIEW-FINDING SHA{digest}. This is a source-review finding, runtime UNRUN, not an invented measured failure. Old9f/4c78 delivery preserved and superseded for source review by this bounded successor. SAME Root integrated reviewer/current4c terminal/archive/explicit Linux subset grant still required; no other source/P5/workflow changes or qualification claim.\n\n'
path=ROOT/'docs/HANDOFF.md';raw=path.read_bytes();marker=b'# HANDOFF: current work\n';path.write_bytes(raw.replace(marker,marker+b'\n'+entry.encode(),1))
lesson='- Static TYPE_CHECKING dependency exemptions must resolve the module binding in its own scope (2026-11-24): a flow-insensitive alias resolver that walks nested functions cannot prove which typing alias guards a module import. Require a single canonical module-level binding and retain conflicting-alias/wildcard negatives. Put unrelated fixture libraries in the declared dependency closure so their own missing-distribution finding cannot hide a failed guard control. This remains static external-dependency validation, not runtime own-Code authentication.\n\n'
path=ROOT/'docs/spec/lessons.md';raw=path.read_bytes();index=raw.index(b'- Architecture reconciliation');path.write_bytes(raw[:index]+lesson.encode()+raw[index:])
entry='## 2026-11-24 - A nested import alias must not authorize a module TYPE_CHECKING exemption\n\nAuthor source review of actual9f found Resolver.__init__ uses ast.walk and a single alias table for all scopes. A nested import typing as t could overwrite the static resolution of a module foreign t.TYPE_CHECKING guard, so the first exemption could skip a real runtime _typeshed dependency. No runtime baseline is invented: this is a source-found guard defect. The bounded successor requires one canonical module-level typing import with no conflicting alias or wildcard and keeps prior Store/arg/definition checks. All original eight case ASTs remain and three new negative cases use an explicitly installed foreign library so unrelated IMP3 does not mask the intended _typeshed refusal. Other seven adopted files remain exact; only imports.py/newtest plus coordination docs change. Ruff/format/strictMypy2 actual GREEN, runtime UNRUN and SAME integrated source review remain required. Old9f delivery and static refusals stay historical.\n\n'
path=ROOT/'docs/spec/mistakes-ledger.md';raw=path.read_bytes();index=raw.index(b'\n')+1;path.write_bytes(raw[:index]+b'\n'+entry.encode()+raw[index:])
print(json.dumps({'source_review_finding_sha256':digest,'static':'GREEN2','other7':'BYTE_HELD','runtime':'UNRUN'}))
