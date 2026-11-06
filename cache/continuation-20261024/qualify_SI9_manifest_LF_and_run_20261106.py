from pathlib import Path
import hashlib
import json
import runpy
import subprocess
import sys
import tomllib
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/existing-ledger-startup'
T=R/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/si9-root-only-candidate-v2'
F=R/'.cache/continuation-20261024/linux-archives/P6-SI9-ROOT-V2-FIRST-20261106'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
head='30c3694ecd5ebd8097d706b8b1d81713186c4ac2';assert api['checked'](W,'git','rev-parse','HEAD')==head
name='src/trader_safebox/data/MANIFEST.toml';raw=(W/name).read_bytes();blob=subprocess.check_output(['git','show',head+':'+name],cwd=W)
assert sha(raw)=='354da606d893a98be7af19f14871bc13b8d80399c1f9d9b82038480e5bb1458c'
assert sha(blob)=='467399d62cafb97ef7656adff52b1df6825172217fc394683f7acaf1c6a0ad59'
assert raw.replace(b'\r\n',b'\n')==blob and tomllib.loads(raw.decode('utf-8'))==tomllib.loads(blob.decode('utf-8'))
m=json.loads((F/'manifest.json').read_text(encoding='utf-8'))
mismatches=[n for n,pin in m['files'].items() if sha((W/n).read_bytes())!=pin];assert mismatches==[name]
(T/'ACTUAL_MF_CRLF_BEFORE_NORMALIZATION.bin').write_bytes(raw)
proof={'failed_preflight':'run_existing_tree_router.assertcheck beforelogcreation/native dispatch','native_tests_started':False,'only_mismatch':mismatches,'raw_candidate_sha256':sha(raw),'committed_LF_sha256':sha(blob),'byte_inverse_CRLF_only':True,'TOML_all_rows_fields_equal':True,'semantic_source_unchanged':True,'no_guard_relaxation':True}
(T/'ACTUAL_MF_GIT_LF_QUALIFICATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert (W/name).read_bytes()==raw;(W/name).write_bytes(blob)
subprocess.run(['git','add',name],cwd=W,check=True)
assert api['checked'](W,'git','diff','--cached','--name-only')==''
assert not api['checked'](W,'git','status','--porcelain')
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 SafeBox production bootstrap preflight CURRENT';state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
state=state.replace('MF354da606','MF Git467399d6 (raw candidate354da606 retained)')
state+=' FIRST dispatch36 preflight STOPPED before native/log creation because only MF physical CRLF differed from canonical Git LF. Exact raw354→Git467 byte inverse and TOML all233 rows/fields equality proven; original bytes/cache/source archive b62 preserved. Only our MF working bytes restored to committed LF, no code delta/guard waiver; index refreshed identical blob. Current docs-successor now refrozen for FIRST actual36 native; no test replay or previous native failure relabel.'
repls=[(prefix,prefix+' (Root01a187fc / UID source / win-naji; PR106DRAFT):** '+state),
 ('| P6 SI9 root-only unrestored startup producer |','| P6 SI9 root-only unrestored startup producer | Root01a187fc / UID source / win-naji; PR106DRAFT | '+state+' |')]
summary='- ROOT أوقف فحص هوية المصدر إرسال اختبارات SI9 قبل بدئها: ملف MANIFEST وحده كان بنهايات أسطر مختلفة عن Git. حُفظت نسخته الأصلية وثبت تطابق محتواه، وصُححت نسخة العمل إلى البايتات الملتزمة دون تغيير منطق أو تخفيف الفحص. يبدأ الآن أول تشغيل فعلي للحالات الـ٣٦.'
branch=api['update'](W,head,'docs: qualify canonical manifest line endings before first root-only native run',repls,summary,cleanup_root_summaries=True)
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: preserve blocked preflight and exact manifest normalization proof',repls,summary,cleanup_root_summaries=True)
label='P6-SI9-ROOT-V2-LF-FIRST-20261106';A=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(W),label],cwd=R,check=True)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(W),str(A),'P6-SI9-ROOT-V2-FIRST36-ARM','tests/safebox/test_unrestored_root_runtime.py'],cwd=R,check=True)
