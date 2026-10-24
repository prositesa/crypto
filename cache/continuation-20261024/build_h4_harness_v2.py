from pathlib import Path
import ast
import hashlib
import json

cache = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
old_dir = cache / 'h4-execution/harness'
new_dir = cache / 'h4-execution/harness-v2'
proposal_raw = (cache / 'h4-execution/harness-explicit-fail-proposal/proposal.json').read_bytes()
assert hashlib.sha256(proposal_raw).hexdigest() == '5f61bec7c8e2d95d5277cf18d122a6da66f2edbfc4e3b2617e974e09375ef994'
proposal = json.loads(proposal_raw)
raws = {}
for name, pin in proposal['all_four_frozen_scripts_unchanged'].items():
    raw = (old_dir / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == pin
    raws[name] = raw
old_fresh = raws['fresh_pytest.py'].decode('utf-8')
assert old_fresh.count(proposal['proposed_delta']['old']) == 1
fresh = old_fresh.replace(proposal['proposed_delta']['old'], proposal['proposed_delta']['new'], 1)
raws['fresh_pytest.py'] = fresh.encode('utf-8')
inner = raws['inner.py'].decode('utf-8')
needle = '            report["results"].append(entry)\n'
assert inner.count(needle) == 1
addition = '''            if row.get("recheck_restored") is True:
                if not entry["byte_exact_restored"] or not entry["whole_private_inventory_restored"]:
                    raise ValueError("Restore must succeed before an optional restored-source recheck")
                restored = run_pytest(label + "-restored", sorted(row["tests"]), {"path": row["path"], "kind": row["target_kind"], "sha256": sha(original)})
                restored["status"] = classify(restored, None, None)
                entry["restored_recheck"] = restored
                save(EVIDENCE / (label + ".restored-recheck.json"), restored, exclusive=True)
                prior = report["baselines"][row["_group"]]["proof"]
                if (restored["status"] != "BASELINE_PASS"
                    or restored["proof"]["collected_nodeids"] != prior["collected_nodeids"]
                    or restored["proof"]["profile"] != prior["profile"]
                    or restored["proof"]["effective_test_settings"] != prior["effective_test_settings"]
                    or inventory(WORK, gate.PRUNED_DIRECTORIES) != private_base):
                    raise ValueError("Restored-source recheck differs from the original green baseline")
'''
raws['inner.py'] = inner.replace(needle, addition + needle, 1).encode('utf-8')
new_dir.mkdir()
for name, raw in raws.items():
    ast.parse(raw)
    compile(raw, name, 'exec', dont_inherit=True)
    (new_dir / name).write_bytes(raw)
old_static = json.loads((old_dir / 'static-verification.json').read_bytes())
proof = {'status': 'ROOT_STATIC_REVIEWED_NATIVE_VALIDATION_PENDING', 'schema': 'h4-harness-v2',
         'proposal_sha256': hashlib.sha256(proposal_raw).hexdigest(),
         'scripts': {name: {'sha256': hashlib.sha256(raw).hexdigest(), 'old_sha256': old_static['pins'][name]['sha256']} for name, raw in raws.items()},
         'common_host_unchanged': True,
         'fresh_delta': 'Exact pytest.fail.Exception identity counts explicit pytest assertion failures; fake-named/subclass/noncall failures remain excluded. All primary/import/profile/origin checks unchanged.',
         'inner_delta': 'Only exact optional row recheck_restored=True adds a fresh ORIGINAL-target green recheck after finally byte/inventory restoration; same nodes/profile/settings/full inventory required and raw proof saved.',
         'resource_profile_install_unchanged': '6slots/7200pack/300child/offline/lockedLinux3.14.8/gate500',
         'old_frozen_packs_untouched': True, 'default_nonopted_rows': 'No extra recheck; existing execution path retained',
         'native_validation_pending': ['0413case baseline/assertion/restore3', 'C3 explicit pytest.fail primary cases'],
         'fresh_H4_credit': 0}
assert raws['common.py'] == (old_dir / 'common.py').read_bytes()
assert raws['host.py'] == (old_dir / 'host.py').read_bytes()
(new_dir / 'source-review.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
(new_dir / 'README.md').write_text('Cache-only H4 driver v2: two bounded changes described in source-review.json.\nNative validation remains pending. Original frozen drivers/results are untouched.\nOnly opted-in survivor041 gets an actual restored-source recheck; no routine replay of closed packs.\nExplicit pytest.fail assertion classification uses the locked pytest class identity.\nValueError/IndexError/Inexact and import/collection/setup/teardown failures remain zero-credit pending separate semantic review.\n', encoding='utf-8')
print(json.dumps(proof), flush=True)
