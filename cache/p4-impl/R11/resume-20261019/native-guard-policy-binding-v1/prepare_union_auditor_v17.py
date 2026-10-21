from pathlib import Path

HERE = Path(__file__).resolve().parent
body = (HERE / 'audit_focus_union211_v14.py').read_text()
body = body.replace('candidate-bundle-v14-pinned.json', 'candidate-bundle-v17-pinned.json').replace('ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300', 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8')
body = body.replace("'_host_v14.py'", "'_host_v17.py'").replace("'_linux_v14.py'", "'_linux_v17.py'")
body = body.replace('cache-v14-union211-completed-audit-v1.json', 'cache-v17-union211-completed-audit-v1.json').replace('cache-v14-completed-union211-audit', 'cache-v17-completed-union211-audit')
before = 'def main():\n'
assert body.count(before) == 1
extra = '''def red_passes():
    record_path = HERE / 'cache-v14-terminal-RED-preserved-v1.json'
    assert sha(record_path) == 'cbc2c3c38e82cb6d4b2bedd939194975eb96bc67808e169b4002698f4ec04b8e'
    red = json.loads(record_path.read_text())
    run = ROOT / '.cache/linux-gate/R11-GUARD-BINDING-FOCUSED211/run-0001'
    assert sha(run / 'run.log') == red['raw_sha256'] == '17f6b9a24e695326720d696cfecaf8fbd860da1bec99da9c98103cfa506b934b'
    assert sha(run / 'summary.json') == red['summary_sha256']
    raw = (run / 'run.log').read_text(encoding='utf-8')
    ids = re.findall(r'^(tests/\\S+) PASSED$', raw, flags=re.MULTILINE)
    assert ids == red['passed52_nodeids'] and len(set(ids)) == 52
    summary = json.loads((run / 'summary.json').read_text())
    assert summary['verdict'] == 'RED' and summary['steps']['run']['exit'] == 1
    assert red['collected'] == 176 and red['executed_failed'] == 1
    assert red['collected_not_executed_due_to_maxfail'] == 123
    prior_bundle_path = HERE / 'candidate-bundle-v14-pinned.json'
    assert sha(prior_bundle_path) == red['bundle_sha256'] == 'ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300'
    prior_bundle = json.loads(prior_bundle_path.read_text())
    new_test = 'tests/unit/ctl/test_native_guard_policy_binding.py'
    assert all(row['candidate_sha256'] == prior_bundle['paths'][name]['candidate_sha256'] for name, row in bundle['paths'].items() if name != new_test)
    assert all(sha(Path(row['candidate'])) == row['candidate_sha256'] for row in prior_bundle['paths'].values())
    return {'label': summary['label'], 'actual_passed': 52, 'nodeids': ids, 'raw_sha256': red['raw_sha256'], 'summary_sha256': red['summary_sha256'], 'verdict_remains': 'RED', 'one_original_fixture_failure_remains_RED': red['pytest_report']['failures'], 'reason_individual52_results_can_be_reused': 'All source6 bytes and shared module imports/helpers/functions for these52 are AST exact in v17. Only the failed, disjoint anchor fixture function changed; its repaired case runs in159.', 'original_count_metadata': 211, 'actual_collected': 176, 'original_not_executed': 123}


'''
body = body.replace(before, extra + before)
body = body.replace("    first = one_run('focused211', 'R11-GUARD-BINDING-FOCUSED211', 176, 211)", "    first = red_passes()")
body = body.replace("    second = one_run('missing35', 'R11-GUARD-BINDING-MISSING35', 35, 35)", "    second = one_run('repaired159', 'R11-GUARD-BINDING-REPAIRED159', 159, 159)")
needle = "    proofs = {\n"
assert body.count(needle) == 1
body = body.replace(needle, needle + "        'candidate-v17-one-fixture-AST-proof-v1.json': '49828d7c45930813467289b4b1510121838d019e05c90110cfabd096ca5afe45',\n        'statics-v17/receipt.json': '5aa4fb60eb59c09631f73f461b152053ef45b78e95a912773888d2126014464e',\n        'guard-v14-independent-full-ast-peer-01a16039.json': '0409b1c5b90fbd92be31008e0be9d0f3ad63de6e02bd628688beb42c797551c9',\n        'guard-v14-source-test-peer-review-01a16039.json': 'c64a39e442b2108cfefaea714931a62501e11513c4b8560317a5118224cf9548',\n        'guard-v17-fixture-delta-peer-01a16039.json': '766880728b3af76d4ec3a3e7e4fd310da0700de2a917ede8d5950adadc85f2ea',\n")
body = body.replace("Original first label/expected_cases211 preserved verbatim; actual first collected/passed176 only. Omitted native-risk-config35 ran once in a separate disjoint terminal run. No first176 rerun or retrospective raw rewrite.", "Original label/expected211 preserved; first collected176, passed52, failed1, unexecuted123. Omitted native-risk-config35 and all remaining cases ran once in repaired159. Original RED remains RED. The final211 count is the disjoint successful-ID union52+159, with exact unchanged prerequisites for the52; no rerun52 or raw rewrite.")
body = body.replace("'adoption_or_whole_gate_acceptance': False,", "'adoption_or_whole_gate_acceptance': False, 'clock_sibling_boundary': 'Synthetic prepared-decision with actual owned guard/account/config. Invalidation sibling proves financial-anchor independence only; no native current clock, temporal policy, ENTRY or execution authority is established or bypassed.',")
out = HERE / 'audit_focus_union211_v17.py'
assert not out.exists()
out.write_text(body, encoding='utf-8')
