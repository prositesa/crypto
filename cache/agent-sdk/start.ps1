# Start the Agent SDK chat (billed to the Console API credit). Run:
#   powershell -ExecutionPolicy Bypass -File C:\Users\NSDAA\CRYPTO\.cache\agent-sdk\start.ps1
# Extra options pass through, for example:  ... start.ps1 --resume
# The key is asked hidden every time and lives only in this window.
$s = Read-Host "Paste key" -AsSecureString
$env:ANTHROPIC_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
& "$env:USERPROFILE\agentsdk\Scripts\python.exe" "$PSScriptRoot\agent_chat.py" @args
