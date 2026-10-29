from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_2d4b76c0-7a4-30'
CACHE = ROOT / '.cache/p7-claude-provider/continuation-20261029'
source = WORK / 'tests/unit/scaffold/test_hypothesis.py'
assert hashlib.sha256(source.read_bytes()).hexdigest() == '567b9df409b22894d8292cabaffd262ab3503328f0d8b6a69ce959977426456b'
plugin = ROOT / '.venv/Lib/site-packages/_hypothesis_pytestplugin.py'
assert hashlib.sha256(plugin.read_bytes()).hexdigest() == '5b8df643a5394e86bfe608b710ff2534ac74f7192f4f81faa091356ad426f182'
audit = {
    'state': 'SOURCE_AUDIT_NOT_GATE_ACCEPTANCE', 'reviewer': '/root/p7_integrated_review',
    'hypothesis_version': '6.168.5', 'plugin_sha256': hashlib.sha256(plugin.read_bytes()).hexdigest(),
    'selection': 'hypothesis and not probes and not soak',
    'source_findings': ['Hypothesis registers marker in pytest_configure155-156 and adds it in collection430-440 before builtin marker selection', 'stateful.py506-510 marks generated runTest; TestCaseFunction subclasses pytest.Function and method unwrapping preserves detection'],
    'ast_inventory': {'modules': 57, 'given_definitions': 210, 'given_parameter_variants': 250, 'stateful_runTest': 1, 'ordinary_definitions_replayed_per_seed_before_fix': 943, 'ordinary_cases_statically_resolved': 2468, 'dynamic_ordinary_paramsets_not_counted': 23},
    'timeout_findings': ['A/B each had3 faulthandler dumps: risk at68%, then two nested seeds at85%', 'dots advanced to94% after both nested seeds; no F/E status symbols found', 'nested runs each >120s but <600s, not final hang or proven sole/dominant7200s cause'],
    'static_checks': {'AST': 'PASS', 'ruff_check': 'PASS', 'ruff_format_check': 'PASS'},
    'native': 'NOT_RUN_ON_NEW_DELTA', 'new_delta_integrated_review': 'OPEN',
}
(CACHE / 'seed-replay-source-audit.json').write_text(json.dumps(audit, indent=2) + '\n', encoding='utf-8')
path = WORK / 'docs/HANDOFF.md'
before = path.read_text(encoding='utf-8')
lines = before.splitlines()
for i, line in enumerate(lines):
    if line.startswith('- **Phase 7 owner change'):
        line = line.replace('NEXT diagnose exact timeout/seed replay without lowering properties/examples/seeds or increasing gate limits; claim any shared harness source before edit, preserve linux_gate.py ownership Claude/PR50.', 'NEXT qualify the bounded property-replay correction under native inclusion/exclusion and both actual seeds, then integrated review/current-source gate. Timeout sole cause remains UNPROVEN; preserve linux_gate.py ownership Claude/PR50.')
        line = line.replace('Earlier source review does not yet accept this prospective delta.', 'Current one-file delta IMPLEMENTED, not native-accepted: add nested marker conjunction and one real given/stateful/ordinary/probe/soak regression; all old test ASTs unchanged. AST/ruff-check/ruff-format GREEN, source567b9df4. New-delta integrated review OPEN; old review does not accept this change. seed-replay-source-audit.json records pinned plugin proof and57module/251property/943ordinary-def inventory.')
        lines[i] = line
    elif line.startswith('| Phase 7 Claude provider continuation |'):
        lines[i] = line[:-2] + ' Current claimed one-file correction IMPLEMENTED/source567b9df4; AST+ruff-check+format GREEN, all old test ASTs held; marker conjunction and real given/stateful/exclusion regression, native/new-delta review OPEN. NEXT validate correction/bothactualseeds before new whole gate; prior INFRA remains. |'
    elif line.startswith('- \u0627\u0644\u0633\u0627\u0628\u0639\u0629:'):
        lines[i] = line.replace('لم يبدأ تعديل المصدر بعد.', 'طُبق التصحيح المحدود مع شاهد فعلي لتشغيل الخصائص والحالات المتتابعة واستبعاد العادي والخارجي، ونجح فحص البنية والتنسيق؛ التحقق الفعلي والمراجعة لهذا التعديل لم يُنجزا بعد.')
assert path.read_text(encoding='utf-8') == before
path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
report = WORK / 'docs/evidence/phase-7/report.md'
text = report.read_text(encoding='utf-8')
needle = '\nEvidence directory'
assert needle in text
text = text.replace(needle, '''- The claimed direct gate prerequisite now limits nested fixed-seed replay to
  `hypothesis and not probes and not soak`. Pinned Hypothesis6.168.5 source confirms
  marking before deselection and generated state-machine `runTest` support.
  The previous57-module selection replayed943 ordinary definitions per seed along
  with251 property nodes. Seeds1/2, dev100, nested600s, outer suite and gate7200s remain.
  One real nested inclusion/exclusion regression was added; the original failing-property
  negative and every old test function AST are unchanged. AST/Ruff check/format pass;
  native validation and integrated review of this new delta are **OPEN**.

Evidence directory''', 1)
report.write_text(text, encoding='utf-8')
for args in [('git','diff','--check'), ('git','add','tests/unit/scaffold/test_hypothesis.py','docs/HANDOFF.md','docs/evidence/phase-7/report.md'), ('git','commit','-m','test(scaffold): replay only properties under fixed seeds'), ('git','push','origin','HEAD')]:
    subprocess.run(args, cwd=WORK, check=True)
head = subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip()
print(json.dumps({'implemented_commit': head, 'native': 'OPEN', 'new_delta_review': 'OPEN'}))
