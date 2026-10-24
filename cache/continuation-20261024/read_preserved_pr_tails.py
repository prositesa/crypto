import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
for head in ['bdeb7d867b4cc732eaa4301ff02d3d969686fb59','0e475029b7b7898c24277d47de6111c4983aaccb']:
    result=subprocess.run(['git','-c','core.fsmonitor=false','show','--format=fuller','--stat','--patch',head,'--','docs/HANDOFF.md'],cwd=root,capture_output=True,text=True,encoding='utf-8',check=True)
    print(result.stdout,flush=True)
