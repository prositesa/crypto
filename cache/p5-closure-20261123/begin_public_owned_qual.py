"""Freeze the actual current-main integration after the measured process fixes."""
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/market-data-recorder-20261124'
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout.strip()
assert not git('status','--porcelain')
main=git('rev-parse','origin/main')
git('merge-base','--is-ancestor',main,'HEAD')
assert main=='f90dd9605fb2528c4d96feef4a22ba098396c03c'
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode().splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:**'):
        lines[i]='- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:** PR215 coherent code now includes released processowner793191e7 (source0b08), currentmainf90dd9605f alreadyancestor, allconflictsresolved beforequalification. Originale7b businessreviewCLOSED0/fullPGREDbeforetests969e9816 retained; measuredstaticfix Ruff/Mypy3+2GREEN andchanged2casesGREEN. Sharedprocesshelper fixes capturedpipe wait and actualnohup→setsid handoff: original71PASS/3RED, changed5GREEN/cheapPGGREEN, no syntheticwholepass. Immutable632517byteseed/check-plan +4causal controls passed withinthatdiagnostic; publicpayload8files prepared. NextfullsharedPG/x86/nativeA/B +independentdelta review, thenofficialdeploy. No newcollector deployed orlongdownloadstarted.\n'
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
git('add','docs/HANDOFF.md')
git('diff','--cached','--check')
git('commit','-m','docs: freeze coherent data source after owned-process repair')
head=git('rev-parse','HEAD')
git('push','origin','codex/market-data-recorder-20261124')
print('QUALIFY SOURCE',head,'BASE',main,flush=True)
raise SystemExit(subprocess.run(['C:/Python314/python.exe','-I','-X','utf8','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/qualify.py',str(repo),'QUAL-PUBLIC-OWNED-X86-B','--leg','B','--target','x86','--base',main],cwd=repo).returncode)
