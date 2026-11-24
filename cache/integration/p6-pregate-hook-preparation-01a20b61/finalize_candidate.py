"""Package reviewed-module inputs and actual CACHE hook/control evidence."""
from pathlib import Path
import ast,difflib,hashlib,json,os,subprocess,zipfile
O=Path(__file__).resolve().parent
LIVE=Path('C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py')
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
b=(O/'pregate-before.py').read_bytes();a=(O/'pregate.py').read_bytes();m=(O/'strict_projection_guard.py').read_bytes()
assert LIVE.read_bytes()==b
assert sha(b)=='e6e5fadc11c6a72a6a7b4fca14ec96363eb727267b67009c53a0a6696d384628'
assert sha(m)=='88a43925104dd7a1b6b1494a8f3afded66164623f836db9a13348ab82a6a6210'
for p in ('pregate.py','strict_projection_guard.py','check_hook_controls.py','check_existing_c13.py','module-selftest.py'):
    ast.parse((O/p).read_bytes())
hook=json.loads((O/'HOOK-CONTROLS.json').read_bytes());c13=json.loads((O/'C13/ACTUAL-TOOL-CONTROLS.json').read_bytes());module=json.loads((O/'selftest-result.json').read_bytes())
assert hook['count']==27 and len(c13['cases'])==13 and module['control_count']==63
patch='diff --git a/pregate.py b/pregate.py\nindex '+blob(b)+'..'+blob(a)+' 100644\n'+''.join(difflib.unified_diff(b.decode().splitlines(True),a.decode().splitlines(True),fromfile='a/pregate.py',tofile='b/pregate.py'))
patch+='diff --git a/strict_projection_guard.py b/strict_projection_guard.py\nnew file mode 100644\nindex '+'0'*40+'..'+blob(m)+'\n--- /dev/null\n+++ b/strict_projection_guard.py\n@@ -0,0 +1,'+str(len(m.splitlines()))+' @@\n'+''.join('+'+line for line in m.decode().splitlines(True))
full=O/'INTEGRATION.full-index.patch'
if full.exists():assert full.read_bytes()==patch.encode()
else:full.write_bytes(patch.encode())
prior=O/'apply-check'
if prior.exists():
    refusal={'status':'CACHE_PATCH_BYTE_READBACK_REFUSED','cause':'Git invoked inside an ignored subdirectory of the repository skipped the relative patch paths despite exit0; byte readback caught the missing changes','shared_tool_writes':0,'original_stage_preserved':str(prior),'files':{p:{'original_candidate_sha256':sha((O/p).read_bytes()),'first_applied_exists':(prior/p).exists(),'first_applied_sha256':sha((prior/p).read_bytes()) if (prior/p).exists() else None} for p in ('pregate.py','strict_projection_guard.py')}}
    (O/'PATCH-FIRST-BYTE-REFUSAL.json').write_bytes((json.dumps(refusal,indent=2,sort_keys=True)+'\n').encode())
stage=O/'apply-check-lf-v2';stage.mkdir();(stage/'pregate.py').write_bytes(b)
patch_env={**os.environ,'GIT_CEILING_DIRECTORIES':str(O)}
outside=subprocess.run(['git','rev-parse','--show-toplevel'],cwd=stage,env=patch_env,capture_output=True,check=False)
assert outside.returncode==128, outside.stdout
done=subprocess.run(['git','-c','core.autocrlf=false','-c','core.eol=lf','apply','--no-index',str(full)],cwd=stage,env=patch_env,capture_output=True,check=False)
assert done.returncode==0,(done.stdout,done.stderr)
assert (stage/'pregate.py').read_bytes()==a and (stage/'strict_projection_guard.py').read_bytes()==m
receipt={'status':'CACHE_PATCH_APPLIED_EXACT_TWO_FILES','exit':done.returncode,'tool_sha256':sha(a),'module_sha256':sha(m),'stdout':done.stdout.decode(),'stderr':done.stderr.decode(),'actual_shared_tool_untouched':LIVE.read_bytes()==b,'static':{'ast_parse':True,'ruff_rules':'isolated E9,F','ruff_exit':0,'ruff_stdout':'All checks passed!','full_pregate_or_product_imports_tests':False}}
(O/'PATCH-AND-STATIC.json').write_bytes((json.dumps(receipt,indent=2,sort_keys=True)+'\n').encode())
readme='''# CACHE pre-gate projection hook

This package is preparation only. The actual shared pre-gate is unchanged at
e6e5fadc11c6a72a6a7b4fca14ec96363eb727267b67009c53a0a6696d384628.
Root P5 still holds the temporary whole-path lease; this packet neither returns
that custody nor authorizes concurrent edits. No full pre-gate or product test ran.

Candidate pregate.py binds exact reviewed strict_projection_guard.py88a439 once
per job into a registered ModuleType, so its dataclasses resolve correctly.
The guard receives only changed src/tests Python paths and the actual added-line
sets from the existing single global Git -U0 diff. Existing Step8 reuses those
sets, including quoted spaces and Git octal UTF8 paths. The original leg-A I/O
classification is unchanged. Committed blob bytes are cached once inside a job;
the protected-name check still happens before any cache lookup or physical read.
No new CLI skip flag or product/runtime authority check is introduced.

27 integration text/AST controls, all13 unchanged historical-pin policy controls
against actual Git-object inputs, and all63 existing module text controls pass.
The full existing5b AST, all preexisting functions outside main/_main_with_oracle,
and the original consumer314/history80573+8bcc policy are held. Ruff E9,F and parse
pass; the full-index patch was actually applied to an isolated CACHE stage and
both output files match exactly. These are CACHE candidate controls, not a report
that the actual shared installation or product cohort is qualified.

The first module selftest attempt omitted its unchanged sibling CLI file and
stopped before writing a result. MODULE-SELFTEST-FIRST-REFUSAL.json preserves it.
Copying exact reviewed CLIeeaa for its two textual diff controls fixed preparation;
no guard, product source or control expectation changed.

The first patch apply returned0 but skipped relative paths from the repository's
ignored CACHE subdirectory; readback caught unchanged/missing files. The original
stage and PATCH-FIRST-BYTE-REFUSAL.json are preserved. The second isolated stage
used an explicit Git discovery ceiling and LF options; both outputs match bytes.

Owner adoption must read the actual current shared tool again. If its bytes moved,
preserve this candidate and contextually adapt under the actual owner rather than
overwrite. Install the two candidate files only after that owner acts or explicitly
returns custody; review the actual installed tool with the SAME integrated reviewer.
The exact current clean product head still needs its normal full official pre-gate,
tool-selected affected Linux B and required A, native where required, and phase gates.
'''
(O/'README.md').write_bytes(readme.encode())
files={str(p.relative_to(O)).replace('\\','/'):p.read_bytes() for p in O.rglob('*') if p.is_file() and not any(x.startswith('apply-check') for x in p.parts) and '__pycache__' not in p.parts and p.suffix!='.pyc'}
manifest={'status':'CACHE_CANDIDATE_CONTROLS_GREEN_NOT_ADOPTED_NOT_SOURCE_REVIEWED','tool_before_sha256':sha(b),'tool_candidate_sha256':sha(a),'module_sha256':sha(m),'full_index_patch_sha256':sha(patch.encode()),'control_counts':{'hook_text_ast':27,'original_historical_policy':13,'original_module_text':63},'shared_tool_untouched':True,'full_pregate_product_runtime_tests_native_ssh':False,'actual_owner':'Root P5 temporary lease, no custody return inferred','same_integrated_actual_installed_review':'OPEN','files':{n:{'sha256':sha(v),'bytes':len(v)} for n,v in sorted(files.items())}}
data=(json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode();(O/'DELIVERY.json').write_bytes(data);files['DELIVERY.json']=data
with zipfile.ZipFile(O/'CANDIDATE-DELIVERY.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
    for n,v in sorted(files.items()):z.writestr(n,v)
with zipfile.ZipFile(O/'CANDIDATE-DELIVERY.zip') as z:
    assert z.testzip() is None and set(z.namelist())==set(files) and all(z.read(n)==v for n,v in files.items())
archive={'path':str(O/'CANDIDATE-DELIVERY.zip'),'sha256':sha((O/'CANDIDATE-DELIVERY.zip').read_bytes()),'crc_byte_members':len(files),'delivery_sha256':sha(data)}
(O/'ARCHIVE.json').write_bytes((json.dumps(archive,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps(archive))
