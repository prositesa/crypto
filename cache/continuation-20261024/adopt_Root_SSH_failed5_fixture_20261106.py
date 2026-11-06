from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
T=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/root-ssh-continuity-fixture-v1'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
assert sha((T/'SOURCE_READY.json').read_bytes())=='0cdd4b5bf9200ee0813146a74075cf5043e722f442dd5aad64dad9091dfc3497'
assert api['checked'](W,'git','rev-parse','HEAD')=='033834b436d538f796e8858902ce880a5a6cd224' and not api['checked'](W,'git','status','--porcelain')
one='tests/unit/deploy/test_supervisor.py';two='tests/unit/deploy/test_image_supervisor.py';paths=[one,two]
old1,old2=(W/one).read_bytes(),(W/two).read_bytes();new1,new2=(T/'files'/one).read_bytes(),(T/'files'/two).read_bytes()
assert sha(old1)=='40a72015e4ab4180b94b0f28da8d0f62bddba4f2497e5edc40093561d0691431'
assert sha(old2)=='3619aac56fb0dc40177de74212b4d4914d7b3055b846d342fdad8200dbf1f149'
assert sha(new1)=='f3f0db512c730d817067f610413812ca7fe534382f30c3bf2e6038a577cf6535'
assert sha(new2)=='6f39dac6933ee810a9d5707ee0b363e27bd08cfc88b4a5e596ada8df6dbb9af6'
assert new1.replace(b'match="sshd-first unique services required"',b'match="maintenance requires"')==old1
newblock=b'            if self.path in {image.STATE / "core", image.STATE / "core-logs"}:\n                calls.append("probe-directory-closed")\n            else:\n                calls.append("directory-closed")'
assert new2.count(newblock)==1 and new2.replace(newblock,b'            calls.append("directory-closed")')==old2
for before,after in ((old1,new1),(old2,new2)):
    a,b=ast.parse(before.decode('utf-8')),ast.parse(after.decode('utf-8'))
    assert [ast.dump(x) for x in ast.walk(a) if isinstance(x,ast.Assert)]==[ast.dump(x) for x in ast.walk(b) if isinstance(x,ast.Assert)]
(T/'ROOT_INDEPENDENT_SOURCE_REVIEW.json').write_text(json.dumps({'reviewer':'Root01a187fc nonauthor','verdict':'CLOSED_0_SOURCE_ONLY','exact_inverse_bytes_both':True,'all295_asserts_AST_exact':True,'production_unchanged':True,'RootFS_producer_exact':True,'limits':'onlyearlierexistingrejectionmatch+validationprobecloseclassification; oldlifetimedircleanupassertpreserved; nativeFAILED5pending'},indent=2)+'\n',encoding='utf-8')
selectors=(T/'FAILED5_SELECTORS.txt').read_text(encoding='utf-8').splitlines();assert len(selectors)==4
syntax=ast.parse(new2.decode('utf-8'));fn=next(x for x in syntax.body if isinstance(x,ast.FunctionDef) and x.name=='test_product_data_or_pid_io_refusal_selects_only_maintenance')
deco=next(x for x in fn.decorator_list if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='parametrize')
assert ast.literal_eval(deco.args[0])=='fault' and not any(k.arg=='ids' for k in deco.keywords)
values=ast.literal_eval(deco.args[1]);assert all(x in values for x in ('core-logs','logs','pid'))
assert selectors==[one+'::test_maintenance_factory_never_accepts_a_product_graph',two+'::test_product_data_or_pid_io_refusal_selects_only_maintenance[core-logs]',two+'::test_product_data_or_pid_io_refusal_selects_only_maintenance[logs]',two+'::test_product_data_or_pid_io_refusal_selects_only_maintenance[pid]']
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines();prefix='- **P6 Root SSH management continuity residual CURRENT'
state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
start=state.index(' CURRENT FAILED5 disposition:');end=state.index(' RootFS RUNNER PRECLAIM',start)
state=state[:start]+(' CURRENT THISFIXTURECOMMIT adopts ONLY two WHOLE fixture files40a720→f3f0db and3619→6f39da after READY0cdd/FREEZE3fc5/Root independent inverse review CLOSED0_SOURCE. Exact existing sshd-first refusal regex and transient validation-probe closure labels are corrected; all295 Assert AST and lifetime cleanup order, RootFS manual producer/main and budgets remain exact. Production c799/4108765e unchanged. FIRST FAILED5-only official ARM pending with literal param-ID proof; no10 replay or fresh15 GREEN claim.')+state[end:]
repls=[(prefix,prefix+' (Root01a187fc / e11 source / UID RootFS runner / win-naji):** '+state),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / e11 source / UID RootFS runner / win-naji | '+state+' |')]
for p,v in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(p)];assert len(ix)==1;lines[ix[0]]=v
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT اعتُمد تصحيح ملفي اختبار SSH بعد مراجعة مستقلة: نص الرفض يطابق الحماية الأصلية، وإغلاق فحص المسار المؤقت منفصل عن موارد التشغيل. جميع التأكيدات والمهل والإنتاج محفوظة؛ يبدأ فحص الخمس الفاشلة فقط، دون إعادة العشر الناجحة.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
for p,b in ((one,new1),(two,new2)):(W/p).write_bytes(b)
(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',*paths,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())==set(paths)|{'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','test: distinguish validation probe closure from SSH lifetime cleanup'],cwd=W,check=True)
head=api['checked'](W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: record fixture-only SSH correction and exact failed-five next scope',[(p,v.replace('THISFIXTURECOMMIT',head)) for p,v in repls],summary,cleanup_root_summaries=True)
(T/'ACTUAL_SOURCE_ADOPTION.json').write_text(json.dumps({'source':head,'main':main,'production_exact':'43e1ee00c8f160f0d5c4acf42d4418446a77b063','changed_only':paths,'failed5_only':selectors,'native_pending':True},indent=2)+'\n',encoding='utf-8')
assert not api['checked'](C,'git','status','--porcelain');subprocess.run(['git','checkout','--detach',head],cwd=C,check=True)
label='P6-ROOT-SSH-FAILED5-FIXTURE-20261106';A=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(C),label],cwd=R,check=True)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(C),str(A),'P6-ROOT-SSH-FAILED5-ONLY-ARM',*selectors],cwd=R,check=True)
