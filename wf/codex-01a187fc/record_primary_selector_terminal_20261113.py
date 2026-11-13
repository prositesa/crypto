from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/ancestry-budget-v1'
E=R/'.cache/claude-85437152/p5-primary-receiver/r6-observed-selector-budget-v1'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
raw=io(B/'DIAG-ANCESTRY-B470-A/ROOT_ACTUAL_RESULT.json').read_bytes()
digest=hashlib.sha256(raw).hexdigest();assert digest=='20967a8ec5ecdac74704e06d71cfce345131b0e38b6183e1e005c1e96a699b17'
result=json.loads(raw)
assert result['head']=='b47057fb7c2373c6f14de2633558b43cb6b96d76' and result['exit']==0
assert result['outcomes']=={'passed':4} and result['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert result['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
stamp=datetime.now(timezone.utc).isoformat()
with io(B/'DIAG-ANCESTRY-B470-A/ROOT_CONTAINER_ABSENCE.json').open('x',encoding='utf-8',newline='\n') as f:
    json.dump({'utc_recorded':stamp,'actual_exec_chunk':'46256b','exit':0,'stdout':'','argv':['docker','ps','-a','--filter','label=trader.linux-gate.label=DIAG-ANCESTRY-B470-A','--format','{{.ID}} {{.Status}}'],'scope':'Exact-label absence only; no removal performed'},f,indent=2);f.write('\n')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(root,*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env,check=True,capture_output=True).stdout
note=f'ANSWER {stamp} TO ROOT: PRIMARYb47057fb7 ancestry selector diagnostic TERMINAL Linux A4PASS/CLEAN, result{digest}, originalPG207 GREENcf9faaaa, source2584metadata2583public. Actual audited PUBLIC history and MODEL scalar selector DATA cover first/middle/last/absent matches, cut at second original revision, complete unchanged retry; no native receiver/READY or production-cost claim. Pytest308.82s/runner311.2s retained, CPU-active slow run did finish; bottleneck not attributed without measurements. Exact-label container absence observed. Existing replay3+prior1/history1/native21/H5 results reused. Other S4 census/enumerators/cost/ARM, R6 reception/QUERY/lifecycle/default, HTTP recovery and full5/6 gates/review/merge/deploy remain OPEN. Native AnyIO bootstrap UNEXECUTED, waiting current user trader-test image-id; no ACK/install/adoption. Normal sync84843 LOCK_HELD; code pushes verified, current cache mirror unconfirmed.'
rule='2026-11-13 workflow path discovery: Resolve unfamiliar source paths with rg --files before a content search. List a newly produced evidence directory before reading its logs, and use the producer names: active bounded outputs are OUTER.*, while ROOT_OUTER.* exists only after archival. Keep discovery and dependent reads sequential. A missing diagnostic path is not a failed product test or an empty result.'
records=[]
for root in (W,R):
    h=root/'docs/HANDOFF.md'; before=h.read_bytes(); s=before.decode('utf-8').replace('\r\n','\n')
    s='\n'.join(line for line in s.splitlines() if not (line.startswith('ANSWER ') and ('SoleRoot continues SAME PRIMARY PR181 with R6 section7 _primary_observed_saved ancestry scan budget' in line or 'PRIMARYb47057fb7 ancestry selector/source statics PASS' in line)) and not line.startswith('SOURCE WIP: R6 ancestry selector') and not line.startswith('SOURCE FIRST ENTRY: original optional history budget'))+'\n'
    anchor='## Now (current entries only)\n';assert s.count(anchor)==1;s=s.replace(anchor,anchor+'\n'+note+'\n',1)
    replacements={
        '| P5 native PAPER PRIMARY effect receiver/completion |':'| P5 native PAPER PRIMARY effect receiver/completion | SoleRoot01a187fc / win-naji; Draft PR181 | b470 ancestry budget4PASS/CLEAN; replay3+prior1/history1/native21/H5 retained. | Remaining S4 census/enumerators/cost/ARM; R6 reception/V2/source/lifecycle/default and integrated acceptance OPEN. |',
        '| Phase 5 full closure |':'| Phase 5 full closure | SoleRoot01a187fc / win-naji | OPEN. b470 ancestry4PASS, replay3+prior1/history1/native21/H5 and earlier5/39/20 retained, original failures preserved. | R6 producers/default/additions, native HTTP recovery/cleanup, full gates/review/verified merges/deployment/acceptance remain. |',
    }
    for prefix,line in replacements.items():
        matches=[v for v in s.splitlines() if v.startswith(prefix)];assert len(matches)<=1
        if matches:s=s.replace(matches[0],line,1)
    if root==R:
        old='- نجحت ضوابط مهلة الاستعادة الثلاثة على Linux بعد إصلاح بيانات الاختبار، مع إعادة استخدام الضابط الأول الناجح لأن كوده لم يتغير. النتائج محفوظة في مسودة١٨١؛ ربط التشغيل والراوتر والفحوص والقبول الكامل باقي. قراءة هوية الحاوية نجحت، وتأكيد image-id الحالي مطلوب قبل صيانة المكتبة.'
        assert s.count(old)==1
        s=s.replace(old,'- نجحت حالات مسح سجل الاستعادة الأربع على Linux، إضافة لضوابط المهلة السابقة المحفوظة. النتيجة والكود محفوظان في مسودة١٨١. ربط التشغيل والقبول الكامل للمرحلتين ما زالا مفتوحين؛ المطلوب من المستخدم الآن image-id الحالي لحاوية الاختبار لمتابعة صيانة المكتبة على الراوتر.',1)
    assert not git(root,'diff','--cached','--name-only')
    assert h.read_bytes()==before;h.write_bytes(s.encode('utf-8'))
    paths=['docs/HANDOFF.md']
    if root==W:
        for name in ('AGENTS.md','docs/spec/mistakes-ledger.md'):
            p=root/name; original=p.read_bytes();text=original.decode('utf-8').replace('\r\n','\n');assert rule not in text
            assert p.read_bytes()==original;p.write_bytes((text+'\n\n'+rule+'\n').encode('utf-8'));paths.append(name)
    git(root,'diff','--check','--',*paths);git(root,'add','--',*paths);git(root,'commit','-m','Record four ancestry budget controls and remaining phase closure work')
    head=git(root,'rev-parse','HEAD').decode().strip();branch=git(root,'branch','--show-current').decode().strip()
    git(root,'push','origin',branch);assert git(root,'ls-remote','origin','refs/heads/'+branch).decode().split()[0]==head
    records.append({'branch':branch,'head':head,'remote_verified':True});print(branch,head,flush=True)
(E/'DELIVERY.json').write_text(json.dumps({'utc':stamp,'result_sha256':digest,'commits':records,'whole_phase_acceptance':'OPEN','current_user_action':'READ ONLY trader-test image-id'},indent=2)+'\n',encoding='utf-8')
