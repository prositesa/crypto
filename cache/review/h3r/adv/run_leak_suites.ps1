$ErrorActionPreference = 'Continue'
$work = 'C:/Users/NSDAA/CRYPTO/.cache/review/h3r/work'
$out = 'C:/Users/NSDAA/CRYPTO/.cache/review/h3r/out'
$py = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
Set-Location $work
$env:PYTHONPATH = "$work/src;$work"
$dirs = @('tests/contract/stream', 'tests/unit/marketdata', 'tests/integration/marketdata', 'tests/unit/ctl/test_market_loopback_hub.py')
# 1. -X dev (ResourceWarning on, asyncio debug), PYTHONUTF8 unset
$env:PYTHONUTF8 = $null
& $py -X dev -X tracemalloc=5 -m pytest @dirs -q -p no:cacheprovider --rootdir=. *> "$out/leak_xdev_utf8unset.txt"
"exit $LASTEXITCODE" | Add-Content "$out/leak_xdev_utf8unset.txt"
# 2. plain, PYTHONUTF8=1
$env:PYTHONUTF8 = '1'
& $py -m pytest @dirs -q -p no:cacheprovider --rootdir=. *> "$out/leak_plain_utf8one.txt"
"exit $LASTEXITCODE" | Add-Content "$out/leak_plain_utf8one.txt"
$env:PYTHONUTF8 = $null
$env:PYTHONPATH = $null
