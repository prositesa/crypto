from pathlib import Path
import hashlib
import json
import re
import subprocess
from datetime import UTC, datetime
R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/schema-6e1-union-v1/active-current155-v1/current-read-frontier-v1'
label='ROOT-ACTIVE-READ-23D-DIAG-ARM'
receipt=R/f'.cache/integration/receipts/{label}.json'
rd=json.loads(receipt.read_text(encoding='utf-8'))
assert rd['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and rd['before']['head']=='23d70e68f3470812bf4e931bc4deda4de823d760'
raw=R/f'.claude/worktrees/p5-native-paper-issuer/.cache/linux-gate/{label}/run-0001/router-pytest-A.log'
b=raw.read_bytes()
dest=R/f'.cache/integration/receipts/{label}.router.log'
dest.write_bytes(b)
text=b.decode('utf-8')
marker=json.loads(re.search(r'^E\s+PAPER-CURRENT-READ-DIAGNOSTIC (\{.*\})$',text,re.MULTILINE).group(1))
report=json.loads(next(x.split('LINUX-GATE-RESULT ',1)[1] for x in text.splitlines() if x.startswith('LINUX-GATE-RESULT ')))
assert report['complete'] and not marker['call_overflow'] and not marker['event_overflow']
doc={'grade':'ACTUAL_RED1_MARKET_ROOT_CHANGED_NO_GUARD_WAIVER', 'source':rd['before']['head'], 'receipt_sha256':hashlib.sha256(receipt.read_bytes()).hexdigest(), 'raw':str(dest.relative_to(R)), 'raw_sha256':hashlib.sha256(b).hexdigest(), 'native_report':report, 'actual_diagnostic':marker, 'finding':'Matched actual failed guard frame: root/market identity changed; all other observed root parts and ownership/lifetime scalars unchanged. Actual producer/schedule cause and remedy need source preflight; no successful ACTIVE case or complete phase accepted.', 'next':'E11 traces actual market update producer versus genuine final currentread. Preserve original changed-market refusal, all ACTIVE oracles/defaults/timings; propose smallest source/fixture correction before edit.'}
p=Q/'ROOT_23D_MATCHED_MARKET_RESULT.json'
p.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8',newline='\n')
sha=hashlib.sha256(p.read_bytes()).hexdigest()
h=R/'docs/HANDOFF.md'; old=h.read_text(encoding='utf-8')
lines=old.splitlines(); stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
for i,line in enumerate(lines):
    if line.startswith('ANSWER ') and 'Root SAMEdelta diagnosticreview CLOSED0_SOURCE23d' in line:
        lines[i]=f'ANSWER {stamp} TO E11/CLAUDE/UID/RECON/ROOT: Actual ROOT-ACTIVE-READ-23D-DIAG-ARM TERMINAL RED1/CLEAN71.48s; ROOT_23D_MATCHED_MARKET_RESULT SHA{sha}. BOUNDED/no call-eventoverflow, actualmatchedfailedframe hasrootfalse/marketfalse, allother7rootpartsTRUE/allownership-lifetimeflagsTRUE/callerfalse. Changedmarket refusal iscorrect; E11 exactproducer/schedule causalpreflight nextbeforeanyfix, no stale-root/Task/budget/oraclewaiver. PriorFE4UNKNOWN preserved, correctedobserver independentlyreview8ee94be5/currentPG171CLEAN. 149freeze RELEASED; no successfulACTIVE/default/phaseclaim. UIDcurrentREADunion andReconhistoricalsourcecontinue; Rootnativequeue freeforqualifiednextpacket.'
new='\n'.join(lines)+'\n'; assert h.read_text(encoding='utf-8')==old
h.write_text(new,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','Record matched native final-read market change'],cwd=R,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=R,check=True)
print(json.dumps({'result':str(p),'sha256':sha,'diagnostic':marker},indent=2))
