from pathlib import Path
import hashlib
import json
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
archive=base/'linux-archives/P6-GROK-CORPUS27'
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
assert manifest['head']=='7664700b49aeb6215b243d65a86b4fbc4e2a25b6'
old=json.loads((base/'linux-archives/P6-GROK-SOURCE/manifest.json').read_text(encoding='utf-8'))
native145=json.loads((base/'phase6-grok-continuation/native-verification.json').read_text(encoding='utf-8'))
assert native145['actual_passed']==145 and native145['source_unchanged'] is True
checkpoint=json.loads((base/'phase6-grok-continuation/programming-checkpoint.json').read_text(encoding='utf-8'))
assert all(manifest['files'][p]==old['files'][p] for p in checkpoint['files']), 'Grok13 changed; do not reuse blindly'
fixtures=sorted((archive/'source/tests/fixtures/brain/grok_cli').glob('*.json'))
assert len(fixtures)==27 and not any(p.name.startswith('s09-') for p in fixtures)
conformance='tests/unit/brain/test_fixture_conformance.py::'
selectors=[]
for path in fixtures:
 for name in ('test_a_file_sits_in_its_provider_folder_and_starts_with_its_scenario','test_every_fixture_gives_the_outcome_it_names','test_every_call_fixture_makes_a_valid_wire_result'):
  selectors.append(conformance+name+'[grok_cli/'+path.stem+']')
selectors += [conformance+x for x in [
 'test_every_provider_has_captured_s01_s02_and_s10_or_s11[grok_cli]',
 'test_a_synthetic_version_mismatch_says_why_it_is_synthetic[grok_cli]',
 'test_every_cell_names_its_provenance_its_source_and_how_it_was_made',
 'test_every_expected_reason_is_the_matrix_reason',
 'test_only_the_cells_the_matrix_names_are_not_applicable_and_each_says_why',
 'test_an_answer_comes_only_with_no_reason_and_never_from_free_text',
 'test_the_captured_streams_parse_without_a_fault',
 'test_no_fixture_holds_an_email_a_token_an_id_or_a_cost',
 'test_the_readme_names_the_cache_source_and_the_rules']]
record={'head':manifest['head'],'selectors':selectors,'new_fixture_files':27,'native145_source_paths_unchanged':True,'acceptance_test_not_run':'test_the_corpus_has_one_file_per_cell_and_nothing_else remains a known OPEN S09 obligation (110/111), no waiver or skip introduced','full_corpus_acceptance':False}
(base/'phase6-grok-continuation/corpus/focused-selection.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
cmd=[sys.executable,'-I',str(base/'run_pinned_linux.py'),str(archive),'P6-GROK-CORPUS27',*selectors]
raise SystemExit(subprocess.run(cmd,cwd=root).returncode)
