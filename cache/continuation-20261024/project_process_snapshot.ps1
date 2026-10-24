$allTaskProcesses = Get-CimInstance Win32_Process
$selectedTaskIds = [System.Collections.Generic.HashSet[uint32]]::new()
$null = $selectedTaskIds.Add(20380)
$null = $selectedTaskIds.Add(32400)
for ($taskRound = 0; $taskRound -lt 4; $taskRound++) {
    foreach ($taskProcess in $allTaskProcesses) {
        if ($selectedTaskIds.Contains([uint32]$taskProcess.ParentProcessId)) {
            $null = $selectedTaskIds.Add([uint32]$taskProcess.ProcessId)
        }
    }
}
$allTaskProcesses | Where-Object { $selectedTaskIds.Contains([uint32]$_.ProcessId) } | Select-Object ProcessId,ParentProcessId,Name,CreationDate,KernelModeTime,UserModeTime,WorkingSetSize | ConvertTo-Json -Compress
