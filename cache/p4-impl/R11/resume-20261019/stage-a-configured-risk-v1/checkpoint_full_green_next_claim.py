"""Run only after both actual Stage A whole-gate raw/source audits close."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
NEXT = HERE.parent / 'minimum-feasibility-v1'
MEMORY = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=ROOT).decode().strip()
freeze = HERE / 'fullgate-before.json'
assert sha(freeze) == '733207bb761969425817241f1bcb2047aa00e8dfc66091ef491464637092291b'
before = json.loads(freeze.read_text())
assert len(before['pins']) == 966
assert all(sha(ROOT / p) == value for p, value in before['pins'].items())
assert before['head'] == before['origin'] == git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main')
assert not git('status', '--porcelain')
ra_path = HERE / 'full-gate-root-audit-run0002.json'
pa_path = HERE / 'independent-fullgate-review-01a15df5-run0002.json'
assert sha(ra_path) == sys.argv[1] and sha(pa_path) == sys.argv[2]
ra, pa = json.loads(ra_path.read_text()), json.loads(pa_path.read_text())
assert ra['verdict'] == 'GREEN'
assert ra['all966_bytes_and_pathset_unchanged']
assert ra['same_existing_two_memory_bytes_unchanged_since_pre_gate_checkpoint']
assert all(x['outcomes']['passed'] == 24013 for x in ra['leg_audits'].values())
# Require explicit peer acceptance; inspect the peer's final schema before execution.
assert pa.get('acceptance_eligible') is True and not pa.get('audit_errors')
assert 'GREEN' in {pa.get('gate_verdict'), pa.get('verdict')}
source_freeze = NEXT / 'source-freeze-v1.json'
assert sha(source_freeze) == 'aa200d7dbb4f5a352a4525766baaf0afbb6f5e77f88dffe9848d5f4f2c663f24'
sources = json.loads(source_freeze.read_text())['files']
test_path = 'tests/unit/risk/test_engine_feasibility.py'
assert not (ROOT / test_path).exists()
test_candidate = NEXT / 'test-candidates-v3' / test_path
assert sha(test_candidate) == '08305dcfc94f62788286e1555b45e1444c9bbbf4be1a7a62f6556771b2e453e1'
scope = []
for name, row in sources.items():
    assert sha(ROOT / name) == row['actual_preimage_sha256']
    assert sha(NEXT / 'candidates-v1' / name) == row['candidate_sha256']
    scope.append({'path': name, 'actual_preimage_sha256': sha(ROOT / name), 'candidate_sha256': row['candidate_sha256']})
scope.append({'path': test_path, 'actual_preimage': 'ABSENT', 'candidate_sha256': sha(test_candidate)})
claim_receipt = NEXT / 'root-before-next-claim.json'
assert not claim_receipt.exists()
claim = {'schema': 'same-r11-historical-minimum-query-exact-four-path-claim-preimages-v1',
         'scope': scope, 'observed_head': before['head'],
         'claim_authority': 'HANDOFF claim must be committed and ordinarily synced BEFORE actual edits',
         'previous_fullgate_root_sha256': sha(ra_path), 'previous_fullgate_peer_sha256': sha(pa_path)}

block = f'''- SAME R11 native StageA configured-source / FULL GREEN; exact historical minimum-query CLAIM, 2026-10-21
  Codex01a15df5/win-naji/main SAME chunk-B/original checkout/existing Claude memory. Published80d20e10 authoritative R11-STAGE-A-CONFIG/run0002 GREEN24013PASS/EACH unfiltered leg: exact original5failed/3collect/115skip/6mypy,zero deselected/novel; all other tools0. Root full-gate-root-audit-run0002.json {sys.argv[1]} and peer independent-fullgate-review-01a15df5-run0002.json {sys.argv[2]} closed complete raw/source audits BEFORE these docs edits. All966 paths/bytes exact against fresh733207bb freeze; all965 non-HANDOFF focused pins exact, SAME2 memory unchanged since focused checkpoint. Freeze command terminal exit0 was awaited BEFORE host gate launch; all3 reported inner snapshot starts follow completed freeze. Earlier MODEL-FEES0006 and actual focused knownRED613+1 remain their own epochs, including the corrected614-case/ALL504architecture count; no relabel/ledger waiver/rerun of unchanged checks.
  Timing observation live-timing-observation-01a15df5.json is retained: software/host UTC advanced15:35 to17:51 while actual Linux pytest process metadata showed about32minutes elapsed/1840CPU seconds, both running at100percent and below1GiB. The unchanged3600-second timeout was not extended; ps was unavailable and a read-only stdlib/proc fallback supplied metadata, with no product imports/test rerun. Cause of the UTC/monotonic gap is unproved; no suspend or identical-clock assertion. Gate raw durations retain their reported meaning, and initial freeze/child chronology is audited separately.
  Bounded StageA component accepted: actual fixed samebook owner/repository/registration, held original getter/descriptors/native key checks before+after derivation, exact detached configured method comparison; original final clock/root checks and off-lock history/model work retained. Finite native dict-backed MappingProxy boundary and coordinated private-memory limits remain explicit. This is not current effective18P/full69/nativeENTRY/admission/lifecycle/durability or full R11 acceptance.
  NEXT exact FOUR-path SAME claim BEFORE CODE: src/trader/risk/engine.py, src/trader_domain/risk_evaluate.py, src/trader_domain/risk_verify.py and NEW tests/unit/risk/test_engine_feasibility.py. Preimages/absence and frozen candidate3+testv3 pins in minimum-feasibility-v1/root-before-next-claim.json. Commit+ordinarysync THIS claim before actual edits. RiskEngine.feasibility returns existing FeasibilityAnswer using the coherent historical PreviewPacket/H1/private-state/root path; ENTER_LONG/SHORT only, original intent/hash/prices/protection unchanged. Distinct pure minimum query ignores only original requested sizing demand, tests exact positive legal joint-grid/native-minnotional quantity across ascending allowed leverages, and keeps configured hard/working/Kelly/brakes/reentry/financial gates. Explicit pointwise net lower-side and direct CVaR at the minimum; independent verifier recomputes exact minimum and existing financial checks. Public query always dryTrue/reservationNone/both approval payloadsNone regardless caller policy flags; no commit authority/new DTO/wire/policy field/token.
  Cache source3 v1 aa200d7d/statics217d0eeb and testv3 08305dcf/56cases/staticsbb023e34 remain UNADOPTED until independent source/test review closes and claim publication succeeds. Preserve frozen52 cases and appendix4; root's initial DRY-placeholder assumption was corrected from actual None-compatible source, without inventing IDs. Meaningful actual statics/focused original engine/kernel/independent verifier/R10 and historical68 compatibility, then one full gate are required after source adoption. Do not repeat unchanged StageA focused/full checks. FullRiskGate/evaluate/recheck/69/18P/nativeENTRY/nonflatledger/durableorders+protection/Linuxvault/e-mail/economic proof remain incomplete. No router/account/mail/LIVE action.

'''
hf = ROOT / 'docs/HANDOFF.md'
old = hf.read_text(encoding='utf-8')
anchor = '## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n'
assert old.count(anchor) == 1
new = old.replace(anchor, anchor + block, 1)
start = new.index('- 2026-10-21، استكمال Codex على اللابتوب:')
end = new.index('\n\n', start)
new = new[:start] + '''- 2026-10-21، استكمال Codex على اللابتوب: نجحت بوابة ربط Stage A بالقارئ المحمي:
  24,013 اختبارًا ناجحًا في كل مسار، دون إخفاق جديد، مع تدقيق مستقل وثبات966 ملفًا.
  التالي استعلام الحد الأدنى للجدوى في أربعة ملفات محددة؛ بقية R11 قيد العمل.''' + new[end:]
lines = new.splitlines(keepends=True)
indices = [i for i, line in enumerate(lines) if line.startswith('| P4 chunk B (R8-R14, H1-H4,')]
assert len(indices) == 1
i = indices[0]
cells = lines[i].split('|')
assert len(cells) == 5
cells[3] = f' ACTIVE SAME R11. StageA configured-source fullrun0002 GREEN24013/EACHleg originaldebt only;root{sys.argv[1][:8]}+peer{sys.argv[2][:8]}/all966exact/freeze733207 fullyawaited. PriorfocusedRED613+1retained. NEXT exact4path CLAIM beforecode: engine.py/risk_evaluate.py/risk_verify.py +NEWtest_engine_feasibility.py, historical read-only exactminimum with independent verifier; candidate3+test56 CACHE only until review+claim commit/sync. FullRiskGate/evaluate/recheck/69/18P/ENTRY/nonflat/durability/Linuxvault/mail/economic incomplete. '
lines[i] = '|'.join(cells)
new = ''.join(lines)
ix, note = MEMORY / 'MEMORY.md', MEMORY / 'project_ai-trader-desktop.md'
oi, on = ix.read_text(encoding='utf-8'), note.read_text(encoding='utf-8')
il, nl = oi.splitlines(keepends=True), on.splitlines(keepends=True)
assert il[0].startswith('- [AI trader desktop app]')
il[0] = '- [AI trader desktop app](project_ai-trader-desktop.md) — current project: Arabic-only, precedence/workflow; SAME R11 StageA full24013 GREEN, exact4path historical minimum-query claim next (2026-10-21)\n'
indices = [i for i, line in enumerate(nl) if line.startswith('CURRENT 2026-10-21 SAME R11/Codex01a15df5: StageA actual2')]
assert len(indices) == 1
nl[indices[0]] = f'CURRENT 2026-10-21 SAME R11/Codex01a15df5: published80d20e10 StageA configured-source fullR11-STAGE-A-CONFIG/run0002 GREEN24013PASS/EACHleg +exactoriginal5fail/3collect/115skip/6mypy,0deselect/novel. Root{sys.argv[1][:8]}+peer{sys.argv[2][:8]} all966733207/fullraw/SAME2memory exact BEFOREdocs; freeze terminalexit0 fullyawaitedBEFOREhostlaunch/all3childsnapshotsafterfreeze. All965nonHFfocusedpins exact, originalfocusedACTUALRED613+1knownIMP3/614total preserved, no rerun/relabel/ledgerwaiver. BoundedStageA componentaccepted only: heldoriginalgetter/nativekey+descriptor/fixedsamebookowner/registry/repo/registration guards before+afterderive, exactdetachedmethod; finiteproxy/coordprivateABA limits explicit. NEXTexactFOURpathCLAIM beforecode: src/trader/risk/engine.py, src/trader_domain/risk_evaluate.py, src/trader_domain/risk_verify.py +NEWtests/unit/risk/test_engine_feasibility.py; root-before-next-claim.json preimages+absence in minimum-feasibility-v1. Commit+ordinarysync claim BEFOREactualadoption. HistoricalexistingFeasibilityAnswer/read-onlyPreviewPacket/H1/root path, ENTERonly, preserveintent/hash/prices/stop; distinctexactminpositivejointgrid/native-notional atascendingallowedleverage, retainhard/working/Kelly/brakes/reentry; pointwisenet/CVaR and independentminimumverifier. PublicalwaysdryTrue/idNone/payloadsNone; no nativepolicyauthority/newDTO/wire/18P/69/token/admission. CACHEsource3aa200/statics217d+testv308305/56/staticsbb023 only untilindependentreview+claimpublication. RootDRYidmisassumptioncorrectedfromactualNone-compatiblecode; no fabricatedID. Actualstatics/focus originalengine/kernel/verifier/R10+68compatibility thenfullgate required. FullRiskGate/evaluate/recheck/69/18P/nativeENTRY/nonflat/durableorders+protection/Linuxvault/e-mail/economicproof INCOMPLETE. SAMEclaim/main/originalcheckout/sharedmemory; usercontinueuntilactualusage/no routinepermissionstop. No router/account/mail/LIVE.\n'
saved = HERE / 'full-green-checkpoint-preimages'
assert not saved.exists()
saved.mkdir()
receipt = []
# Re-read immediately before each mutation; never overwrite another session's update.
claim_receipt.write_text(json.dumps(claim, indent=2) + '\n')
for path, text, prior in [(hf, new, old), (ix, ''.join(il), oi), (note, ''.join(nl), on)]:
    assert path.read_text(encoding='utf-8') == prior, 'concurrent update ' + str(path)
    raw = path.read_bytes()
    (saved / path.name).write_bytes(raw)
    path.write_text(text, encoding='utf-8', newline='\n' if path == hf else None)
    receipt.append({'path': str(path), 'before': hashlib.sha256(raw).hexdigest(), 'after': sha(path)})
out = HERE / 'full-green-checkpoint-next-claim-receipt.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps({'checkpoint_sha256': sha(out), 'claim_preimages_sha256': sha(claim_receipt)}))
