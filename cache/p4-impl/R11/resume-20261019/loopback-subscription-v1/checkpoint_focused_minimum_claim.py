"""After both actual loopback focus audits, publish the SAME exact minimum claim."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
NEXT = HERE.parent / 'minimum-feasibility-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
freeze_path = HERE / 'focused-before.json'
assert sha(freeze_path) == '62fcb0f838b011754e6b22f343e63ebcb7e6f69459b889141d22f4b2958c50e7'
freeze = json.loads(freeze_path.read_text())
assert len(freeze['pins']) == 966
assert all(sha(ROOT / p) == s for p, s in freeze['pins'].items())
assert all(sha(Path(p)) == s for p, s in freeze['shared_memory_pins'].items())
assert git('rev-parse', 'HEAD') == freeze['head'] and git('rev-parse', 'origin/main') == freeze['origin']
assert git('status', '--porcelain') == freeze['status']
ra_path = HERE / 'focused-root-audit-run0001.json'
pa_path = HERE / 'independent-focused-review-01a15df5-run0001.json'
assert sha(ra_path) == 'b8971b6808c97a0977c50a3707ce8b245ecf44cd41e6622d64a498281f036c13'
assert sha(pa_path) == 'de1c44e01f1b29545ea82a07ca2239f2d44db7d755d87e36777100d00d20f6c6'
ra, pa = json.loads(ra_path.read_text()), json.loads(pa_path.read_text())
assert ra['acceptance_eligible'] and ra['actual_outcomes'] == {'passed': 3}
assert pa['focused_acceptance_eligible'] and pa['gate_verdict'] == 'GREEN' and not pa['audit_errors']
assert pa['all966_source_bytes_and_paths_exact_before_after'] and pa['SAME2_exact_before_after']
source_freeze = NEXT / 'source-freeze-v1.json'
assert sha(source_freeze) == 'aa200d7dbb4f5a352a4525766baaf0afbb6f5e77f88dffe9848d5f4f2c663f24'
assert sha(NEXT / 'independent-source-test-review-01a15df5-v1-v3.json') == '1dc84326032e2dbad3517f08214de84b083ed19453467d8d1a31f67203e9ffa1'
assert sha(NEXT / 'ordinary-false-branch-normalization-v2.json') == '8d209053b69f31f9a7750e0f717f1311197e2851e221144a99c77cd851f410e2'
assert sha(NEXT / 'future-whole-risk-count-independent-01a15df5-v1.json') == '66eb53ad1b9716e73096979b9afa7800eeed941a6fcc13b0eae91480c4d0ded1'
sources = json.loads(source_freeze.read_text())['files']
scope = []
for name, row in sources.items():
    assert sha(ROOT / name) == row['actual_preimage_sha256']
    assert sha(NEXT / 'candidates-v1' / name) == row['candidate_sha256']
    scope.append({'path': name, 'actual_preimage_sha256': row['actual_preimage_sha256'], 'candidate_sha256': row['candidate_sha256']})
test = 'tests/unit/risk/test_engine_feasibility.py'
assert not (ROOT / test).exists()
assert sha(NEXT / 'test-candidates-v3' / test) == '08305dcfc94f62788286e1555b45e1444c9bbbf4be1a7a62f6556771b2e453e1'
scope.append({'path': test, 'actual_preimage': 'ABSENT', 'candidate_sha256': sha(NEXT / 'test-candidates-v3' / test)})
claim_path = NEXT / 'root-before-next-claim.json'
assert not claim_path.exists()
block = '''- SAME R11 loopback repair FOCUSED GREEN; exact historical minimum-query CLAIM, 2026-10-21
  Codex01a15df5/win-naji/main SAME chunk-B/original checkout/existing Claude memory. ExactONEpathclaim f472f8e8 +ordinarysync +separate clean HEAD==origin/preimage check preceded actual test adoptionc824a4cd. Actual test_market_loopback_hub.py b129c438 is reviewed candidate: exactly one finite initial SUBSCRIBE expectation correction, plus two real ControlLedger startup ordering/LIST-echo controls. All33 other original assertions/helpers/constants and6s/.2s/30s limits retain full-module normalized AST9fed4919; independent source7c49377d closed. Actual Ruff/format/strictmypy all0 in1ec182de; original format cache-write-denied warning retained with exit0, no rerun or source formatting change.
  Actual Linux R11-LOOPBACK-BATCH/run0001 GREEN3PASS/0fail/collect/skip/deselect,8.65s pytest/10.4s recorded step/RSS124820KiB, Python3.14.8/x86_64. Root focused-root-audit-run0001.json b8971b6808c97a0977c50a3707ce8b245ecf44cd41e6622d64a498281f036c13 and peer independent-focused-review-01a15df5-run0001.json de1c44e01f1b29545ea82a07ca2239f2d44db7d755d87e36777100d00d20f6c6 closed full raw/command/source audits BEFORE these docs edits. All966 paths/bytes and SAME2 memory stable against before-launch62fcb0f8. This closes the corrected focused expectation only; StageA whole0002 remains ACTUAL RED24012+6fail/rootbd5c/peere6e6/all18 raw fingerprints retained, and StageA/R11 acceptance remains PENDING one combined fullgate. No new ledger/threshold/timeout/skip/seed/production handshake change. Prior selected RED publication29/29 EXACT atmainf472/stateb5238976 in stage-a-configured-full-red-publication-v1.json includes source/HF/SAME2/raw/claims; not a blanket entire-cache claim.
  NEXT exact FOUR-path SAME claim BEFORE CODE: src/trader/risk/engine.py, src/trader_domain/risk_evaluate.py, src/trader_domain/risk_verify.py and NEW tests/unit/risk/test_engine_feasibility.py. Original3 hashes/newtest absence and reviewed candidate pins in minimum-feasibility-v1/root-before-next-claim.json. Commit actual loopback test+THIS claim and ordinarysync; separately verify clean published HEAD before actual4 adoption. Only historical read-only RiskEngine.feasibility→existing FeasibilityAnswer and distinct exact minimum query/checker: ENTER_LONG/SHORT, retain original intent/hash/price/stop, ignore only original requested sizing demand, retain configured hard/working/Kelly/brakes/reentry and pointwise financial constraints. Exact native positive joint-grid/minnotional at ascending allowed leverages; direct lower-side net/CVaR check, independent verifier recomputes exact minimum and original financial checks. Public always dryTrue/reservationNone/bothpayloadsNone regardless caller policy. No new DTO/wire/policy field/token/native authority/admission.
  CACHE sources3 frozenaa200d7d and final testv3 08305dcf/56cases are independently CLEAR1dc84326; seven ordinary default-path AST normalization8d209053 exact, conditional fixed original binding assumptions explicit. Source statics217d0eeb and testbb023e34 passed without runtime import; actual statics and actual tests still required. Future whole-risk expected3100 independently derived66eb53ad =original2981+engine38+fee25+minimum56, not observed passes. Run meaningful all-risk module directory and original immutable68-byte Linux compare after actual adoption (same967-source freeze, original baseline unchanged); then root+peer raw/source audits, checkpoint+ordinarysync/fresh fully awaited clean-published freeze and ONE combined authoritative fullgate. Expected full24071/EACHleg =accepted23992+StageA21+loopback2+minimum56, original5fail/3collect/115skip/6mypy only. No component acceptance until whole GREEN; reuse unchanged StageA/fee/native positive evidence. FullRiskGate/evaluate/recheck/69/18P/nativeENTRY/nonflatledger/durableorders+protection/Linuxvault/e-mail/economic proof incomplete. No router/account/mail/LIVE action.

'''
hf = ROOT / 'docs/HANDOFF.md'
old = hf.read_text(encoding='utf-8')
anchor = '## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n'
assert old.count(anchor) == 1
new = old.replace(anchor, anchor + block, 1)
start = new.index('- 2026-10-21، استكمال Codex على اللابتوب:')
end = new.index('\n\n', start)
new = new[:start] + '''- 2026-10-21، استكمال Codex على اللابتوب: نجح اختبار loopback الأصلي والضابطان الجديدان
  على Linux، وأُغلق التدقيقان مع ثبات966 ملفًا والذاكرة. التالي إدخال الجدوى في أربعة ملفات
  محددة؛ اعتماد Stage A وبقية R11 ينتظر البوابة الشاملة المشتركة.''' + new[end:]
lines = new.splitlines(keepends=True)
indices = [i for i, line in enumerate(lines) if line.startswith('| P4 chunk B (R8-R14, H1-H4,')]
assert len(indices) == 1
i = indices[0]
cells = lines[i].split('|')
assert len(cells) == 5
cells[3] = ' ACTIVE SAME R11. Loopbackactualb129/source7c493/oneassert+2controls; Linuxfocused3GREEN/rootb897+peerde1c/all96662f+SAME2exact. StageAfull0002RED24012+oneunownednode remainsretained/unaccepted. NEXT exact4path CLAIM engine.py/risk_evaluate.py/risk_verify.py +NEWtest_engine_feasibility.py; publishclaim+actualtestfix beforeactualminadoption. CACHEsource3+test56CLEAR1dc/ordinary8d/count3100proof66eb. Actualstatics/focusrisk3100+old68 thenONEcombinedfullgateexpected24071/EACHleg originaldebt only; no component acceptanceuntilGREEN. FullRiskGate/evaluate/recheck/69/18P/ENTRY/nonflat/durability/Linuxvault/mail/economic incomplete. '
lines[i] = '|'.join(cells)
new = ''.join(lines)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
ix, note = memory / 'MEMORY.md', memory / 'project_ai-trader-desktop.md'
oi, on = ix.read_text(encoding='utf-8'), note.read_text(encoding='utf-8')
il, nl = oi.splitlines(keepends=True), on.splitlines(keepends=True)
assert il[0].startswith('- [AI trader desktop app]')
il[0] = '- [AI trader desktop app](project_ai-trader-desktop.md) — current project: Arabic-only, precedence/workflow; SAME R11 loopback3 GREEN, exact4path minimum-query claim; combined fullgate pending (2026-10-21)\n'
indices = [i for i, line in enumerate(nl) if line.startswith('CURRENT 2026-10-21 SAME R11/Codex01a15df5: published80d20e10 StageA full')]
assert len(indices) == 1
nl[indices[0]] = 'CURRENT 2026-10-21 SAME R11/Codex01a15df5: loopback1fileactualb129 afterpublishedclaimf472+sync/cleanpreflight, adoptionc824; exactly1finitebatchassertcorrection+2actualControlLedger controls, all33otherassert/helpers/constants/window/timeouts AST9fed exact/sourcepeer7c493. Actualstatics1ec all0 (formatcachedeniedwarning retainedexit0). LinuxR11-LOOPBACK-BATCH/run0001GREEN3PASS/0fail/collect/skip/deselect,8.65stest/10.4step; rootb8971b68+peerde1c44e0 all96662f/SAME2/fullraw exact BEFOREdocs. StageA full0002 remainsACTUALRED24012+6fail/3collect/115skip/6mypy perleg, rootbd5c+peere6e6/all18FP preserved, no fullacceptance. Selected REDpublication29EXACT mainf472/stateb523; no blanketcacheclaim. NEXT EXACT4pathCLAIM engine.py/risk_evaluate.py/risk_verify.py +NEWtests/unit/risk/test_engine_feasibility.py; preimages/absenceinminimum-feasibility-v1/root-before-next-claim.json. Commitactualtest+HFclaim,ordinarysync,separatecleanpublishedpreflight BEFOREactualmin4. HistoricalexistingFeasibilityAnswer/PreviewPacket/H1/root ENTERonly minimumquery, preserveintent/hash/price/stop, retainhard/working/Kelly/brakes/reentry/financialcaps, exactnativejointgrid/minnotional acrossallowedleverage/directnet+CVaR/independentminimumverifier; publicalwaysdryTrue/idNone/payloadsNone. CACHEsource3aa200+finaltest08305/56CLEAR1dc, ordinarydefault7AST8d exact, statics217d/bb023; actualstatics+allriskexpected3100(66eb)+immutableoriginal68Linuxcompare required. Afterfocus/audits checkpoint+sync andONEcombinedWHOLEgateexpected24071/EACHleg=23992+21StageA+2loopback+56minimum, originaldebt only; no acceptancebeforeGREEN/no repeatedunchangedStageAfocus. No newDTO/wire/policyfield/token/nativeENTRY/admission. FullRiskGate/evaluate/recheck/69/18P/nativepolicy/compiler/nonflat/durableorders+protection/Linuxvault/e-mail/economicproof incomplete. SAMEclaim/main/originalcheckout/sharedmemory; continueuntilactualusage/no routinepermissionstop, no router/account/mail/LIVE.\n'
saved = HERE / 'focused-checkpoint-minimum-claim-preimages'
assert not saved.exists()
saved.mkdir()
claim_path.write_text(json.dumps({'schema': 'same-r11-historical-minimum-query-exact-four-path-claim-preimages-v2',
    'scope': scope, 'observed_head': freeze['head'], 'previous_scope': 'Focused loopback3 GREEN; fullStageA stillRED, combined fullgate pending',
    'loopback_focused_root_sha256': sha(ra_path), 'loopback_focused_peer_sha256': sha(pa_path),
    'claim_authority': 'HANDOFF claim must be committed and ordinarily synced BEFORE actual edits'}, indent=2) + '\n')
receipt = []
for p, text, prior in [(hf, new, old), (ix, ''.join(il), oi), (note, ''.join(nl), on)]:
    assert p.read_text(encoding='utf-8') == prior, 'concurrent update ' + str(p)
    raw = p.read_bytes()
    (saved / p.name).write_bytes(raw)
    p.write_text(text, encoding='utf-8', newline='\n' if p == hf else None)
    receipt.append({'path': str(p), 'before': hashlib.sha256(raw).hexdigest(), 'after': sha(p)})
out = HERE / 'focused-checkpoint-minimum-claim-receipt.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps({'checkpoint_sha256': sha(out), 'claim_preimages_sha256': sha(claim_path)}))
