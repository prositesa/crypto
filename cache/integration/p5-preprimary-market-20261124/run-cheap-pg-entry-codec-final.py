from pathlib import Path
import contextlib,hashlib,importlib.util,json,subprocess,sys
canon=Path('C:/Users/NSDAA/CRYPTO'); root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-preprimary-market-20261124'); out=canon/'.cache/integration/p5-preprimary-market-20261124'
path=canon/'_wf/claude-85437152/pregate.py'
spec=importlib.util.spec_from_file_location('actual_shared_preprimary_pregate',path); guard=importlib.util.module_from_spec(spec); spec.loader.exec_module(guard)
original=subprocess.run; rows=[]
def stdin_ruff(command,*args,**kwargs):
    if isinstance(command,list) and str(command[0]).lower()==str(canon/'.venv/Scripts/ruff.exe').lower():
        files=[str(value) for value in command[1:] if str(value).endswith('.py')]
        if not files: return original(command,*args,**kwargs)
        prefix=command[:-len(files)]; outputs=[]; errors=[]; code=0
        for index,file in enumerate(files):
            data=(root/file).read_bytes(); actual=[*prefix,'--stdin-filename',file,'-']
            binary_options={key:value for key,value in kwargs.items() if key not in ('text','encoding','errors','universal_newlines')}
            raw=original(actual,*args,input=data,**binary_options)
            result=subprocess.CompletedProcess(actual,raw.returncode,raw.stdout.decode('utf-8',errors='replace'),raw.stderr.decode('utf-8',errors='replace'))
            rows.append({'requested':command,'actual':actual,'path':file,'sha256':hashlib.sha256(data).hexdigest(),'exit':result.returncode})
            outputs.append(result.stdout);errors.append(result.stderr);code=code or result.returncode
        return subprocess.CompletedProcess(command,code,''.join(outputs),''.join(errors))
    return original(command,*args,**kwargs)
subprocess.run=stdin_ruff;sys.argv=[str(path),str(root),'--base','634681ee84171f5f25f93b18555f028cfca7c7cd']
code=0
try:
    with (out/'cheap-pg-entry-codec-final-stdout.txt').open('x',encoding='utf-8') as stdout,(out/'cheap-pg-entry-codec-final-stderr.txt').open('x',encoding='utf-8') as stderr,contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
        code=guard.main() or 0
except SystemExit as error: code=error.code
finally:
    subprocess.run=original
(out/'cheap-pg-entry-codec-final.json').write_text(json.dumps({'source':original(['git','rev-parse','HEAD'],cwd=root,capture_output=True,text=True,encoding='utf-8').stdout.strip(),'scope':'actual shared full cheap pre-gate; Ruff exact-file stdin transport only','tool_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'exit':code,'ruff_requests':rows},indent=2)+'\n',encoding='utf-8')
print((out/'cheap-pg-entry-codec-final-stdout.txt').read_text(encoding='utf-8'));print((out/'cheap-pg-entry-codec-final-stderr.txt').read_text(encoding='utf-8'));raise SystemExit(code)








