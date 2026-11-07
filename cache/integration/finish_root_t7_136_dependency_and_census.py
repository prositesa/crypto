from pathlib import Path
from types import SimpleNamespace
import ast
import datetime
import hashlib
import json
import os
import shlex
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-image-input-identity';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
assert git('rev-parse','HEAD')=='ca92efbe1a07511ab1fde8a491534d5e72c6840b'
assert {line.split('\t',1)[1] for line in git('ls-files','-u').splitlines()}=={'docs/HANDOFF.md'}
files=['scripts/container_checks.py','tests/unit/deploy/test_container_checks.py'];old={f:subprocess.check_output(['git','show','HEAD:'+f],cwd=W).decode('utf-8') for f in files};new=dict(old)
S=files[0];T=files[1]
def replace(f,a,b):
    assert new[f].count(a)==1,(f,a,new[f].count(a));new[f]=new[f].replace(a,b,1)
replace(S,'    "deploy/router/release_manifest.py",\n)\n','    "deploy/router/release_manifest.py",\n    "deploy/router/safebox_state.py",\n)\n')
replace(S,'    "/usr/local/sbin/trader-release": "deploy/router/supervisor_image.py",\n}','    "/usr/local/sbin/trader-release": "deploy/router/supervisor_image.py",\n    "/usr/local/lib/trader-vps/safebox_state.py": "deploy/router/safebox_state.py",\n}')
replace(S,'    """Closed COPY census, including every wrapper alias and all seven artifacts."""','    """Closed COPY census, including every wrapper alias and all eight artifacts."""')
replace(S,'    expected["/opt/sbox-bootstrap/source.json"] = "sbox-bootstrap/source.json"\n','    expected["/opt/sbox-bootstrap/source.json"] = "sbox-bootstrap/source.json"\n    expected["/opt/sbox-bootstrap/" + context_builder.CORE_SUBSETS] = context_builder.CORE_SUBSETS\n')
replace(S,'            "sbox-bootstrap/source.json",\n        }\n','            "sbox-bootstrap/source.json",\n            context_builder.CORE_SUBSETS,\n        }\n')
replace(S,'    baked["/opt/sbox-bootstrap/source.json"] = checked["sbox-bootstrap/source.json"]\n','    baked["/opt/sbox-bootstrap/source.json"] = checked["sbox-bootstrap/source.json"]\n    baked["/opt/sbox-bootstrap/" + context_builder.CORE_SUBSETS] = checked[context_builder.CORE_SUBSETS]\n')
replace(T,'        if sources[0].startswith(("safe-box-wheels/", "sbox-bootstrap/")):\n','        if sources[0].startswith(("safe-box-wheels/", "sbox-bootstrap/")) or sources == [\n            "core-builder-subsets.json"\n        ]:\n')
replace(T,'        "sbox-bootstrap/source.json",\n    ]\n','        "sbox-bootstrap/source.json",\n        "core-builder-subsets.json",\n    ]\n')
replace(T,'    baked["/opt/sbox-bootstrap/source.json"] = SOURCE\n','    baked["/opt/sbox-bootstrap/source.json"] = SOURCE\n    baked["/opt/sbox-bootstrap/core-builder-subsets.json"] = SOURCE\n')
replace(T,'@pytest.mark.parametrize("mutation", ["none", "missing_bootstrap", "unmeasured_copy"])\n','@pytest.mark.parametrize(\n    "mutation", ["none", "missing_bootstrap", "missing_core_subsets", "unmeasured_copy"]\n)\n')
replace(T,'    """Actual Docker producer, synthetic public file DATA; no wheel/build acceptance."""','    """Actual Docker producer, all eight public artifact DATA; no wheel/build acceptance."""')
replace(T,'        "safe-box-wheels/safebox.lock": b"public lock fixture",\n','        "safe-box-wheels/safebox.lock": b"public lock fixture",\n        "core-builder-subsets.json": b"public generated subset fixture",\n')
replace(T,'    elif mutation == "unmeasured_copy":\n','    elif mutation == "missing_core_subsets":\n        del files["core-builder-subsets.json"]\n    elif mutation == "unmeasured_copy":\n')
replace(T,'        "/opt/wheels/safebox.lock": checks.digest(artifacts["safe-box-wheels/safebox.lock"]),\n','        "/opt/wheels/safebox.lock": checks.digest(artifacts["safe-box-wheels/safebox.lock"]),\n        "/opt/sbox-bootstrap/core-builder-subsets.json": checks.digest(\n            artifacts["core-builder-subsets.json"]\n        ),\n')
def constants(text):
    tree=ast.parse(text); result={}
    for n in tree.body:
        if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {'SOURCE_FILES','BAKED_FILES'}:result[n.target.id]=ast.literal_eval(n.value)
    return result
before=constants(old[S]);after=constants(new[S]);assert after['SOURCE_FILES'][:-1]==before['SOURCE_FILES'] and after['SOURCE_FILES'][-1]=='deploy/router/safebox_state.py';assert all(after['BAKED_FILES'][k]==v for k,v in before['BAKED_FILES'].items())
docker=(W/'deploy/router/Dockerfile').read_bytes();source_data={name.removeprefix('deploy/router/'):b'public source DATA' for name in after['SOURCE_FILES']};source_data.update({'Dockerfile':docker,'sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl':b'public bootstrap DATA','sbox-bootstrap/source.json':b'public census DATA','safe-box-wheels/safebox.lock':b'public lock DATA','core-builder-subsets.json':b'public generated subset DATA',**{f'safe-box-wheels/public_{i}.whl':bytes([i]) for i in range(4)}})
class Refused(ValueError):pass
def probe(text,data):
    tree=ast.parse(text);fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_context_baked');env={'Mapping':dict,'BAKED_FILES':constants(text)['BAKED_FILES'],'context_builder':SimpleNamespace(SAFEBOX_REQUIREMENTS=tuple(range(4)),CORE_SUBSETS='core-builder-subsets.json'),'Path':Path,'WHEEL_NAME':'trader_safebox_bootstrap-0-py3-none-any.whl','ControlError':Refused,'shlex':shlex,'re':__import__('re'),'digest':lambda b:hashlib.sha256(b).hexdigest()};exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),S,'exec'),env);return env['_context_baked'](data)
try:probe(old[S],source_data)
except Refused as exc:assert str(exc)=='CONTEXT_COPY_SCOPE'
else:raise AssertionError('old union must refuse')
accepted=probe(new[S],source_data);assert accepted['/opt/sbox-bootstrap/core-builder-subsets.json']==hashlib.sha256(source_data['core-builder-subsets.json']).hexdigest()
for leaf in ['core-builder-subsets.json','sbox-bootstrap/source.json','safebox_state.py']:
    damaged=dict(source_data);del damaged[leaf]
    try:probe(new[S],damaged)
    except Refused as exc:assert str(exc)=='CONTEXT_COPY_SCOPE'
    else:raise AssertionError(leaf)
proof={'grade':'HOST_EXACT_ORIGINAL_COPY_FUNCTION_ON_DECLARED_PUBLIC_DATA_NOT_IMAGE_BUILD_OR_NATIVE','source_parent136':'ca92efbe1a07511ab1fde8a491534d5e72c6840b','ordinary_dependency142':'42d81c91d9976ee83c3349ee8a9e50305a681f0d','measured_original':'Original3nativeunionfailures; exact committed Dockerfile has safebox_state.py and generated CORE_SUBSETS omitted from136 source/COPY/report scopes. Actual context_builder context_files already recomputes exact generated artifact against held source before byte equality.','host_old':'CONTEXT_COPY_SCOPE','host_new':'Exact source+8 artifact copies accepted; missing source/bootstrap/generated subset all specifically refused','legacy':'Original entire SOURCE_FILES tuple retained as exact prefix, thus historical V1 first13 unchanged. All prior BAKED mappings unchanged. Closed parser/flags/duplicate/missing/unmeasured-copy oracles intact.','source_sha256':{f:hashlib.sha256(new[f].encode()).hexdigest() for f in files},'native':'UNRUN','image':'NOT_BUILT_NOT_DEPLOYED'}
(Q/'EXACT_COPY_SOURCE_CAUSE_AND_REMEDY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
for f,text in new.items():
    assert (W/f).read_text(encoding='utf-8') in {old[f],text}
    (W/f).write_text(text,encoding='utf-8',newline='\n')
lesson='  (48) When generated IMAGE inputs change, update the exact source, COPY and report provenance censuses\n  together. Keep generated artifacts bound to their original source producer, preserve legacy field order,\n  and test missing or substituted new leaves; never solve drift with a broad COPY allowlist or omitted hashes.\n'
ap=R/'AGENTS.md';canon_a=ap.read_text(encoding='utf-8');assert '  (48)' not in canon_a;assert canon_a.count('\n- Live coordination')>=1;adopt=canon_a.replace('\n- Live coordination','\n'+lesson+'- Live coordination',1);(W/'AGENTS.md').write_text(adopt,encoding='utf-8',newline='\n')
(Q/'RULE_MARKER_PREPARATION_REFUSAL.json').write_text(json.dumps({'grade':'PREPARATION_ASSERTION_AFTER_SOURCE_DATA_PROOF_BEFORE_RULE_OR_COMMIT','cause':'Current canonical AGENTS already has two Live coordination paragraphs; unique marker assumption refused. Preserve both existing paragraphs, insert new lesson before FIRST. Source staged merge and original conflict stages retained; no runtime or readiness claim.'},indent=2)+'\n',encoding='utf-8')
(Q/'LESSON48_EXACT.txt').write_text(lesson,encoding='utf-8')
env=dict(os.environ);env['MYPYPATH']=str(W/'src');checks=[]
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*files]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*files]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',*files])]:
    r=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8');(Q/f'CURRENT_{name.upper()}.log').write_text(r.stdout+r.stderr,encoding='utf-8');checks.append({'tool':name,'exit':r.returncode});assert r.returncode==0,(name,r.stdout,r.stderr)
canon=(R/'docs/HANDOFF.md').read_bytes();(Q/'CURRENT_CANONICAL_HANDOFF_ADOPTED.bin').write_bytes(canon);hf=canon.decode('utf-8').replace('\r\n','\n');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');marker='## Now (current entries only)\n\n';assert hf.count(marker)==1
hf=hf.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT: Root SAME136 ordinary142dependency42d81 union resolvedONLY HANDOFF conflict; allstage1/2/3/originalbytes archived, latestcanonical currentboard adopted while obsoletebranch currentrows superseded, originalhistoryretained. Exact sourceidentity adds safebox_state onlyatEND soV1first13 unchanged; generatedCORE_SUBSETS boundoriginal contextproducer +exactCOPY/report/bakedhashscope, now8artifacts. ActualoldfunctionHOSTDATArefused, newfunctionexactclosurePASS and3missing-source/bootstrap/subset refuse; NOTnative/imagebuild. CurrenttwoRuff/format/mypyGREEN, newmissing_subset control; alloriginalfixture goals preserved, Rule48samefix. Native/fulltrain/review OPEN, no mergeACK.\n',1)
lines=hf.splitlines();at=next(i for i,x in enumerate(lines) if x.startswith('| TRAIN7 PR136 container context union repair |'));lines[at]='| TRAIN7 PR136 container context union repair | Root01a187fc personally / win-naji / SAME136 | Ordinary14242d81 dependency integrated; allproduct files merged without conflicts, HFOld/current/stages archived/currentcanonical board preserved. Actual3nativeunion causes repaired exactSOURCE/COPY/report/core-subsets identity; legacyV1first13 exact, originalstrictrefusals +newmissing_subset. HostexactAST DATA oldrefused/newclosed census/missing3refused, Ruff/format/mypy2GREEN. Native/currentPG/fulltrain/review OPEN; no image build/deploy or broadallowlist. |';hf='\n'.join(lines)+'\n';(W/'docs/HANDOFF.md').write_text(hf,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md','AGENTS.md',*files],['git','commit','-m','merge: integrate current image dependency and close exact context provenance census'],['git','push','origin','codex/p6-image-input-identity']]:subprocess.run(command,cwd=W,check=True)
proof['head']=git('rev-parse','HEAD');proof['checks']=checks;(Q/'SOURCE_COMMIT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({'head':proof['head'],'checks':checks,'native':'UNRUN'}))
