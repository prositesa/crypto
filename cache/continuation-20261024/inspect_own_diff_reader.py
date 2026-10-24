from pathlib import Path
import subprocess
root = Path('C:/Users/NSDAA/CRYPTO')
result = subprocess.run(['C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(root/'.cache/continuation-20261024/inspect_own_diff_reader.ps1')], cwd=root, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
print(result.stdout)
print(result.stderr)
raise SystemExit(result.returncode)
