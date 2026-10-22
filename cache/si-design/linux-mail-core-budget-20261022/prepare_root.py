"""Prepare isolated core-mail budget evidence; no current project writes/imports."""
from pathlib import Path
import ast
import hashlib
import json
import shutil

here=Path(__file__).resolve().parent
root=here.parents[2]
source=here/'source'
base=['pyproject.toml','src/trader_safebox/__init__.py','tests/__init__.py','tests/safebox/__init__.py']
for rel in base:
    path=source/rel
    assert not path.exists()
    path.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(root/rel,path)
(source/'tests/safebox/mail/__init__.py').write_text('"""Cache-only pure mail policy tests."""\n')
pins={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*') if p.is_file()}
assert len(pins)==8
shutil.copytree(source,here/'initial-source-before-statics')
scope={
 'status':'ROOT_CACHE_ONLY_CORE_MAIL_BUDGET_IMPLEMENTATION_DEFAULTS',
 'basis':'.cache/si-design/PLAN.md section4.17 and retargetedP17FN12, latest mandatoryEMAIL userdecision. SAMEoriginalcheckout/main/sharedclaim; actual969/SAME2 frozen during guardwhole gate.',
 'new_paths':['src/trader_safebox/mail/__init__.py','src/trader_safebox/mail/core_budget.py','tests/safebox/mail/__init__.py','tests/safebox/mail/test_core_budget.py'],
 'base4_raw_exact':{p:pins[p] for p in base},
 'contract':'Pure core+sictl shared10/hour100/rolling24h,30reservedforurgent so normal<=70/day;urgentmayuseunusednormalcapacity. Urgent pair(template,condition)6h sharedactors. No scheduler/send/statecommit;trustedclassification/history/permailboxtransaction/clockremaincallerresponsibility.',
 'explicit_implementation_defaults':'Intervals(now-window,now], exactexpiryrestorescapacity; nativeu64time incl0/max, futurehistory refuses. Repeat suppression precedescapdeferral,thenDAY/HOUR/RESERVED. Exactnative tuple/records/scalars;metadataopaque native nonemptytext notfutureclosedmailschema. No currentnowread, newpacingthreshold,recipient,password orforeignprotocol.',
 'out_of_scope':'Actual source/docs/memory/Git/MANIFEST/grants/wire changes;SMTP/network/accounts/mail sends;queue/durability/atomicreservation/batching/activeconditionclear/own150reserve/batch24/RouterOS48/sanitizer/templates/identity/wholemailfeatureacceptance.',
 'verification':'Only new focusedtests+statics3 x64 andA/Bx64+ARM isolateddevimages,notoldvault/quality/guardsuite rerun. Meaningfulcapacity/reserve/dedup/nativetype/boundary/epoch/oraclecontrols. Independentpeer and rootrawreview required beforecacheacceptance.'
}
(here/'root-scope.json').write_text(json.dumps(scope,indent=2)+'\n')
prototype=here.parent/'linux-vault-key-20261021/composition-v1'
runner=(prototype/'run_linux.py').read_text().replace('si3-composition','mail-core-budget').replace('SECRET_MASKER_RESULT ','MAIL_BUDGET_RESULT ').replace('CACHE ONLY bytes-only vault composition new module; no earlier foundation rerun, storage/runtime/full SI3 acceptance','CACHE ONLY pure core/sictl mail-budget primitive; no accounts/network/SMTP/queue/actual adoption or whole mail acceptance')
inner=(prototype/'run_inner.py').read_text()
start=inner.index("for name in ['errors'")
end=inner.index("assert not any(n=='trader'",start)
inner=inner[:start]+"module=importlib.import_module('trader_safebox.mail.core_budget')\nassert Path(module.__file__).resolve()==root/'src/trader_safebox/mail/core_budget.py'\n"+inner[end:]
inner=inner.replace('src/trader_safebox/vault','src/trader_safebox/mail').replace('tests/safebox/vault','tests/safebox/mail').replace('test_composition.py','test_core_budget.py').replace('SECRET_MASKER_RESULT ','MAIL_BUDGET_RESULT ')
for name,text in [('run_linux.py',runner),('run_inner.py',inner)]:
    ast.parse(text)
    (here/name).write_text(text,newline='\n')
shutil.copyfile(prototype/'pytest.ini',here/'pytest.ini')
print(json.dumps({'source_files':len(pins),'scope_sha256':hashlib.sha256((here/'root-scope.json').read_bytes()).hexdigest()}))
