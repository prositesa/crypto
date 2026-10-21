"""Record the audited actual RED and publish one exact follow-up claim before code."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
NEXT = HERE.parent / 'loopback-subscription-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
freeze_path = HERE / 'fullgate-before.json'
assert sha(freeze_path) == '733207bb761969425817241f1bcb2047aa00e8dfc66091ef491464637092291b'
freeze = json.loads(freeze_path.read_text())
assert len(freeze['pins']) == 966
assert all(sha(ROOT / p) == s for p, s in freeze['pins'].items())
assert freeze['head'] == freeze['origin'] == git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main')
assert not git('status', '--porcelain')
ra_path = HERE / 'full-gate-root-red-audit-run0002.json'
pa_path = HERE / 'independent-fullgate-review-01a15df5-run0002-RED.json'
assert sha(ra_path) == 'bd5c104f38dfe0b5414a9faba1726e30dd5392712fad453e3e24f1650bd8cde2'
assert sha(pa_path) == 'e6e6124e46f6c8198f99185fe93fb65743dfa548a1262ec0aea847bb9cc5cbc0'
ra, pa = json.loads(ra_path.read_text()), json.loads(pa_path.read_text())
assert ra['verdict'] == pa['gate_verdict'] == 'RED'
assert not ra['acceptance_eligible'] and not pa['acceptance_eligible'] and not pa['audit_errors']
assert ra['all966_bytes_and_pathset_unchanged'] and pa['all966_source_paths_and_bytes_exact_before_after']
assert all(x['outcomes'] == {'collect': 3, 'failed': 6, 'passed': 24012, 'skipped': 115} for x in ra['leg_audits'].values())
path = 'tests/unit/ctl/test_market_loopback_hub.py'
assert sha(ROOT / path) == freeze['pins'][path]
NEXT.mkdir(exist_ok=True)
preimage = NEXT / 'original-test_market_loopback_hub.py'
assert not preimage.exists()
preimage.write_bytes((ROOT / path).read_bytes())
claim_path = NEXT / 'root-before-next-claim.json'
assert not claim_path.exists()
claim_path.write_text(json.dumps({'schema': 'same-r11-loopback-exact-one-path-claim-preimage-v1',
    'scope': [{'path': path, 'sha256': sha(ROOT / path)}], 'observed_head': freeze['head'],
    'root_red_audit_sha256': sha(ra_path), 'peer_red_audit_sha256': sha(pa_path),
    'adoption_precondition': 'This exact HANDOFF claim must be committed and ordinarily synced before actual test edits.'}, indent=2) + '\n')
block = '''- SAME R11 StageA configured-source / FULL actual RED; exact loopback follow-up CLAIM, 2026-10-21
  Codex01a15df5/win-naji/main SAME chunk-B/original checkout/existing Claude memory. Published80d20e10 authoritative R11-STAGE-A-CONFIG/run0002 is ACTUAL RED24012PASS/6FAIL/3collect/115skip per unfiltered leg,zero deselected; six original mypy diagnostics and all other tools0. Original5failed/3collect perleg retain all16 fingerprints. Exactly ONE new failed node/leg is tests/unit/ctl/test_market_loopback_hub.py::test_the_whole_check_runs_on_the_real_stack_over_loopback_and_leaves_nothing_behind, UNOWNED: A439dcd3b8ab836ec49c0fa00b59dfa92b44ad5751068e9bef57e03c4e0c82584 / B7f76cefe3d23c6643c12e053001e22c34fe6caa9f4ea2aba20f1e4a8be06ea62. Original ledger0e2b8548 unchanged; no waiver/relabel or StageA component acceptance.
  Root full-gate-root-red-audit-run0002.json bd5c104f38dfe0b5414a9faba1726e30dd5392712fad453e3e24f1650bd8cde2 and peer independent-fullgate-review-01a15df5-run0002-RED.json e6e6124e46f6c8198f99185fe93fb65743dfa548a1262ec0aea847bb9cc5cbc0 closed full raw/source audits BEFORE these docs edits. All966 paths/bytes against733207bb and SAME2 memory exact; all965 non-HANDOFF focused bytes exact. Freeze terminal exit0 fully awaited before host launch; all3 child pre-snapshot timestamps after completed freeze. Both pytest runtimes2424.6/2442.0s and RSS796828/798068KiB. Software UTC gap15:35→17:51 with live Linux elapsed32min/CPU1840s at100percent recorded in live-timing-observation-01a15df5.json; cause unproved, original3600 timeout unchanged, no suspend/identical-clock claim. Root raw parser first required4 underscores and missed new long title with1; initial script/failure observation preserved, corrected v2 recognizes actual headings and independently reconstructs all9 fingerprints/leg. No gate rerun or expected hash regeneration during audits. Prepared GREEN auditors/checkpoint/minimum claim helpers remain UNEXECUTED, not acceptance or published claim.
  Complete trace fails at test line288 on FIRST f/market SUBSCRIBE params: base !markPrice@arr@1s +tradingSession plus requested btcusdt@kline_1m. It does NOT prove a leftover subscription after close; later cleanup assertions were not reached. Source reading shows runner applies watch after listing readiness, while supervisor starts connection tasks and ControlLedger plans the current desired set when the subscriber runs. Canonical control contract allows base-only first then Kline delta OR combined base+requested Kline first; canary order/chunk50/IDs/LIST echo still required. No evidence the UTC gap caused this assertion and no production handshake change is justified by it.
  NEXT exact ONE-path SAME claim BEFORE CODE: tests/unit/ctl/test_market_loopback_hub.py only. Original raw preimage and SHA in loopback-subscription-v1/root-before-next-claim.json. Correct only the invalid base-only initial-packet expectation to the two finite legal batches; preserve all other original REST/security/route/ordering/ID/catalog/flow/socket/thread assertions and all windows/timeouts/limits. Add two meaningful actual ControlLedger startup-order controls with exact methods/params/IDs and LIST echoes, no donated result, broad subset acceptance or production change. Require independently reviewed CACHE candidate, commit+ordinarysync THIS claim before actual adoption, actual statics and whole affected loopback module, then root+peer raw/source audits.
  After the repaired focused scope closes, StageA remains full-gate PENDING. Continue SAME R11 with a separately published exact minimum-query4path claim and meaningful risk3100/immutable original68 focused evidence, then ONE combined authoritative fullgate covering StageA+loopback repair+minimum, instead of repeating unchanged full suites between independent slices. No component or task acceptance until that whole gate is GREEN against unchanged ledger. Historical minimum source3/test56 remain CACHE ONLY now; no actual minimum file/claim yet. Prior MODEL-FEES0006 GREEN23992 and StageA focused RED613+1 remain their own epochs. FullRiskGate/evaluate/recheck/69/18P/nativeENTRY/nonflatledger/durableorders+protection/Linuxvault/e-mail/economic proof incomplete; no router/account/mail/LIVE action.

'''
hf = ROOT / 'docs/HANDOFF.md'
old = hf.read_text(encoding='utf-8')
anchor = '## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n'
assert old.count(anchor) == 1
new = old.replace(anchor, anchor + block, 1)
start = new.index('- 2026-10-21، استكمال Codex على اللابتوب:')
end = new.index('\n\n', start)
new = new[:start] + '''- 2026-10-21، استكمال Codex على اللابتوب: بوابة Stage A حمراء:24,012 نجاحًا بكل مسار،
  وإخفاق جديد واحد مكرر في توقع دفعة اشتراك loopback الأولى. التدقيقان وثّقا ثبات966 ملفًا.
  التالي إصلاح توقع الاختبار المحدد، ثم الجدوى وبوابة شاملة مشتركة؛ بقية R11 قيد العمل.''' + new[end:]
lines = new.splitlines(keepends=True)
indices = [i for i, line in enumerate(lines) if line.startswith('| P4 chunk B (R8-R14, H1-H4,')]
assert len(indices) == 1
i = indices[0]
cells = lines[i].split('|')
assert len(cells) == 5
cells[3] = ' ACTIVE SAME R11. StageA full0002 ACTUALRED24012/EACHleg +one newloopback initialbatch assertion(6FAIL/3collect/115skip/6mypy),rootbd5c+peere6e6/all966733207 exact. NEXT exact1path CLAIM tests/unit/ctl/test_market_loopback_hub.py: finite legal initialbatch correction+2 actualledger startup controls; preserveotherasserts/timeouts/ledger. Claimcommit+sync beforeactual. Focusrepair then separate min4claim/focus3100+old68 andONEcombinedfullgate; no acceptanceuntilGREEN. FullRiskGate/69/18P/ENTRY/nonflat/durability/Linuxvault/mail/economic incomplete. '
lines[i] = '|'.join(cells)
new = ''.join(lines)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
ix, note = memory / 'MEMORY.md', memory / 'project_ai-trader-desktop.md'
oi, on = ix.read_text(encoding='utf-8'), note.read_text(encoding='utf-8')
il, nl = oi.splitlines(keepends=True), on.splitlines(keepends=True)
assert il[0].startswith('- [AI trader desktop app]')
il[0] = '- [AI trader desktop app](project_ai-trader-desktop.md) — current project: Arabic-only, precedence/workflow; SAME R11 StageA full24012 RED newloopback batch expectation, exact1path repair claim; minimum CACHE (2026-10-21)\n'
indices = [i for i, line in enumerate(nl) if line.startswith('CURRENT 2026-10-21 SAME R11/Codex01a15df5: StageA actual2')]
assert len(indices) == 1
nl[indices[0]] = 'CURRENT 2026-10-21 SAME R11/Codex01a15df5: published80d20e10 StageA fullR11-STAGE-A-CONFIG/run0002 ACTUALRED24012/EACHleg,6FAIL/3collect/115skip/6mypy/0deselect. Original16FP exact; ONEnewunownedloopback firstSUBSCRIBEbatch assertion/leg A439dcd3b/B7f76cefe; notcleanupfailure. Rootbd5c104f+peere6e6124e fullraw/all966733207/SAME2memory stable BEFOREdocs; fullyawaitedfreeze terminalBEFORElaunch/all3childsnapshotsafter. Runtimes2424.6/2442s; UTCgap15:35to17:51liveLinux32min/CPU1840s metadata retained, causeunproved/no timeoutchange. Rootfirstrawparsermissed1underscorelongheader; v1historypreserved/v2all9FP exact, no rerun/expectedregeneration. NEXT EXACT1pathCLAIM tests/unit/ctl/test_market_loopback_hub.py, preimage+SHAloopback-subscription-v1/root-before-next-claim.json. Sourcecontract currentdesired batch maybase2ORbase2+requestedBTCkline beforefirstsend; preserveallotherasserts/windows/timeouts, add2actualControlLedger ordering/LISTecho controls, no productionhandshakechange. Commit+ordinarysync claim BEFOREactualreviewedcandidate; actualstatics/affectedwholemodule/root+peer. StageA remainsFULLPENDING, no acceptance. Then separatelyclaimminimum4/publish/adopt/risk3100+original68compare andONEcombinedfullgate StageA+loopback+minimum, no phasegatewaiver. Source3/test56min CACHEONLY/noactualclaim; priorMODEL-FEES0006GREEN23992 andfocusedStageARED613+1 retainproper epochs. FullRiskGate/evaluate/recheck/69/18P/nativeENTRY/nonflat/durableorders+protection/Linuxvault/e-mail/economicproof INCOMPLETE. SAMEclaim/main/originalcheckout/sharedmemory, usercontinueuntilactualusage/no routinepermissionstop; no router/account/mail/LIVE.\n'
saved = HERE / 'full-red-checkpoint-preimages'
assert not saved.exists()
saved.mkdir()
receipt = []
for p, text, prior in [(hf, new, old), (ix, ''.join(il), oi), (note, ''.join(nl), on)]:
    assert p.read_text(encoding='utf-8') == prior, 'concurrent update ' + str(p)
    raw = p.read_bytes()
    (saved / p.name).write_bytes(raw)
    p.write_text(text, encoding='utf-8', newline='\n' if p == hf else None)
    receipt.append({'path': str(p), 'before': hashlib.sha256(raw).hexdigest(), 'after': sha(p)})
out = HERE / 'full-red-checkpoint-loopback-claim-receipt.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps({'checkpoint_sha256': sha(out), 'claim_preimages_sha256': sha(claim_path)}))
