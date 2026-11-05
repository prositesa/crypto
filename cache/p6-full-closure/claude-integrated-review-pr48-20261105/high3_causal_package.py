"""Freeze sole old-API causal test; never execute/import product or tests."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');parent=Path(__file__).parent/'high3-repair'
out=parent/'causal-old4c';rel='tests/unit/service/test_safety_boot_causal.py'
raw=(out/'files'/rel).read_bytes();tree=ast.parse(raw)
assert all(r['exit']==0 for r in json.loads((out/'ruff.json').read_text(encoding='utf-8')))
assert json.loads((out/'mypy.json').read_text(encoding='utf-8'))['exit']==0
assert hashlib.sha256((parent/'v2/SOURCE_READY.json').read_bytes()).hexdigest()=='311a09f54cfeee63db098ec7239b748ee3608223681db52881a1d31eeb24baa3'
v2=json.loads((parent/'v2/SOURCE_READY.json').read_text(encoding='utf-8'))
for name,pin in v2['pins'].items():assert hashlib.sha256((parent/'v2/files'/name).read_bytes()).hexdigest()==pin['sha256']
mutations=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='setattr']
assert len(mutations)==1 and ast.unparse(mutations[0].args[0])=='composition' and ast.literal_eval(mutations[0].args[1])=='EMERGENCY_DIRECTORY'
for n in ast.walk(tree):
    if isinstance(n,ast.ImportFrom):
        assert 'safety_boot' not in (n.module or '')
        assert all(a.name!='JournalCustody' for a in n.names)
tests=[n.name for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
assert tests==['test_original_factory_restores_previous_history_for_actual_current_boot']
base='4c1386f1efd689b21a1f80d6f506fc2323129d60'
inputs=['src/trader/sys/service/admin_composition.py','src/trader/sys/service/safety_runtime.py','src/trader/sys/service/kernel_boot.py','src/trader/execution/ejournal.py','src/trader/sys/service/control_fallback.py','src/trader/sys/service/admin_wiring.py','src/trader/store/runtime.py','src/trader_domain/clock.py','tests/unit/execution/test_ejournal.py','tests/unit/service/test_app.py','tests/unit/service/test_server.py','pyproject.toml']
pins={p:hashlib.sha256(subprocess.check_output(['git','show',base+':'+p],cwd=root)).hexdigest() for p in inputs}
packet={'status':'CACHE_SOLE_CAUSAL_TEST_STATIC_READY_NATIVE_UNRUN','before_edits_claim':'11d9ef7b2 verified ancestor published origin/main','original_context':{'commit':base,'tree':subprocess.check_output(['git','rev-parse',base+'^{tree}'],cwd=root).decode().strip(),'rule':'FULL ORIGINAL publishedPR48 tree plus THIS SOLEtest only. No seven-source/18-prototype modules in baseline archive. No altered producer helpers/runtime/config/budgets.','relevant_original_SHA256':pins},'file':rel,'sha256':hashlib.sha256(raw).hexdigest(),'whole_added':len(raw.splitlines()),'deleted':0,'authored_cases':2,'selectors':[rel+'::'+tests[0]+'[False]',rel+'::'+tests[0]+'[True]'],'AST':'literal bool parametrization torn2/reserved request absent; exactlyone mutation redirects only production emergency DIRECTORY INPUT to private filesystem fixture. No UID/metadata/kernelboot/SystemClock/sourceAPI/positiveRoot observations patched.','causal_setup':'ExistingOLD4c EmergencyJournal constructor creates validdeclaredpriorUUIDnativehistory; existingOLDControlFallback.provision with actualOLDStoreControlAudit creates real globalnotes/locks/spares. SystemClock is actualnativeinstance sharedwith actualStore/EJ. Current kernelboot read via unchangedoldgetter, asserted different from declaredprior fixtureUUID. No safety_boot/Custody import or newkwarg anywhere. Torn case changes onlyactualownednativefile incomplete tail, preservingvalidprefix.','expected_old_failure':'OriginalactualAdminServerFactory -> SafetyRuntime.open_existing -> _preflight -> nativeStateDirectory.file(currentactualkernelboot.ejl) FileNotFoundError. Currentfileabsence assertedbeforecall. This is missing boot producer behavior, not missingPythonAPI or favourablefakeRoot. Setup/provisiongrade/fsync failures are unrelated/unqualified and mustnotbe calledcausalproof.','expected_remedy':'After Root oldcausalproof and qualified exactV2seven-source adoption, SAMEsolefile verifies actualfactory SafetyRuntime ownership/currentkernelboot, sameSystemClock identity, entry remainsfalse, actualSQL importedCREATEDrow, read-onlypriorarchiveprefix, andfullforensicrawbytes fortorn case. No listener/network/privateaccount starts.','cleanup':'PriorEJ/fallback close beforefactory; actualCoreServer ifcreated closes viafinally beforeactualStore.close. Fresh ownedtmp_path only; no keys/credentials/realaccounts/router mutations.','limits':'Filesystem directory seam and priorUUID/safetyrecord are declaredfixtureDATA; no nativeCore1001/RootHUMAN/targetARM/powercutattestation inferred. SystemClock and500registeredbudget remainactual; no timeout increase. Native execution entirely UNRUN.','prototype_identity':'V2 READY311a andall7pinsverified unchanged; WHOLE18modules stillbyteexact. Syscall/race prototypecases separate UNRUN andnotusedoldproducerabsence baseline.','static':'Ruffcheck+format2 andstrictmypy1 GREEN on FULL ORIGINAL4c source projection+SOLEcausalfile, no imports/pytest/native/Docker. Firsttoo-many-statements Ruff preservedruff-first; meaningfuloldfixtureconstruction helper keeps allpayload/assertions, no split/capforcing.'}
(out/'SOURCE_READY.json').write_text(json.dumps(packet,indent=2),encoding='utf-8')
freeze={n:hashlib.sha256((out/n).read_bytes()).hexdigest() for n in ['SOURCE_READY.json','ruff.json','mypy.json','mypy.log']}
freeze[rel]=hashlib.sha256(raw).hexdigest()
(out/'FREEZE.json').write_text(json.dumps(freeze,indent=2),encoding='utf-8')
print(json.dumps({'READY':freeze['SOURCE_READY.json'],'file_sha256':freeze[rel],'whole_added':len(raw.splitlines()),'cases':2,'FREEZE':hashlib.sha256((out/'FREEZE.json').read_bytes()).hexdigest()}))
