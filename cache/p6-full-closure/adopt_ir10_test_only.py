from pathlib import Path
import ast, hashlib, json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; e=root/'.cache/p6-full-closure/parallel-closure-20261030/control-worker/ir10-cancelled-start'
test=repo/'tests/unit/brain/test_control_worker.py'; raw=test.read_bytes(); assert hashlib.sha256(raw).hexdigest()=='d80cd6e1556f3b995e6ae11b8262d4c8c5aadea18b1756c634ab00f94e6f035d'
assert hashlib.sha256((repo/'src/trader_harness/supervisor/control_worker.py').read_bytes()).hexdigest()=='01af28faeb5ab56e13c14c7e62cb54dafc881eda0f2bf961d6c8f2b242ba7d5f'
old=subprocess.check_output(['git','show','HEAD:tests/unit/brain/test_control_worker.py'],cwd=repo); assert hashlib.sha256(old).hexdigest()=='6d8e36314486e9a26c23647172344ba5795a09ec3819fd6dd2b62dcd3e45626e'
oldnodes=[ast.dump(n) for n in ast.parse(old.decode('utf-8')).body]; newnodes=[ast.dump(n) for n in ast.parse(raw.decode('utf-8')).body]; assert all(n in newnodes for n in oldnodes)
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines(); note=' IR10 test-onlyd80cd6e1 adopted with all old22 functions/helpers/module AST preserved; production01af byte-exact. New real AF_UNIX cancelled-first-STARTING witness asserts CancelledError +actual writer close/peerEOF beforefixturecleanup; only declared unit admission seam, actual UID1000 metadata, no fake ACK/identity/cleanup. Baseline functional scope not yet run, negative expected FAIL until actual outcome; no source repair released. SQL guard companion3c913 now needs onlyfailedglobalguard+affectedrawguard+5newidentity/context controls; prior7+8 architecture passes retained on unchanged inputs.'
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel Core control and account-context relay |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+' '+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: حُفظ شاهد إلغاء الاتصال الفعلي دون تغيير كود الإنتاج أو الاختبارات السابقة. شاهد انتهاء الموافقة محفوظ أيضًا، وفحصهما الأول هو التالي بعد إصلاح الحواجز المعمارية المحددة. لا نجاح تشغيلي مفترض.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(e/'root-adoption.json').write_text(json.dumps({'test_sha256':hashlib.sha256(raw).hexdigest(),'all_old_module_AST_nodes_exact':True,'production_byte_exact':True,'native_status':'UNRUN'},indent=2)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','tests/unit/brain/test_control_worker.py','docs/HANDOFF.md'],['git','commit','-m','test(p6): preserve real cancelled sign-in stream ownership witness'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
