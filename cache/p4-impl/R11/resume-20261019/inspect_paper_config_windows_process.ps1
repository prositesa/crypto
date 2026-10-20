$ErrorActionPreference = 'Stop'
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*--basetemp=.cache/pcw1*' } | Select-Object ProcessId,ParentProcessId,CreationDate,WorkingSetSize,KernelModeTime,UserModeTime,ThreadCount | ConvertTo-Json -Compress
