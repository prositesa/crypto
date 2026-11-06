from pathlib import Path
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
T=R/'.claude/worktrees/p6-image-input-identity'
C=R/'.cache/p6-full-closure/image-input-identity-20261106'
def git(*a):return subprocess.check_output(['git',*a],cwd=T,encoding='utf-8').strip()
head=git('rev-parse','HEAD')
assert head=='0b71e2db22dadec72bdb0cf193b40a5802605f48'
names=['scripts/container_checks.py','tests/unit/deploy/test_container_checks.py']
assert set(git('diff','--name-only').splitlines())==set(names)
source={n:(T/n).read_bytes() for n in names}
smoke=json.loads((C/'source-capture-smoke-v3-99d1/RESULT.json').read_text(encoding='utf-8'))
assert hashlib.sha256(source[names[0]]).hexdigest()==smoke['script_sha256']
for name in names:
    oldtree=ast.parse(subprocess.check_output(['git','show',head+':'+name],cwd=T).decode('utf-8'))
    newtree=ast.parse(source[name].decode('utf-8'))
    old={n.name:ast.dump(n) for n in oldtree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
    new={n.name:ast.dump(n) for n in newtree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
    assert all(new.get(n)==body for n,body in old.items()),name
checks=[]
for args in [['-m','ruff','check',*names],['-m','ruff','format','--check',*names],['-m','mypy',*names]]:
    command=[str(R/'.venv/Scripts/python.exe'),'-I',*args]
    run=subprocess.run(command,cwd=T,capture_output=True,encoding='utf-8')
    checks.append({'argv':command,'exit':run.returncode,'stdout':run.stdout,'stderr':run.stderr})
    (C/'SOURCE_CAPTURE_STATIC.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
    assert run.returncode==0
report={'status':'PARTIAL_SOURCE_CAPTURE_NOT_WIRED_NOT_GOAL_READY','before':head,'files':{n:hashlib.sha256(b).hexdigest() for n,b in source.items()},'all_previous_named_function_class_AST_exact':True,'host_smoke':smoke,'new_test_cases_native_UNRUN':14,'preserved_failures':['source-capture-smoke-99d1/FIRST_SMOKE_FAILURE.json','source-capture-smoke-99d1/FAILED_WINDOWS_METADATA_OBSERVATION.json','source-capture-smoke-v2-99d1/ZIP_MODE_OBSERVATION.json'],'remaining':'Wire typedcontext/exact4ARMwheels/SBwheel-census/nativeCOPYartifactcensus/V2receipt+historicalreader; no IMAGE/nativeRoot/approval/deploy proof.'}
p=C/'SOURCE_CAPTURE_WIP_PROOF.json'
p.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
pin=hashlib.sha256(p.read_bytes()).hexdigest()
extra=(' Sourcecaptureincrement WIP: actualknownGithead+ALL2354capturedZIP members/map/blob identities verifiedinHOSTsmoke1positive+4closedmetadatarefusals, proof'+pin+'. ReusesauditedB10nativeWindowsChangeTime/heldFDreader afteroldnaivefstat-lstatctimeidentityRED; originalfailure/metadata preserved. WindowsGitDOSarchive explicitclosedvariant afterUnix-onlyarchiveRED; actualGitfilemode/blob checksretained, links/unknownmodesrefused. Allpreviousnamedfunctions/classesASTexact; WHOLE2hostRuff/format/mypyGREEN; new14fixturecasesUNRUN. NOTwiredintoactualmanifest/runtime yet: typedcontext/exact4wheels/SBwheel-census/nativeCOPYartifactcensus/V2receipt+historicalreader NEXT, no Goal/IMAGE/phaseacceptance.')
doc=T/'docs/HANDOFF.md'
old=doc.read_text(encoding='utf-8');lines=old.splitlines()
for prefix in ['- **P6 full image input identity CURRENT','| P6 full image input identity |']:
    indices=[i for i,x in enumerate(lines) if x.startswith(prefix)]
    assert len(indices)==1
    i=indices[0]
    lines[i]=lines[i][:-2]+extra+' |' if lines[i].endswith(' |') else lines[i]+extra
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
lines.insert(mark+2,'- ROOT حفظ المصدر المجمد صار يتحقق من كل الملفات مقابل Git، مع بقاء ربط سياق الصورة والمكتبات والقبول الأصلي مفتوحًا. هذا تقدم جزئي محفوظ وليس إغلاقًا للخامسة أو السادسة.')
assert doc.read_text(encoding='utf-8')==old
assert all((T/n).read_bytes()==b for n,b in source.items())
doc.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
git('diff','--check')
subprocess.run(['git','add',*names,'docs/HANDOFF.md'],cwd=T,check=True)
subprocess.run(['git','commit','-m','WIP: capture exact Git source before wiring image artifact provenance'],cwd=T,check=True)
subprocess.run(['git','push','origin','codex/p6-image-input-identity'],cwd=T,check=True)
branch=git('rev-parse','HEAD')
assert git('ls-remote','origin','refs/heads/codex/p6-image-input-identity').split()[0]==branch
(C/'SOURCE_CAPTURE_CHECKPOINT.json').write_text(json.dumps({'branch':branch,'proof_sha256':pin})+'\n',encoding='utf-8')
print(branch)
