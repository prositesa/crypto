from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration'
test=tree/'tests/safebox/test_guard_rules.py';text=test.read_text(encoding='utf-8')
prefix='from decimal import Inexact, localcontext\nfrom trader_safebox.guard.money import exact_decimal\n'
assert text.startswith(prefix);text=text[len(prefix):]
assert text.count('from decimal import Decimal\n')==1
text=text.replace('from decimal import Decimal\n','from decimal import Decimal, Inexact, localcontext\n',1)
assert text.count('from trader_safebox.guard.money import GuardInputError, Side, up\n')==1
text=text.replace('from trader_safebox.guard.money import GuardInputError, Side, up\n','from trader_safebox.guard.money import GuardInputError, Side, exact_decimal, up\n',1)
test.write_text(text,encoding='utf-8',newline='\n')
paths=['src/trader_safebox/guard/'+x+'.py' for x in ['money','accounting','cover','rules']]+['tests/safebox/test_guard_rules.py']
python=str(root/'.venv/Scripts/python.exe')
commands=[['-m','ruff','check','--fix',*paths],['-m','ruff','format',*paths]]
for args in commands:
    result=subprocess.run([python,'-I',*args],cwd=tree)
    if result.returncode: raise SystemExit(result.returncode)
subprocess.run(['C:/Python314/python.exe','-I',str(root/'.cache/continuation-20261024/refresh_guard_test_manifest.py')],cwd=root,check=True)
# Format can change the producer bytes: refresh only these four existing manifest rows.
import hashlib
import tomllib
manifest=tree/'src/trader_safebox/data/MANIFEST.toml';text=manifest.read_text(encoding='utf-8');rows=tomllib.loads(text)['file']
for name in paths[:4]:
    old=next(row['sha256'] for row in rows if row['path']==name);new=hashlib.sha256((tree/name).read_bytes()).hexdigest()
    needle=f'path = "{name}"\nkind = "FILE"\nsha256 = "{old}"';assert text.count(needle)==1
    text=text.replace(needle,f'path = "{name}"\nkind = "FILE"\nsha256 = "{new}"',1)
manifest.write_text(text,encoding='utf-8',newline='\n')
raise SystemExit(subprocess.call([python,'-I','-m','mypy','--strict',*paths],cwd=tree))
