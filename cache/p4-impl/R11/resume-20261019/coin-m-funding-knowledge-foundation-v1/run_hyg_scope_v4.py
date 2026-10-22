"""Original scanners only: metadata conftest projection, no candidate/product import."""
import ast
import dataclasses
import hashlib
import json
from pathlib import Path
import sys
import types

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
SOURCE=HERE/'candidates-v4'
OUT=HERE/'hyg-scope-v4'
assert not OUT.exists();OUT.mkdir()
helpers=['tests/__init__.py','tests/architecture/__init__.py','tests/architecture/rules/__init__.py',
         'tests/architecture/rules/sources.py','tests/architecture/rules/imports.py',
         'tests/architecture/rules/hygiene.py','tests/architecture/rules/scope.py']
sha=lambda b:hashlib.sha256(b).hexdigest()
pins={}
for name in helpers:
    raw=(ROOT/name).read_bytes();dest=OUT/'helpers'/name
    dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw);pins[name]=sha(raw)
sys.path.insert(0,str(OUT/'helpers'))
metadata=types.ModuleType('tests.conftest')
metadata.PROJECT_ROOT=HERE/'mypy-v4/closure'
sys.modules['tests.conftest']=metadata
from tests.architecture.rules.hygiene import scan_import_time_state,scan_suppressions
from tests.architecture.rules.scope import scan_scope_law
records=[]
for path in sorted((SOURCE/'src').rglob('*.py')):
    name=path.relative_to(SOURCE).as_posix();before=(HERE/'preimages'/name).read_text(encoding='utf-8');after=path.read_text(encoding='utf-8')
    row={'path':name,'sha256':sha(path.read_bytes())}
    for label,text in [('original',before),('candidate',after)]:
        tree=ast.parse(text,filename=name)
        row[label]=[dataclasses.asdict(x) for x in [*scan_import_time_state(tree,name),*scan_suppressions(text,name),*scan_scope_law(tree,name)]]
    key=lambda r:(r['path'],r['rule'],r['detail'])
    assert sorted(map(key,row['original']))==sorted(map(key,row['candidate'])),name
    row['new_findings']=[];records.append(row)
assert not any(n=='trader' or n.startswith('trader.') or n.startswith('trader_domain') for n in sys.modules)
assert all(sha((ROOT/n).read_bytes())==v for n,v in pins.items())
result={'status':'ORIGINAL_HYG_SCOPE_FINDINGS_UNCHANGED_NO_NEW_FINDINGS','records':records,'helper_pins':pins,
        'projection':'Only PROJECT_ROOT metadata; no actual conftest, pytest, product or test body imported.',
        'limitation':'AST scanner projection, not actual architecture gate/functional acceptance; existing raw SCOPE findings remain raw and are not new grants.',
        'helper_sha256':sha(Path(__file__).read_bytes())}
(OUT/'receipt.json').write_bytes((json.dumps(result,indent=2)+'\n').encode())
print(json.dumps({'receipt_sha256':sha((OUT/'receipt.json').read_bytes()),'targets':len(records),
                  'candidate_raw_findings':sum(len(x['candidate']) for x in records),'new':0}))
