"""Journal the real runner boundary finding and the separate qualified native controls."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1'
QN=Path('//?/' + Q.as_posix())
p=QN/'DIAG-P5-ROWC446-ARM-A/ROOT_ACTUAL_RESULT.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='5902b004b2223db73764eb5a5ed9e0fa5590915f1b2807ecc193233b23dfc61e'
d=json.loads(p.read_bytes())
assert d['exit']==0 and d['outcomes']=={'passed':71} and d['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
withdrawal=QN/'LOCAL_DOCKER_FILTER_QUALIFICATION_WITHDRAWAL.json'
assert not withdrawal.exists()
withdrawal.write_text(json.dumps({'status':'LOCAL_PRIVATE_NAME_EXCLUSION_UNQUALIFIED_NO_LOCAL_GATE_ACCEPTANCE',
    'actual_local_result':'303dbe3a7539fa531c785cb124268b899a994ea2d4063849625ece5b3276f7a0',
    'actual_local_outcomes':{'passed':71},
    'source_finding':'scripts/linux_gate.py snapshot1268 only prunes directories; file Path/lstat/read before any secret-name refusal, unlike native snapshot_refusal',
    'local_counts':{'files':2565,'skipped':0},
    'inference_limit':'protected NAME is present in Git metadata; local runner does not prove exclusion; no protected bytes/stat/hash examined by Root audit and no content inference',
    'protected_NAME':'deploy/router/bootstrap.toml','protected_Git_OID':'007735c8c2f6a76bc7e5788597dbf8b32228b47f',
    'protected_physical':'UNQUALIFIED_NO_PHYSICAL_CREDIT',
    'separate_native':'5902b004b2223db73764eb5a5ed9e0fa5590915f1b2807ecc193233b23dfc61e',
    'native_actual':'71PASS/CLEAN/2563publicfiles/secret-name-refused1/complete+removedtrue',
    'next':'fix pre-Path local snapshot name filtering on claimed branch; preserve local71 fact, no repeat without changed runner/current required scope'},indent=2)+'\n',encoding='utf-8')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
p=R/'docs/HANDOFF.md'
text=p.read_text(encoding='utf-8')
paras=text.split('\n\n')
matches=[i for i,v in enumerate(paras) if v.startswith('ANSWER ') and 'Currentrowcopy c4468f32' in v[:250]]
assert len(matches)==1
paras[matches[0]]=f'ANSWER {stamp} TO ROOT: Currentrowcopy c4468f32/treeda52/SAMEreview9541/defaultPG0: FIRSTnativeWHOLE71 TERMINAL71PASS/89.9s/CLEAN/public2563RAW+all2564metadataheld/5902b004, actualpack2563/secretnameREFUSED1/skipped0/complete+removedTRUE, originalsource/pin/masks/61peers held. Firstlocal71PASS303d fact preserved BUT localprivate-NAMEexclusion UNQUALIFIED bynewrunnerfinding below; no localgateacceptance/protectedphysicalcredit. Root next originalchangedfinancialPAPER ONE676 failure costOFF onSAMEc446 after literal/inputpreflight; no speed/solecause/PRIMARY/fill/default/fullphase claim. .3ordinaryqueueFREE/noRolewindow; no unchanged71native replay. PartialCOPY2BDUNKNOWN preserved.'
text='\n\n'.join(paras)
new=f'ANSWER {stamp} TO ROOT/E11: CLAIM newactualP5/P6 runner prerequisite LOCAL-SNAPSHOT-NAME-01, ownerE11/root review/win-naji. scripts/linux_gate.py snapshot1268 only directoryprunes thenconstructsPath/lstat/read; native snapshot_refusal alreadysecret-name rejects. ProtectedNAME deploy/router/bootstrap.toml actualGitmetadata007 ONLY/no Path/stat/read/hash/protectedcontentinspection bythisaudit. Localc44671passes303d retained asactualoutcomes but privateexclusionUNQUALIFIED; withdrawal in schedule-preinvoke-v1/LOCAL_DOCKER_FILTER_QUALIFICATION_WITHDRAWAL.json. Separate native71qualified5902refusedsecretname1; continueoriginalPAPERnative, no replay71. PR170wholeGATE6e9e2487 protectedABSENT/RUNNING unaffected. E11READONLYpreflight exactsnapshot/sharedpredicate/existingtestpath then sourcelease: ONEnewisolatedclaimedbranch fromcanonicalmain, snapshotONLYpre-Path secret-namefilter+secret-dirprune/meaningfulsynthetic no-filesystem sentinel/publicmode-mtime controls, nativefilterliteralheld. No actualprotectedfile access/newframework/policywaiver. Claimbranch/rule/ledger/statics/freeze BEFOREanytests/PG/native; Root reviews+qualifies, allwholephaseacceptanceOPEN.\n\n'
marker='## Now (current entries only)\n\n'
assert text.count(marker)==1
text=text.replace(marker,marker+new,1)
section='## Work board (claim before you start; one line per task; open tasks only)\n\n| Task | Machine | State |\n|---|---|---|\n'
assert text.count(section)==1
row='| P5/P6 local snapshot protected-name refusal | E11 Source / Root review+qualification / win-naji | CLAIMED LOCAL-SNAPSHOT-NAME-01; Docker snapshot lacks pre-Path secret-name filtering, native filter already present. Existing local71PASS fact retained/privacyexclusionUNQUALIFIED, separate native71PASS5902qualified/refused1. READONLY exactnodes proposal then narrow snapshot+existingtests sourcelease/rule/statics/freeze; no protected file access or test replay now. |\n'
text=text.replace(section,section+row,1)
rows=text.splitlines()
i=[i for i,l in enumerate(rows) if l.startswith('| P5 current PAPER consumer integration |')]
assert len(i)==1
rows[i[0]]='| P5 current PAPER consumer integration | Root01a187fc / UID boundedinputpreflight / win-naji | Original6761FAIL1teardownERROR/c4feb4d8 and3de failures retained, no acceptedPRIMARY/result. Copyrepairc446/SAMEreview9541/defaultPG0 now FIRSTnative71PASS5902/CLEAN/complete+removed/secret-name-refused1; firstlocal71PASS303d outcomes retained/privateexclusionUNQUALIFIED byLOCAL-SNAPSHOT-NAME-01. Next original676financialPAPER ONEcostOFF onexactc446 afterinputpreflight; no unchanged71native repeat/61peer orclockweakening/performanceclaim. |'
text='\n'.join(rows)+'\n'
text=text.replace('actual71localPASS303d/native71released','actual71nativePASS5902/local71actual303d-privateexclusionUNQUALIFIED/nextPAPER1')
p.write_text(text,encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
g=['git','-c','core.fsmonitor=false']
subprocess.run(g+['add','docs/HANDOFF.md'],cwd=R,env=env,check=True)
subprocess.run(g+['commit','-m','Claim local snapshot boundary repair and record qualified native quality controls'],cwd=R,env=env,check=True)
subprocess.run(g+['push','origin','main'],cwd=R,env=env,check=True)
print('MAIN_CLAIM',subprocess.check_output(g+['rev-parse','HEAD'],cwd=R,env=env).decode().strip())
