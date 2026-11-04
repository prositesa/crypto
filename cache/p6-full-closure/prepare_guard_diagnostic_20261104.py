from pathlib import Path
import hashlib
import json

base = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure')
source = base / 'frozen_native.py'
target = base / 'frozen_native_short_failure_diagnostic.py'
text = source.read_text(encoding='utf-8')
old = "'--label',label,'--',*selectors]"
new = "'--label',label,'--','--tb=short',*selectors]"
assert text.count(old) == 1 and not target.exists()
target.write_text(text.replace(old, new), encoding='utf-8')
(base / 'GUARD-DIAGNOSTIC-TRACEBACK-ONLY-PROOF.json').write_text(json.dumps({'base_sha256': hashlib.sha256(source.read_bytes()).hexdigest(), 'wrapper_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'exact_text_change_only': {'old': old, 'new': new}, 'reason': 'Full B stopped at unreported failing case while recursive dataclass repr_args exhausted process; native count2+5 isolated2PASS does not reproduce, qualify actual preceding module order to surface failure with bounded traceback formatting', 'diagnostic_only': True, 'no_budget_resource_seed_policy_assertion_or_source_change': True, 'no_whole_gate_acceptance': True}, indent=2) + '\n', encoding='utf-8')
