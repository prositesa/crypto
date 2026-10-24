from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/kimi-p6-chatgpt'
out=root/'.cache/continuation-20261024/phase6-grok-continuation/spec-config'
out.mkdir(exist_ok=True)
paths=['src/trader_domain/brain_specs.py','src/trader/config/keys.py','tests/unit/brain/test_specs.py','tests/unit/brain/test_specs_grok.py','tests/unit/config/test_defaults.py','tests/unit/config/test_loader_fail_closed.py']
pins={p:hashlib.sha256((tree/p).read_bytes()).hexdigest() for p in paths}
commands=[['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check',*paths],['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check',*paths]]
results=[]
for i,cmd in enumerate(commands):
 done=subprocess.run(cmd,cwd=tree,text=True,encoding='utf-8',stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 (out/f'static-{i}.log').write_text(done.stdout,encoding='utf-8',newline='\n')
 results.append({'command':cmd,'exit':done.returncode,'log_sha256':hashlib.sha256((out/f'static-{i}.log').read_bytes()).hexdigest()})
 assert done.returncode==0,done.stdout
# The last mypy6 run passed after the dict-unpacking and annotation fixes. The only later
# source change split one long literal into adjacent literals: same parsed AST and type.
test_tree=ast.parse((tree/paths[3]).read_text(encoding='utf-8'))
assert any(isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=='GROK_DENYLIST' and ast.literal_eval(x.value)=='run_terminal_cmd,grep,read_file,search_replace,list_dir,web_search,web_fetch,todo_write,task,Agent' for x in test_tree.body)
assert all(hashlib.sha256((tree/p).read_bytes()).hexdigest()==sha for p,sha in pins.items())
receipt={'owner':'ROOT/Codex01a16a93/win-naji','files':pins,'static':results,'mypy6':'ACTUAL_TOOL_EXIT0_SUCCESS_6_FILES_AFTER_ANNOTATION_AND_DICT_FIX_BEFORE_EQUIVALENT_LITERAL_SPLIT','native':'NOT_RUN','phase_acceptance':False,'notes':['Grok enable true requires HUMAN row; default false preserved','Other pending adapters held; account readiness separate','argv labeled derived recommendation, not verbatim CAPTURED','Corpus and real B6 lockdown signal remain open; no tool visibility claim']}
(out/'source-ready.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps({'files':pins,'receipt_sha256':hashlib.sha256((out/'source-ready.json').read_bytes()).hexdigest(),'native':'NOT_RUN'}),flush=True)
