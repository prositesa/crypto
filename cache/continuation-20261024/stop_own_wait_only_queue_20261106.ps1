$ErrorActionPreference = 'Stop'
$archive = 'C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P6-ARCH-REPAIR-CURRENT-20261106'
if (Test-Path -LiteralPath ($archive + '/P6-ARCH-FAILED2-AND-AFFECTED-ARM.log')) { throw 'Official run already launched; do not stop.' }
$all = @(Get-CimInstance Win32_Process)
$owned = @($all | Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -match ' -I -X utf8 .cache/continuation-20261024/queue_architecture_repair_scope_20261106.py$' })
if ($owned.Count -ne 1) { throw 'Expected exactly one original owned wait queue.' }
$queuePid = $owned[0].ProcessId
$children = @($all | Where-Object { $_.ParentProcessId -eq $queuePid })
if ($children.Count -ne 0) { throw 'Queue has a child; wait rather than interrupt.' }
if (Test-Path -LiteralPath ($archive + '/P6-ARCH-FAILED2-AND-AFFECTED-ARM.log')) { throw 'Official run already launched.' }
$record = @{ status='CANCEL_OWN_WAIT_ONLY_NO_NATIVE_LAUNCHED'; pid=$queuePid; command=$owned[0].CommandLine; child_count=0; reason='Move unchanged official test to claimed immutable Git review copy so source integration can continue'; evidence_preserved=$true }
$dest = $archive + '/ORIGINAL_WAIT_QUEUE_STOP.json'
if (Test-Path -LiteralPath $dest) { throw 'Preserve previous evidence.' }
$record | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $dest -Encoding utf8
Stop-Process -Id $queuePid -ErrorAction Stop
if (Test-Path -LiteralPath ($archive + '/P6-ARCH-FAILED2-AND-AFFECTED-ARM.log')) { throw 'Unexpected launch race; inspect before further action.' }
$record | ConvertTo-Json -Depth 3
