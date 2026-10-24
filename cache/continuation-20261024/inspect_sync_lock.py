from pathlib import Path
import subprocess

lock = Path('C:/Users/NSDAA/CRYPTO/.git/sync-state/lock')
print({'exists': lock.exists(), 'contents': lock.read_text(encoding='utf-8') if lock.exists() else None})
result = subprocess.run(['powershell.exe', '-NoProfile', '-Command', 'Get-Process -Id 20380 -ErrorAction SilentlyContinue | Format-List Id,ProcessName,CPU,StartTime,Responding'], capture_output=True, text=True)
print(result.stdout)
print(result.stderr)
