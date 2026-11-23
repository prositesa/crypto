"""Apply only safe import/noqa fixes and canonical formatting through stdin, without product imports."""
import ast
from pathlib import Path
import subprocess
import sys

ruff='C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
for name in sys.argv[1:]:
    path=Path(name)
    text=path.read_text(encoding='utf-8')
    result=subprocess.run([ruff,'check','--no-cache','--select','F401,I','--fix','--stdin-filename',name,'-'],input=text,capture_output=True,text=True,encoding='utf-8')
    assert result.returncode==0,result.stderr
    text=result.stdout
    ast.parse(text)
    result=subprocess.run([ruff,'format','--no-cache','--stdin-filename',name,'-'],input=text,capture_output=True,text=True,encoding='utf-8',check=True)
    ast.parse(result.stdout)
    path.write_text(result.stdout,encoding='utf-8',newline='')
    print(name, 'safe import/noqa cleanup and formatting complete')
