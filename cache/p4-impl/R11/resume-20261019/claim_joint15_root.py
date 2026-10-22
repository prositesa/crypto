"""Claim disjoint native6+funding9 in the existing task before actual adoption."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent / 'native-quality-funding-joint15-v1'
here.mkdir(exist_ok=False)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=root).decode().strip()
assert not git('status', '--porcelain')
head = git('rev-parse', 'HEAD')
assert head == git('rev-parse', 'origin/main') and head.startswith('8d1de9f6')
native = here.parent / 'native-quality-downward-binding-v1'
funding = here.parent / 'coin-m-funding-history-v1'
reviews = {
 native / 'final-source6-static-root-review.json': '0f432e3f4fdd16fcc6165b5e69332116bbe22ce014e5dcc42524094c8c262fae',
 native / 'candidate6-final-source-statics-independent-peer-r11-v2.json': 'cb26252b44210017702838a0b80e98df0e76c14ad34c2eb814be48b04fa45cbb',
 funding / 'source9-static-root-review.json': '17c5f6da5e8195534b9afc11708bc0410a788b3ab57e93c0ddafa49f3c5e53ac',
 funding / 'source9-static-independent-peer-r11-v1.json': 'ede9b4637f14efd110420e14be56c2bde8ba100e5e60f23679365b02e752c98d',
}
assert all(sha(p) == d for p, d in reviews.items())
np = load(native / 'candidate6-static-preparation-packet-01a16039.json')
fp = load(funding / 'candidate-packet-v6.json')
paths = {}
for folder, pins, preimages in [(native / 'candidate6', np['paths6_pins'], np['preimage5_pins']),
    (funding / 'candidates-v6', fp['candidate_pins'], fp['base_preimages_unchanged_now'])]:
    for name, digest in pins.items():
        assert name not in paths and sha(folder / name) == digest
        before = preimages.get(name)
        assert (not (root / name).exists()) if before is None else sha(root / name) == before
        paths[name] = {'candidate': str(folder / name), 'candidate_sha256': digest, 'preimage_sha256': before}
assert len(paths) == 15 and sum(p['preimage_sha256'] is None for p in paths.values()) == 4
tracked = {n: sha(root / n) for n in git('ls-files').splitlines()}
assert len(tracked) == 976
stamp = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
hf = root / 'docs/HANDOFF.md'
old = hf.read_bytes()
marker = b'## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
at = old.index(b'\n', old.index(marker)) + 1
note = f'''
- {stamp} Riyadh SAME win-naji/Codex01a16039 ACTIVE exact joint15 claim,
  same unfinished R11, no separate lane/branch/worktree/memory. Root sole actual
  writer; cache authors disjoint and finished. Both source/static reviews CLOSED:
  native6 packet36d9f35c/root0f432e3f/peercb26252b; funding9 packet45961760/
  root17c5f6da/peerede9b463. No functional cases executed from either candidate.
  Exact15 paths, candidate SHA256 (11 old paths,4 currently absent):
'''
for name, row in paths.items():
    note += f'  {name} {row["candidate_sha256"]}\n'
note += '''  Native repair: removes ALL six reverse admin imports, original runtime-held
  L0 metadata installed FIRST before callbacks. Exact Ops/CAS/controller3/initial
  lease predicate/root anchors retained; offlock helddiscard. Original224 function
  AST and all old assertions retained outside declared wiring/11docs/fixtureonly.
  Linux statics3 GREEN/originalHYGscope0, 218rawpins; REDstatic1/2 retained. Final
  pubc71+NEWd242; 16NEW cases ASTforecast only, no passes donated. Funding known
  factual projection: explicit public CMweight1 oneGET, original configuredcap/
  budget/errors/decoder/protocol/B2bounds unchanged, extras ignored without values,
  completepagefail on badknownrow, preserve order/duplicates/signedDecimal. No
  hash/asof/prediction/last/native/coverage authority. Windows statics9 GREEN,
  originalHYGscope0/helpers7/235rawpins, 161NEW cases forecast only. Old6 whole
  modules+clientclass recover exactAST under explicit additive inverse. Root
  auditor pinrow-schema stop preserved/corrected without any runtime rerun.
  NEXT commit+sync THIS claim BEFORE actual15, then adopt exact15 with original11
  backup and other965 oldtrackedbytes unchanged. Freeze actual980/SAME2/hashonly
  appsetting/snapshot981. Run TWO normal LinuxCLI focused suites in parallel on
  SAME snapshot: native76+NEW16+originalmarketstatic/import/HYG; funding NEW161+
  fullold3affectedmodules/import/HYG. Use verbose raw successfulIDs; observe actual
  counts, no historical donation. Both root+peer audits before docs/source edits.
  Then commit finished15/updateexistingHF/SAME2/sync and ONE fresh combined
  authoritative whole gate, originalledger0e2b8548/baseline41f3dfa9 unchanged.
  Original qualitywhole0001 RED/new4 hostd19b/root5d0a/peer5b71 immutable;
  canonicalactual139 component whole still pending. No acceptance from statics.
  Selected new publication095bab88 CLOSED187/187 rawexact at main8d1de9f6,
  including canonical139/wholeRED/UTC/fundingdraft; no allcache completeness claim.
  Featureboundary4817ab1c: currentB2typed64KiB/8symbols/currentfunding shape and
  ratebound1 remain; no arbitrarynews/historydump/newfeatures without typed
  grounded/versioned design. ActualB6-B8/journal/provider delivery still absent.
  FullR11/69/18P/UTCconsumer/ENTRY/economics INCOMPLETE. NativeUTCcountermodel
  and refusal retained; vaultatomicwriter d5af6247 is read-only proposal only.
  V6FAILED/causeUNKNOWN/SSHreturned; no deploy/retry/tuning/account/model/mail/
  paid/reset/newuserdecision. Continue independent cache work while gates run.
'''
backup = here / 'claim-preimages'
backup.mkdir()
(backup / 'HANDOFF.md').write_bytes(old)
new = old[:at] + note.encode() + old[at:]
lines = new.split(b'\n')
matches = [i for i,s in enumerate(lines) if s.startswith(b'| P4 chunk B (R8-R14')]
assert len(matches) == 1
i = matches[0]
parts = lines[i].split(b' | ')
assert len(parts) == 3
ending = b'\r' if lines[i].endswith(b'\r') else b''
lines[i] = b' | '.join(parts[:2]) + b' | ACTIVE SAME R11 root01a16039/win-naji exact joint15 claim native6+funding9 source/static CLOSED root+peer. Commit/sync claim then exact15adoption/frozen980-SAME2-981/TWO actualfocused parallel; combinedwhole follows. QualityoldwholeRED kept; canonical139 focusedGREEN. FullR11/69/18P/ENTRY/economics INCOMPLETE. |' + ending
new = b'\n'.join(lines)
assert hf.read_bytes() == old
hf.write_bytes(new)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index = memory / 'MEMORY.md'
old_index = index.read_bytes()
(backup / index.name).write_bytes(old_index)
end = old_index.index(b'\n')
ending = old_index[:end][len(old_index[:end].rstrip(b'\r')):] + b'\n'
new_index = b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME R11 exactjoint15 claim native6+funding9 source/static root+peer CLOSED; nextsync/adopt/parallelfocused/combinedwhole; canonical139GREEN; oldqualityWHOLE RED retained/fullR11 incomplete (2026-10-22)' + ending + old_index[end+1:]
assert index.read_bytes() == old_index
index.write_bytes(new_index)
topic = memory / 'project_ai-trader-desktop.md'
old_topic = topic.read_bytes()
(backup / topic.name).write_bytes(old_topic)
message = f'\nSAME {stamp} root01a16039 ACTIVE exactjoint15 claim existingHF(native6+funding9), source/static root0f432+peercb262 /root17c5+peerede9 CLOSED. Commit+sync claim BEFOREadopt15; freeze980/SAME2/981 then2actualfocusedparallel(native76+NEW16+arch;fundingNEW161+old3+arch), bothroot+peeraudits beforeedits; ONEcombinedwholelater. Zero functionalpasses yet for15. Canonical139GREEN/oldqualitywholeRED/new4immutable. Publication095bab187selectedexact; B2featureboundary4817 original limits/typedshape retained. UTCcountermodel/refusal stays, vaultwriterd5afreadonlyproposal. FullR11/69/18P/ENTRY/economics INCOMPLETE; no deploy/account/model/mail/paid/reset/newdecision.\n'.encode()
assert topic.read_bytes() == old_topic
topic.write_bytes(old_topic + message)
assert all(sha(root / n) == d for n, d in tracked.items() if n != 'docs/HANDOFF.md')
out = here / 'joint15-claim.json'
out.write_text(json.dumps({'status':'EXACT15_CLAIM_REQUIRES_PUBLICATION_BEFORE_ADOPTION',
    'prior_head':head,'paths15':paths,'reviews':{str(p):d for p,d in reviews.items()},
    'preclaim_tracked976_pins':tracked,'postclaim_handoff_sha256':sha(hf),
    'shared_memory_pins':{str(memory/n):sha(memory/n) for n in ['MEMORY.md','project_ai-trader-desktop.md']},
    'next':'Commit+sync thisclaim then adoptexact15/run2focusedparallel ononefreeze; no actual or componentacceptance yet.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out)}))
