from pathlib import Path
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/activation-build-web-source')
for file in ('static_build_check.py','check_build_mypy.py'):
    target=p/file;s=target.read_text(encoding='utf-8')
    assert "cwd='C:/Users/NSDAA/CRYPTO'" in s,file
    target.write_text(s.replace("cwd='C:/Users/NSDAA/CRYPTO'","cwd='C:/Users/NSDAA/CRYPTO/.cache/integration/p7-brain-cli-source-4177-20261124'"),encoding='utf-8',newline='\n')