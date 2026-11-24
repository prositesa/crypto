"""Carry the independent real-loss findings and their bounded fixes with the source."""
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/market-data-recorder-20261124'
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode().splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('| PUBLIC-DERIBIT-LIVE-20261124 |'):
        lines[i]='| PUBLIC-DERIBIT-LIVE-20261124 | Root Codex01a20925 / win-naji | Delivered eae32/source2f72 x8636GREEN integrated0665. Independent review OPEN3 found final flush leaving newer rows behind frozen retry batch, missing externaldata escaping parser, and nested-root precreation bypassing ancestorfsync. Root fixes drainafterjoin, existing malformed boundary .get, and Journal durablecreationbeforelock; realJournal lostACK/newrow run-stop +realWS missingdata/followingvalid +nestedinstalledCLI fsync controls added. Changed-sourceDIAG/reviewclosure/fullqualification pending; no new collector deployed. |\n'
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
path=repo/'docs/spec/mistakes-ledger.md'
text=path.read_text(encoding='utf-8')
text+='\n\n### A frozen retry batch is not the complete shutdown backlog (Root,2026-11-24)\n\nIndependent integrated review of0665 found that Buffer deliberately keeps an old failed batch while later rows join pending, but run finally called flush only once. An ordinary stop could durably retry the old batch then successfully exit with newer rows still in memory. After producers/flusher join, shutdown now drains until pending is empty or propagates the actual I/O failure; retry batch bytes and backpressure stay unchanged. A realJournal lost-ACK/new-arrival run-stop control catches the previously uncovered path. The same batch review found an external acknowledged subscription without data escaped via KeyError; .get routes it through existing trade validation and invalid_frame capture, with the actual WebSocket malformed/nextvalid sequence extended. Finally plain lock-root mkdir bypassed Journal ancestor fsync for a nested --root; Journal now durably creates the chain before lock opens. The installed isolatedCLI uses multiple missing ancestors and observes real fsync calls before first durable publication. Original independent OPEN3 artifact is retained; source fixes alone are not acceptance.\n'
path.write_text(text,encoding='utf-8',newline='')
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout.strip()
git('add','scripts/public_deribit_recorder.py','tests/unit/scaffold/test_public_deribit_recorder.py','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
git('diff','--cached','--check')
git('commit','-m','fix(data): drain all options rows at stop and contain malformed frames')
print(git('rev-parse','HEAD'),flush=True)
git('push','origin','codex/market-data-recorder-20261124')
raise SystemExit(subprocess.run(['C:/Python314/python.exe','-I','-X','utf8','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/qualify.py',str(repo),'DIAG-DATA-DERIBIT-REVIEW-B','--leg','B','--diagnostic','--','tests/unit/scaffold/test_public_deribit_recorder.py'],cwd=repo).returncode)
