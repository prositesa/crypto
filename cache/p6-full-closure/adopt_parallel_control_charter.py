from pathlib import Path
import ast, hashlib, json, subprocess, tomllib
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'
base=root/'.cache/p6-full-closure/parallel-closure-20261030'; out=base/'root-adopt-control-charter'; out.mkdir()
control=json.loads((base/'control-worker/ready-static.json').read_text(encoding='utf-8'))
charter=json.loads((root/'.cache/p6-full-closure/safebox-charter-v1/ready-static.json').read_text(encoding='utf-8'))
expected={k:v['sha256'] for k,v in control['owned_source'].items()}|{k:v['sha256'] for k,v in charter['source'].items()}
assert len(expected)==7
for name,pin in expected.items():
 data=(repo/name).read_bytes(); assert hashlib.sha256(data).hexdigest()==pin and b'\r\n' not in data,name
 ast.parse(data.decode('utf-8'))
mf=repo/'src/trader_safebox/data/MANIFEST.toml'; original=mf.read_text(encoding='utf-8'); before=tomllib.loads(original)
(out/'MANIFEST-before.toml').write_text(original,encoding='utf-8',newline='\n')
changed=original; old_pins={}
for name,pin in expected.items():
 if not name.startswith(('src/trader_safebox/','tests/safebox/')): continue
 rows=[r for r in before['file'] if r['path']==name]
 if rows:
  assert len(rows)==1 and rows[0]['kind']=='FILE'; old=rows[0]['sha256']; old_pins[name]=old
  needle='path = "'+name+'"\nkind = "FILE"\nsha256 = "'+old+'"'; assert changed.count(needle)==1
  changed=changed.replace(needle,needle.replace(old,pin),1)
 else: changed+='\n[[file]]\npath = "'+name+'"\nkind = "FILE"\nsha256 = "'+pin+'"\n'
after=tomllib.loads(changed)
assert len(after['file'])==len(before['file'])+3
assert {k:v for k,v in before.items() if k!='file'}=={k:v for k,v in after.items() if k!='file'}
for row in before['file']:
 new=next(r for r in after['file'] if r['path']==row['path'])
 assert new==({**row,'sha256':expected[row['path']]} if row['path'] in old_pins else row)
mf.write_text(changed,encoding='utf-8',newline='\n')
scope=repo/'tests/architecture/rules/scope_brain.py'; old_scope=scope.read_text(encoding='utf-8'); (out/'scope_brain-before.py').write_text(old_scope,encoding='utf-8',newline='\n')
marker=')\n"""The exact two attestd rows and two core-link rows; no process or restricted grants."""'
assert old_scope.count(marker)==1
addition='''    Grant(
        "src/trader_harness/supervisor/control_worker.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 sign-in relay",
        "R7 start/code/cancel to fixed attestd; actual uid1120 checked before bytes.",
    ),
'''
new_scope=old_scope.replace(marker,addition+')\n"""Exact local attestd/core-link/sign-in rows; no process or restricted grants."""',1)
def grants(text): return [ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(text)) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='Grant']
assert grants(new_scope)[:-1]==grants(old_scope) and len(grants(new_scope))==len(grants(old_scope))+1
scope.write_text(new_scope,encoding='utf-8',newline='\n')
checks=[]
for args in (('check','--no-cache'),('format','--check')):
 d=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(scope)],cwd=repo,capture_output=True,text=True,encoding='utf-8')
 checks.append({'args':args,'exit':d.returncode,'stdout':d.stdout,'stderr':d.stderr}); (out/'root-glue-static.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n'); assert d.returncode==0,(d.stdout,d.stderr)
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines()
now='- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** Continue whole6, then7, then8; no Kimi messaging. PR48 previous code4de760cb2/docsf10db8181. Adopted exact seven worker files: control_worker01af28fa/test6d8e3631; Ledger9751640d/Webcef49171/consent-initb2d50dbd/charter4feeb6f3/teste1f80add. Worker Ruff/strict mypy GREEN; new tests and supplemental Root control are UNRUN. MF only2 existing FILE hashes+3new FILE rows, old PIN/FROZEN/LOCK rows unchanged. Exact one nonrestricted harness NET open_unix_connection row; existing grants unchanged. Actual Start/Code/Cancel uses same Core InvocationSession, separate R7 IDs, uid1120 before bytes, genuine cleanup; VERIFYING never DONE_OK. Charter/device/audit/PENDING receipt commit in one SQLite transaction; Ledger.record behavior changed under BEGIN IMMEDIATE, so old tests require affected qualification. No baseline initializer, global approval namespace or SMTP delivery claim. New/affected native cohort next after frozen source AST preflight; ordinary source is not runtime acceptance. Existing validated proofs retained: Coreidle B8/raw404ccf1f; policy B244/raw292e0d59; IMAGE Root12/eea5de6b; SafeBox Root21/977691c2 with original65dd+hoststatic failures preserved; published SI5 internal exact060b->4de architecture B9/2865ac82 plus affected SI6A B54/4e36c2a3, source1936/ZIPabdb123d held. Earlier cohorts/recovery/Windows/P7/P8 proofs remain in task rows/cache and are not replayed. Current SafeBox payload/MF changed; old program wheel/full-offline witness is bounded historical and needs payload refresh. Helper still owns four uncommitted projection files; actual boot/time-namespace and protected brainRW/CoreRO projection, explicit HUMAN selections required. SAME integrated reviewer resumed for exact source; IR01-07 previously closed, IR08 repaired/native8 awaiting disposition. Core worker read-only next actual account HOME/STATUS ABI preflight. Whole6 remains OPEN: genuine account HOME/STATUS/canary/logout; protected installed pins/live factory; SI7 approved confirmed baseline/global consent/HUMAN config/HTTP ingress; SI9 confirmed state/seq/export; live Seams; wheel/offline payload; full gates/mutations/review/verified main merge; native ARM root/P0/container/C8-C14/release/deploy. Exact next: freeze adopted7 only, run architecture boundary then new2 cohorts and affected10 ledger/web selectors; preserve all outcomes, then integrate helper source and real composition. Last sync7914 LOCK_BUSY respected; current sync80277 pending, direct pushes normal.'
i=next(i for i,l in enumerate(lines) if l.startswith('- **P6 integrated startup CURRENT CLAIM')); lines[i]=now
for prefix,note in (('| P6 parallel Core control and account-context relay |','Source2 adopted01af/6d8e; static GREEN, 22 functions/56 AST cases authored not collected. Native56+Root UID1131 wrong-peer control UNRUN. Actual START/CODE/CANCEL implemented, STATUS/HOME/canary/logout OPEN.'),('| P6 parallel SI7 charter persistence and authenticated acts |','Source5 adopted9751/cef4/b2d5/4fee/e1f8; static GREEN. Atomic device+charter+chain+PENDING receipt; 28 new test functions+10 affected literal selectors UNRUN. Ledger.record behavior changed, no reused old behavior proof. Genuine baseline/globalconsent/config/HTTP/SMTP/livecomposition OPEN.')):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=prefix+' ROOT01a187fc / win-naji; PR48 | '+note+' |'
i=next(i for i,l in enumerate(lines) if l.startswith('| Phase 6 full closure (')); lines[i]='| Phase 6 full closure (ChatGPT provider and shared harness) | ROOT01a187fc / win-naji; PR48 | Source7/static adopted; new/affected tests next. Helper4 still owns WIP. Existing proofs retained, whole6 OPEN; no merge or deployment. |'
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: استُؤنف العمل بعد توقف الرد المبكر. حُفظ مسارا تسجيل الدخول ومعاملة SafeBox في7ملفات، وفحوص المصدر والأنواع ناجحة؛ فحوص التشغيل الجديدة والمتأثرة هي التالية. مسار الصورة مستمر، والمرحلة كاملة لم تُغلق.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(out/'adoption.json').write_text(json.dumps({'source_sha256':expected,'old_manifest_FILE_hashes':old_pins,'manifest_rows':len(after['file']),'only_3_new_FILE_and_2_changed_FILE_rows':True,'old_grants_prefix_exact':True,'new_NET_only':1,'native_status':'UNRUN','worker_evidence_retained':True},indent=2)+'\n',encoding='utf-8',newline='\n')
for argv in (['git','add',*expected,'src/trader_safebox/data/MANIFEST.toml','tests/architecture/rules/scope_brain.py','docs/HANDOFF.md'],['git','commit','-m','feat(p6): persist authenticated sign-in relay and atomic charter decisions'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(argv,cwd=repo,check=True)
