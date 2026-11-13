from pathlib import Path
import ast
import copy
import datetime
import hashlib
import json
import subprocess
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
C = B / 'root-remaining235-v1/failed3-mapping-repair-v1'
BEFORE = B / 'root-remaining235-v1/failed3-mapping-claim-v2/BEFORE'
E = B / 'root-remaining235-v1/failed3-mapping-preservation-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
cp = (C / 'CHECKPOINT.json').read_bytes()
assert sha(cp) == '9c414811ed7a5d617236e15a257432562a228a80f567e0a641f46cb31baf7f11'
q = json.loads(cp)
assert sha((C / 'PROOF.json').read_bytes()) == q['proof_sha256']
proof = json.loads((C / 'PROOF.json').read_text(encoding='utf-8'))
assert sha((C / 'static-001/RESULT.json').read_bytes()) == q['static_sha256']
core = 'tests/unit/service/test_brain_current_status.py'
native = 'tests/safebox/attestd/test_current_status_native_execution.py'
for n, hashes in q['sources'].items():
    assert sha((W / n).read_bytes()) == hashes['sha256']
    assert sha((BEFORE / n).read_bytes()) == hashes['before_sha256']
for n, pin in proof['all_fixed_source_dependencies_before_after'].items():
    assert sha((W / n).read_bytes()) == pin, n
old = (BEFORE / native).read_bytes()
new = (W / native).read_bytes()
added_import = b'from trader_domain.brain_wire import BrainReason\n'
old_reason = b'                    assert report.reason.value == "CLI_ERROR"\n'
new_reason = b'                    assert report.reason is BrainReason.CLI_ERROR\n'
extra = b'                    assert report.version_ok is None\n                    assert report.auth_method is None\n                    assert report.reason is BrainReason.CLI_ERROR\n'
assert new.count(added_import) == new.count(extra) == old.count(old_reason) == 1
inverse = new.replace(added_import, b'', 1).replace(extra, b'', 1).replace(new_reason, old_reason, 1)
assert inverse == old
ta = ast.parse((BEFORE / core).read_text(encoding='utf-8'))
tb = ast.parse((W / core).read_text(encoding='utf-8'))
dump = lambda n: ast.dump(n, include_attributes=False)
get = lambda t: next(n for n in t.body if isinstance(n, ast.FunctionDef) and n.name == 'retire_current_from_native')
a, b = get(ta), get(tb)
assert dump(a.body[1]) == dump(b.body[1])
assert isinstance(b.body[2], ast.If)
assert [dump(n) for n in a.body[2:4]] == [dump(n) for n in b.body[2].body]
assert [dump(n) for n in a.body[4:]] == [dump(n) for n in b.body[3:]]
ta.body.remove(a)
tb.body.remove(b)
assert dump(ta) == dump(tb)
assert proof['bridge_callers_before_after'] if 'bridge_callers_before_after' in proof else proof['Core_helper_callers_before_after'] == q['failed_selectors']
E.mkdir()
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
review = {
    'utc': stamp, 'reviewer': 'Root, independent of source2 author',
    'status': 'SOURCE_ONLY_C0_EXACT_FAILED3_FIXTURE_MAPPING',
    'checkpoint': sha(cp), 'sources': q['sources'],
    'actual_original': '9f1f8f2d actual3FAIL232PASS/CLEAN retained; no runtime cure inferred',
    'independent_checks': ['Native whole-byte inverse exact import/oracle/strictadded3 only', 'Core all-other AST exact, original decoder/client/report/runtime call statements exact', 'Original output SHA assertion AST exact under correct schema branch', 'Closed actual Refused verified by original Runner read_output without descriptors; no invented terminal/hash/report/cleanup', 'Author exact static2 PASS13e4 and affected ONLY two functions/3cases; all product/deadlines and prior passing232 fixed'],
    'next': 'Root MF one existing FILE -> commit/currentPG -> only actualfailed3; formal/default/native/full6 OPEN',
}
rp = B / 'integrated-review-v1/DELTA_NATIVE_FAILED3_MAPPING_REVIEW.json'
assert not rp.exists()
rp.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8', newline='\n')
rsha = sha(rp.read_bytes())
mp = W / 'src/trader_safebox/data/MANIFEST.toml'
mold = mp.read_bytes()
assert sha(mold) == '872f4133097f7d413527ee3a628afc69179bf869e131fd132361252a3ce30fb0'
m = tomllib.loads(mold.decode('utf-8'))
assert len(m['file']) == 321
rows = [row for row in m['file'] if row['path'] == native]
assert len(rows) == 1 and rows[0]['kind'] == 'FILE'
assert rows[0]['sha256'] == sha(old)
assert mold.count(sha(old).encode('ascii')) == 1 and sha(new).encode('ascii') not in mold
mnew = mold.replace(sha(old).encode('ascii'), sha(new).encode('ascii'), 1)
assert mnew.replace(sha(new).encode('ascii'), sha(old).encode('ascii'), 1) == mold
mm = tomllib.loads(mnew.decode('utf-8'))
undo = copy.deepcopy(mm)
next(row for row in undo['file'] if row['path'] == native)['sha256'] = sha(old)
assert undo == m
physical = {}
for row in mm['file']:
    name = row['path']
    assert name != 'deploy/router/bootstrap.toml' and not Path(name).is_absolute() and '..' not in Path(name).parts
    physical[name] = sha((W / name).read_bytes())
    assert physical[name] == row['sha256'], name
assert len(physical) == 321 and mp.read_bytes() == mold
mp.write_bytes(mnew)
(E / 'BEFORE_MANIFEST.toml').write_bytes(mold)
(E / 'AFTER_MANIFEST.toml').write_bytes(mnew)
(E / 'MANIFEST_PROOF.json').write_text(json.dumps({'before': sha(mold), 'after': sha(mnew), 'sole_existing_FILE': native, 'row_count': 321, 'byte_and_deep_inverse_exact': True, 'all321physical': physical, 'all_kinds_PIN_INVARIANT_order_7locks_fixed': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
lp = W / 'docs/spec/mistakes-ledger.md'
lo = lp.read_bytes()
heading = '### 2026-11-13 Codex / Phase6: a fixture confused output and refused reply schemas'
assert heading not in lo.decode('utf-8')
entry = ('\n\n' + heading + '\n\nActual remaining235 ROOT9f1f8f2d/raw329b reported232PASS3FAIL/CLEAN, retained unchanged. Two postcleanup cases reached real terminal/EOF/closed HelperSession/slot and debt release/Core consumption but asserted bare CLI_ERROR instead of the authoritative BrainReason.CLI_ERROR value PROV.CLI_ERROR. The preflight no-grant/no-native/no-descriptor refusal reached an existing test bridge that indexed output-only SHA fields; its KeyError prevented the original report, so runtime.close correctly retained debt. No product defect was demonstrated.\n\n'
         'Before-edit claim797692fc permits only two existing test files. Native46118 uses exact enum identity and strengthens the refusal report unknown version/authentication checks. Core3a59 preserves the original decoder/client/_current_report/runtime consumer and output SHA assertions; the disjoint closed Refused branch checks empty supplied bytes through original read_output(row, []). No fake terminal, hashes, cleanup, report or caught debt refusal. Whole inverses/other AST/case counts and bridge callers unchanged; exact static2 PASS13e4, Root source-only review' + rsha + '. Root updates only the existing Native FILE row77c1->46118; all321 rows/kinds/PIN/INVARIANT/order/locks and physical hashes match. Only failed3 runtime is next, passing232 not replayed. Formal54/native/default/merge/deploy/fullPhase6 remainOPEN. Claim-v1 helper safely refused an obsolete Arabic summary selector before any tracked write; claim-v2 is the published797692fc scope.\n')
assert lp.read_bytes() == lo
lp.write_text(lo.decode('utf-8').rstrip() + entry, encoding='utf-8', newline='\n')
hp = W / 'docs/HANDOFF.md'
ho = hp.read_bytes()
parts = ho.decode('utf-8').split('\n\n')
ids = [i for i, x in enumerate(parts) if x.startswith('ANSWER ') and 'CURRENTSTARTUP' in x]
assert len(ids) == 1
parts[ids[0]] = (f'ANSWER {stamp} TO ROOT / STARTUP OWNERS: CURRENTSTARTUP failed3 fixture mapping SOURCE2 FROZEN/PRESERVED afterclaim797692fc, parentRootGitHF/index/MF; sourceauthorHOLD. Coretest3a59/Native46118/checkpoint9c414811/static2PASS13e4/proofe689/RootSOURCE_C0' + rsha + '/MF' + sha(mnew) + '. Only exact authoritative reason enum and existing fixture bridge closed Refused/no-output mapping; unchanged original decoder/read_output/_current_report/runtime consumer, output SHA/native terminal/EOF/FD/debt/currentness/assertions/payloads/deadlines/products retained. MF sole existing Native FILE row77c1->46118, all321 physical/kinds/PIN/INVARIANT/order/7locks and inverse exact. Actual remaining235 H0c6a/T9d88/2513 stays3FAIL232PASS/CLEAN ROOT9f1f8f2d/raw329b, no cure inferred; passing232 scope custody67cc retained, old243 interrupted/incomplete preserved. Prior subject2PASS922802c0/Core4PASS98fd/newpipe1PASS6a1fb/healthy6 retained separately. NEXT freeze committedH/T -> original full effectivePG -> ONLY two functions/3actualfailed cases. Formal54/currentwholeaffected/nativeUID/default/VERSIONhistory/finaltrain/integratedacceptance/verifiedmerge/release/deploy/full6 OPEN. Portal194source9held/new74 diagnostic separate; HTTP new5claimdced separate branch active. Effective6/currentanswers2b73 held, actualprovider signins/Kimirenewal/canaries/probes BLOCKEDuntilP7P8acceptance; no earlyask/fakeGREEN. Source/docs ordinary pushed, originalsyncLOCK_HELD/no break/ignoredcachememorymirrorUNCONFIRMED. Evidence root-remaining235-v1/failed3-mapping-claim-v2 and failed3-mapping-repair-v1/preservation-v1; earlier v1 HFselector refusal had no tracked writes.')
lines = '\n\n'.join(parts).splitlines()
prefix = '| P6 genuine current-account STARTUP STATUS vertical |'
ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
assert len(ids) == 1
lines[ids[0]] = prefix + ' RootCodex01a1d35d-6f16 / Source2HOLD +RootGitHF/MF / win-naji; codex/p6-current-status-startup Draft193 | Actual2353FAIL232PASS/CLEAN9f1f retained; fixturemapping2 Core3a59/Native46118/static13e4/RootC0' + rsha[:8] + '/MF' + sha(mnew)[:8] + '/321held PRESERVED. Original product/nativecleanup/deadlines fixed; currentPG then ONLY failed3 next. No passing232 replay; formal54/native/default/VERSION/release/full6OPEN. |'
end = lines.index('## Now (current entries only)')
ids = [i for i, s in enumerate(lines[:end]) if s.startswith('- انتهى فحص٢٣٥ حالة')]
assert len(ids) == 1
lines[ids[0]] = '- اجتاز تصحيح الحالات الثلاث الفحوص الثابتة ومراجعة المصدر، وحُفظ مع تحديث بصمته دون تعديل المنتج. التالي الفحص السابق ثم الحالات الثلاث وحدها؛٢٣٢ نجاحًا محفوظة، والقبول الشامل والمرحلة٦ مفتوحان.'
assert hp.read_bytes() == ho
hp.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
paths = [core, native, 'src/trader_safebox/data/MANIFEST.toml', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md']
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).strip()
changed = subprocess.check_output(['git', 'diff', '--name-only'], cwd=W).decode().splitlines()
assert set(changed) == set(paths), changed
subprocess.run(['git', 'add', '--', *paths], cwd=W, check=True)
assert set(subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=W).decode().splitlines()) == set(paths)
subprocess.run(['git', 'commit', '-m', 'test(p6): map original refused status and authoritative reason in native fixtures'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
tree = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=W).decode().strip()
subprocess.run(['git', 'push', 'origin', 'codex/p6-current-status-startup'], cwd=W, check=True)
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/codex/p6-current-status-startup'], cwd=R).decode().split()[0] == head
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
(E / 'RESULT.json').write_text(json.dumps({'head': head, 'tree': tree, 'sources': q['sources'], 'MF': sha(mnew), 'Root_source_review': rsha, 'all321physical': True, 'runtime_not_run': True, 'next': 'originalPG then failed3 only'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('NATIVE_FAILED3_MAPPING_PRESERVED', head, tree, sha(mnew), rsha)
