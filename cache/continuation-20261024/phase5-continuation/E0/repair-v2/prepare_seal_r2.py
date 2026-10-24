"""Preserve first frozen seal and write a distinct corrected Sys-parent delta receipt."""
from pathlib import Path
import hashlib
import json

root = Path(__file__).resolve().parent
old = root / 'seal.py'
text = old.read_text(encoding='utf-8')
for before, after in (
    ("'_phase_5_pattern_covers', 'test_phase_5_dispatch_patterns_pin_every_named_future_source',", "'_phase_5_pattern_covers', 'test_phase_5_trade_face_frontier_covers_every_core_module_except_the_service', 'test_phase_5_dispatch_patterns_pin_every_named_future_source',"),
    ("('optional-r2', 'optional-r3')", "('optional-r2', 'optional-r3', 'optional-r4')"),
    ("statics[name]['ruff'] = {", "statics[name].setdefault('ruff', {"),
    ("'not_a_fabricated_raw_log': True}", "'not_a_fabricated_raw_log': True})"),
    ("'five-path-repair.patch'", "'five-path-repair-r2.patch'"),
    ("'native-selection.json'", "'native-selection-r2.json'"),
    ("'mutation-proposal.json', proposal", "'mutation-proposal-r2.json', proposal"),
    ("'final-source-review.json'", "'final-source-review-r2.json'"),
    ("'TRADEFACE_as_packages_false': True,", "'TRADEFACE_as_packages_false': True, 'future_control_parent': 'Not present; current preflight/marketcheck parents are pinned exact. When control/__init__.py is created the independent frontier forces its deliberate literal registration; no optional source widening or placeholder.',"),
):
    assert before in text, before
    text = text.replace(before, after)
target = root / 'seal_r2.py'
assert not target.exists()
target.write_text(text, encoding='utf-8')
provenance = {'original_seal_sha256': hashlib.sha256(old.read_bytes()).hexdigest(),
              'derivative_seal_sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
              'frozen_original_outputs_unchanged': True}
(root / 'seal-r2-generation.json').write_text(json.dumps(provenance, indent=2) + '\n', encoding='utf-8')
print(provenance)
