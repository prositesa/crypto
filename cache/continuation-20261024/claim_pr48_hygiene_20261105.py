from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
cache=ROOT/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/known-hygiene-7ac'
diag=cache/'DIAGNOSTIC_PRECLAIM.json'
assert hashlib.sha256(diag.read_bytes()).hexdigest()=='2a7fe707ecae6f6ae53bcc0b18bc2cb2646431a1121d4050db9b65690c5a1082'
pins={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ('.cache/brain-design/PLAN.md','.cache/si-design/PLAN.md','docs/spec/RULES-PRECEDENCE.md')}
assert pins['.cache/brain-design/PLAN.md']=='c588a63edf99ea01bb27a813451f146785e800fd7e0fbd63a33059612b22cbdc'
assert pins['.cache/si-design/PLAN.md']=='7298b6ecc32f4abc5b5f92438d3ed884bdc7083eec78ad4e242e830184e27d5d'
assert pins['docs/spec/RULES-PRECEDENCE.md']=='ebf5124fe6c341c28a9df99a0bc61149d7ff9dc16a6e804531ca6e9ff2f074fe'
(cache/'ROOT_PREFLIGHT.json').write_text(json.dumps({'effective':pins,'goal':'Refresh current reviewed FILE digests and exact file inventory only; no PIN/INVARIANT/dependency/policy change','lease':['src/trader_safebox/data/MANIFEST.toml','tests/unit/deploy/test_container_checks.py'],'original_actual_native':'UNRUN: current source mismatch statically measured, prior reviewer receipt absent','native_plan':'old exact3 first; then changed3 plus whole container_checks on same current source','separate_open_debt':'Existing SOURCE_FILES/BAKED_FILES incomplete relative to later Dockerfile inputs and wheel/alias destinations; literal13 remedy is not complete image binding and cannot authorize deployment.'},indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'))
checked=api['checked']
claim=('**P6 PR48 frozen inventory/count hygiene CLAIM (Root01a187fc / win-naji):** BEFORE source edits precise diagnostic2a7fe707 / ROOT_PREFLIGHT effective Brainc588/SI7298/precedenceebf512; '
 'Root solely owns src/trader_safebox/data/MANIFEST.toml plus tests/unit/deploy/test_container_checks.py in SAME PR48. '
 'Current static exact roots289 vs291: four stale FILE digests (server/test_server_output/helper_client/test_execution), two missing FILE tests backend_profile_held/cancel_send_completion. '
 'Only those four FILE values and two FILE rows; no PIN/INVARIANT/dependency/frozen-contract/source-policy edits or dropped inventory. '
 'Current SOURCE_FILES has exactly13 real pinned build inputs, old test literal10 stale; only10to13 and retain all source/artifact negatives. '
 'First actual native exact3 old selectors required; reviewer failedScopes empty is NOT native receipt. Root serializes manifest/image against LOGOUT authors, no concurrent source adoption. '
 'SEPARATE complete image-binding debt: later Dockerfile sources/wheels/aliases omitted by SOURCE_FILES/BAKED_FILES remain OPEN; this bounded count/inventory correction cannot qualify image/deploy/fullphase. '
 'Independent integrated review/current authoritative acceptance still required; native source/cleanup identity held, no unchanged GREEN replay.')
for work in (ROOT/'.claude/worktrees/p6-attestd-runkinds',ROOT):
    assert not checked(work,'git','status','--porcelain')
    p=work/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines()
    at=next(i for i,l in enumerate(lines) if l.startswith('## Now'))
    lines[at+2:at+2]=['- '+claim,'']
    at=next(i for i,l in enumerate(lines) if l.startswith('| P6 integrated high-priority fixture regressions |'))
    lines.insert(at,'| P6 PR48 frozen inventory/count hygiene | Root01a187fc / win-naji | Exact two-file claim in Now; static291 files vs289 rows and strict13inputs vs stale10. Native old3 UNRUN first, FILE-only deterministic remedy after actualfailure; complete image binding separately OPEN. |')
    at=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
    lines[at+2:at+2]=['- ROOT حُجز تحديث بصمات الملفات وجرد الحاوية في ملفين فقط. سأثبت الإخفاق الحالي أولًا؛ هذا النطاق لا يغلق فحوص الصورة أو يسمح بالنشر وحده.','']
    p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
    assert checked(work,'git','diff','--name-only')=='docs/HANDOFF.md'
    subprocess.run(['git','diff','--check'],cwd=work,check=True)
    subprocess.run(['git','add','docs/HANDOFF.md'],cwd=work,check=True)
    subprocess.run(['git','commit','-m','docs: claim exact PR48 inventory and container count correction'],cwd=work,check=True)
    branch=checked(work,'git','branch','--show-current')
    subprocess.run(['git','push','origin',branch],cwd=work,check=True)
    head=checked(work,'git','rev-parse','HEAD')
    assert checked(work,'git','ls-remote','origin','refs/heads/'+branch).split()[0]==head
    print(branch,head,flush=True)
