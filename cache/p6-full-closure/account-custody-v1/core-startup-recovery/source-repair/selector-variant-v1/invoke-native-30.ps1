$ErrorActionPreference = 'Stop'
$p6Variant = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/account-custody-v1/core-startup-recovery/source-repair/selector-variant-v1/frozen_native_ir15_selectors.py'
$p6Work = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9'
$p6Frozen = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/account-custody-v1/core-startup-recovery/source-repair/selector-variant-v1/native-repair-30'
$p6SelectorsPath = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/account-custody-v1/core-startup-recovery/source-repair/selector-variant-v1/selectors-30.json'
$p6Selectors = @(Get-Content -LiteralPath $p6SelectorsPath -Raw -Encoding UTF8 | ConvertFrom-Json)
if ($p6Selectors.Count -ne 18) { throw 'Unexpected selector argument count' }
# ROOT only: invoke after the intended source is committed and adopted.
# The original freezer records HEAD and excludes separately owned uncommitted WIP.
& C:/Python314/python.exe -I $p6Variant freeze $p6Work $p6Frozen
if ($LASTEXITCODE -ne 0) { throw 'P6 committed-source freeze failed' }
& C:/Python314/python.exe -I $p6Variant pytest $p6Frozen P6-IR15-TEMP-REPAIR30 B @p6Selectors
if ($LASTEXITCODE -ne 0) { throw 'P6 repair30 is RED or unqualified; preserve its original evidence' }
