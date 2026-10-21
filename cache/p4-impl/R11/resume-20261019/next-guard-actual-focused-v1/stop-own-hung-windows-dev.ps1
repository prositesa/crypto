$ErrorActionPreference = 'Stop'
$guardExpected = [IO.Path]::GetFullPath('C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe')
$guardProcesses = @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains('-I -m pytest -q tests/unit/risk/test_paper_guard_source.py') -and $_.CommandLine.Contains('tests/unit/risk/test_paper_config_source.py') -and $_.CommandLine.Contains('tests/safebox/test_wire_codec.py') })
if ($guardProcesses.Count -ne 1) { throw 'Expected exactly one own guard pytest process' }
$guardProcess = $guardProcesses[0]
if ([IO.Path]::GetFullPath($guardProcess.ExecutablePath) -ine $guardExpected) { throw 'Unexpected interpreter path' }
$guardPid = $guardProcess.ProcessId
Stop-Process -Id $guardPid -Force -ErrorAction Stop
[pscustomobject]@{ processId=$guardPid; executablePath=$guardExpected; reason='Own Windows development pytest hung after eight progress dots; Linux production verification retained separately'; stopped=$true } | ConvertTo-Json -Compress
