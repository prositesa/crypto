from pathlib import Path
import hashlib
import json
import subprocess
import re

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent
GH='C:/Program Files/GitHub CLI/gh.exe'
BASE='b4315687b9ec3ea944dd32f3407f995905d37422'
def call(args):
    return subprocess.run(args,cwd=W,check=True,capture_output=True).stdout
def git(*args):return call(['git',*args])
assert git('rev-parse','HEAD').decode().strip()==BASE and not git('status','--porcelain')
receipt=json.loads((Q/'PG_NATIVE_FLAT_B431_RECEIPT.json').read_text(encoding='utf-8'))
assert receipt['exit']==0 and receipt['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert receipt['before']['head']==BASE and receipt['printed_affected_command']
hf=W/'docs/HANDOFF.md'; raw=hf.read_bytes();(Q/'WIP3_PG_HANDOFF_BEFORE.bin').write_bytes(raw)
text=raw.decode('utf-8')
old='Next clean current-default pregate/input qualification, Root integrated source review in parallel;'
new=('Current DEFAULT pregate on exactb431 is GREEN/static169 with PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS, '
     'toolde21/base3283c6056/tree91b42deb/2517tracked; receiptPG_NATIVE_FLAT_B431 SHAd0e33bcc10203e5869a5a3a8242ef3b2119d641ccb0b21f832eb6f0f9f15ed39 '
     'retains printed ALL-owner169 scope, no native run. Next genuinely affected input/callee qualification and Root integrated source review;')
assert text.count(old)==1
text=text.replace(old,new,1)
lines=text.splitlines(keepends=True)
indices=[i for i,line in enumerate(lines) if line.startswith('| P5 MV20 native PAPER profile DATA |')]
assert len(indices)==1
line=lines[indices[0]]
line=line.replace('PG/review/native/whole5/6 OPEN. Next currentdefaultPG +Root source review;',
                  'CurrentdefaultPG169 GREEN/static/CLEAN b431; review/native/whole5/6 OPEN. Next affectedscopequalification +Root source review;')
assert line!=lines[indices[0]]
lines[indices[0]]=line;text=''.join(lines)
hf.write_bytes(text.encode('utf-8'))
git('diff','--check');git('add','--','docs/HANDOFF.md')
git('commit','-m','Record native flat WIP3 current static pregate and remaining acceptance')
head=git('rev-parse','HEAD').decode().strip()
assert git('diff','--name-only',BASE,head).decode().splitlines()==['docs/HANDOFF.md']
assert not git('status','--porcelain')
git('push','origin','codex/p5-native-paper-issuer')
pr=json.loads(call([GH,'pr','view','149','--repo','prositesa/crypto','--json','body,headRefOid,isDraft']))
assert pr['headRefOid']==head and pr['isDraft']
(Q/'PR149_BEFORE_WIP3.json').write_text(json.dumps(pr,indent=2),encoding='utf-8')
body=pr['body']
old='E11 product source review e0c022 is closed; final foreign-oracle/physical-close result delta review remains pending.'
new=('E11 product source review e0c022 and final fixed-delta/physical-close bounded result review '
     '(INDEPENDENT_TRUST_FINAL_DELTA_REVIEW_E11.json) are CLOSED0 for that exact earlier scope.')
assert old in body
body=body.replace(old,new,1)
addition=(
 '\n\nNative-flat fresh-start continuation is SOURCE WIP on b4315687b9ec3ea944dd32f3407f995905d37422 '
 '(result-only carrier '+head+'). The genuine Core profile/fee/risk/seed loan builds a tagged flat policy with one shared virtual USD seed pool. '
 'Per-core wallet values are original accounting subtraction bases, with zero posted collateral and selected leverage unset. '
 'The closed actual Source binds the same once-open Runtime/Paper/config/Clock. The existing retained worker waits one SAME-loop original Venue GENESIS coroutine before unchanged native risk initialization. '
 'The actual public funding cut is captured before the original transition; same-Writer issued history/current predecessor is checked before the original FULL, and original accounting precedes postchecks outside FULL. '
 'A concrete canonical original capsule and completed-source registry refuse donated callbacks and copied shells. No new event loop, pool, ledger, financial default or Core Writer wait inside Paper FULL is introduced.\n\n'
 'This continuation has Ruff/format/mypy GREEN on 8 affected source/test files and a CLEAN current-default static pregate over 169 cumulative affected paths, with the complete printed owner scope retained. '
 'All 22 new cases remain UNRUN: 13 arithmetic/DATA cases and 9 genuine Core/Writer/retained custody refusals. '
 'The genuine fresh GENESIS/currentness/cancellation/FULL positive controls remain OPEN: the funding owner\'s actual full-wire Clock positive is RED and under causal diagnosis. '
 'There are no fabricated samples or substitute healthy fixtures. ENTRY, advanced-position restore and final native PAPER clock/default composition remain HELD.\n\n'
 'Separately, the profile/configuration identity fix is bounded native ARM31 PASS (0 skipped/deselected,234.54s,clean isolated8b50759,three source/test files exact78ca314). '
 'Its original490c RED1/29UNRUN is retained. These31 do not cover financial WIP, do not replay or upgrade the earlier104, and do not close the PR or Phases5/6. '
 'The new integrated source review, affected native/architecture/hardening qualification, required whole gates, verified MAIN integration and deployment remain OPEN. '
 'Evidence: native-fresh-startup-preflight-v1/native-flat-pool-v1/WIP3_SOURCE_PROOF.json and PG_NATIVE_FLAT_B431_RECEIPT.json.'
)
body=body.replace('\r\n','\n').rstrip()+addition+'\n'
bodyfile=Q/'PR149_WIP3_BODY.md';bodyfile.write_text(body,encoding='utf-8',newline='\n')
call([GH,'pr','edit','149','--repo','prositesa/crypto','--body-file',str(bodyfile)])
after=json.loads(call([GH,'pr','view','149','--repo','prositesa/crypto','--json','body,headRefOid,isDraft']))
assert after['headRefOid']==head and after['isDraft']
assert after['body'].replace('\r\n','\n')==body
result={'source':BASE,'carrier':head,'diff':['docs/HANDOFF.md'],
        'current_default_static':'GREEN169/CLEAN/unchanged tool+inputs','new_native':'22UNRUN',
        'review':'Root integrated source review OPEN','pr149_body_verified':True,
        'body_sha256':hashlib.sha256(bodyfile.read_bytes()).hexdigest()}
(Q/'WIP3_PG_RESULT_CARRIER.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
