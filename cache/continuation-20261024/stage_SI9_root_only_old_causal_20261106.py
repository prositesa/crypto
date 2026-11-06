from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/existing-ledger-startup'
T=R/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/si9-root-only-candidate-v2'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
assert sha((T/'SOURCE_READY.json').read_bytes())=='cefb9f4e3577e053de47745ea4c0d5428d3bb440a6bbefc5d93d655edf0fd610'
assert sha((T/'INDEPENDENT_DELTA_REVIEW_PARENT.json').read_bytes())=='7d66d592f141b3039e4728100b07bbece8fa317a5ca9d44849e6bb327ee683ee'
assert api['checked'](W,'git','rev-parse','HEAD')=='058f2f19b30a0d3764ed263dba33f4ab9e93a85f' and not api['checked'](W,'git','status','--porcelain')
ready=json.loads((T/'SOURCE_READY.json').read_text(encoding='utf-8'));name='tests/safebox/test_unrestored_root_runtime.py';data=(T/'files'/name).read_bytes();assert not (W/name).exists()
syntax=ast.parse(data.decode('utf-8'));fn=next(x for x in syntax.body if isinstance(x,ast.FunctionDef) and x.name=='test_actual_main_unrestored_keeps_only_root_socket_and_never_initializes')
param=next(d for d in fn.decorator_list if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize')
assert len(ast.literal_eval(param.args[1]))==3
assert sha((W/'src/trader_safebox/sbx.py').read_bytes())=='252595e88e05d42d0337ff044b204fc22dfeeafdb7795c237ce2e772ea4879c7'
assert sha((W/'src/trader_safebox/gate/server.py').read_bytes())=='0b7251ff624e58a19226e861956b52b92320bac38cc8675b2faf8efd71b004be'
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
state=('CURRENT THISTESTCOMMIT stages ONLY new WHOLE tests/safebox/test_unrestored_root_runtime.py from frozen V2 on SAME PR106 DRAFT; production remains exact0a7/read-only ledger guard and old exit78. No V2 sbx/server/manifest adopted yet. FIRST actual old-main three-case missing/empty/corrupt native ARM causal witness pending on pure committed Git source; no new-API AttributeError baseline and no whole-R2 replay. '
 'V2 READYcefb9/FREEZE68b6, independent original IR7ca9 plus delta7d66 CLOSED0_SOURCE: cooperating runtime lease,0700 parent/empty0600 lock/flock/O_PATH/inode, native same-process bind proof, live refusal and stale ECONNREFUSED checks, inode-preserving cleanup. Original19 test AST plus17 new controls =36 UNRUN. Normal start/protect and old stop body held; V1sbx held; manifest233 only2FILE hashes+new member. No invented400 PR cap. '
 'Accepted source boundary is ONLY native root.sock maintenance when UNRESTORED; no Ledger/Journal/IO/KeySource/selftest/signing/other listeners or private vault/db/pins/STATE creation. Closed maintenance handlers remain empty/unavailable, no init/import/restore ACK. Runtime lock is not private ledger state; no atomic unlink guarantee against malicious same-UID Root replacement. '
 'Effective SI7298 SF-P369/531/2100 and precedenceebf512; retained preflightsef38/430809/a44/bc99. P0 already accepted/cleaned. Full actual SI9 init/import/restore, AEAD vault/genesis/pins/mount binding, ROLE=sbox/UID1010/FD deployment, native current gates/independent integrated review/verified MAIN merge/release/full5/6 remain OPEN. Claude SI8 composition still waits its shared source; no concurrent edits. No Root credentials/RouterOS/LIVE/paid/product-container/power actions.')
prefix='- **P6 SafeBox production bootstrap preflight CURRENT';repls=[(prefix,prefix+' (Root01a187fc / UID author / win-naji; PR106DRAFT):** '+state),
 ('| P6 SI9 root-only unrestored startup producer |','| P6 SI9 root-only unrestored startup producer | Root01a187fc / UID author / win-naji; PR106DRAFT | '+state+' |')]
for p,v in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(p)];assert len(ix)==1;lines[ix[0]]=v
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT أُغلقت ملاحظة ملكية root.sock في مراجعة مصدر SI9 المحدد. أُضيف ملف الاختبارات وحده أولًا، لإثبات إخفاق بدء البرنامج القديم عند الحالة المفقودة والفارغة والتالفة. إصلاح الإنتاج يُعتمد بعد هذا الإثبات؛ التهيئة وربط الخزنة الكامل ما زالا مفتوحين.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
(W/name).write_bytes(data);(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','test: stage actual unrestored SafeBox main causal witnesses'],cwd=W,check=True)
head=api['checked'](W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','codex/p6-existing-ledger-startup'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/codex/p6-existing-ledger-startup').split()[0]==head
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: bind root-only SafeBox causal stage and reviewed source limits',[(p,v.replace('THISTESTCOMMIT',head)) for p,v in repls],summary,cleanup_root_summaries=True)
(T/'ACTUAL_TEST_ONLY_ADOPTION.json').write_text(json.dumps({'source':head,'main':main,'test_sha256':sha(data),'production_V2_adopted':False,'native_causal_pending':True},indent=2)+'\n',encoding='utf-8')
label='P6-SI9-ROOT-OLD-MAIN-20261106';A=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(W),label],cwd=R,check=True)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(W),str(A),'P6-SI9-ROOT-OLD3-ARM',name+'::test_actual_main_unrestored_keeps_only_root_socket_and_never_initializes'],cwd=R,check=True)
