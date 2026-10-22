"""Checkpoint only AFTER both frozen complete whole audits; preserve shared bytes."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
load = lambda p: json.loads(p.read_bytes())
freeze = load(here / 'whole2-before.json')
root_audit, peer_audit = here / 'whole2-root-completed-audit.json', here / 'whole2-independent-completed-audit-r11-v1.json'
assert sha(root_audit.read_bytes()) == '8bdeb1899831db9b71dfdebfc91263489c7cd54c8fee9e2cce3c4274a06168d3'
assert sha(peer_audit.read_bytes()) == 'a19bd21dad1755565deb2bc613b4e4a9272bb9497792ac75bce446e3c119b45c'
assert load(root_audit)['acceptance_eligible'] and load(peer_audit)['acceptance_eligible']
assert all(sha((root / name).read_bytes()) == value for name, value in freeze['pins'].items())
assert all(sha(Path(name).read_bytes()) == value for name, value in freeze['shared_memory_pins'].items())
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip() == freeze['head']
assert subprocess.check_output(['git', 'status', '--porcelain=v1'], cwd=root) == b''
hf = root / 'docs/HANDOFF.md'
before = hf.read_bytes()
stamp = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
entry = f'''
- {stamp} Riyadh SAME win-naji/Codex01a16039; ACTIVE parallel continuation.
  Guard binding/import repair component ACCEPTED: ordinary whole
  R11-GUARD-BINDING/run0002 at published57f7c99c GREEN24169PASS EACH A/B,
  0deselected; EXACT unchanged5failed+3collect+115skip/leg and6mypy debt.
  Host16939113; root8bdeb189 +independent a19bd21d CLOSED complete raw fingerprints,
  originalledger0e2b8548/baseline41f3dfa9 and all969 tracked/SAME2/snapshot970/
  hash-only ignored appsetting/head/status before these edits. No settings content
  read, no ledger/architecture exemption. Original whole0001 RED/HYG-1 retained.
  Runtime constructor binding/nativeLock/exactsame3metadata repair from57f accepted
  within that component; fullR11/ENTRY/full69/effective18P/evaluate-recheck/nonflat/
  durableorders/protection/nativeUTC-consumer/economic proof remain INCOMPLETE.
  Native quality5+2 CACHE is now frozen v20 d607709d, source5/test2/statics7+strict7
  GREEN, expected76newcases NOT executed. LegacySourceOps wholeAST exact; legacy
  publishAST exact after declarednativebranch/carry removal, proof3936b589.
  Held finite slots/header/storage/current/completion/source/controller/lock and
  fixed native-only CAS predicate replace late donor dispatch. Peer source review
  ACTIVE, no clearance yet. Old v3probe2 belongs to3; v5RED44+1 wildcard and v8
  latecausal2RED retained. No runtime started on629af: HOLD until this checkpoint/
  ordinarysync and fresh source+SAME2 freeze; no repeat unchanged old suites.
  Calibration lineage CACHE CLOSED packet5841a01d/root274b3c7f:74/EACH A/Bx64+ARM,
  statics3/fresh14functionalmutants,600raw+4externalpins. Original59b9 first fails
  2new ambiguous-scope regressions before4b68 fix; fulloldAST/reuse proved. All
  rows TIMING_UNQUALIFIED and CLI_MAJOR_UNQUALIFIED; no fitting/scoring/n_eff/prior/
  actualdataset/economic improvement or activation. Original label-known-at,
  historicalCLI major and actualrolevisibleinput provenance still missing.
  Precall owner CACHE CLOSED packet a8ce59d7/root87e6bae2: source61c74b7c,
  63/EACH A/Bx64+ARM/statics3/fresh10functionalmutants,409raw+13externalpins.
  Strict detached original request/pack BEFORE transport, existing_checked_call,
  explicit nonforecastcandidate, fresh outbound/view, actualB2 validation retained.
  Allpublicshells clear ownedrefs before fixed errors; reusableowner. Fullpack,
  marketSHA and exactUTF8texthashes separate; no delivery/nativeorigin/READY/
  STRONG/quorum/risk/ENTRY claim. Old62+1wrongunknownsymbol fixtureRED retained;
  onlyETH->DOGE+notinpackassert repaired, originalwholeAST retained. B6/B8 actual
  promptassembly/deliveredbytes/journal/adapter integration remains unadopted.
  Linux vault authenticated-reader3delta CACHE grant2e837dd4 after independent
  0b740518+925003d2/root fullread; helperlinux implements newfilevault/readtest and
  appends only3fixedIOerrors. Readonly/descriptoranchors/preIOcapturedkeys/deferred
  sentinels/exactlyonceauth/closederrors/singleclose; writer/create/flock/prev/
  durability/SI3activation deferred. Original composition133/rootbbb0e939 and
  coremail55/peer30a22db1 remain bounded CACHE; no realkeys/mail/router action.
  New selected publication68f2665b at main57f/state93d893d2:289/291 loosefiles exact;
  excluded2C13 rawstreams already EXACT in ORIGINAL remote mutationreceipt,
  closureff791d21. No filterbypass/newencodedpayload/allcache completeness claim.
  Postquality actualsource read45cd4527: one rawmark funding field cannot supply
  both explicit predicted+last FundingSample; servicehealth/venue facts need
  genuine observations, never healthy defaults or currenttime restamps.
  Existing rolecards/eval remain reviewed prose; providerdispatch87/B2grounding75
  accepted cache unchanged. Provider v6 FAILED/installedfalse/causeUNKNOWN;
  SSH returned, no newdiagnostic/install/deploy/tuning/account/model call.
  NEXT commit thisHF; ordinarysync; confirmcleanpublishedHEAD then fresh969/SAME2/
  970 quality-cache freeze and release focused76 ONLY after sourcepeer clearance.
  Root owns eventual separate exact actual5+2 claim/publication before adoption;
  reader proceeds standalone cache without holding trackedHF/SAME2. No new user
  answer fabricated from implementation choices; same shared memory/main/project.
'''.encode('utf-8')
marker = b'## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
assert before.count(marker) == 1
at = before.index(b'\n', before.index(marker)) + 1
after = before[:at] + entry + before[at:]
lines = after.split(b'\n')
provider_prefix = b'| Official provider account/subscription login and future-brain audit'
risk_prefix = b'| P4 chunk B (R8-R14'
provider_count = risk_count = 0
for index, line in enumerate(lines):
    ending = b'\r' if line.endswith(b'\r') else b''
    if line.startswith(provider_prefix):
        left = line.split(b' | ACTIVE SAME.')[0]
        assert left != line
        lines[index] = left + b' | ACTIVE SAME. All8 formalplan B13/B14/B15. CACHE dispatch87/root7a67c7aa+B2grounding75/roota317525b+precall63x4/root87e6bae2 accepted boundedly; actual adapters/READY/account/deliveredbytes/journal pending. v6FAILED/15s/noinstall/causeUNKNOWN; no retry/deploy/tuning/account/model. |' + ending
        provider_count += 1
    if line.startswith(risk_prefix):
        left = line.split(b' | ACTIVE SAME R11.')[0]
        assert left != line
        lines[index] = left + b' | ACTIVE SAME R11. Guard component whole R11-GUARD-BINDING/run0002 at57f GREEN24169/EACH unfilteredleg, originaldebt exact; root8bdeb189+peera19bd21d CLOSED969/SAME2/970. OriginalRED retained. Quality5+2 CACHEv20 d607709d/statics7+strict7GREEN,76expected NOT executed; peerreviewACTIVE, HOLD for freshcheckpointfreeze. No fullR11/ENTRY/economic acceptance. |' + ending
        risk_count += 1
assert provider_count == risk_count == 1
after = b'\n'.join(lines)
board = b'| three-way sync, handoff docs, merge check'
board_at = after.index(board)
new_rows = b'| Decision-quality uplift (existing B2/B3/B6/B8/LE owners) | SAME win-naji/Codex01a16039; disjoint helpers under SAME continuation | ACTIVE CACHE. Rolecards/eval prose reviewed; cohort74x4/root274b3c7f and precall63x4/root87e6bae2 CLOSED. All calibration rows time/CLI unqualified; actual runtime/learning/economics remain pending. |\n| Linux SAFE BOX foundation (existing SI3/SI7) | SAME win-naji/Codex01a16039; helperlinux under SAME claim | ACTIVE CACHE. Composition133/rootbbb0e939+coremail55/peer30a22db1 reviewed. Exact reader3delta grant2e837dd4: newfilevault/readtest+append3fixedIOerrors only; standalone isolated tests, no tracked/doc/memory freeze. No actualplacement/grant/deploy/keys/mail/service acceptance. |\n'
assert b'| Linux SAFE BOX foundation (existing SI3/SI7)' not in after
after = after[:board_at] + new_rows + after[board_at:]
# Re-read immediately before each shared write; no concurrent assistant changes discarded.
assert hf.read_bytes() == before
hf.write_bytes(after)
changed = {'docs/HANDOFF.md': {'before': sha(before), 'after': sha(after)}}
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index = memory / 'MEMORY.md'
old = index.read_bytes()
first_end = old.index(b'\n')
first = old[:first_end]
tail = first[len(first.rstrip(b'\r')):] + b'\n'
new = b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME: guardwhole24169GREEN/root+peer; quality20 static76 pending freshfreeze; cohort74/precall63 cache CLOSED; reader3 cache active; v6FAILED/causeUNKNOWN (2026-10-22)' + tail + old[first_end+1:]
assert index.read_bytes() == old
index.write_bytes(new)
changed[str(index)] = {'before': sha(old), 'after': sha(new)}
topic = memory / 'project_ai-trader-desktop.md'
old = topic.read_bytes()
front = list(re.finditer(rb'(?m)^---\r*$', old))
assert len(front) >= 2 and front[0].start() == 0
front_end = old.index(b'\n', front[1].end()) + 1
note = f'''\nSAME continuation {stamp} Riyadh, root01a16039. Guard component whole0002 at57f\nGREEN24169/EACH A/B, original5fail3collect115skip+6mypy exact; root8bdeb189/\npeera19bd21d closed all969/SAME2/970 BEFORE this checkpoint. OriginalRED kept.\nQuality CACHEv20 d607709d/statics7+strict7 GREEN,76expected NOT executed; peer\nreview ACTIVE, no runtime until fresh publishedcheckpointfreeze. FullR11/18P/\n69/evaluate-recheck/nonflat/orders/protection/ENTRY/economic evidence incomplete.\nCohort74x4 packet5841/root274b3c7f and precall63x4 packeta8ce/root87e6bae2\nCLOSED CACHE; no time/CLI calibration qualification or actual B6/B8 adoption.\nLinux readonly vaultreader3delta grant2e837dd4 active cache; no writer/SI3\nactivation/keys/deploy. Selected publication68f2665b loose289/291 exact plus2\noriginalremote receipt rawstreams exactff791d21; nofilterbypass/allcacheclaim.\nNext: ordinarysync, cleanpublishedHEAD/fresh969+SAME2/970 then release quality76\nonlyafterpeer sourceclearance. v6FAILED/installedfalse/causeUNKNOWN; no retry,\nprovider/account/model/mail/router action. Same main/project/shared memory.\n\n'''.encode()
new = old[:front_end] + note + old[front_end:]
assert new[:front_end] == old[:front_end] and topic.read_bytes() == old
topic.write_bytes(new)
changed[str(topic)] = {'before': sha(old), 'after': sha(new), 'frontmatter_raw_exact': True}
assert all(sha((root / name).read_bytes()) == value for name, value in freeze['pins'].items() if name != 'docs/HANDOFF.md')
status = subprocess.check_output(['git', 'status', '--porcelain=v1'], cwd=root).decode()
assert status.strip() == 'M docs/HANDOFF.md', repr(status)
out = here / 'whole2-checkpoint-root.json'
assert not out.exists()
out.write_text(json.dumps({'whole_root_sha256': sha(root_audit.read_bytes()), 'whole_peer_sha256': sha(peer_audit.read_bytes()),
    'changed': changed, 'unchanged_other968_tracked_exact': True, 'user_decision_file_changed': False,
    'scope': 'After both complete frozen whole audits. Checkpoint existingHF/board+SAME2 only; all other actual source/config/tests/readme exact. No component/fullR11 conflation. Commit+ordinarysync next.'}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes()), 'changed_paths': list(changed)}))
