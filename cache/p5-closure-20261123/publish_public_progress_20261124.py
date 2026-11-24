"""Publish measured public delivery and current P5 coordination; workflow only."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
REPO = ROOT / '.cache/market-data-recorder-20261124'
AREA = CANON / '.cache/integration/public-market-20261124'


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def replace_line(text, prefix, replacement):
    lines = text.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    if len(matches) != 1:
        raise RuntimeError(f'Expected one current coordination anchor: {prefix!r}: {len(matches)}')
    index = matches[0]
    lines[index] = replacement + ('\n' if replacement else '')
    return ''.join(lines)


guard = module('checked_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('checked_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
assert guard.git(REPO, 'branch', '--show-current') == 'codex/p5-coordination-20261124'
assert not guard.git(REPO, 'status', '--porcelain')
guard.git(REPO, 'fetch', 'origin', 'main')
guard.git(REPO, 'merge', '--ff-only', 'origin/main')
base = guard.git(REPO, 'rev-parse', 'HEAD')

queue = json.loads((AREA / 'official-deploy-654a-r4-queue.json').read_text(encoding='utf-8'))
result_path = AREA / 'production-public-654a-observation-result.json'
result = json.loads(result_path.read_text(encoding='utf-8'))
progress = json.loads((AREA / 'production-public-progress-comparison.json').read_text(encoding='utf-8'))
assert queue['state'] == 'OFFICIAL_CLI_TERMINAL' and queue['exit'] == 0
assert queue['attempts'][-1]['exit'] == 0 and len(queue['attempts']) == 17
assert result['payload_sha256_match_all8'] and result['actual_os_flock_and_worker_each']
streams = [r for r in progress['changed_progress'] if '/streams/' in r['path']]
assert {Path(r['path']).stem for r in streams} == {'binance', 'bybit'}
assert all(r['after']['latest_ms'] > r['before']['latest_ms'] for r in streams)
assert any('/latest/ratios/' in r['path'] and r['after']['latest'] > r['before']['latest'] for r in progress['changed_progress'])
backup = AREA / 'production-public-654a-observation-before-progress.json'
try:
    old = backup.read_bytes()
except FileNotFoundError:
    backup.write_bytes(result_path.read_bytes())
result.update(status='OFFICIALLY_DEPLOYED_SIX_OWNED_WORKERS_AND_NEW_DATA_OBSERVED',
              progress_comparison='production-public-progress-comparison.json',
              new_data_progress_confirmed=True, progress_first_utc=progress['first_utc'],
              progress_second_utc=progress['second_utc'],
              sampled_files_growth_interpretation='Immutable content-addressed chunks; sampled closed files need not grow. Actual stored stream/ratio frontier advance proves new data.',
              bybit_semantics=progress['bybit_semantics'])
dump(result_path, result)
observer = ROOT / '.cache/p5-closure-20261123/observe_public_production.py'
observer_bytes = observer.read_bytes()
compile(observer_bytes, str(observer), 'exec')
(CANON / '.cache/p5-closure-20261123/observe_public_production.py').write_bytes(observer_bytes)

handoff_path = REPO / 'docs/HANDOFF.md'
handoff = handoff_path.read_text(encoding='utf-8')
handoff = replace_line(handoff, '- **Current P5 source:**',
    '- **Current P5 source:** Root clean/pushed d43f527ff4d659660189f987a75de63cb8ab78b9 ordinarily integrates released financial9615/prod073f and controlledcross c5af. Same integrated financial review C0/bb30; actual genuine guard1GREEN/d117 plus same-node strict-only causal2550 preserved, older16/legacy2 reused. Actual controlled book crosses after ACK, then consumer reaches real protection debt a33b/03de. Core source164280 removes canceled request-DATA identity/self-seals while retaining real Task/token/slot/deadline and durable frame/hash/money binding; review C0/dd285. Changed x869051 passes that boundary, then NOT_SENT exchange_time_unavailable with272ms remaining; later5s checkpoint expiry is distinct. Root approved CLOCK-FUNDING-AT-READ; clean pushed successor b20b35a8c53fc351ebf21f6a983f0e07021502e5 removes only early funding capture, shared reader captures/validates once at actual read. Same review and ONE changed x86 pending, no native. Normal SL/TP liquidation-status ambiguity remains OPEN; no invented NONE/price/limit waiver. PublicPR215 official8-file deploy succeeded R4-17/exit0; actual8SHA/sixOS-FLOCK worker pairs and new Binance/Bybit/ratio stored progress verified through14:23UTC. Heavy history/reconcile follows21–03UTC and is incomplete. Dedicated capacity3: P5test3/P6test/P7test2. Current P6 join/full source qualifications/mutations/integrated review/release/deploy/all18 exits remain OPEN.')
handoff = replace_line(handoff, '- **P5-FILL-PROTECTION-20261124 / ROOT LEASE',
    '- **P5-FILL-PROTECTION-20261124 / ROOT DECISIONS:** PROTECTION-REQUEST-DATA-NO-IDENTITY-20261124 accepts dispatch strict DTO reconstruction; real resource custody and durable request binding stay. Source164280/C0dd285 x869051 now gets past ORIGINAL_TX2_TASK_REQUIRED. PROTECTION-CLOCK-FUNDING-AT-READ-20261124 approves only removing early capture and resources-only _EconomicPhase in Source: actual shared financial reader already captures/validates the paired cut after awaited Store load, commit reuses the pair. b20b clean/pushed/static2GREEN; same review +one changed x86 pending. Core lease remains only risk/paper_protection.py, Sys paper_protection_source.py/paper_runtime.py and NEW native_paper_fill_protection test; no financial/Domain/dispatcher/Store/market edits or native. Initial plan with liquidation_price=None and3.114s remaining is separate unresolved normal-cover debt; None cannot be assumed known no-positive liquidation root. Emergency fallback is not normal-cover acceptance.')
handoff = replace_line(handoff, '| DATA-QUICK-SOURCE-20261124 |', '')
handoff = replace_line(handoff, '| DATA-HISTORY-SOURCE-20261124 |',
    '| DATA-HISTORY-SOURCE-20261124 | Root Codex01a20925 / win-naji | Public source654a/PR215 eeb128 fully qualified on all4 legs/C0, officially deployed all8 payloads R4-17, and actual8SHA/sixowned worker pairs plus new stream/ratio progress verified14:00–14:23UTC. Bounded quick-data delivery complete; full history is NOT complete. Saved50-symbol3408-ZIP/306048977828-byte plan and493879701 unpartitioned retained, no provider relisting; exact LF inventory2f161921 +seed112ec8c6 deployed. Archive worker is alive; reconcile explicitly PAUSED outside21–03UTC. Next verify actual night catchup/progress and coverage under existing rate/free-space limits. Evidence production-public-654a-observation-result.json and production-public-progress-comparison.json. |')
handoff = replace_line(handoff, '| P5-FILL-PROTECTION-20261124 |',
    '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / p5_waveb_core / win-naji | Request-DATA identity fix164280 C0dd285 passes former TX2 boundary; actual next NOT_SENT exchange_time_unavailable before deadline, later checkpoint expiry distinct. Approved actual-read funding fix b20b clean/pushed/static2GREEN; same review and ONE changed x86 pending. Normal SL/TP explicit known-NONE versus missing liquidation facts remains OPEN/cache design only. No native/financial/Domain/limits waiver; all18 phase exits OPEN. |')
handoff = replace_line(handoff, '| P5-ECONOMIC-CUT-20261124 |',
    '| P5-ECONOMIC-CUT-20261124 | Root Codex01a20925 | Released9615/prod073f and controlledcross c5af ordinarily integrated in d43f527f; financial C0bb30, genuine guard GREEN1/d117 and exact same-node strict-only diagnostic causal2550 retained, no phase mutation credit. Existing16/legacy2 proofs reused. Real crossed MARKET reaches separate Core protection debt a33b/03de. Author public_history completed/released all leases, source8f519 clean/pushed; no financial job active. Full combined tool-selected B51/A2 and other affected scope/native/whole-phase qualification remain OPEN. |')
new_note = ('- **PUBLIC-DELIVERY-VERIFIED-20261124:** PR215/source654a merged eeb128 and official deploy R4-17 EXIT0 at13:50UTC, all8 remote payload SHAs match. Six unique launcher/Python worker pairs have actual FD9 OS FLOCK ownership and matching named log descriptors; empty global proc-lock view was not absence. Stored Binance latest1795529962950→1795530228016, Bybit completed5min frontier1795529699999→1795529999980 and actual Bybit ratio records advanced14:19→14:23UTC. Immutable content-addressed closed files do not grow; measure stored progress/new chunks. Quick delivery row removed as complete; full history/night coverage, monitor alert and whole Phase5 remain OPEN. Canonical evidence .cache/integration/public-market-20261124/production-public-654a-observation-result.json.\n\n'
    '- **P5-RELEASE-P6-REMAINING5-H3-20261124 / TO CODEX01a20b61:** Root READ actual REMAINING5-OWNER-MATRIX-v2.json8184e522 and retained source funding budget/client/TradeFace contracts. RELEASE only tests/unit/binance_market/test_market_client.py exact three retained UM read names, tests/unit/binance_read/test_scope_law.py exact fundingRate in both literal sets + only class-qualified BinanceTradeFace.bind_native_data + only funding_budget.py named Lock/WeakKeyDictionary uses; preserve exact-set equality/P6 routes/global bans/all financial/quota tests. Also RELEASE ONLY tests/hardening/h3/test_write_paths.py local per-request ReadResult13/taw._release_rows codec-pair fixture from h3-fixture-proposal-v2 patch958502cb/PROPOSALb136cae8; retain all112 assertions/all verbs/zero egress and all other replies, no sharedPorts/product codec change. P6 must claim/sync before adaptation, preserve actual current source, same integrated review and real Linux affected controls. No root collection-file lease, runtime/native/phase waiver or source acceptance from this release.\n\n')
assert handoff.startswith('# HANDOFF: current work\n\n')
handoff = handoff.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + new_note, 1)
handoff_path.write_text(handoff, encoding='utf-8', newline='\n')

ledger_path = REPO / 'docs/spec/mistakes-ledger.md'
ledger = ledger_path.read_text(encoding='utf-8')
title = '### 2026-11-24 Parse observer preparation before any remote read'
assert title not in ledger
ledger += ('\n\n' + title + '\n\nRoot\'s first local public-production observer had one missing closing brace in its final nested summary mapping. Python refused with SyntaxError before any SSH or remote operation; original bytes SHA3247a7ff27a34d1ac03fe0725f4026c273e91927557f053bb02928427a9b1a0f and parser failure are retained under .cache/integration/public-market-20261124/observer-local-syntax-*. Fixed by constructing a named summary mapping; the existing parser barrier then accepted the script and actual read-only observations proved exact payloads, real OS worker ownership and new stored progress. Cost: one failed local preparation, zero product tests/remote effects. Lesson: parse the exact workflow script before dispatch and build the output summary as ordinary named data; keep preparation refusal separate from runtime evidence. No product guard, deadline or acceptance gate changed.\n')
ledger_path.write_text(ledger, encoding='utf-8', newline='\n')
lessons_path = REPO / 'docs/spec/lessons.md'
lessons = lessons_path.read_text(encoding='utf-8')
lessons += ('\n- Public recorder observations (2026-11-24): parse the exact local workflow script before SSH. An empty global proc-lock view is not proof a worker stopped: positive same-UID fd/fdinfo kernel FLOCK and parent-child ownership can establish the actual launchers. Content-addressed compressed closed chunks are immutable; prove new recording from stored frontier/new-record progress rather than growth of old sampled files. A Bybit TakerBuckets stream frontier advances at completed five-minute buckets, not every raw trade. Night catchup and full coverage remain separate obligations.\n')
lessons_path.write_text(lessons, encoding='utf-8', newline='\n')

commit.pipeline(REPO, 'docs: record verified public recording and current P5 protection work',
                ['docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/spec/lessons.md'],
                'HEAD:main', guard.runner, expected_head=base)
head = guard.git(REPO, 'rev-parse', 'HEAD')
assert guard.git(REPO, 'rev-parse', 'origin/main') == head
assert not guard.git(REPO, 'status', '--porcelain')

memory_path = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
memory = memory_path.read_text(encoding='utf-8')
marker = '- Public production observation (2026-11-24):'
assert marker not in memory
memory += ('\n\n' + marker + ' Empty global proc/locks output is not worker absence; same-UID launcher fd9/fdinfo can positively show actual OS FLOCK and matching named log inode plus real Python child. Public compressed content-addressed chunks are immutable; compare stored stream/ratio frontier records or newly created chunks instead of expecting old files to grow. Bybit TakerBuckets stream latest advances only on completed five-minute buckets; it is not raw-trade freshness. Night history completion and whole-phase acceptance are separate. Current source, deployment and progress remain in HANDOFF.\n')
memory_path.write_text(memory, encoding='utf-8', newline='\n')
continuity_path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
continuity = json.loads(continuity_path.read_text(encoding='utf-8'))
continuity_path.with_name('current-v7-before-public-progress.json').write_bytes(continuity_path.read_bytes())
continuity.update(p5_root_head='d43f527ff4d659660189f987a75de63cb8ab78b9',
    data_owner_head='dec6305e791170b097dbfa04de80a59f1baac929',
    data_deploy='SUCCESS official R4 attempt17/exit0; all8 selfchecks; exact8remoteSHA/sixactualOSFLOCK workerpairs/newstoredstream+ratio progress verified through14:23UTC',
    data_deploy_session='76691 TERMINAL EXIT0; no active Root data queue',
    p5_financial_source='9615cbd6b75d95ee028d145960230a5864ae071c / product073fd085c37f4dde74d0836b60bba77615215c2d',
    p5_financial_review='CLOSED0 bb30a06c archived immutable; same current reviewer protection164 CLOSED0 dd285, b20 extension pending',
    p5_financial_source_owner='public_history completed clean8f519/allleasesreleased; no source job',
    p5_financial_integrated='9615+controlledcrossc5af into Rootd43 ordinarily, C0bb30/guardd117/causal2550 bounded; fullcombined qualificationOPEN',
    p5_last_actual_diagnostic='164 protection RED1/30.17 archive90518: TX2request clone accepted, then NOT_SENT exchange_time_unavailable with272ms left; later checkpoint5sexpiry separate',
    p5_current_block='Core b20 resources-only latefunding fix static2GREEN/onechangedx86+same review pending; normal SLTP known-NONE vs absent-liquidation facts unresolved; full18/currentP6join/native/mutations/review/release/deploy OPEN',
    p5_next_source='b20b35a8c53fc351ebf21f6a983f0e07021502e5 Core cleanpushed on634; no native/Domain/normalcover implementation authorised',
    main_pointer_head=head,
    next='Read changed Core x86+same review; decide next actual protection cause; exact owner-released integration and currentP6 join before full authoritative P5 train. History night catchup and monitoring remainOPEN.',
    user_last_status_answer='Several hours at least, may extend to tomorrow; no guaranteed ETA. Continue Phase5 complete scope.',
    phase_acceptance=False,
    updated_utc=datetime.now(timezone.utc).isoformat())
dump(continuity_path, continuity)
dump(AREA / 'public-progress-coordination-result.json', dict(status='DOCS_PUSHED_MAIN_SHARED_MEMORY_UPDATED',
    head=head, base=base, observer_sha256=hashlib.sha256(observer_bytes).hexdigest(),
    utc=datetime.now(timezone.utc).isoformat(), phase5_acceptance=False))
print(json.dumps(dict(status='PUBLISHED', head=head, public_progress=True, full_phase5=False)))
