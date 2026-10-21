"""Stop the verified launcher/child pair of this own stalled pytest run."""
import json
from pathlib import Path
import subprocess
HERE=Path(__file__).resolve().parent
code=r'''
$ErrorActionPreference = 'Stop'
$guardProcesses = @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains('pytest') -and $_.CommandLine.Contains('test_paper_guard_source.py') -and $_.CommandLine.Contains('test_paper_config_source.py') -and $_.CommandLine.Contains('test_wire_codec.py') })
if ($guardProcesses.Count -ne 2) { throw 'Own pytest pair changed; refusing stop' }
$guardLauncher = @($guardProcesses | Where-Object { $_.ProcessId -eq 17236 -and [IO.Path]::GetFullPath($_.ExecutablePath) -ieq 'C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe' })
$guardChild = @($guardProcesses | Where-Object { $_.ProcessId -eq 15232 -and $_.ParentProcessId -eq 17236 -and [IO.Path]::GetFullPath($_.ExecutablePath) -ieq 'C:\Python314\python.exe' })
if ($guardLauncher.Count -ne 1 -or $guardChild.Count -ne 1) { throw 'Own paths/parent chain changed; refusing stop' }
Stop-Process -Id 15232 -Force -ErrorAction Stop
if (Get-Process -Id 17236 -ErrorAction SilentlyContinue) { Stop-Process -Id 17236 -Force -ErrorAction Stop }
[pscustomobject]@{ stoppedChild=15232; stoppedLauncher=17236; scope='Own Windows-development pytest only'; productRuntimeChanged=$false } | ConvertTo-Json -Compress
'''
result=subprocess.run(['powershell.exe','-NoProfile','-Command',code],capture_output=True,timeout=30,check=False)
row={'exit':result.returncode,'stdout':result.stdout.decode(errors='replace'),'stderr':result.stderr.decode(errors='replace')}
with (HERE/'own-windows-pair-stop-result.json').open('x',encoding='utf-8') as stream:
 json.dump(row,stream,indent=2);stream.write('\n')
print(json.dumps(row))
raise SystemExit(result.returncode)
