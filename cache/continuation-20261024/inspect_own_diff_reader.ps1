$ErrorActionPreference = 'Stop'
Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
  Where-Object { $_.CommandLine -match 'review_prose_deltas\.py(?:"|\s|$)' } |
  Select-Object ProcessId, ParentProcessId, CreationDate |
  ConvertTo-Json -Compress
