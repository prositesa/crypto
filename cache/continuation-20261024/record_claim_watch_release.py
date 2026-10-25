from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out=root/'.cache/continuation-20261024/linux-runtime-reconciliation/supported-fence-and-integration-claims'
assert not (out/'source-release.json').exists()
text=(root/'.git/sync-state/watch.log').read_text(encoding='utf-8')
start=text.index('[round 1532] sync win-naji: claude/project-status-remaining-dd262f at 89fb5641')
end=text.index('[round 1592] sync win-naji:',start)
proof=text[start:end]
assert '[round 1532] state: up 29, down 0, conflicts 0' in proof
assert '[round 1591] state: up 7, down 0, conflicts 0' in proof
assert '[round 1532] deploy: nothing to deploy' in proof
assert '[round 1591] deploy: nothing to deploy' in proof
for t,claim in [(root,'89fb56413bfa2d83b50e9f35aa4be42f22823e44'),(tree,'8ffbc376e2f197d0aa94cbc81e984a47c26fc306')]:
    subprocess.run(['git','-c','core.fsmonitor=false','merge-base','--is-ancestor',claim,'HEAD'],cwd=t,check=True)
(out/'completed-watch-rounds.log').write_text(proof,encoding='utf-8',newline='\n')
record={'source_release':'RELEASED_BY_VERIFIED_COMPLETED_EXISTING_WATCH_SYNC','claimed_canonical_head':'89fb56413bfa2d83b50e9f35aa4be42f22823e44','claimed_task_head':'8ffbc376e2f197d0aa94cbc81e984a47c26fc306','watch_rounds':[{'round':1532,'up':29,'down':0,'conflicts':0},{'round':1591,'up':7,'down':0,'conflicts':0}],'completed_watch_log_sha256':hashlib.sha256((out/'completed-watch-rounds.log').read_bytes()).hexdigest(),'manual_sync':'59479 and72540 terminated LOCK_BUSY;30712 attempt pending. The synchronizer itself completed the claimed head twice; no fabricated manual EXIT0.','preservation':'7697 refused historical deletions remain refused; no allowdeletions, lock breaking or process stopping.'}
(out/'source-release.json').write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(record),flush=True)
