from pathlib import Path
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
MEMORY = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before = MEMORY.read_bytes()
old = before.decode('utf-8')
marker = 'Historical checkpoint follows; newer HANDOFF/source wins.'
assert old.count(marker) == 1
front, tail = old.split(marker, 1)
backup = ROOT / '.cache/continuation-20261024/shared-memory-current-20261106'
pin = hashlib.sha256(before).hexdigest()
saved = backup / ('project_pr-workflow-before-' + pin + '.md')
if saved.exists():
    assert saved.read_bytes() == before
else:
    saved.write_bytes(before)
replacements = {
    '- Claude also owns B2 then B3': '- Claude owns Bybit B2/B3. Their source-complete PR137/138 are now in train4, not still open Codex work. Root must not edit recon_reads.py, user_stream.py or key_reads.py. MV23 remains Root-owned.',
    '- PR134 source20fae264a': '- PR134 source V2 review e5ccc84b remains closed. First current architecture was RED: 1399 pass and three failures, with raw evidence preserved. Separate remedies pass E8 failed two plus new six (8), and HYG2 parent App5 plus HYG1 (6); both source delta reviews closed. These are not a fresh whole architecture pass.',
    '- PR134 next:': '- PR134 ordinary parent integration is now2b4735be8. App is exact repaired parent8158665df; all parent and E2-only test nodes are preserved. Fresh full2147 source ZIPec2dd3d8 and pristine driver v2 bind that current source. Peer source579fb38f and inner1be01e remain exact. Root changed host loading to compile exact captured gate bytes; UID independent driver delta review must close before first five-case native peer execution. Real Guard/Core1001/Clock/factory/whole acceptance remains open.',
    '- PR135 is frozen DRAFT:': '- PR135 SF1 remedy a2baf577/docs2650c4837 is frozen and Root-reviewed. READ source requires nlink1: no legacy-format exception. New four ordinary controls pass with the documented HANDOFF-only CRLF qualification limit. Old import source review identified this actual P2 and its remedy closes it; native positive Root/1010 import still unrun. Original FileVault managed backup bytes remain unchanged.',
    '- UID\'s next-init preflight': '- Authenticated init authority remains missing: native Root0400 pins/key provenance, immutable state_id, literal first ledger event and genuine initial SBox slot authority. Signed export/Brain receivers cannot bootstrap it. No version0/caller flag or unused initializer may replace actual authority.',
    '- Official installed-role ARM control': '- Official installed-role ARM source5754390af/docs4bc2a9df4 has first ordinary130 PASS, identity and cleanup held. UID integrated review found ROLE-CAPTURED-EXEC-01: spec.loader can execute stale pyc/reopened bytes. P6 author owns the narrow captured-bytes loader fix and new negative controls on the same four paths. Review remains one batch; native ARM held. Preserve original shared lock,180 seconds and single shared2 physical containment; post-fetch metadata-only cleanup cannot signal or erase uncertainty.',
    '- After final current-main/Role source integration': '- After final corrected Role source freeze, Root builds one fresh pure SafeBox wheel/census packet. Exact eight-field v2 schema binds fullGit head/ZIP/manifest/files, every actual package input plus builder/verifier/lock, and seven artifact sizes/hashes. Current package161 plus three is164 inputs; derive actual set. Use captured code execution. Reuse ARM4/lock unchanged, no download/native4 repetition. Old156-input packet remains stale and must refuse.',
}
lines = front.splitlines()
for prefix, text in replacements.items():
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1, (prefix, hits)
    lines[hits[0]] = text
extra = [
    '- Current main11f592fd8 records ordinary130, E2 parent integration, the exact private-source dependency lease and PR98 release. Claude train4 includes patient functional database waits, H5/PR132/B2/B3. Trains5 and6 are built and gating; no Root blanket MERGE ACK exists.',
    '- Claude database repair is tests-only patient functional wait after actual500ms writer timeout inside SQLite FULL COMMIT/fsync; product timeout and true timeout tests stay unchanged. Preserve original RED. Claude owns all database diagnosis/repair and integration trains.',
    '- Root released PR98 versus PR95 configuration conflict resolution to Claude on claude/* follow-up only, preserving both key/default/assertion sets. No Codex branch push or merge ACK; current source gates and integrated delta review remain required.',
    '- E11 is ACTIVE on codex/p6-private-vault-migration-source. The twelve-path private source/Root borrower-quiescence producer plus five exact dependency conflict paths were claimed before edits. Preserve stages and current Web/grant/MF/oracle union; qualify auto-merged package/config inputs. Private source must authenticate all records, publish identical ciphertext to a new single-link primary under original EX lock/budget, preserve backup/prev and hold unknown. V1 runs before VPS stop while original Root/SSH/custody lives, with observed borrowers and durable restart hold. This is L9 interim migration capability under A3, not final keyless policy or whole SI9 kit.',
]
insert = next(i for i, line in enumerate(lines) if line.startswith('Previous detailed current notes'))
lines[insert:insert] = extra + ['']
updated = '\n'.join(lines).rstrip() + '\n\n' + marker + tail
assert MEMORY.read_bytes() == before
MEMORY.write_bytes(updated.encode('utf-8'))
record = {'before_sha256': pin, 'after_sha256': hashlib.sha256(MEMORY.read_bytes()).hexdigest(), 'backup': str(saved), 'historical_tail_exact': MEMORY.read_text(encoding='utf-8').split(marker,1)[1] == tail, 'new_mirror_confirmed': False}
(backup / 'REFRESH_AFTER_REMEDIES.json').write_text(json.dumps(record, indent=2)+'\n', encoding='utf-8')
print(json.dumps(record), flush=True)
