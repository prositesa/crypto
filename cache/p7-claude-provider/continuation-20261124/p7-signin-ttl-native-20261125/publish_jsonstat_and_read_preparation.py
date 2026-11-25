"""Publish exact measured repair/read preparation while target remains held."""
from pathlib import Path

C = Path('C:/Users/NSDAA/CRYPTO')
L = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124')
entry = b'- **P7 JSON STAT REPAIR GREEN6 / FIXED6404 READ PREPARED, 2026-11-25:** New exclusive sibling p7-test2-ttl-disposition-jsonstat-r1-20261125 has manifest06e53f08/core2ec95080/host1b04c03b/program9dbaf3a2/ZIP79b2f0b4(32bytes), Rootparent7cffb5bf. Exactly two record-stat comparisons normalize expected JSON list to tuple; all9 metadata fields/hash/freshFD remain, closed retention secondary emitted without replacing primary; actual6404pair added to explicit previous-unknown absence checks. Actual original Linux6/6aaf4bfe GREEN6/0.006s proves old real-record JSON mismatch and new positive/tamper refusals/retention secondary/known3; UID1000, not nativeRoot. Static5 GREEN; originalba05 ALL manifested files restored and verified, old62a refusal/reviews/logs immutable. Separate fixed6404 public-read packetbf463414/ZIPcc812099(18bytes), Rootparent471967e3, probe9ae7/host66dd/programbe69: exact P6v5 generic helpers/dependencies and actualLinuxdeb67 reused, original P7 facts retained. Fixed6404birth33203044 plus69 freshbirth, sameboot/ns/2s/15s; public executable/socket metadata only, no classification/ownership effect. SAME specific read review and SAME JSONSTAT successor review requested; no additional target read/effect occurred. Next composed e919 readiness547ceb3b/ZIPca475d83 keeps original32cells/Root180host480 with14of15 savedAST held, changedworker covered6485; prepared only. test2/737 remains HELD; TTL900/native32/vendor/currentwholeQA/PAPER/recovery/prior5+6/finaltrain/release/deploy remain OPEN.\n\n'
for repo in (C, L):
    path = repo / 'docs/HANDOFF.md'
    old = path.read_bytes()
    assert b'P7 JSON STAT REPAIR GREEN6 / FIXED6404 READ PREPARED' not in old
    path.write_bytes(entry + old)
for name in ('report.md', 'closure-plan.md'):
    with (L / 'docs/evidence/phase-7' / name).open('ab') as out:
        out.write(b'\n\n' + entry)
with (C / 'docs/spec/mistakes-ledger.md').open('ab') as out:
    out.write(b'\n- P7 public metadata JSON contract, 2026-11-25: original reader returns a9-int stat tuple; JSON persists an array/list. Direct equality falsely refused unchanged records in both guard and marker retention. Normalize expected representation at the comparison boundary while preserving every field/hash/FD check. Actual producer-file->JSON->consumer controls prove positive and metadata/hash tamper refusal, not mocks with matching in-memory types (Linux6/6aaf4bfe, source2ec95080). Earlier actual secondary cause stays unrecorded; do not retrofit it from source proof.\n')
with (C / 'docs/spec/lessons.md').open('ab') as out:
    out.write(b'\n- Public metadata serialization boundaries: use the real reader and JSON roundtrip in causal controls; tuples become lists. Normalize representation before exact comparison and retain all identity/hash/held-FD guards. In-memory fixtures alone cannot validate this boundary (P7 JSONSTAT6, 2026-11-25).\n')
print('Recorded measured JSON contract correction, real controls and pending read/effect reviews.')
