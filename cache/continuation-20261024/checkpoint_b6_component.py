from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/kimi-p6-chatgpt'
base=root/'.cache/continuation-20261024'
ready=base/'p6-b6-component/source-ready.json'
assert hashlib.sha256(ready.read_bytes()).hexdigest()=='04ce1587163b2381a3006f9317c51a3089347d4a2145ea2149c61256f0dc2977'
record=json.loads(ready.read_text(encoding='utf-8'))
pins=record['source_sha256']
def git(place,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
assert git(tree,'branch','--show-current')=='kimi/p6-chatgpt-provider'
assert git(tree,'rev-parse','HEAD')=='7664700b49aeb6215b243d65a86b4fbc4e2a25b6'
assert len(pins)==8
for name,digest in pins.items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==digest,name
block='''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / win-naji: B6 component8 source checkpoint.
  BrainRunner now implements fixed-provider/account admission, constant-only env preflight,
  native request/result JSON revalidation and exact correlation/version/model/deadline checks,
  one call through request-only CallPort, localbusy and finallycleanup with no retry/accountchoice.
  Missing backend/tree pin refuses. No concrete backend/socket/spawn/authfileaccess/attestflag;
  limits/bytecustody/actualtreecheck/peertrust remain attestd/IMAGE, not botrunner authority.
  Source8 Ruff/format/mypy PASS, source-ready04ce1587; selected new63+affected7 native PENDING.
  Old43tripwire/15prepGrok function ASTs exact; emptygrants unchanged; package-opening control
  alone updates for actual supervisor component. No wholesale replay of145+97passed cohorts.
  S09 remains OPEN110/111; no tool observation or fullB6/Phase6acceptance claimed.
  Existing B2/cohort accepts received==deadline, so component preserves that exactboundary;
  zero-budget admission refuses; monotonic elapsed also guards wallrollback. No arbitrarytightening.
  E0 PR14 source048cef actualnative321PASS/7callASSERTIONFAIL/0errors/0skip,1261files unchanged;
  raw9a329d144ae600ea1a6328bb889445cb3cb950f96a6a034783bd4a46816d90c6.
  Grimp**one-or-more leaves directfuture DISPATCH/GUARD unmatched; exact optional-source custom
  policy repair in kr4owned9paths ongoing, seven BROKEN oracles unchanged, mutants0executions.
  PR9/source97e firstfullgateGREEN33493PASS/leg and knownledgerexactdebt; V2/37propertyjobs75901/
  94629 continue. FormalPhase4close/PR9+PR10merge awaitactualremainingevidence, no repeatedH4/R9.
'''
arabic='- 2026-10-24، بوابة إغلاق الرابعة الأولى GREEN والثانية والخصائص المتبقية جارية. الخامسة: فحصE0 كشف321نجاحًا و7إخفاقات في مطابقة قواعد الاستيراد؛ إصلاحها جارٍ دون تغيير اختبارات الرفض. السادسة: تكملةGrok اجتازت145و97حالة Linux؛ مكوّنB6 الجديد مجمّد لفحص70حالة. المراحل4و5و6 غير معتمدة نهائيًا بعد.'
heads={}
for place,branch in [(tree,'kimi/p6-chatgpt-provider'),(root,'claude/project-status-remaining-dd262f')]:
 assert git(place,'branch','--show-current')==branch
 assert not git(place,'diff','--cached','--name-only')
 assert 'docs/HANDOFF.md' not in git(place,'diff','--name-only').splitlines()
 p=place/'docs/HANDOFF.md'
 before=p.read_text(encoding='utf-8')
 assert 'B6 component8 source checkpoint.' not in before
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+block,1)
 first=next(x for x in after.splitlines() if x.startswith('- 2026-10-24'))
 after=after.replace(first,arabic,1)
 old=next((x for x in after.splitlines() if x.startswith('| P5 E0 independent guardrail preparation |')),None)
 if old:after=after.replace(old,'| P5 E0 independent guardrail preparation | win-naji; Codex01a16a93 ROOT / kr4_review; PR14 | Source048cef native321PASS/7FAIL from exactfutureleaf matching; targeted policy repair ongoing, mutants0. No productwrites or E0/Phase5 acceptance. |',1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 paths=['docs/HANDOFF.md']+([*pins] if place==tree else [])
 subprocess.run(['git','-c','core.fsmonitor=false','add','--',*paths],cwd=place,check=True)
 assert set(git(place,'diff','--cached','--name-only').splitlines())==set(paths)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','feat(brain): add scoped call coordination with an explicit execution boundary'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
with (base/'p6-b6-component/programming-checkpoint.json').open('x',encoding='utf-8') as f:json.dump({'heads':heads,'files':pins,'native':'PENDING','phase_acceptance':False},f,indent=2)
print(json.dumps({'heads':heads,'files':8,'native':'PENDING'}),flush=True)
