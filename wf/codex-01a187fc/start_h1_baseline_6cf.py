from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-reconciliation-runtime'
D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1/systemclock-native-commit-replay-v1'
head='6cf493d060f80cf351b556046ff0a73186061bd6'; base='807fcfe497a333f80eb182af00780f3ad43e64b5'
def git(*a):return subprocess.check_output(['git',*a],cwd=W).decode('utf-8')
assert git('rev-parse','HEAD').strip()==head and not git('status','--porcelain')
assert git('diff','--name-only',base,head).splitlines()==['docs/HANDOFF.md']
pg=json.loads((D/'ascii3/pg/PG_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity_exact']
for key in ('canonical_plans','tools'):
    for file,digest in pg['after'][key].items():assert hashlib.sha256((R/file).read_bytes()).hexdigest()==digest
paths=(D/'scope3/H1_SELECTORS.txt').read_text(encoding='utf-8').splitlines()
assert paths==[f'tests/hardening/h{i}' for i in range(1,6)]
proof={'source':head,'qualified_pg_source':base,'delta':['docs/HANDOFF.md'],'all_non_HF_blobs_equal':True,'current_tool_plan_hashes_held':True,'selectors':paths,'ARM':'queued; x86 actual dev baseline only'}
(D/'scope3/ROOT_BASELINE_INPUT_QUALIFICATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md'; old=p.read_bytes(); s=old.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry='ANSWER '+stamp+' TO CLAUDE/ROOT/RECON: STARTONLY ROOT-H1H5-BASE6CF-X86-A originalfiveH1-H5paths onclean6cf493d060f80cf351b556046ff0a73186061bd6; boundedinputproofvs807 actualPGGREEN, onlyHFdiff/allproducttesttoolinputs+canonicalplanssame, literal50fileAST/reservedparampreflightGREEN. Nativeamd64Dockerdev/noARM emulation; no productrename untilactualbaseline. .3 availablependingSI9currentpacketpreparation. SI9ARM-A terminalINFRA3/CLEAN BEFOREprotectedcreation: localcourier containsonlysourcepack, no nativecontrol/layout started. Currentfixedpacket source56dc differsactuald856; exactfailurequalification+freshacceptedproducerpacket next, originalinfra/parse receiptsretained, nevernativePASS. Full5/6/default/finaltrain/deployOPEN.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
s=s.replace('H1-H5baselinequeued BEFOREanyrename.','H1-H5actualx86baselineRUNNING6cf BEFOREanyrename; ARMqueued.')
s=s.replace('Root parserexit2 UNRUN retained; corrected ARM-A --legA STARTONLY ondedicatedfrozenW;','Root parse2/ARM-A localcourierINFRA3 UNRUN retained; freshcurrentartifactpacket required BEFOREnativecontrol;')
assert p.read_bytes()==old;p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Start original hardening baseline and preserve SI9 courier refusal'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
label='ROOT-H1H5-BASE6CF-X86-A'
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--','-x',*paths],cwd=R).returncode)
