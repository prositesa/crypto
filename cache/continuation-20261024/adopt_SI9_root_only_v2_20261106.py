from pathlib import Path
import hashlib
import json
import runpy
import shutil
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/existing-ledger-startup'
T=R/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/si9-root-only-candidate-v2'
A=R/'.cache/continuation-20261024/linux-archives/P6-SI9-ROOT-OLD-MAIN-20261106'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
assert sha((T/'SOURCE_READY.json').read_bytes())=='cefb9f4e3577e053de47745ea4c0d5428d3bb440a6bbefc5d93d655edf0fd610'
assert sha((T/'INDEPENDENT_DELTA_REVIEW_PARENT.json').read_bytes())=='7d66d592f141b3039e4728100b07bbece8fa317a5ca9d44849e6bb327ee683ee'
assert api['checked'](W,'git','rev-parse','HEAD')=='e5d6820ef79247195c4e140af4a7e06e9e7fa5bd' and not api['checked'](W,'git','status','--porcelain')
r=json.loads((A/'P6-SI9-ROOT-OLD3-ARM-result.json').read_text(encoding='utf-8'));assert r['exit']==1 and r['source_archive_identity_held_before_after'] and r['log_sha256']=='3e0149e6da814b2c2a460b982d3c6e4cb843f37b9793f25f3c5dbf8a431587fc'
raw=W/'.cache/linux-gate/P6-SI9-ROOT-OLD3-ARM/run-0001';s=json.loads((raw/'summary.json').read_text(encoding='utf-8'));assert s['router']['removed'] and s['complete'] and s['steps']['pytest-B']['report']['outcomes']=={'failed':3}
dest=A/'router-receipts';dest.mkdir(exist_ok=True)
for f in raw.iterdir():
    if f.is_file():
        p=dest/f.name
        if p.exists():assert p.read_bytes()==f.read_bytes()
        else:shutil.copyfile(f,p)
ready=json.loads((T/'SOURCE_READY.json').read_text(encoding='utf-8'));pins=ready['pins']['files'];test='tests/safebox/test_unrestored_root_runtime.py'
originals={'src/trader_safebox/sbx.py':'252595e88e05d42d0337ff044b204fc22dfeeafdb7795c237ce2e772ea4879c7',
 'src/trader_safebox/gate/server.py':'0b7251ff624e58a19226e861956b52b92320bac38cc8675b2faf8efd71b004be',
 'src/trader_safebox/data/MANIFEST.toml':'54773a0f5a251543723f8c575967ceb82eb7380cba75d6ad34a77c1e4bec85b6'}
assert sha((W/test).read_bytes())==pins[test]=='fcc54756b5b55dff62fe53bdce3726f8538511fed01eaa6914cc2368f38942b9'
for name,digest in originals.items():
    assert sha((W/name).read_bytes())==digest
    assert sha((T/'files'/name).read_bytes())==pins[name]
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
state=('CURRENT THISSOURCECOMMIT adopts reviewed SI9 root-only V2 on SAME PR106 DRAFT: production sbx d0fefc64, server5811c676, MF354da606; WHOLE new testfcc547 was already staged at e5d682. Original read-only ledger guard remains exact; no MAIN or phase acceptance. '
 'FIRST actual old-main missing/empty/corrupt ARM3 all FAIL3e0149e6da814b2c2a460b982d3c6e4cb843f37b9793f25f3c5dbf8a431587fc on actuale5d682/full2062GitZIP91608/source+archive beforeAFTER held/complete/removedtrue. All three real children exit78 before root.sock, not missing new API. This is the causal baseline, not a failure caused by the new production. '
 'READYcefb9/FREEZE68b6, original critical review7ca9 and delta7d66 CLOSED0_SOURCE. Genuine root-only startup avoids Ledger/Journal/IO/KeySource/selftest/signing/other listeners/private state creation. Runtime maintenance lease uses actual0700 parent, empty0600 flock, held parent/O_PATH inode and same-process native bind proof; live owner refuses, stale endpoint requires actual ECONNREFUSED plus inode checks; cleanup preserves replacements. No atomic conditional unlink promise against malicious same-UID Root changes. Normal start/protect and old stop body remain exact. '
 'All original19 new-test AST plus17 ownership/race/failure controls retained (36 total first whole native ARM now PENDING). Existing root UID0 positive native PID/namespace admission,0700 socket and empty maintenance handler table remain; init/import/restore is UNAVAILABLE with no success ACK. MF only two FILE hashes and one new FILE member232→233; other rows/LOCKED/PIN rules held. Host Ruff/format/mypy3 GREEN on exact candidate. '
 'Full actual SI9 handlers, authenticated vault AEAD/genesis/pins/state/mount binding, ROLE=sbox/UID1010/FD deployment and native complete gates/review/verified MAIN merge/release remain OPEN. Prior fullR2 on0a7 remains INFRA/RED728389 (A48075P1F/B killed); isolated1PASS11fb is unknown-cause diagnostic only. Current changed producer requires new affected integration/current gates, not a relabel of old R2. ClaudeSI8 composition retains its later shared-file claim. No invented400 PR cap or SI11/12 blocker; no credential/Root vault cross-import/RouterOS/LIVE/paid/product-container/power action.')
prefix='- **P6 SafeBox production bootstrap preflight CURRENT';repls=[(prefix,prefix+' (Root01a187fc / UID source / win-naji; PR106DRAFT):** '+state),
 ('| P6 SI9 root-only unrestored startup producer |','| P6 SI9 root-only unrestored startup producer | Root01a187fc / UID source / win-naji; PR106DRAFT | '+state+' |')]
for p,v in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(p)];assert len(ix)==1;lines[ix[0]]=v
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT أثبت فحص الراوتر أن البرنامج القديم يخرج في الحالات الثلاث قبل فتح منفذ الصيانة. اعتُمد إصلاح SI9 المحدد بعد مراجعة ملكية المقبس، ويبدأ فحص الحالات الـ٣٦ على مصدره الفعلي. هذا يختبر منفذ الصيانة وحده؛ التهيئة والاستعادة وربط الخزنة وقبول المرحلة كاملة ما زالت واجبة.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
for name in originals:(W/name).write_bytes((T/'files'/name).read_bytes())
(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',*originals,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())==set(originals)|{'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','feat: retain root-only SafeBox maintenance on unrestored private state'],cwd=W,check=True)
head=api['checked'](W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','codex/p6-existing-ledger-startup'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/codex/p6-existing-ledger-startup').split()[0]==head
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: record reviewed SafeBox root-only producer and exact native next scope',[(p,v.replace('THISSOURCECOMMIT',head)) for p,v in repls],summary,cleanup_root_summaries=True)
(T/'ACTUAL_SOURCE_ADOPTION.json').write_text(json.dumps({'source':head,'main':main,'changed':list(originals),'test_staged':test,'native36_pending':True,'SI9_init_binding_complete':False,'phase_closed':False},indent=2)+'\n',encoding='utf-8')
label='P6-SI9-ROOT-V2-FIRST-20261106';F=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(W),label],cwd=R,check=True)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(W),str(F),'P6-SI9-ROOT-V2-NEW36-ARM',test],cwd=R,check=True)
