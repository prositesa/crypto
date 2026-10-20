$ErrorActionPreference = 'Stop'
$taskProcesses = Get-CimInstance -ClassName Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like '*next-risk-projection-finite-config-v1.json*' -or $_.CommandLine -like '*next-risk-projection-runtime-inputs-v1/windows-inputs.json*' }
$taskProcesses | Select-Object ProcessId, ParentProcessId, CreationDate, KernelModeTime, UserModeTime, CommandLine | ConvertTo-Json -Compress
