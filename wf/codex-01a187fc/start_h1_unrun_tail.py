from pathlib import Path
import ast
import datetime
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-reconciliation-runtime'
D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1/systemclock-native-commit-replay-v1/scope3'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()=='6cf493d060f80cf351b556046ff0a73186061bd6'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
file='tests/hardening/h3/test_tripwire_mutations.py';tree=ast.parse((W/file).read_text(encoding='utf-8'))
tests=[n.name for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_')]
index=tests.index('test_m04_code_plus_its_grant_silences_the_scope_test_but_not_the_pin')
paths=[file+'::'+n for n in tests[index+1:]]
later=[p.relative_to(W).as_posix() for p in sorted((W/'tests/hardening/h3').glob('test_*.py')) if p.name>'test_tripwire_mutations.py']
assert later==['tests/hardening/h3/test_write_paths.py']
paths.extend([*later,'tests/hardening/h4','tests/hardening/h5'])
(D/'H1_UNRUN_TAIL_SELECTORS.txt').write_text('\n'.join(paths)+'\n',encoding='utf-8')
(D/'ROOT_UNRUN_TAIL_PROOF.json').write_text(json.dumps({'head':'6cf493d060f80cf351b556046ff0a73186061bd6',
    'original':'ROOT-H1H5-BASE6CF-X86-A RED1+325PASS/CLEAN',
    'no_order_mutating_hook':'tests/conftest pytest_collection_modifyitems adds markers only',
    'scope':'originalfailed m04 preserved/excluded; onlyalllaterfunctions+laterH3path+H4/H5; 325passed excluded',
    'selectors':paths,'fail_fast':False,'reason':'complete original baseline before any rename; collect every remaining genuine failure rather than stop at already-known global scope finding'},indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md';b=p.read_bytes();s=b.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry='ANSWER '+stamp+' TO CLAUDE/ROOT/RECON: STARTONLY ROOT-H1H5-TAIL6CF-X86-A actualUNRUNtail oforiginalbaseline beforeproposedfactoryrename. Exact6cfCLEANfrozen/allnonHFinputsame807/currentPGproof retained; originalm04failed+325PASS excluded, remaining26functions(m05onward)+H3writepaths+H4/H5 literals validatedfrozenAST/sourceconftestnoreorder. Runwithout-x tocompletebaseline andreportallremainingrealREDs, notstoprepeatedlyatknownscopefinding; no waivedchecks/rerunpassed. H1-H5 wholebaseline remainsRED/INCOMPLETE untilactualtailterminal. SI9R2native .3running; SYSTEM8bcurrentPGrunning/sourcebatchreview next; full5/6/default/finaltrain/deployOPEN.\n'
entry=entry.replace('remaining26functions(m05onward)',f'remaining{len(tests[index+1:])}functions(m05onward)')
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
s=s.replace('laterH3/H4/H5unrun BEFOREanyrename, ARMqueued.','laterH3/H4/H5tailRUNNING beforeanyrename, ARMqueued.')
assert p.read_bytes()==b;p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Complete only unrun hardening baseline before factory correction'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
label='ROOT-H1H5-TAIL6CF-X86-A'
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--',*paths],cwd=R).returncode)
