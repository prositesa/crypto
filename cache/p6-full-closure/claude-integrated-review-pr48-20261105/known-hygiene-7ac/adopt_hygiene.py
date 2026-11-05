from pathlib import Path
import ast
import hashlib
import json
import re
import shutil
import subprocess
import tomllib

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
HERE=Path(__file__).resolve().parent
def sha(data):return hashlib.sha256(data).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK,encoding='utf-8').strip()
assert git('rev-parse','HEAD')=='e7045a9b8256cdca1382996178e0ca26d9a02f86'
assert not git('status','--porcelain')
archive=ROOT/'.cache/continuation-20261024/linux-archives/P6-PR48-HYGIENE-ORIGINAL-20261105'
receipt=json.loads((archive/'P6-PR48-HYGIENE-OLD-ARM-result.json').read_text(encoding='utf-8'))
assert receipt['exit']==1 and receipt['source_archive_identity_held_before_after']
assert receipt['log_sha256']=='dd0cb1fa2a550ecc0ad4a4d77bce4e54b8c4a5b95a22d9bf4516e27c12832467'
raw=WORK/'.cache/linux-gate/P6-PR48-HYGIENE-OLD-ARM/run-0001'
summary=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert summary['steps']['pytest-B']['report']['outcomes']=={'failed':3}
assert summary['router']['removed'] is True
shutil.copytree(raw,HERE/'native-original-e704')
diag=json.loads((HERE/'DIAGNOSTIC_PRECLAIM.json').read_text(encoding='utf-8'))
for n,d in diag['pins'].items():assert sha((WORK/n).read_bytes())==d,n
manifest_name='src/trader_safebox/data/MANIFEST.toml';test_name='tests/unit/deploy/test_container_checks.py'
old=(WORK/manifest_name).read_bytes();text=old.decode('utf-8')
before=tomllib.loads(text);original_rows={x['path']:x for x in before['file']}
for row in diag['manifest_static_diff']['wrong']:
    n=row['path'];assert original_rows[n]['kind']=='FILE'
    pattern=r'(\[\[file\]\]\s*path = "'+re.escape(n)+r'"\s*kind = "FILE"\s*sha256 = ")'+row['recorded']+'(")'
    text,count=re.subn(pattern,lambda m:m[1]+row['actual']+m[2],text)
    assert count==1,n
for row in diag['missing_rows_proposal']:
    assert row['path'] not in original_rows
    text+='\n\n[[file]]\npath = "'+row['path']+'"\nkind = "FILE"\nsha256 = "'+row['sha256']+'"\n'
after=tomllib.loads(text);rows={x['path']:x for x in after['file']}
assert len(original_rows)==289 and len(rows)==291
assert {k:v for k,v in before.items() if k!='file'}=={k:v for k,v in after.items() if k!='file'}
changes={r['path'] for r in diag['manifest_static_diff']['wrong']}
assert {n for n in original_rows if rows[n]!=original_rows[n]}==changes
for n,r in original_rows.items():
    assert {k:v for k,v in r.items() if k!='sha256'}=={k:v for k,v in rows[n].items() if k!='sha256'}
for n,r in rows.items():assert sha((WORK/n).read_bytes())==r['sha256'],n
old_test=(WORK/test_name).read_bytes();new_test=old_test.replace(b'assert len(files) == 10',b'assert len(files) == 13')
assert old_test.count(b'assert len(files) == 10')==1 and new_test!=old_test
old_ast=ast.parse(old_test.decode('utf-8'));new_ast=ast.parse(new_test.decode('utf-8'))
nodes=[n for n in ast.walk(new_ast) if isinstance(n,ast.Assert) and ast.unparse(n.test)=='len(files) == 13']
assert len(nodes)==1
nodes[0].test.comparators[0].value=10
assert ast.dump(new_ast,include_attributes=False)==ast.dump(old_ast,include_attributes=False)
for n,data in ((manifest_name,text.encode('utf-8')),(test_name,new_test)):
    orig=HERE/'originals'/n;orig.parent.mkdir(parents=True,exist_ok=True);orig.write_bytes((WORK/n).read_bytes())
    candidate=HERE/'files'/n;candidate.parent.mkdir(parents=True,exist_ok=True);candidate.write_bytes(data)
proof={'original_native':'3FAIL/dd0cb1fa; extra strict0pass floor is not a fourth case','native_source_identity':True,'native_removed':True,
 'manifest_changed_FILE_rows':sorted(changes),'manifest_added_FILE_rows':sorted(set(rows)-set(original_rows)),
 'metadata_PIN_INVARIANT_dependency_values_unchanged':True,'all_other_test_AST_assertions_exact':True,
 'production_code_changed':False,'separate_complete_image_binding':'OPEN: no claim this13 literal proves every current Dockerfile input/wheel/alias',
 'new_pins':{manifest_name:sha(text.encode('utf-8')),test_name:sha(new_test)},'independent_integrated_review':'OPEN; per-slice review not blocking; final batch before merge',
 'root_ready_metadata_addendum':'logout-producer/ROOT_READY_ADDENDUM.json only strict correlation after durable claim; no effect/cleanup authority'}
(HERE/'ROOT_SOURCE_PRESERVATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
doc=WORK/'docs/HANDOFF.md';lines=doc.read_text(encoding='utf-8').splitlines()
prefix='- **P6 PR48 frozen inventory/count hygiene CLAIM'
i=next(i for i,l in enumerate(lines) if l.startswith(prefix))
lines[i]=('- **P6 PR48 frozen inventory/count hygiene CURRENT (Root01a187fc / win-naji):** Actual old e704 /2271 ZIP610e native3FAIL dd0cb1fa, all source held, router strict removedtrue. '
 'Failures are precisely missing2 FILE rows, stale4 FILE digests and13-vs10 count; strict0pass floor adds finding not fourthcase. AFTER real failure repair ONLY MANIFEST four FILE hashes+two FILE rows (289to291) and test count10to13; '
 'all other test AST/assertions, FILE/PIN/INVARIANT metadata and dependency values exact. Production/scanner/frozen tests unchanged. Proof/source/raw .cache/p6-full-closure/claude-integrated-review-pr48-20261105/known-hygiene-7ac. '
 'FIRST remedy2 TW1 cases+whole container_checks native/x86 NEXT; source/integrated final review/fullcurrent gates OPEN. Complete Dockerfile source/wheel/alias binding remains separate OPEN debt, no image/deploy/phase claim. '
 'LOGOUT literal ready addendum saved under existing exact35 lease: strict format/helper.account-operation.ready.v1+operation_id+start_nonce only after native guards/durable claim; no success or cleanup authority.')
i=next(i for i,l in enumerate(lines) if l.startswith('| P6 PR48 frozen inventory/count hygiene |'))
lines[i]='| P6 PR48 frozen inventory/count hygiene | Root01a187fc / win-naji | Actual old e704 native3FAILdd0c/sourceheld/removed; four FILE hashes+two FILE rows and strict10to13 repaired, all other metadata/AST/asserts exact. First affected native/x86 UNRUN, final batch/current gate and complete image binding/deploy/fullphase OPEN. |'
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT ثبتت الإخفاقات الثلاثة على الراوتر، ثم صُححت البصمات والجرد فقط مع إبقاء فحوص الرفض. فحص الإصلاح على الجهازين هو التالي؛ لا قبول للصورة أو نشر نهائي بعد.','']
assert (WORK/manifest_name).read_bytes()==old and (WORK/test_name).read_bytes()==old_test
(WORK/manifest_name).write_bytes(text.encode('utf-8'));(WORK/test_name).write_bytes(new_test)
doc.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
assert set(git('diff','--name-only').splitlines())=={manifest_name,test_name,'docs/HANDOFF.md'}
subprocess.run(['git','diff','--check'],cwd=WORK,check=True)
subprocess.run(['git','add',manifest_name,test_name,'docs/HANDOFF.md'],cwd=WORK,check=True)
subprocess.run(['git','commit','-m','test: refresh frozen inventory and preserve strict container input count'],cwd=WORK,check=True)
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=WORK,check=True)
head=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
print(json.dumps({'head':head,**proof}),flush=True)
