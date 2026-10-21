"""Read only safe process metadata for this exact development test selection."""
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
code = r"""
$ErrorActionPreference = 'Stop'
Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object {
    $_.CommandLine -and $_.CommandLine.Contains('pytest') -and
    $_.CommandLine.Contains('test_paper_guard_source.py') -and
    $_.CommandLine.Contains('test_paper_config_source.py') -and
    $_.CommandLine.Contains('test_wire_codec.py')
} | Select-Object ProcessId,ParentProcessId,ExecutablePath | ConvertTo-Json -Compress
"""
result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", code],
                        capture_output=True, timeout=30, check=False)
row = {"exit": result.returncode, "stdout": result.stdout.decode(errors="replace"),
       "stderr": result.stderr.decode(errors="replace")}
with (HERE / "own-windows-process-metadata-v2.json").open("x", encoding="utf-8") as stream:
    json.dump(row, stream, indent=2)
    stream.write("\n")
print(json.dumps(row))
