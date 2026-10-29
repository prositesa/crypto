param([Parameter(ValueFromRemainingArguments=$true)][string[]]$Rest)
$R = "C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_2d4b76c0-7a4-30"
$env:PYTHONPATH = "$R\src;$R;C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache\claude-85437152\mut\P4-23\shim"
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:TMP = "C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p7-p10/pt/P78-3/tmp"
$env:TEMP = $env:TMP
Push-Location $R
& C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp=C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p7-p10/pt/P78-3/run @Rest
$code = $LASTEXITCODE
Pop-Location
exit $code
