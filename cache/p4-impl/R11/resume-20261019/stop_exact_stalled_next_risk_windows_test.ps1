$ErrorActionPreference = 'Stop'
$receiptPath = Join-Path $PSScriptRoot 'next-risk-projection-windows-stall-stop-v1.json'
if (Test-Path -LiteralPath $receiptPath) { throw 'Exclusive receipt already exists' }
$testProcess = Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId = 16624'
if ($null -eq $testProcess -or $testProcess.ParentProcessId -ne 37824) { throw 'Owned process identity changed' }
if ($testProcess.CommandLine -notlike '*next-risk-projection-runtime-inputs-v1/windows-inputs.json*' -or $testProcess.CommandLine -notlike '*455564b4a0261ef85c9cfebf9f29cb8daf3cc8397510ea7ef4b50f5688c8d88d*') { throw 'Not the exact current test command' }
if ($testProcess.KernelModeTime -ne 19218750 -or $testProcess.UserModeTime -ne 32343750) { throw 'CPU changed; do not stop progressing test' }
$redirector = Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId = 37824'
$launcherProcess = Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId = 35692'
if ($redirector.ParentProcessId -ne 35692 -or $launcherProcess.CommandLine -notlike '*next-risk-projection-finite-config-v1.json windows*') { throw 'Owned parent chain changed' }
$proof = [ordered]@{ schema = 'owned-windows-test-stall-stop-v1'; at = [DateTime]::UtcNow.ToString('o'); processId = 16624; parentId = 37824; launcherId = 35692; creation = $testProcess.CreationDate; kernelModeTime = $testProcess.KernelModeTime; userModeTime = $testProcess.UserModeTime; commandLine = $testProcess.CommandLine; reason = 'Two prior independent read-only WMI snapshots had identical CPU totals over several minutes; no progress. Stop only exact owned pytest child, preserve original launcher for captured raw result and945 after check. Future retry uses normal elevated test context, not a pass relabel.'; stopped = $false }
Stop-Process -Id 16624 -Force
$proof.stopped = $true
$text = $proof | ConvertTo-Json -Depth 4
$writer = [System.IO.File]::Open($receiptPath,[System.IO.FileMode]::CreateNew,[System.IO.FileAccess]::Write)
try { $bytes = [System.Text.UTF8Encoding]::new($false).GetBytes($text + [Environment]::NewLine); $writer.Write($bytes,0,$bytes.Length) } finally { $writer.Dispose() }
Write-Output $text
