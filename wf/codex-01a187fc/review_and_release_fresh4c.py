from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
N=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1'
NX=Path('//?/' + N.as_posix())
assert hashlib.sha256((NX/'FRESH_ANNOTATIONS_FROZEN.json').read_bytes()).hexdigest()=='0120b5679af6c810f7505a0dcc86ca2263559a6a6e183e1a6dbe5c99bea338c2'
head='4c4200fc3c1153ab101696d04d7b4d7f388e248b'
base='0eac5bc009738788d1390eb89ed966f07025ad3a'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
g=['git','-c','core.fsmonitor=false']
def read(revision,name):
    return subprocess.check_output(g+['show',revision+':'+name],cwd=R,env=env).decode('utf-8')
name='src/trader_domain/market_source.py'
old=ast.parse(read(base,name))
current=ast.parse(read(head,name))
def target(tree):
    return next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_checked_fields')
a,b=target(old),target(current)
assert len(a.body)==len(b.body)
assert isinstance(a.body[1],ast.Assign) and isinstance(b.body[1],ast.Assign) and isinstance(b.body[1].value,ast.IfExp)
assert ast.dump(b.body[1].value.orelse)==ast.dump(a.body[1].value)
b.body[1]=a.body[1]
assert ast.dump(old)==ast.dump(current)
pg=json.loads((NX/'current-pregate/RESULT.json').read_bytes())
assert pg['head']==head and pg['exit']==0 and pg['included_RAW_and_all_metadata_before_after_exact']
review={'status':'CLOSED0_SOURCE_ONLY','reviewer':'Root nonauthor integrated delta review',
        'head':head,'base':base,'whole_Domain_AST_inverse':'ONLY declared hints IfExp; generic fallback exact; comments only elsewhere',
        'reasoning':['Exactly two known dataclasses have own resolved annotations and empty annotated base; fresh shallow mapping preserves actual annotation objects without a cache or callable seam.',
          'Original existing native class/MRO/annotation/annotator/Field/function guards dominate checked copy and row strict constructors; actual values still pass original fields/getattr/_typed/setattr and strict nested constructors.',
          'Other types retain exact get_type_hints path; subclass/inherited generic behavior is unchanged. Namespace damage cannot grant cached schema authority because no schema is cached.',
          'Whole new tests read: actual original get_type_hints Code PY_START positive baseline and targetkind observation, no fenced-helper replacement; metadata refusal/restoration, strict nested/shell and detachment; original71 retained.',
          'PAGE compile-only pin change796→803 follows actual seven-code source shift; original assertions and all unrelated runtime inputs held.'],
        'runtime':'UNRUN; no speed/sufficient14pages/PRIMARY/fill/default/phase acceptance'}
p=NX/'ROOT_FRESH_ANNOTATIONS_SOURCE_REVIEW.json'
assert not p.exists()
p.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
reviewsha=hashlib.sha256(p.read_bytes()).hexdigest()
p=NX/'CONTROL83.json'
assert not p.exists()
p.write_text(json.dumps(['tests/unit/risk/test_market_source_quality_copy.py'])+'\n',encoding='utf-8')
p=NX/'PAPER1.json'
assert not p.exists()
p.write_text(json.dumps(['tests/unit/service/test_native_paper_market_refresh.py::test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt'])+'\n',encoding='utf-8')
hf=R/'docs/HANDOFF.md'
s=hf.read_text(encoding='utf-8')
marker='## Now (current entries only)\n\n'
assert s.count(marker)==1
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO ROOT/UID P5: Freshannotations Source4c4200fc3/treecc974341/packet0120b567 CLEAN/PUSHED/static3+PAGE7GREEN/currentdefaultPG0/CLEAN/public2563RAW+all2564metadata/207paths. Rootnonauthor SAMEdeltaSOURCEreview {reviewsha} CLOSED0_SOURCE_ONLY: wholeDomainASTinverseONLYchecked_fields hintsIfExp, oldgenericfallbackexact, exactly2ownresolvednativeannotations/freshdetachedmap/no cache/resolver/parent/7thop/newauthority; old_typed/strictctors/quality+Store independentcopy/currentness/CAS held. Original71AST+new12/current83 runtimeUNRUN. RootRELEASES FIRSTnativeWHOLE83 DIAG-P5-FRESH4C-ARM-A ownrun-p5-fresh4c-arm/fixed.3/unchanged845diagnostic, actualoldcontrols rerunbecauseconstructorinputchanged, notroutine71replay. LocalDockerprivate-name exclusion onthisoldSourcebranch remainsUNQUALIFIED so no localphysicalacceptance; requiredfuturecurrentx86/finaltrain retained. Next ONLYafter83GREEN originalcostOFFPAPER1 onSAME4c/PAGE7 beforecourier, no newprofiling/budget/61peer/mask/field weakening. P6SINGLELOCK_HELDterminal/zero remotefiles, E11waiternotifyONLY/freshACK needed; ordinary.3 free/noRolewindow. No performance/sufficiency/PRIMARY/fill/default/fullphaseclaim.\n\n'
s=s.replace(marker,marker+entry,1)
hf.write_text(s,encoding='utf-8')
for args in [['add','docs/HANDOFF.md'],['commit','-m','Review precise PAPER metadata fix and release native changed controls'],['push','origin','main']]:
    subprocess.run(g+args,cwd=R,env=env,check=True)
print('ROOT_SOURCE_REVIEW_SHA256',reviewsha)
