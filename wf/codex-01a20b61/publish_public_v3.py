"""Verify the bounded public delivery and prepare its durable owner release."""
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-coordination-01a20b61'
S = C / '.claude/worktrees/p6-phase-join-01a20b61'
O = C / '.cache/integration/p6-phase-join-01a20b61/p5-public-closure-v3'

def sha(b):
    return hashlib.sha256(b).hexdigest()

def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args])

assert not git(R, 'status', '--porcelain')
head = git(R, 'rev-parse', 'HEAD').decode().strip()
mraw = (O / 'MANIFEST.json').read_bytes()
assert sha(mraw) == 'b137f6974080648e5d147ae7e52e1ad863f8a4ccea3640a6a7920d1e251d0e20'
m = json.loads(mraw)
assert m['public_source_files'] == 17 and m['fixture_input_files'] == 24
assert len(m['files']) == 41
assert m['source_head'] == '694ad997ee30fc40e0db3ea431f1b48c8d6b1c07'
zraw = (O / 'PUBLIC-CLOSURE.zip').read_bytes()
assert sha(zraw) == '7e7f8b2336572322124c5cebe1b50a2e813c90ca23ee799d528389d77ef0755b'
with zipfile.ZipFile(O / 'PUBLIC-CLOSURE.zip') as z:
    assert z.testzip() is None and len(set(z.namelist())) == len(z.namelist())
    assert z.read('MANIFEST.json') == mraw
    for p, pin in m['files'].items():
        raw = git(S, 'show', m['source_head'] + ':' + p)
        assert sha(raw) == pin['sha256'] and len(raw) == pin['bytes']
        assert (O / 'source' / p).read_bytes() == z.read('source/' + p) == raw
    for key, ev in m['evidence'].items():
        raw = Path(ev['path']).read_bytes()
        assert sha(raw) == ev['sha256'] and z.read('evidence/' + key + '.json') == raw
    for p in ('PUBLIC17-vs6b.patch', 'SERVER_PUBLIC_R3_ONLY.patch', 'FakePublicHub-PUBLIC-ONLY-methods.py.txt'):
        expected = z.read(p)
        actual = (O / p).read_bytes()
        if expected != actual:
            assert p == 'FakePublicHub-PUBLIC-ONLY-methods.py.txt'
            assert actual.replace(b'\r\n', b'\n') == expected and b'\r' not in expected
            prior = O / 'UNPUBLISHED-SNIPPET-CRLF.original.txt'
            assert not prior.exists()
            prior.write_bytes(actual)
            (O / p).write_bytes(expected)
        assert z.read(p) == (O / p).read_bytes()
    members = len(z.namelist())
proof = {'format': 'p6.public-v3.parent-byte-inspection.v1', 'source': m['source_head'], 'manifest_sha256': sha(mraw), 'archive_sha256': sha(zraw), 'crc_byte_verified_members': members, 'current_git_source_files': 41, 'source_or_runtime_writes': False}
proof_raw = (json.dumps(proof, sort_keys=True, indent=2) + '\n').encode()
p = O / 'PARENT-DELIVERY-INSPECTION.json'
assert not p.exists()
p.write_bytes(proof_raw)
row = '- **P6-P5-PUBLIC-DEPENDENCY-CLOSURE-V3-20261124 / EXPLICIT RELEASE TO ROOT P5:** Root READ actual30b STATIC_RED95errors/9files and complete report; the earlier19-only package omitted required public APIs and included unreleased private server suffix/imports. Corrected immutable packet at C:/Users/NSDAA/CRYPTO/.cache/integration/p6-phase-join-01a20b61/p5-public-closure-v3/MANIFEST.json SHAb137f6974080648e5d147ae7e52e1ad863f8a4ccea3640a6a7920d1e251d0e20, PUBLIC-CLOSURE.zip SHA7e7f8b2336572322124c5cebe1b50a2e813c90ca23ee799d528389d77ef0755b, parent inspection ' + sha(proof_raw) + '. All41 source inputs/currentGit694 and ZIP' + str(members) + ' members CRC/bytes verified. RELEASE all17 exact PUBLIC source paths named by manifest (existing15 producer/HubParts/MarketHub + Domain health_wire/trade_page_budget) for contextual currentP5 adoption, plus24 public test/fixture inputs and only3 FakePublicHub public methods/td import snippet. Reuses existing943ff/667/R3/fixture3 maps; no mapping agent or new source implementation. PUBLIC17-vs6b.patch is comparison/context only: preserve newer PR215/funding/private/financial/currentcore0005 and ONE display_rest=bundle.market. SERVER_PUBLIC_R3_ONLY.patch9033 is the ONLY server release; restore/preserve original950 private imports/constructor/Brain suffix, NEVER copy whole590/e920 server or add brain_current_status/CurrentStatusOwner/AccountStatusReportV2/installation_retired/notify_startup. No private STATUS module supplied or lease expanded. Existing source reviews8944/05293/6ff1 and fixture3 source delivery are linked and byte-held; H3 scanner remains explicitly P5-owned97cfa while schema fixture112 assertions stays. RootP5 may claim/sync and adopt these public deltas now without waiting Phase6/Source17/Kernel/Gate/IMAGE/watch, then same integrated review/full official selector/all affected importer Linux as required. Historical953PASS5FAIL and467PASS1FAIL remain bounded, no current qualification/native/default/phase/release/deploy credit. P6 carrier current694 additionally fixes9 measured static rows/sourcepin review5b3ac; exact9b helper ordering ordinary4GREEN05c48/source reviewd0c7 ready for adoption, other owners/debts held. Sharedpregate custody still temporarily P5 per950d, no P6 full job until exact tool return.\n\n'
hf = R / 'docs/HANDOFF.md'
old = hf.read_text(encoding='utf-8')
anchor = '- **P5-BOUNDED-P6-PREREQUISITES-19-20261124 / ROOT CLAIM:**'
assert old.count(anchor) == 1 and 'P6-P5-PUBLIC-DEPENDENCY-CLOSURE-V3-20261124' not in old
hf.write_text(old.replace(anchor, row + anchor, 1), encoding='utf-8', newline='')
ledger = R / 'docs/spec/mistakes-ledger.md'
old = ledger.read_text(encoding='utf-8')
title = '### 2026-11-24: release the public dependency closure without private server imports'
assert title not in old
ledger.write_text(old + '\n\n' + title + '\n\nThe bounded19 metadata/public delivery was insufficient in actual P5 context: full pre-gate30b refused95 type errors across9 files because HubParts/MarketHub and Trade DTO/wire/test adapters were missing, while whole current server carried an unreleased private STATUS import. Root preserved30b/rawcb854 and reused existing Source15/R3/fixture maps to deliver exact17 public producer/wire paths,24 fixture inputs and only the three FakePublicHub methods. The server release is the original public-only9033 patch; original P5 private suffix/imports stay held. All41 Git inputs and archive members were byte/CRC checked. Rule: carry every public API dependency and its actual fixture adapter in one bounded release, and release a mixed public/private file by the exact authorized hunk rather than its whole later bytes. Contextual review and actual full selector remain required; the packet is source input, not a GREEN result. Evidence: p5-public-closure-v3/MANIFEST.json b137f697 and PUBLIC-CLOSURE.zip7e7f8b23.\n', encoding='utf-8', newline='')
print(json.dumps({'coord_expected_head': head, 'inspection_sha256': sha(proof_raw), 'zip_members': members, 'prepared': ['docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md']}))
