from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p6-sbox-role-bootstrap'; p=WORK/'deploy/router/.dockerignore'; assert p.is_file()
r={'status':'SEVENTH_EXACT_FILE_SUPPLEMENTAL_CLAIM_BEFORE_EDIT','owner':'E11 author / Root reviewer / win-naji','file':'deploy/router/.dockerignore','original_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'same_goal':'Actual buildable installed registry/Role IMAGE context on existing PR131; original six-file contract remains','finding':'Deny-all Docker context currently omits the generated registry metadata leaf and existing fixed SafeBox bootstrap wheel/source.json COPY inputs. Dockerfile COPY alone cannot make the actual context buildable.','scope':'Only exact fixed generated core-builder-subsets.json and actual existing bootstrap parent directory + exact bootstrap wheel/source.json leaves. Preserve deny-all and all original allows; no broad source/secret/cache/profile wildcard, credentials or unrelated path. No payload rebuild or native acceptance by claim.','checks':'Actual source/context/COPY reachability, fixed Dockerignore inclusion/exclusion controls, exact retained payload/lock/census/source checks and final required real image build/native gates remain. Claim on source branch before edits.','phase_accepted':False}
out=Q/'INSTALLED_REGISTRY_DOCKERIGNORE_SUPPLEMENTAL_CLAIM.json'; assert not out.exists(); out.write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
lines=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines(); changes=[]
for prefix in ('- **P6 actual sbox role bootstrap CURRENT','| P6 actual sbox role bootstrap |'):
    old=next(l for l in lines if l.startswith(prefix))
    suffix=' SEVENTH EXACT SOURCE CLAIM BEFORE EDIT: E11 additionally owns deploy/router/.dockerignore, original SHA'+r['original_sha256'][:12]+', to admit ONLY the fixed generated registry leaf and existing exact bootstrap wheel/source.json COPY inputs/parents. Preserve deny-all and every original allowance; no broad source/cache/secret wildcard. Actual current producer code statics are bounded GREEN but process/file/image controls remain unrun. See INSTALLED_REGISTRY_DOCKERIGNORE_SUPPLEMENTAL_CLAIM.json; record branch claim before source.'
    changes.append((prefix,old[:-2]+suffix+' |' if old.startswith('|') and old.endswith(' |') else old+suffix))
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
mod.update(ROOT,head,'docs: claim exact Docker context inclusion needed by installed metadata producer',changes,
 '- ROOT نجاح تشغيل الراوتر موثق في تقريره الأصلي. أُسند أيضًا تصحيح قائمة ملفات بناء الصورة، لأن بياناتها الجديدة وملفات bootstrap يجب أن تدخل فعليًا في البناء؛ فحص الصورة النهائي ما زال مطلوبًا.',True)
