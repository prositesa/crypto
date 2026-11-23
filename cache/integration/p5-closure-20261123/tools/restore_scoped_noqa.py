"""Restore original suppressions removed by RUF100 under an incomplete selected rule set."""
import ast
from pathlib import Path
import subprocess
import sys
ruff='C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
for name in sys.argv[1:]:
    old=subprocess.run(['git','show',f'HEAD:{name}'],capture_output=True,text=True,encoding='utf-8',check=True).stdout
    comments={}
    for line in old.splitlines():
        if '# noqa:' in line:
            code,comment=line.split('# noqa:',1)
            comments.setdefault(code.rstrip(),set()).add('  # noqa:'+comment)
    path=Path(name)
    lines=path.read_text(encoding='utf-8').splitlines(keepends=True)
    restored=0
    for i,line in enumerate(lines):
        code=line.rstrip('\r\n')
        if code in comments and len(comments[code])==1:
            lines[i]=code+next(iter(comments[code]))+'\n'
            restored+=1
    text=''.join(lines)
    ast.parse(text)
    # Evaluate unused suppressions only with the entire configured rule set enabled.
    result=subprocess.run([ruff,'check','--no-cache','--fix','--stdin-filename',name,'-'],input=text,capture_output=True,text=True,encoding='utf-8')
    assert result.returncode==0,result.stderr
    ast.parse(result.stdout)
    path.write_text(result.stdout,encoding='utf-8',newline='')
    print(name,'restored original relevant suppressions:',restored)
