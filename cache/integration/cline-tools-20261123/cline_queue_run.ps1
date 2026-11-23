# Start one queued run_with_receipt leg as soon as a watched Docker leg process exits
# (keeps at most 2 laptop slots for this owner, PARALLEL WORK LAW 5). Log only; no product code.
param(
    [int[]]$WaitPids,
    [string]$Label,
    [string]$Worktree,
    [string]$Mode,          # '--diagnostic' or '--delta-base=<sha>'
    [string]$PathsFile
)
$ErrorActionPreference = 'Stop'
$root = 'C:/Users/NSDAA/CRYPTO'
$log = "$root/.claude/worktrees/$Label.queue.log"
"queued $(Get-Date -Format o) waiting for any of: $($WaitPids -join ',')" | Out-File -Encoding utf8 $log
while ($true) {
    $alive = @($WaitPids | Where-Object { Get-Process -Id $_ -ErrorAction SilentlyContinue })
    if ($alive.Count -lt $WaitPids.Count) { break }
    Start-Sleep -Seconds 15
}
$paths = Get-Content -Encoding UTF8 $PathsFile | Where-Object { $_ }
$argList = @('-I', '_wf/claude-85437152/run_with_receipt.py', $Worktree, $Label, $Mode, 'pytest', '--leg', 'B', '--label', $Label, '--') + $paths
"starting $(Get-Date -Format o)" | Out-File -Encoding utf8 -Append $log
$p = Start-Process -FilePath 'C:/Python314/python.exe' -ArgumentList $argList -WorkingDirectory $root `
    -RedirectStandardOutput "$root/.claude/worktrees/$Label.out" -RedirectStandardError "$root/.claude/worktrees/$Label.err" `
    -WindowStyle Hidden -PassThru
"pid $($p.Id)" | Out-File -Encoding utf8 -Append $log
$p.WaitForExit()
"exited $(Get-Date -Format o) code $($p.ExitCode)" | Out-File -Encoding utf8 -Append $log
