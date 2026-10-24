"""Cache-only three-site legitimate native clock recovery proposal; production stays frozen."""
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
REL = 'src/trader/admin/ctl/risk_wiring.py'
original = (WT / REL).read_bytes()
assert hashlib.sha256(original).hexdigest() == '2fe9418537c0878627479af3e75c432ed726b965da8eeedafc24882b2aee1fee'
text = original.decode('utf-8')


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('\n\nasync def _bootstrap_risk_listings(', '''

async def _corrected_public_now(runtime: VirtualAccountRuntime, inputs: HubRiskInputs) -> int:
    """One native probe if the owned clock is unavailable; no host-time substitute."""
    now = inputs.owned_clock.now_utc_ns()
    if now is not None:
        return now
    await runtime.clock_bundle.service.refresh_once()
    return inputs.now()


async def _bootstrap_risk_listings(''')
replace('                    end_ms=inputs.now() // NS_PER_MS - 1,', '                    end_ms=(await _corrected_public_now(runtime, inputs)) // NS_PER_MS - 1,')
replace('''            if read is None:
                continue
            inputs.depths[key] = depth_sample(''', '''            if read is None:
                continue
            await _corrected_public_now(runtime, inputs)
            inputs.depths[key] = depth_sample(''')
replace('''            snapshot.ledger,
            inputs.now(),
        )''', '''            snapshot.ledger,
            await _corrected_public_now(runtime, inputs),
        )''')
candidate = text.encode('utf-8')
compile(candidate, REL, 'exec')
out = HERE / 'minimal-proposal'
out.mkdir(exist_ok=False)
(out / 'risk_wiring.py').write_bytes(candidate)
(out / 'minimal.patch').write_text(''.join(difflib.unified_diff(original.decode('utf-8').splitlines(keepends=True), text.splitlines(keepends=True), fromfile='a/' + REL, tofile='b/' + REL)), encoding='utf-8', newline='')
receipt = {'status': 'CACHE_ONLY_PROPOSAL_NATIVE2_BASELINE_RUNNING', 'base_sha256': hashlib.sha256(original).hexdigest(), 'candidate_sha256': hashlib.sha256(candidate).hexdigest(), 'patch_sha256': hashlib.sha256((out / 'minimal.patch').read_bytes()).hexdigest(), 'refresh_method': 'runtime.clock_bundle.service.refresh_once()', 'maximum_native_refresh_attempts_per_unavailable_consumer': 1, 'healthy_branch_HTTP_requests': 0, 'sites': ['history end_ms', 'successful depth read before moment conversion', 'paper_account_of current time'], 'no_clock_store_or_policy_source_changes': True, 'no_hostUTC_age_raise_old_fact_retimestamp_generic_catch_or_exit_normalization': True, 'actual_A70_cause_limit': 'Only RepositoryClock None / now ValueError is observed. The new expiry fixture is a causal native availability regression, not proof that the real A70 sample expired.', 'production_not_modified': True}
(out / 'review.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps(receipt))
