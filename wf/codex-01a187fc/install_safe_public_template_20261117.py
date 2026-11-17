from pathlib import Path
import json,datetime,hashlib,subprocess,os
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-public-bootstrap-template';E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/safe-public-bootstrap-template-v1';branch='codex/p6-public-bootstrap-template';sha=lambda b:hashlib.sha256(b).hexdigest()
def g(w,*a,input=None):return subprocess.run(['git','-C',str(w),*a],input=input,capture_output=True,check=True).stdout.decode('utf-8').strip()
def save(n,d):
 b=(json.dumps(d,ensure_ascii=False,indent=2)+'\n').encode('utf-8');(E/n).write_bytes(b);return sha(b)
assert sha((E/'IR.json').read_bytes())=='685df03030e040f46bac999de40bf6ccfd603d30a160977998064e8a33fa3149'
assert sha((E/'BASE_CONTEXT.json').read_bytes())=='afedad446d470a44a4e3180c0c18eeffd0a97a3de7bdb739b122a8f2843b974e'
raw=(E/'candidate.toml').read_bytes();assert sha(raw)=='b0ad3c1274e6d08ba3174632e3189e6522f48ff5207bfd5074a8eff2fc14b734'
old=g(W,'rev-parse','HEAD');assert old==json.loads((E/'CLAIM.json').read_text(encoding='utf-8'))['head'];assert g(W,'symbolic-ref','--short','HEAD')==branch
assert not g(W,'diff-index','--cached','--no-renames','--name-only',old,'--')
# Do not open or stat the old logical alias. This no-checkout review copy never materialized it.
parent=W/'deploy/router';parent.mkdir(parents=True,exist_ok=True);temporary=parent/'.public-bootstrap-new'
with temporary.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
os.replace(temporary,parent/'bootstrap.example.toml')
assert (parent/'bootstrap.example.toml').read_bytes()==raw
stamp=datetime.datetime.now(datetime.UTC).isoformat();name='deploy/router/bootstrap.example.toml';oid=g(W,'hash-object','-w','--stdin',input=raw);assert oid=='eaa2021c1f614a2da1c5c9c484555758e3b21a02'
hf=g(W,'show',old+':docs/HANDOFF.md').splitlines()
now=f'ANSWER {stamp} TO ROOT / CODEX-P5: PUBLIC_BOOTSTRAP_SAFE_REAUTHOR CURRENT FRESH_SOURCE_INSTALLED_SOURCE_REVIEW_C0_RUNTIME_UNRUN. Exact one-public-file owner RootCodex01a1d35d-6f16/win-naji. Claimbeforeedit main d3294f95/cache471435; original spec/parser/test review yields fresh554bytes SHAb0ad3c1274e6d08ba3174632e3189e6522f48ff5207bfd5074a8eff2fc14b734 GitOIDeaa2021c1f614a2da1c5c9c484555758e3b21a02 distinct olddenied007735. IndependentIR685df03030e040f46bac999de40bf6ccfd603d30a160977998064e8a33fa3149 sourceC0; actualtaskbasecontextafedad446d470a44a4e3180c0c18eeffd0a97a3de7bdb739b122a8f2843b974e holds parser/vocab/wrapper/entrypoint4 bytes and exact existing DockerCOPY plus CORE_RUN semantics. WholeIMAGE2 differs from Native526bb and is not accepted/unchanged. Atomic fresh-temp replacement in no-checkout taskcopy; oldalias NEVER read/stat/hash/materialized; no denydeclassification or oldSHA borrowing. Only publicTOML+ownHF changed, no parser/test/Docker/locks. Original parser runtime/templateconsumers/currentPG/build/native UNRUN. NEXT meaningful Linux original parser/consumer scopes and immutable publicinput qualification, then exactonepath dependency delivery into199/200/201/202 without oldblob access. Native/.3 remainsClaude; fullphaseOPEN. Originalsync11496terminalLOCK_HELD80a4c7be/nooverride/mirrorUNCONFIRMED.'
ids=[i for i,l in enumerate(hf) if l.startswith('ANSWER ') and 'PUBLIC_BOOTSTRAP_SAFE_REAUTHOR CURRENT' in l];assert len(ids)==1;hf[ids[0]]=now
ids=[i for i,l in enumerate(hf) if l.startswith('| P6 safe public bootstrap template ')];assert len(ids)==1;hf[ids[0]]='| P6 safe public bootstrap template | RootCodex01a1d35d-6f16 +p6_sse contract audit / win-naji; codex/p6-public-bootstrap-template | Fresh public554bytes b0ad/OIDeaa202 independently reviewed685d; actualbasecontextafed qualified. ExactoneTOML+ownHF only; old007735 alias unread/denied historical. Runtimeparser/consumers/currentPG and dependencydelivery UNRUN; no IMAGE/native/phase acceptance. |'
ids=[i for i,l in enumerate(hf) if l.startswith('- المرحلة٦ مفتوحة.')];assert len(ids)==1;hf[ids[0]]='- المرحلة٦ مفتوحة. حُفظ تصحيح اختبارات الواجهة بعد نجاح الفحص الثابت والمراجعة المستقلة، و٤١ حالة لم تُشغّل. أُعيد تأليف القالب العام من الصفر واجتاز مراجعة مصدره ثم ثُبت ذريًا في فرعه دون قراءة النسخة المحمية؛ فحوص المحلل ومستهلكاته ودمج الاعتماد باقية. مسارPAPER والقبول الكامل باقيان، وحاوية الراوتر مع كلاودي حسب القرار الأحدث.'
for n,data in [(name,raw),('docs/HANDOFF.md',('\n'.join(hf)+'\n').encode('utf-8'))]:
 if n=='docs/HANDOFF.md':
  (W/'docs').mkdir(exist_ok=True);(W/n).write_bytes(data)
 noid=g(W,'hash-object','-w','--stdin',input=data);g(W,'update-index','--cacheinfo','100644,'+noid+','+n)
assert set(g(W,'diff-index','--cached','--no-renames','--name-only',old,'--').splitlines())=={name,'docs/HANDOFF.md'}
tree=g(W,'write-tree');head=g(W,'commit-tree',tree,'-p',old,input=b'Reauthor the public router bootstrap template from its declared contract\n');g(W,'update-ref','refs/heads/'+branch,head,old)
assert oid in g(W,'ls-tree',head,'--',name)
receipt={'at':stamp,'status':'ONE_PUBLIC_TEMPLATE_ATOMIC_INSTALLED_COMMITTED_SOURCE_REVIEWED_RUNTIME_UNRUN','parent':old,'head':head,'tree':tree,'branch':branch,'sha256':sha(raw),'git_oid':oid,'owned_source_paths':[name,'docs/HANDOFF.md'],'publicsource_IR_sha256':'685df03030e040f46bac999de40bf6ccfd603d30a160977998064e8a33fa3149','actualbase_context_sha256':'afedad446d470a44a4e3180c0c18eeffd0a97a3de7bdb739b122a8f2843b974e','old_alias_read_stat_hash_blob_materialized':False,'diff_check':'metadata-only exacttwo changed paths; never request patch/diff of oldtemplate','push_method':'normal push --no-thin with pack.window=0 avoids thin/delta reads of old denied template object','runtime':'UNRUN; not ready for main merge'};save('LOCAL.json',receipt)
g(W,'-c','pack.window=0','-c','pack.threads=1','push','--no-thin','origin','HEAD:refs/heads/'+branch)
assert g(W,'ls-remote','origin','refs/heads/'+branch).split()[0]==head;receipt['remote_verified']=True;print('SOURCE',head,'RESULT',save('DELIVERY.json',receipt),flush=True)
