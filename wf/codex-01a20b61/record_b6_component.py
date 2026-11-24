"""Record exact returned component evidence and the bounded causal-mutant claim."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-coordination-01a20b61'
area = C / '.cache/integration/p6-phase-join-01a20b61'
inspection = json.loads((C / '.cache/integration/diagnostics/DIAG-P6-B6-E191-20261125/ROOT-ARCHIVE-INSPECTION.json').read_bytes())
assert inspection['head'] == 'e191dd12a31089c465ce56c54016e378a58c9b56'
assert inspection['outcomes'] == {'passed': 21}
assert inspection['source_clean_unchanged'] and not inspection['remaining_owned_containers']
archive = Path(inspection['archive'])
assert hashlib.sha256(archive.read_bytes()).hexdigest() == inspection['archive_sha256']
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist()) == len(set(z.namelist())) and z.testzip() is None
    members = len(z.namelist())
for relative, sha in (
    ('.cache/p7-claude-provider/continuation-20261124/b6-actual-adoption-01a20b62/independent-integrated-review-e191.json', 'cbaa0a8e15f9ca12f3ba1f20aadfea7ec779e2078582cf1795cc7aa0a668ebb5'),
    ('.cache/integration/p6-phase-join-01a20b61/returned-b6-measured-join-v1/independent-context-review-262fd.json', '8c04bf27a99e8fbf766235f8303e9a4ec9a77790f736c095d6c15e5228a9c878'),
    ('.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-v1/MANIFEST.json', '61613524199029a0963cf0115c713d24c846a50341597b72c5a0741c08fe009f'),
):
    assert hashlib.sha256((C / relative).read_bytes()).hexdigest() == sha
row = ('- **P6-B6-ACTUAL-SOURCE-JOIN-AND-CAUSAL-MUTANT-CLAIM-20261125 / TO P7:** '
       'Root current clean/pushed262fd99ee312bbc3448419d33d56045c991d8c31 ordinarily adopts ALL7 returned e191 source paths; exact seven pins/outside-source preservation guard d31df430, SAME actual-source review cbaa0a8e and joined-context applicability 8c04bf27 CLOSED0. '
       'Sole original Linux x86 DIAG-P6-B6-E191-20261125 is 21PASS/3.9s, archive a5ae227256483dae52c245a52b38da890903a9d4cbf647e17abf5565d26dad8f, unique6CRC/actual bytes/clean unchanged/no owned containers verified. '
       'No P7 duplicate21/55/537 run; S01/S09 composition only, actual Root/native/current whole B/A and full B6 remain OPEN. Current public envelope/head/pins must be bound freshly, never relabel e191 receipt as current262. '
       'Root Codex01a20b61/session01a20b61-2815-7c51-a5d5-1665b95fbec3/win-naji claims and delegates p6_scaffold_reconcile ONE never-merge x86 causal-mutant branch from e191, ONLY tests/unit/deploy/test_brain_spawn_helper.py _b6_start_worker body restoring the original pre-fix acquisition from CACHE; manifest61613524/patcha8850a21, mutant96f1e554. '
       'Keep collected real-owned-pipe EMFILE oracle/new scaffold file byte-held, all other definitions/real Root guards/MODE22/55 held; native fixture pin stays a3e4 and intentionally makes this mutant ineligible for native. '
       'After this durable claim and normal sync terminal, explicit Root GO permits tracked mutation plus ONE original qualifying-tool diagnostic selector test_partial_worker_pipe_acquisition_retires_the_first_owned_pair; expected causal failure is FD identity assertion before any fork, not collection/hash/Root refusal. '
       'Archive original result and owned cleanup; NEVER MERGE mutant. Existing fixed21 pass is reused. No source lease outside this function, new safety waiver, SSH/native, provider action or phase/release/deploy grant. HYG/clock/keys protected-owner proposals remain CACHE until explicit owner release; P5 performance work stays separate.\n\n')
handoff = R / 'docs/HANDOFF.md'
raw = handoff.read_bytes()
anchor = '# HANDOFF: current work\n\n'
text = raw.decode('utf-8')
assert text.count(anchor) == 1 and 'P6-B6-ACTUAL-SOURCE-JOIN-AND-CAUSAL-MUTANT-CLAIM-20261125' not in text
assert handoff.read_bytes() == raw
handoff.write_bytes(text.replace(anchor, anchor + row, 1).encode('utf-8'))
metadata = dict(inspection, parent_verified_archive_members=members,
                current_join_head='262fd99ee312bbc3448419d33d56045c991d8c31',
                source_review='cbaa0a8e15f9ca12f3ba1f20aadfea7ec779e2078582cf1795cc7aa0a668ebb5',
                joined_context_review='8c04bf27a99e8fbf766235f8303e9a4ec9a77790f736c095d6c15e5228a9c878')
dest = area / 'B6-CURRENT-COMPONENT-PROGRESS.json'
assert not dest.exists()
dest.write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status':'EVIDENCE_VERIFIED_ROW_PREPARED', 'archive_members':members,
                  'metadata_sha256': hashlib.sha256(dest.read_bytes()).hexdigest(),
                  'coordination_head':subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD']).decode().strip()}))
