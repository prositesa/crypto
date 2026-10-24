from pathlib import Path
import json
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
archive=base/'linux-archives/P6-GROK-SOURCE'
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
assert manifest['head']=='b3ab9a91dde7dcd1535a330c3bae56cd97535bab'
parser=json.loads((base/'phase6-grok-continuation/parser/native-selection.json').read_text(encoding='utf-8'))
prep=json.loads((base/'p6-grok-prep/native-selection.json').read_text(encoding='utf-8'))
specs='tests/unit/brain/test_specs.py::'
defaults='tests/unit/config/test_defaults.py::'
loader='tests/unit/config/test_loader_fail_closed.py::'
selectors=[*parser,*prep['new_file_selectors'],*prep['affected_existing_selectors'],
 'tests/unit/brain/test_specs_grok.py',
 specs+'test_the_runner_can_call_the_delivered_providers_now_and_nothing_else',
 specs+'test_the_specs_are_frozen',
 specs+'test_the_binaries_are_started_by_their_absolute_pinned_path',
 specs+'test_no_spec_requires_a_forbidden_name',
 specs+'test_what_is_still_unverified_is_named_with_the_step_that_settles_it',
 defaults+'test_true_enables_a_provider_or_is_refused_with_its_reason[grok_cli]',
 defaults+'test_false_is_accepted_for_every_provider[grok_cli]',
 defaults+'test_a_provider_that_can_be_enabled_has_a_terms_chip_that_is_not_unavailable[grok_cli]',
 defaults+'test_default_equals_the_user_decision[provider.grok_cli.enabled]',
 defaults+'test_every_provider_id_has_an_enable_key_and_none_is_enabled_by_default',
 loader+'test_reserved_adapters_and_pending_providers_cannot_be_enabled_by_a_row',
 loader+'test_a_human_row_enables_grok_without_changing_its_default']
assert len(selectors)==len(set(selectors))
record={'head':manifest['head'],'selectors':selectors,'reason':'NEW_GROK_AND_CHANGED_SHARED_PROVIDER_ENUMERATION_OR_CONFIG_OR_PACKAGE_SCOPE','not_selected':'unchanged Codex2327 cohort; separately uncommitted Grok corpus/B6/S09','phase_acceptance':False}
(base/'phase6-grok-continuation/focused-selection.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
cmd=[sys.executable,'-I',str(base/'run_pinned_linux.py'),str(archive),'P6-GROK-FOCUSED',*selectors]
raise SystemExit(subprocess.run(cmd,cwd=root).returncode)
