from pathlib import Path
import ast
import datetime
import hashlib
import importlib.util
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1'
T=R/'.cache/claude-85437152/router-test-containers'
head='77e8bccae855bd635c3e5f8634ebf84e5336dcbd'
label='DIAG-PRICE-LOOP-77E8-T2-ARM-A'
for target in ('T2','T3'):
    receipt=json.loads((R/'.cache/integration/receipts'/f'ROOT-PROBE1-{target}-796B-ARM-A.json').read_text(encoding='utf-8'))
    summary=json.loads((T/f'ROOT-PROBE1-{target}-796B-ARM-A.summary.json').read_text(encoding='utf-8'))
    assert receipt['exit']==0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert summary['verdict']=='GREEN' and summary['router']['removed'] is True
pg=json.loads((Q/'target-integration-v1/pg/ROOT-PRICE-TARGET-PORT_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['before']['head']==pg['after']['head']==head and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert pg['exit']==1 # Actual guard82 RED retained, never qualification GREEN.
pglog=(Q/'target-integration-v1/pg/ROOT-PRICE-TARGET-PORT.log').read_text(encoding='utf-8')
failures=[s.strip() for s in pglog.splitlines() if s.startswith(' - ')]
assert len(failures)==82 and all(s.startswith('- guard ') for s in failures)
assert hashlib.sha256((R/'_wf/claude-85437152/pregate.py').read_bytes()).hexdigest()==pg['after']['tool_sha256']
W=R/'.claude/worktrees/run-price-loop-77e8-target2-native'
assert not W.exists()
subprocess.run(['git','worktree','add','--detach',str(W),head],cwd=R,check=True)
file='tests/unit/service/test_native_paper_contract_prices.py'
test='test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'
source=(W/file).read_text(encoding='utf-8'); tree=ast.parse(source)
assert len([n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==test])==1
freeze=json.loads((Q/'loop-profile-v1/FROZEN.json').read_text(encoding='utf-8'))
assert hashlib.sha256((W/file).read_bytes()).hexdigest()==freeze['test_sha256']
for n in ast.walk(tree):
    if isinstance(n,ast.Call) and ast.unparse(n.func).endswith('parametrize') and n.args:
        try: value=ast.literal_eval(n.args[0])
        except (ValueError,TypeError): continue
        names=value.split(',') if isinstance(value,str) else value
        assert not isinstance(names,(tuple,list)) or 'request' not in [str(x).strip() for x in names]
spec=importlib.util.spec_from_file_location('_root_price_target_actual_gate',W/'scripts/linux_gate.py')
assert spec and spec.loader; gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
selector=file+'::'+test
args=['router-pytest','--leg','A','--target','test2','--label',label,'--','-x',selector]
parsed=gate._parser().parse_args(args); job=gate._router_job_of(parsed)
assert job==gate.RouterJob('pytest','A',('-x',selector),target='test2')
assert gate.RouterTarget(host='root@172.31.0.4',port=22,name='test2').hostname=='trader-test2'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
pre={'head':head,'worktree':str(W),'scope':'DIAGNOSTIC_NOT_QUALIFYING','prior_pregate_actual':'RED82_GUARDS_ONLY_SOURCE_AND_TOOL_IDENTITY_HELD','prior_pg_not_upgraded':True,'selector_frozen_AST_and_fcb_test_sha_exact':True,'actual_parser_required_leg_closedtarget_validated':True,'singles':'test2/test3 actual3426PASS each/CLEAN/ownedrunremoved','queue':'one native job now; maximum2; no .3 job until governed retirement','command':args}
(Q/'target-integration-v1/NATIVE_DIAGNOSTIC_PREFLIGHT.json').write_text(json.dumps(pre,indent=2)+'\n',encoding='utf-8')
assert not subprocess.check_output(['git','diff','--cached','--name-only'],cwd=R).strip()
p=R/'docs/HANDOFF.md'; before=p.read_bytes(); s=before.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'''ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL test3 single3426PASS/CLEAN/runremoved nowjoins test2sameGREEN; both publictargetsummary/currentSource796b receipts archived. STARTONLY {label} REAL actualfailedPRICE booksetup callback-cost measurement ontest2 literalroot@172.31.0.4/trader-test2/22 fromOWNDETACHEDclean {str(W).replace(chr(92),'/')} exact{head}; ORIGINALfcb test/helper/product bytesheld, all13closedtargetASTnodesexactreviewed796b/oldinstalledpurposeallowlistheld, actualCLI --leg/selectorAST/reservednames preflightpassed. CurrentofficialPG actualRED82 GUARDS ONLY/identityheld, same classes Recon83repairinprogress (no PRICEcase sourcefinding); RED explicitlyretained/no normalSourceREADY/fullaffectedacceptance. OFFICIAL --diagnostic router-pytest command is allowed causalmeasurement, receipt DIAGNOSTIC_NOT_QUALIFYING, no bypass/--delta-base/scopequalification claim. This obtains actualfirst256sync loopcallbacks and native readiness/error with originalbudgets, no guessedperformancefix. Bothsingleprobes complete; max2nativejobs userreleased, .3stillblockedSI9retirement. Next actualSourceprofile/cause, no passedGreenreplay; new61peer/fullPAPERordinalnext afterguardrepair/explicitcoherenttoolport. UIDactualPRIMARYscalarpublisher implementing, E11nonemptyS9contract/read-onlyclaim e12f8371 active, SourcehooksUIDuntouched. Furthest acceptednativePAPER remainsolder8d7startup/P4 thenFIRSTorderREFUSED; noacceptedorder/durableresult/restart/recovery/full5/6.
'''
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P5 PRICE native target integration |'):
        lines[i]=f'| P5 PRICE native target integration | Root01a187fc / win-naji; temporary codex/p5-price-target-integration | Source77e8/product+testexactfcb,13targetnodesexact796b; currentPG RED82guards/identityheld retained. {label} STARTONLY actualfailedPRICE callbackmeasurement ontest2 viaOFFICIAL --diagnostic, notqualifying. test2/test3 singlesGREEN; max2jobs, .3heldretirement. |'
    elif line.startswith('| Phase 5 full closure |'):
        lines[i]='| Phase 5 full closure | Root01a187fc / Claude85437152 carrier / UID PRIMARY+E11 recovery+Recon guards / win-naji | OPEN. Furthest native8d7startup/P4 then firstorderREFUSED beforeacceptedorder; component/trains retained separately. Coherent9a peer61 sourcefix pendingguardrepair; PRIMARY genuine observed FULL publisher implementing UID; real existing-state S9 recovery facts producer E11 contract pending. Actual acceptedPAPERorder/durableresult/restart/correctrecovery, fullcurrentacceptance/integratedreview/verifiedmerge/requiredrelease+deploy OPEN. |'
    elif line.startswith('| Phase 6 full closure (then 7, then 8) |'):
        lines[i]='| Phase 6 full closure (then 7, then 8) | Root01a187fc / Claude85437152 SI9source+carrier / win-naji; PR166DRAFT | OPEN. Actuald856ADV12nativeINFRA/cappedDAC parentEACCES correctlyrefused; foreignlayout+markerretained/.3blocked. Claude exactgovernedretirement implementation/source+gates next; Root separatelyreviewsactualphase1censusSHA beforephase2. ActualRoot/mount/init/credentials/startup/operatingrecovery, coherentpath/fullacceptance/review/verifiedmerge/requiredrelease+deploy OPEN. GrokP8 addition recorded butpaused until5/6then7. |'
s='\n'.join(lines)+'\n'
row='| P5 nonempty S9 operating recovery facts | E11 /root/e11_takeover contract+newcofactor / Root review / UID existing hooks | READONLY claim e12f837128412d33ad65a1ed67da1087de71e888f896426750c351dfe595da29 oncurrentP5d89/AM5. Derive actual complete persisted local facts for ORIGINALrestore_book/newowners; pristine initialS9 doesnotqualify. Exactcontract/modulelease next, no overlapping UID fileedits/nativeproof. |\n'
anchor='| P5 native PAPER SYSTEM setting producer |'; at=s.index(anchor); assert '| P5 nonempty S9 operating recovery facts |' not in s; s=s[:at]+row+s[at:]
assert p.read_bytes()==before; p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=R,check=True)
assert subprocess.check_output(['git','diff','--cached','--name-only'],cwd=R).decode().splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','commit','-m','Start actual price diagnosis on qualified second test container'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
result=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'--diagnostic',*args],cwd=R)
raise SystemExit(result.returncode)
