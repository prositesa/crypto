# CLEAN-AFTER-EVERY-RUN-20261123: archive a finished run's logs into the canonical .cache, then
# remove its frozen worktree. Only worktrees named in -Worktrees are touched; a worktree whose
# run is still running (receipt missing) or that is locked is skipped. Nothing else is removed.
param([string[]]$Worktrees, [string]$Archive = 'cline-runs-20261123')
$ErrorActionPreference = 'Stop'
$root = 'C:/Users/NSDAA/CRYPTO'
$dest = "$root/.cache/integration/run-logs/$Archive"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
foreach ($name in $Worktrees) {
    $wt = "$root/.claude/worktrees/$name"
    if (-not (Test-Path $wt)) { "skip $name (absent)"; continue }
    $gate = "$wt/.cache/linux-gate"
    $labels = @()
    if (Test-Path $gate) { $labels = Get-ChildItem $gate -Directory | Select-Object -ExpandProperty Name }
    $pending = @($labels | Where-Object { -not (Test-Path "$root/.cache/integration/receipts/$_.json") })
    if ($pending.Count -gt 0) { "skip $name (run without receipt: $($pending -join ','))"; continue }
    $gitdir = (git -C $wt rev-parse --absolute-git-dir).Trim()
    if (Test-Path "$gitdir/locked") { "skip $name (locked)"; continue }
    if ($labels.Count -gt 0) {
        $zip = "$dest/$name.zip"
        Compress-Archive -Path "$gate/*" -DestinationPath $zip -Force
        $count = (Get-ChildItem $gate -Recurse -File | Measure-Object).Count
        "archived $name -> $zip ($count files)"
    }
    git -C $root worktree remove --force $wt 2>&1 | Out-String | ForEach-Object { if ($_.Trim()) { "  git: $($_.Trim())" } }
    if (Test-Path $wt) { "  WARNING $name still present" } else { "removed $name" }
}
