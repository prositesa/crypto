from datetime import datetime,timezone
import os
from pathlib import Path
import subprocess

repo=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],check=True,env=env,capture_output=True,text=True,encoding='utf-8').stdout.strip()
assert git('branch','--show-current')=='claude/p5-path-merge'
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode('utf-8').splitlines(keepends=True)
idx=next(i for i,line in enumerate(lines) if line.startswith('- **ROOT CODEX') and 'P5-FULL-CLOSURE-SOLE-CODEX-20261123' in line)
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
lines[idx]=lines[idx].rstrip('\r\n')+(
    f' UPDATE {stamp}: permanent SOURCE WIP measured clock fix now follows current-main mergeb31aed2c1b. '
    'PaperVenue._local_plan loads/genesis first, then captures the operation clock and wire plan in the same '
    'synchronous section as market preparation. Native SYSTEM funding cut is captured once there, rather '
    'than before task transfer/awaited durable lookup; operation deadline/approval-expiry checks and original '
    'funding age/period checks remain. Duplicate durable replies still check local time/deadline without '
    'creating a new physical-effect clock. Paired-history positive fixture keeps the genuine peer live '
    'only through intake/prepare, then restores quiet; no negative expiry control changed or TTL enlarged. '
    'Causal evidence DIAG-P5-FUNDINGPAIR/LIVESETTING/READCLOCK:4706-4713ms>4000ms; then newer top/contract '
    'than pre-await cut; after capture-at-read SYSTEM RECORDED/ACCEPTED, recovery old self-fence RED. '
    'Permanent source AST/Ruff/format preparation GREEN, actual coherent-source Linux qualification '
    'UNRUN pending delivered S08/S13/S14 and in-progress S09/S10/S11 integration.\n')
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
path=repo/'docs/spec/mistakes-ledger.md'
text=path.read_text(encoding='utf-8').rstrip()+('''

### SYSTEM setting used a pre-await market/funding instant (Root,2026-11-23)

The actual leverage path returned SettingsVerdict.NOT_SENT after a RECORDED SYSTEM outcome. The first bounded diagnostic proved a funding pair aged4706-4713ms against the real configured4000ms bound while the fixture had paused its actual exchange peer; every non-age predicate passed. Resuming the real peer cleared that refusal and exposed newer top/contract receipts than the earlier operation instant. Re-capturing at the synchronous venue market read changed the SYSTEM result to ACCEPTED on the same scenario, then a separate old recovery self-fence failed. These three diagnostic receipts preserve exact clean identities and all failures; none is whole-phase qualification.

The permanent fix captures SYSTEM funding/operation time after the awaited operation lookup and Store load, once before the synchronous market read and wire plan. It preserves received/event-age limits, funding-period validation, caller deadlines, approval expiry, lock ownership and post-FULL accounting. The genuine positive paired-history fixture keeps its actual exchange peer live through intake/prepare and restores quiet afterward. A consumer NOT_SENT verdict forbids ENTRY; it must never be described as proof that the preceding SYSTEM request did not reach the venue.
''')
path.write_text(text,encoding='utf-8',newline='')
path=repo/'docs/spec/lessons.md'
text=path.read_text(encoding='utf-8').rstrip()+('''

- SYSTEM clock at the read (2026-11-23): an awaited operation lookup or Store load lets actual public producers advance. Capture the funding/operation instant after those awaits, in the same synchronous section as the market read and wire plan, while preserving original deadline, approval expiry and data-age/settlement limits. A positive integration fixture keeps its actual exchange peer live through the operation; silence stays explicit in negative freshness controls. SettingsVerdict.NOT_SENT is an ENTRY prohibition, not evidence about the earlier SYSTEM dispatch outcome.
''')
path.write_text(text,encoding='utf-8',newline='')
files=['src/trader/adapters/paper/venue.py','src/trader/sys/service/paper_financial_source.py','tests/unit/service/test_native_paper_system_journal.py','docs/HANDOFF.md','docs/spec/mistakes-ledger.md','docs/spec/lessons.md']
git('add','--',*files)
git('diff','--cached','--check')
git('commit','-m','fix(paper): capture SYSTEM funding and market time after awaited Store reads')
git('push','origin','claude/p5-path-merge')
print(git('log','-1','--format=%h %s'))
