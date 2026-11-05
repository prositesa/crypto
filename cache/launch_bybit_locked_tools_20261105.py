import ast,json,subprocess,sys
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO');original=(root/'.cache/continuation-20261024/run_pinned_gate.py').read_text(encoding='utf-8')
old="assert mode in {'gate', 'arm64'}";assert original.count(old)==1
text=original.replace(old,"assert mode == 'tool'")
old="command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), mode, '--label', label]";assert text.count(old)==1
text=text.replace(old,"command = [sys.executable, '-I', str(source / 'scripts/linux_gate.py'), 'tool', 'all', '--label', label]")
ast.parse(text);runner=root/'.cache/continuation-20261024/run_pinned_tools.py';runner.write_bytes(text.encode('utf-8'))
packet=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104'
(packet/'locked-tool-launch-preflight-failures.json').write_bytes(json.dumps({'host_ruff':'C:/Python314/python.exe -m ruff unavailable; no source diagnostic','first_builder':'PowerShell quoting rejected Python command before runner creation','dependent_invocation':'runner did not exist; no Docker started/no source changed','correction':'checked Python-file builder; existing linux_gate.py tool all in pinned locked Linux image','readiness':False},indent=2).encode('utf-8'))
subprocess.run([sys.executable,'-I',str(runner),str(root/'.cache/continuation-20261024/linux-archives/P5-BYBIT-MARGIN-ACTUAL-57b'),'tool','P5-BYBIT-MARGIN-LOCKED-TOOLS-57b'],cwd=root,check=True)
