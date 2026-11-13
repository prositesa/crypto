from pathlib import Path
from datetime import datetime, timezone
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');h=R/'docs/HANDOFF.md';a=R/'docs/spec/readme-answers.md'
raw={p:p.read_bytes() for p in (h,a)};text={p:raw[p].decode('utf-8').replace('\r\n','\n') for p in (h,a)}
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO ROOT: SOLE takeover confirmed by user: Claude exhausted quota, Root responsible for everything. Internal anyio_maintenance/final_train_prepare/s9_completion are now actually ERRORED quota-stopped, no agent counted active; all saved candidates retained. Root resumes their unfinished source review/qualification in place. PRIMARY0ea636689eaad8a26fc6a57eca8d7cab006243fe/tree88a7bf99 now includes allocator test-only62af isolation and one-row H5CF02 real-fault984c repair; static candidate results retained, runtime UNRUN. Original H5 result corrected ZERO_CREDIT:other, final-baseline1passed was not mutant success. Current defaultPG c6bb/original3da9 on immutable0ea starts next, then only original ordered allocator4 and changed/new/failed controls; no full H/image/native pass replay.'
anchor='## Now (current entries only)\n';assert text[h].count(anchor)==1;text[h]=text[h].replace(anchor,anchor+'\n'+note+'\n',1)
text[h]=text[h].replace('كلاودي سلّم كامل العمل وتوقف؛ Root وثلاثة وكلاء يكملون مهام مختلفة، وRoot وحده يدمج الملفات المشتركة.','كلاودي سلّم كامل العمل وتوقف، ووصل الوكلاء الثلاثة لحد الاستخدام أيضًا؛ Root يكمل وحده على الفروع والأدلة المحفوظة.',1)
rows={
'| P5 native PAPER PRIMARY effect receiver/completion |':'| P5 native PAPER PRIMARY effect receiver/completion | Root01a187fc / win-naji; sole active writer after all quota stops | PRIMARY0ea includes dispatch ownerf709, isolated constructor1f85, real H5CF02 fault repair0ea. NativeS0b4P1F and actual allocator3P1F retained; no current runtime qualification yet. | Current PG and only changed/failed/new controls, then actual R6 callback/V2/capture/QUERY/preS9/default and full acceptance. |',
'| Phase 5 full closure |':'| Phase 5 full closure | Root01a187fc / win-naji; sole active successor | OPEN. PRIMARY0ea latest fixes committed/pushed; current PG next. Native5/39/20 andS0b4 retained; full H3/H5 RED not waived. | Current affected checks, remaining actual R6 producers/default/additions; gates/integrated review/merges/deploy/final acceptance. |'
}
for prefix,value in rows.items():
 old=[line for line in text[h].splitlines() if line.startswith(prefix)];assert len(old)==1;text[h]=text[h].replace(old[0],value,1)
decision='## 2026-11-13 - Root owns every unfinished task after the actual quota handover'
assert decision not in text[a]
text[a]+='\n'+decision+'\n\nThe user reaffirmed: «كمل ولاعاد توقف لين تقفل وتنهي كل شي» and «كلاودي خلص حد الاستهلاك انت المسؤول عن كل شي الان». Root continues all unfinished work from the actual saved Claude handover, preserving the same branches, files, shared memory, source-qualified results and later-phase work. No task waits for Claude or another routine handover. Internal helpers that actually hit their quota are recorded as stopped, not counted as progress; Root succeeds them in place. The existing solo-no-poll exception applies while external assistants are stopped. Existing phase order, full acceptance, original gates, source identity, integrated review, deployment rules and user-only RouterOS/LIVE/account acts remain unchanged.\n'
for p in (h,a):assert p.read_bytes()==raw[p];p.write_bytes(text[p].encode('utf-8'))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True,capture_output=True).stdout
assert not git('diff','--cached','--name-only');git('diff','--check','--','docs/HANDOFF.md','docs/spec/readme-answers.md');git('add','--','docs/HANDOFF.md','docs/spec/readme-answers.md');git('commit','-m','Record sole Root takeover and current primary failure repairs');head=git('rev-parse','HEAD').decode().strip();git('push','origin','main');assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==head
m=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_live-sync.md');b=m.read_bytes();s=b.decode('utf-8');addition='\n**SOLE-ROOT-20261113:** After the actual full Claude handover and the user reaffirmation that Root owns everything, apply the existing SOLO-NO-CLAUDE-POLL exception while all external assistants remain stopped. Continue their saved unfinished branches and exact next steps without another handover request. Internal helper quota errors are stopped work, never active progress; preserve their candidates and let the active Root continue. Current heads and results belong only in HANDOFF.\n';assert addition not in s;assert m.read_bytes()==b;m.write_bytes((s+addition).encode('utf-8'))
print(head)
