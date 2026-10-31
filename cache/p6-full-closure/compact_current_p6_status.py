from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
RELAY = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
STATUS = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')


def git(work, *args):
    return subprocess.check_output(['git', *args], cwd=work, encoding='utf-8').strip()


def replace_rows(work, replacements, message):
    assert not git(work, 'diff', '--cached', '--name-only')
    assert not git(work, 'status', '--porcelain', 'docs/HANDOFF.md')
    path = work / 'docs/HANDOFF.md'
    original = path.read_bytes()
    lines = original.decode('utf-8').splitlines()
    for prefix, value in replacements.items():
        indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        assert len(indexes) == 1, prefix
        lines[indexes[0]] = value
    assert path.read_bytes() == original
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', message], ['push', 'origin', git(work, 'branch', '--show-current')]):
        subprocess.run(['git', *args], cwd=work, check=True)


replace_rows(STATUS, {
    '- **P6 R12 Core STATUS CURRENT': (
        '- **P6 R12 Core STATUS CURRENT (ROOT01a187fc / win-naji; PR70 DRAFT):** '
        'Phase6/operational STATUS OPEN. Production source43aea832: Runtime75344d7c + serviceServer52c3cce5; '
        'closed5/14 wire df369b2f, protected intent Context362f retained. Actual Core publishes/fsyncs before one correlated account.check, '
        'consumes current report then DONE_OK, confirms STATUS+LOGIN retirement before private completed receipt; '
        'probe/forecast admission requires it plus existing model/charter/account/canary/budgets. Shared3/provider1 physical slots, '
        'proven-unsent versus sending/delivered cancellation, exact owned cleanup ACK correlation and provider UNKNOWN debt are implemented; '
        'legacy positive cannot admit or clear physical debt. Independent source review6710744a CLOSED0 only. '
        'First frozen43ae/2028/ZIP9d8691 native36 remains RED34PASS2FAIL e3adbe0d/rawbab001a1. '
        'Test-only repair6601ca3e under claim9ab preserves None schema refusal and genuine HUMAN spare first activation before target signin; '
        'target generation0/old assertions remain, no terms acceptance gate. Fresh actual10 PASS on0afe/2028/ZIP95769615 '
        'result1e342b42/raw7a0023f6, exact prior26 input bridge8a4f4696 and same integrated reviewae48efe1 CLOSED0/reportd7b7daf8. '
        'Eight passes overlap; no fresh36/44 or whole-gate acceptance. Original failures and static/cache/walker stops remain in canonical evidence. '
        'CURRENT regression author p6_helper_runtime ACTIVE under affected-old-inputs-v1 claim7933c5b0 and AMENDMENT1 0b4f822f: '
        'effective18 selectors (original17 e39b plus current-verifying), four existing test files plus optional helper; all production/newtest pins readonly. '
        'Actual Admin/current STATUS setup only, preserve old assertions/params; two obsolete no-check predicates become stronger exactly1 bound/0 unbound strict5 checks. '
        'Duplicate-verifying identity assertions stay exact; original preflight named the wrong boundary selector and that correction is explicit. '
        'No fake receipt/canary/activation/Root cleanup; cycle/pool files readonly. NEXT immutable READY, Root frozen affected native scope and same integrated review. '
        'Historical intent3/prior43 evidence stays on its original source and does not qualify these changed old inputs; codec133 result2bbdb018 remains bounded to its held direct inputs. '
        'Coupled factory/Runner/SBox/IMAGE/Root STATUS context/output/EOF/cleanup producer, actual signout/canary/account metadata, Core1001/readonly mount/target/P0 '
        'remain unfinished. SIZE actual split/classification/SI925, full gates/mutations/integrated merge review/verified merge/release/deploy/whole6 OPEN. '
        'Evidence: canonical .cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1/.'
    ),
    '| P6 R12 protected Core STATUS intent |': (
        '| P6 R12 protected Core STATUS intent | ROOT01a187fc / p6_helper_runtime / win-naji; PR70 DRAFT | '
        'Production43ae source peer6710 closed; original36 RED34P2F preserved, fresh10 PASS1e342 + exact prior26 bridge8a4f / reviewae48 CLOSED0 '
        '(8 overlap, not fresh36). Effective18 old-input selectors now authorACTIVE claim7933/AMENDMENT0b4f, genuine opt-in setup only; '
        'NEXT frozen READY -> Root native affected scope -> integrated review. Coupled producer/Core1001/target/P0/SIZE split/gates/phase remain OPEN. |'
    )
}, 'docs(p6): make current STATUS ownership and qualification explicit')
replace_rows(RELAY, {
    '- **P6 integrated startup CURRENT CLAIM': (
        '- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji; 2026-10-31):** '
        'Whole Phase6 OPEN, then7 then8; PR48/70 DRAFT, no Phase6 acceptance merge/release/deployment. '
        'Current CLOCK production Kernel e9aa0362/Image76f81778/Helper884f7266/Probe259b6ddf. '
        'IR22 census component independently CLOSED4ab23bf1: native new83+affected38 both x86 and actualARM on1e1/2030/ZIP8e749d26, '
        'retarget3 both onf398/2030/ZIP24cadd39 with input bridge0534dc9e. Original ARM failures remain original RED; no fresh124/125/old64 claim. '
        'Retained IR20 closurecc4f and untraced Root observer1 receipt30f3961d/closure40e86d65 are bounded; manual Root Group1 PASS2890b86c/raw91a2af1b '
        'onf398 proves its actual group fixture only, not daemon/P0 or independently sampled same-UID negative. '
        'CURRENT actual relay witness sourcebda59945 is committed18c626f1 and frozen clean .cache/p6-clock-relay1:2031/ZIP6def5a03. '
        'Source claimc8c3 plus stage refinemente77; READY7d660904, source peer94126a9c CLOSED0/reportd7bc8bee, ROOT adoptionf916b743. '
        'Original e091 missing-stage receipt and0c94 read-binding gap383ece/READY6ad are preserved unqualified nativeUNRUN; '
        'six real files/seven dirs now bind native full9/held-FD hash before+after actual unlink/closure/absence, all original controls/trace/product/reaper and nine production pins held. '
        'p6_core_invocation ACTIVE on cache-only strict V5 wrapper, no native by author. NEXT finish two separately bound single-control packages, '
        'Root resource/source/staging review and actual first untraced HelperClient/daemon CLOCK-engine control plus separately labelled source-pinned causal worker-birth trace. '
        'Product result precedes outer fixture cleanup; no manufactured factory approval/native PID/Root stamp, no production worker-gap finding until actual causal RED. '
        'Engine DATA seam cannot qualify production_from_paths/installed release, whole privileged lifecycle/roles/cross-container/target/P0. '
        'IR19 first target framing9 dispatch on7a99/2031/ZIP436d stopped infrastructure BUSY exit3 result62b0d300/raw882afe64; '
        'Phase5 stack-p5-arm-6a9bacc33-20261031T060610Z pid8529/pgid8526 owns runner lock. No tests ran/no ARM9 acceptance. '
        'Queue: existing Phase5 run first, then Root IR19 exact9 after actual release; no lock edits or replay of x86 nine/83/38/3/oldRoot2/12. '
        'PR70 dedicated current Now/row is authoritative: source43ae, fresh repair10 PASS1e342+prior26 bridge8a4f/reviewae48; '
        'helper author ACTIVE effective18 old-input selectors claim7933/AMENDMENT0b4f, no operational STATUS acceptance. '
        'Phase5 dependency SI5 PR49 VERIFIED MERGED58f5/head4ea and imported5eb; architecture original681P1F plus focused2/input bridgec0da '
        'remain bounded, final manual classifier/SI925 not waived. Claude85437152 still owns actual SI7 approved charter/permission store '
        'and SI9 confirmed export/DB-sequence composition; partial existing store/ceilings/consent/key custody credited. '
        'Remaining whole6: coupled STATUS/account operations/canary, minimal authenticated P6 portal/official account metadata, '
        'current signed CLI/program wheel/offline images, actual Root/Core1001/1120/readonly container/target/P0, '
        'full authoritative gates/mutations/integrated review/SIZE actual split/classification/SI925/verified merges/release/deploy/router acceptance. '
        'Sync27627 exit0/startmain6bd5/wip6/backups230/stateup29/down0/conflicts0/skipped32516/ChangedWhileReading1/case2/symlink1/refused18444 deletions; '
        'router reachable/drift5 read-only, cache mirror inventory INCOMPLETE. Latest72691 sync pending; no deletion override/lock break/deploy. '
        'Only canonical coordination/cache/shared Claude memory; no Kimi messaging/schedules/LIVE/paid/quota/secrets. '
        'Evidence remains at canonical .cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/; '
        'all earlier receipts retain their original source and failure status.'
    ),
    '| P6 CLOCK ephemeral observer lifetime |': (
        '| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / p6_core_invocation / win-naji; PR48 DRAFT | '
        'IR22 census bounded CLOSED4ab; native83+38 both1e1 and retarget3 bothf398/bridge0534 retained. Manual Root group1 PASS2890 only. '
        'New actual relay witness bda committed18c/frozen2031/ZIP6def, stage source review9412 CLOSED0; strict V5 wrapper authorACTIVE/nativeUNRUN. '
        'NEXT immutable two-control packages -> Root review/actual positive and causal controls. First IR19 target9 infraBUSY62b0/no tests; '
        'Phase5 stack owns target window, retry only after release. Full factory/privileged lifecycle/roles/target/P0/SIZE/gates/phase remain OPEN. |'
    )
}, 'docs(p6): consolidate the current closure work and exact native queue')
print('Current entries compacted; original evidence retained at its source; foreign entries untouched.')
