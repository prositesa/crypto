from pathlib import Path
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1'
gh='C:/Program Files/GitHub CLI/gh.exe'
branch='codex/p5-native-async-publication'
head='fb29ff70b1ffe2a29028356a4c97b7813d0734ec'
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/'+branch],cwd=R,text=True).split()[0]==head
existing=json.loads(subprocess.check_output([gh,'pr','list','--repo','prositesa/crypto','--state','open','--head',branch,'--json','number'],cwd=R))
assert not existing
body='''Execution can await the actual native owner for TX1, TWAP open/commit/release/END, SYSTEM reserve/O2 and TX2. Current clock uncertainty is rechecked after publication and claim waits against the original bounds. A committed SENT claim stays held when handoff is refused; it never takes CREATED-only O2. Legacy interfaces, original share math and send horizons are retained.

This is the optional execution supplier for the genuine native PAPER owner. It creates no financial issuer, Writer, signing authority or complete production factory. The branch includes its reviewed P6/control dependency ancestry and remains a draft until coherent integration, required whole gates and native ARM checks are qualified.

Validation:

- Executed source 8476f08b4: 15 new and 12 affected controls, strict 27 PASS on Linux x86_64/Python 3.14.8; complete 2,479-file Git archive and original before/after source, index, physical, caller, image and retirement guards held.
- Original first run remains 35 PASS/1 fixture FAIL. The canonical DATA-clone expectation was fixed and only that case rerun: 1 PASS. These are separate observations, not a new 36-case pass.
- One integrated independent review is closed for the bounded supplier: E11 reviewed Root's Engine/tests; Root reviewed E11's dispatcher/tests. Actual M5-04 and E14R-R12 mutation rounds remain qualified and every other catalogue row is preserved.

Canonical evidence: `.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1/ROOT_ASYNC_INTEGRATED_DELIVERY_REVIEW.json`; current coordination is `docs/HANDOFF.md`. Full gates, actual PAPER receiver/factory, deployment and Phases 5/6 acceptance remain open.
'''
path=Q/'PR_BODY.md';path.write_text(body,encoding='utf-8',newline='\n')
subprocess.run([gh,'pr','create','--repo','prositesa/crypto','--base','main','--head',branch,'--draft','--title','P5 E17: await native execution publication and recheck handoff clock bounds','--body-file',str(path)],cwd=R,check=True)
data=json.loads(subprocess.check_output([gh,'pr','view',branch,'--repo','prositesa/crypto','--json','number,headRefOid,isDraft,state,url'],cwd=R))
assert data['headRefOid']==head and data['isDraft'] is True and data['state']=='OPEN'
(Q/'DRAFT_PR.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print(json.dumps(data))
