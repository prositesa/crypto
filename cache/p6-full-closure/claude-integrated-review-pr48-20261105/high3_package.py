"""Freeze whole seven-file proposal and AST preservation; never collect/import tests."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');out=Path(__file__).parent/'high3-repair'
base='4c1386f1efd689b21a1f80d6f506fc2323129d60'
def sha(raw):return hashlib.sha256(raw).hexdigest()
assert all(row['exit']==0 for row in json.loads((out/'ruff.json').read_text(encoding='utf-8')))
assert json.loads((out/'mypy.json').read_text(encoding='utf-8'))['exit']==0
pins={};patch=[];total=0;cases=[];preserved={}
for p in sorted((out/'files').rglob('*.py')):
    rel=p.relative_to(out/'files').as_posix();raw=p.read_bytes();ast.parse(raw)
    original=out/'originals'/rel;old=original.read_bytes() if original.exists() else b''
    if original.exists():
        assert subprocess.check_output(['git','show',base+':'+rel],cwd=root)==old
        diff=subprocess.run(['git','diff','--no-index','--numstat','--',str(original),str(p)],capture_output=True)
        assert diff.returncode==1
        a,d=map(int,diff.stdout.decode().split('\t')[:2])
    else:a,d=len(raw.splitlines()),0
    total+=a+d;pins[rel]={'original_sha256':sha(old) if old else None,'sha256':sha(raw),'added':a,'deleted':d,'whole_lines':len(raw.splitlines())}
    patch.extend(difflib.unified_diff(old.decode('utf-8').splitlines(True),raw.decode('utf-8').splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
    if rel.startswith('tests/'):
        tree=ast.parse(raw)
        for n in tree.body:
            if not isinstance(n,ast.FunctionDef) or not n.name.startswith('test_'):continue
            count=1
            for dec in n.decorator_list:
                if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
                    assert isinstance(dec.args[0],ast.Constant) and 'request' not in [x.strip() for x in dec.args[0].value.split(',')]
                    assert isinstance(dec.args[1],(ast.List,ast.Tuple));count*=len(dec.args[1].elts)
            cases.append({'selector':rel+'::'+n.name,'cases':count})
    elif rel.endswith(('ejournal.py','replay.py')):
        oldtree=ast.parse(old);newtree=ast.parse(raw)
        oldnodes={n.name:n for n in oldtree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
        newnodes={n.name:n for n in newtree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
        changed='EmergencyJournal' if rel.endswith('ejournal.py') else 'JournalArchive'
        for name,n in oldnodes.items():
            if name!=changed:assert ast.dump(n,include_attributes=False)==ast.dump(newnodes[name],include_attributes=False),name
            else:
                oldmethods={m.name:ast.dump(m,include_attributes=False) for m in n.body if isinstance(m,(ast.FunctionDef,ast.AsyncFunctionDef)) and m.name!='__init__'}
                newmethods={m.name:ast.dump(m,include_attributes=False) for m in newnodes[name].body if isinstance(m,(ast.FunctionDef,ast.AsyncFunctionDef))}
                assert all(newmethods[k]==v for k,v in oldmethods.items())
                preserved[changed]={'ALL_original_methods_except_narrow_constructor':'EXACT_AST','old_methods':list(oldmethods)}
assert len(pins)==7
rel='src/trader/sys/service/app.py'
oldtree=ast.parse((out/'originals'/rel).read_bytes())
newtree=ast.parse((out/'files'/rel).read_bytes())
oldnodes={n.name:n for n in oldtree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
newnodes={n.name:n for n in newtree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
for name,node in oldnodes.items():
    candidate=copy.deepcopy(newnodes[name])
    if name=='main':
        candidate.body=[n for n in candidate.body if not isinstance(n,ast.If) or '--provision-safety' not in ast.unparse(n.test)]
    assert ast.dump(node,include_attributes=False)==ast.dump(candidate,include_attributes=False),name
preserved['app']='ALL_original_named_nodes_AST_EXACT_after_removing_only_explicit_provision_main_branch'
rel='src/trader/sys/service/admin_composition.py'
oldtree=ast.parse((out/'originals'/rel).read_bytes());newtree=ast.parse((out/'files'/rel).read_bytes())
oldnodes={n.name:n for n in oldtree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
newnodes={n.name:n for n in newtree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
for name,node in oldnodes.items():
    candidate=copy.deepcopy(newnodes[name])
    if name=='AdminServerFactory':
        oldcall=next(n for n in node.body if isinstance(n,ast.FunctionDef) and n.name=='__call__')
        newcall=next(n for n in candidate.body if isinstance(n,ast.FunctionDef) and n.name=='__call__')
        newcall.body=[copy.deepcopy(oldcall.body[0]),*newcall.body[2:]]
    assert ast.dump(node,include_attributes=False)==ast.dump(candidate,include_attributes=False),name
preserved['admin_composition']='ALL_original_named_nodes_AST_EXACT_after_normalizing_only_safety_boot_health_initialization'
# Existing original tests are retained wholesale, including known obsolete
# factory-raises expectations; no covert fixture edits are in this proposal.
existing=['tests/unit/service/test_safety_runtime.py','tests/unit/service/test_safety_admin_binding.py','tests/unit/service/test_current_safety_owner_integration.py','tests/unit/service/test_admin_composition.py','tests/unit/execution/test_ejournal.py','tests/unit/execution/test_ej_replay.py']
oldtests={rel:sha(subprocess.check_output(['git','show',base+':'+rel],cwd=root)) for rel in existing}
historical={p.relative_to(out/'historical-six-file-lock-gap/files').as_posix():sha(p.read_bytes()) for p in (out/'historical-six-file-lock-gap/files').rglob('*.py')}
proof={'preserved_original_named_nodes':preserved,'all_original_forensic_capture_witness_replay_finish_prune_methods':'EXACT_AST','narrow_constructor_changes':'Path OR genuine JournalCustody; same native directory/flock descriptor transfer and ownership validation, defaultPath behavior/existing_only predicates retained. Imports Path now runtime only for strict sum-type guard.','whole_original_tests_sha256':oldtests,'literal_reserved_parametrize':'PASS','cases':cases,'historical_six_file_lock_gap':historical}
(out/'AST-proof.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
(out/'candidate.patch').write_text(''.join(patch),encoding='utf-8')
packet={'status':'CACHE_SOURCE_STATIC_READY_NATIVE_UNRUN_INDEPENDENT_REVIEW_PENDING','base_PR48':base,'claims':['dcca42341 initial5','02259edb2 replay6','2f0d3002c ejournal7'],'pins':pins,'whole_source_test_added_deleted':total,'new_whole_tests_authored_cases':sum(c['cases'] for c in cases),'selectors':cases,'static':'Ruff/check+format14 and strictmypy7 GREEN against exactPR48 intended source projection, no product imports/native/tests.','history':'historical-six-file-lock-gap is preserved UNQUALIFIED, all6 pins inASTproof; first draft Ruff and firstmypy6 raw retained. Intermediate authoring errors summarized separately, never native acceptance.','scope':'ActualCore boot/init orchestration at real deferredfactory, explicit hardened provisioning main entry; no SafeBox vault/state binding, Rootpins/credentials/LIVE proof or newfinancialauthority. Caller callbacks only abort; no caller ready flag/expectedpin.','lifetime':'JournalCustody opens actualexisting private native lock, checks directory/UID/fileidentity andexclusiveflock; duplicate nativeownedFD shares SAME kernelOFD. Archive recover+allocation holds originalflock continuously; one-use custody transferred toEJ duplicate. All producerhandlesclose before independent unchangedSafetyRuntime.open_existing strict consumer rechecks actualrequiredstate.','health':'Typed refusal keeps CoreServer public health/readonlyreads alive withSAFETY_HELD, no composed safetyauthority. Existingfactory formerlyraised; old raise-oracles preserved and require explicit reviewed disposition under later exactlease, not falselyclaimedpassing.','native_plan':{'baseline_actual_defect':'OLDactualPR48production +WHOLEnew2testfiles; select test_actual_factory_recovers_previous_boot_before_opening_actual_current_boot[False] and[True]. All collection imports existing APIs; no newhelper import used by those cases. Expect original missingcurrentboot_file refusal before actualfactory can own safety.','handoff_causal':'Historical6filelockgap implementation +WHOLEnewtests select test_same_kernel_flock_survives_history_to_allocation_barrier only. No missingAPI: actual6prepare_existing and existingEmergencyJournal active allocator used; nativecompetitor canacquiregap beforefix. Exactownedbarrier/finally release/awaitingfuture prevent leaked worker.','remedy':'Root schedules whole2newmodules16cases on exact7sources; meaningful affected originalEJ/replay/safety/factory scopes after known oracle disposition. No blanket old passes replay without changed-input need; full authoritativegates/integratedreview/verifiedmerge required.','fixture_limits':'NativeLinux/testerUID fixture/businessManualClockDATA only; actualcurrentkernelboot obtained natively. Hardenedentry called inside subprocess guard unchanged, no fakeRoot1001/targetproof. Crash subprocess ownsnewStore afterparentclosed; actualcurrentfallocate hook exitsownedprocess, zero nativefile preservedHELD onrestart. No network/credential/productionDB calls.'},'remaining_limits':['No automatic repair of partialcurrent/torncurrent or unreceipted artifacts; preserve and reportheld, no newdeletedhistory/prune.','No hardwall kernelIO/fsync promise; existing configured budgets unchanged.','Currentmain/pendingD/H1/H2/etc integration source qualification stillrequired; staticPR48 projection isnotacceptedcurrentmain.','No foreignSafeBoxledger authentication claim; existingCore journal nativecustody and actualSQL lineage checks reused, not newcryptographicinstallationidentity.'],'effective_plan_hashes':{rel:sha((root/rel).read_bytes()) for rel in ['.cache/p5-design/PLAN.md','.cache/si-design/PLAN.md','.cache/linux-design/PLAN.md','docs/spec/RULES-PRECEDENCE.md','docs/spec/readme-answers.md']},'authority':'P5E5/SC9.2 preservevalidprefix/forensic/witness/idempotentSQLreplay beforeentry; retentiondeletionDEFERRED/no prune. P5AM5/QSI3A3 unchanged. Actualself-updatebundleSIZE/LOCKED/approvalrules remain; no universalGitPRcap.'}
(out/'SOURCE_READY.json').write_text(json.dumps(packet,indent=2),encoding='utf-8')
freeze={n:sha((out/n).read_bytes()) for n in ['SOURCE_READY.json','AST-proof.json','candidate.patch','ruff.json','mypy.json','mypy.log']}
(out/'FREEZE.json').write_text(json.dumps(freeze,indent=2),encoding='utf-8')
print(json.dumps({'SOURCE_READY_sha256':freeze['SOURCE_READY.json'],'whole_numstat':total,'cases':packet['new_whole_tests_authored_cases']}))
