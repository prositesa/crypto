"""Update the temporarily leased PR9 board with the exact root-authorized test/weight claims."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
path = WT / 'docs/HANDOFF.md'
before = path.read_bytes()
assert hashlib.sha256(before).hexdigest() == '19454a689b264fc0abeae49fb98154e54fb5523081d857279e0d59235e0b41d9'
assert hashlib.sha256((WT / 'src/trader/admin/ctl/risk_wiring.py').read_bytes()).hexdigest() == '2fe9418537c0878627479af3e75c432ed726b965da8eeedafc24882b2aee1fee'
text = before.decode('utf-8')
heading = '## Now (latest checkpoint first; assistant/session ownership is on the work board)\n\n'
assert text.count(heading) == 1
entry = '''- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: test-only clock-expiry checkpoint.
  A70 exact public CLI4/119.4s/no verdict/no weight is retained21b5e344; diagnostic79ac09ce
  pins HubRiskInputs.now202 from history end_ms424: native corrected clock is unavailable.
  Existing13 native PASS87d53260 and source2fe94185 remain unchanged. Added exactly2
  parametrized regressions in test_risk_command/risk_support: actual native sample expiry
  between schedule/public reads, fresh public-time recovery, unavailable clock endpoint stays4.
  Fixture advances both observed UTC/monotonic beyond the unchanged native max_sample_age;
  no policy/source snapshot/guard facts are forged, and actual native service/publication runs.
  Ruff/format/strictmypy2 PASS; first fixture statement-count RED retained and extracted.
  Native2 baseline P4-R12-CLOCK-BASELINE/RED is NEXT, not yet a functional RED/PASS claim.
  Windows fcntl collectionINFRA0 reused, no retry. Production risk_wiring2fe9 is untouched
  until causal baseline. Native refresh_once helper uses same owned clock/shared budget;
  no hostUTC fallback, raised age, old-fact retimestamp, or no-verdict3 normalization.
  ROOT additionally CLAIMS whole-run charged-weight metric BEFORE edits: handoff_audit/ROOT
  owns ONLY binance/budget.py + tests/unit/binance_read/test_budget.py; read-only
  lifetime_charged_weight must retain quota/Snapshot and native admit/refund/expiry/duplicate
  semantics. kr4_review coordinates one-line risk_wiring consumption after property exists.
  Budget edits wait canonical+PR9 claim commits and sync. No runtime weight credit yet.

'''
text = text.replace(heading, heading + entry)
old_row = '| P4 R12 public boundary repair | win-naji; Codex01a16a93 ROOT / kr4_review; PR9 | CLAIMED risk_wiring.py + tests/unit/ctl/test_risk_command.py/risk_support.py only. PubliccheckEXIT4; concrete declared-read/nontrading-depth boundaries. Real native verdict required; no generic catch/exit relaxation. |'
assert text.count(old_row) == 1
new_rows = '| R12 whole-run charged-weight metric | win-naji; Codex01a16a93 ROOT / handoff_audit; PR9 | CLAIMED BEFORE edit: ONLY src/trader/adapters/binance/budget.py + tests/unit/binance_read/test_budget.py, read-only lifetime_charged_weight with unchanged quota/Snapshot/native admit-refund semantics incl expiry+duplicate. Coordinate one-line consumer with kr4_review; code waits canonical+PR9 committed synced claim. No weight acceptance. |\n' + '| P4 R12 public boundary repair | win-naji; Codex01a16a93 ROOT / kr4_review; PR9 | Existing3pathclaim ACTIVE: risk_wiring.py + tests/unit/ctl/test_risk_command.py/risk_support.py. Native13 bounded PASS; A70public4 clockNone. New2 expiry/clockendpoint controls test-only checkpoint, native baseline NEXT; genuine native refresh only, no clock/store/policy/default/exit relaxation. |'
text = text.replace(old_row, new_rows)
path.write_text(text, encoding='utf-8', newline='')
record = {'before_sha256': hashlib.sha256(before).hexdigest(), 'after_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'temporary_doc_lease_from_root': True, 'only_tracked_doc': 'docs/HANDOFF.md', 'native_cases_not_yet_executed': 2, 'source_risk_wiring_unchanged': True}
(HERE / 'test-handoff-receipt.json').write_text(json.dumps(record, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps(record))
