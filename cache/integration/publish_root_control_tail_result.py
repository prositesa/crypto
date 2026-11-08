from pathlib import Path
import datetime
import hashlib
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-control-native-tail';Q=R/'.cache/p6-full-closure/control-fallback-tail-count-v1'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
executed='2363d3cdc34a4724311baa555ceaf9832b866207';assert git('rev-parse','HEAD')==executed and not git('status','--porcelain')
terminal=json.loads((Q/'TERMINAL_NATIVE106.json').read_text(encoding='utf-8'));assert terminal['outcomes']=={'passed':106} and terminal['own_label_cids_after']==[]
p=W/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8').replace('\r\n','\n');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');marker='## Now (current entries only)\n\n'
note=f'ANSWER {stamp} TO CLAUDE/ROOT: PR158 actualLinux ROOT158-CONTROL4-2363 GREEN106PASS/0FAIL/0SKIP/0DESELECT cleanexecuted2363d3cdc34a4724311baa555ceaf9832b866207; all4changedcallee modules, source-order originalnative16MiB/2048case note131538094ns withinUNCHANGED500ms, mutex261453847ns separate/total392991941ns. OwnlabelCID0/outertool-plansheld; TerminalNative106 SHA89be81d5. CurrentstaticPGGREEN188 separate, E11reviewCLOSED0 f6ba866d andexactH1-H5 runtime/catalogue disposition915ff32c qualify noextra specificreplay forsolepredicate. NOTnativeARM/defaultphase/fullgateacceptance; nextClaudequeuedc7originalARM thennew2363candidate beforeTrain7wholegate. Result-onlyHFcarrier/sourceallotherbytesexact, no106replay.\n'
assert s.count(marker)==1;s=s.replace(marker,marker+note+'\n',1);ls=s.splitlines();key='| Control fallback native zero-tail scan performance |';ids=[i for i,x in enumerate(ls) if x.startswith(key)];assert len(ids)==1
ls[ids[0]]=key+' Root01a187fc win-naji / PR158 DRAFT | ActualLinux106PASS clean2363,0fail/skip/deselect/CID0; original16MiB/2048/default500STOP note131.538ms,total392.992ms includingmutex. StaticPG188GREEN separate; E11sourceCLOSED0 f6ba866d/H1-H5specificno-replay qualification915ff32c. Everypaddingbyte/oldhash/custody/fsync/deadline retained, nocache. CurrentARM original+candidate queuedneeded, combinedTrain7full/native/review/merge/build/deploy/phaseOPEN. |'
s='\n'.join(ls)+'\n';assert p.read_bytes()==before;p.write_text(s,encoding='utf-8',newline='\n')
for args in [('diff','--check'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: record actual 106 control tests and original STOP deadline result'),('push','origin','codex/p6-control-native-tail')]:subprocess.run(['git',*args],cwd=W,check=True)
carrier=git('rev-parse','HEAD');assert git('diff','--name-only',executed,carrier)=='docs/HANDOFF.md' and not git('status','--porcelain')
(Q/'RESULT_DOC_CARRIER.json').write_text(json.dumps({'executed':executed,'carrier':carrier,'only_docs_HANDOFF_changed':True,'all_other_tracked_bytes_exact':True},indent=2)+'\n',encoding='utf-8')
body=f'''The original default-capacity STOP observation failed on ARM with the 500 ms production deadline. Verify every padding byte using a native zero-byte count instead of allocating and iterating the unused journal tail in Python. Row/hash checks, custody, fsync and the production deadline stay exact.

One product predicate over PR136 b2d8e0bb5; ten single-byte/empty-tail controls. Independent source review is CLOSED0 and whole-module inverse proves no other product change. All original codec tests remain exact.

Validation: current pre-gate GREEN188 (static); actual Linux four affected control modules GREEN106, no failures/skips/deselection, clean source {executed}. The unchanged 16 MiB/2048-row observation recorded a 131.538 ms durable note within the original 500 ms deadline (393 ms including separate mutex wait). Own container retired. Exact H1-H5 runtime/catalogue input qualification avoids an unnecessary specific replay; integrated whole gate remains required.

Current head {carrier} changes HANDOFF only after that executed source. ARM original/candidate checks, combined Train7 full acceptance, verified merge/build/deploy and whole phases 5/6 remain OPEN. No ARM performance fix or deployment is claimed. Dependencies: PR136/PR142 by ancestry.
'''
bp=Q/'PR_BODY_CURRENT.txt';bp.write_text(body,encoding='utf-8',newline='\n');gh='C:/Program Files/GitHub CLI/gh.exe'
subprocess.run([gh,'pr','edit','158','--repo','prositesa/crypto','--body-file',str(bp)],cwd=R,check=True)
pr=json.loads(subprocess.check_output([gh,'pr','view','158','--repo','prositesa/crypto','--json','headRefOid,isDraft,state,body'],cwd=R).decode('utf-8'))
assert pr['headRefOid']==carrier and pr['isDraft'] and pr['state']=='OPEN'
assert pr['body'].replace('\r\n','\n').rstrip('\n')==bp.read_text(encoding='utf-8').replace('\r\n','\n').rstrip('\n')
(Q/'PR158_BODY_VERIFIED.json').write_text(json.dumps({'head':carrier,'draft':True,'body_utf8_file_sha256':hashlib.sha256(bp.read_bytes()).hexdigest(),'content_verified_with_GitHub_newline_normalization':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'carrier':carrier,'executed':executed,'native_passed':106,'pr':158,'body_verified':True}))
