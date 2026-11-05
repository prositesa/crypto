"""Package narrow failed-rollback remedy without imports or native execution."""
import ast
import hashlib
import json
import sys
from pathlib import Path

base = Path(__file__).parent
text = (base / 'package_natural.py').read_text(encoding='utf-8')
text = text.replace("'_READY.json'", "'_READY_V2.json'")
sys.argv = ['package_natural.py', 'A']
exec(compile(text, str(base / 'package_natural.py'), 'exec'))
out = base / 'natural-producer-A'
rel = 'tests/unit/store/test_reader_abort_snapshot.py'
old = ast.parse((out / 'preserved221-before-A-SNAPSHOT-01/files' / rel).read_text(encoding='utf-8'))
new = ast.parse((out / 'files' / rel).read_text(encoding='utf-8'))
new.body = [node for node in new.body if not isinstance(node, ast.FunctionDef) or node.name != 'test_native_refused_rollback_retires_handle_and_new_store_reader_is_healthy']
assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
path = out / 'A_READY_V2.json'
packet = json.loads(path.read_text(encoding='utf-8'))
packet['narrow_remedy'] = {
    'finding': 'A-SNAPSHOT-01 P2, Root recorded main5b0c1bd51 before edits; IRc47bdfb6/testplan9d2a7c61 preserved',
    'original221': 'preserved221-before-A-SNAPSHOT-01/files/pins/A_READY/INDEPENDENT_SOURCE_REVIEW/A-SNAPSHOT-01-NATIVE-TEST-PLAN',
    'original_whole_test_AST': 'EXACT after removing ONLY appended new test; all original169 lines/functions/assertions retained',
    'source': 'On actual fixedROLLBACK Exception close/invalidate ReaderConnection and rethrow original error; if native close also raises, original rollback error is raised with close error as explicit cause. Callback/state already reset in finally. No arbitrary cleanup SQL or authorizer bypass.',
    'additional_test': 'Actual SQLite authorizer denies ONLY SQLITE_TRANSACTION/ROLLBACK, delegates original read_only_authorizer for all other actions. Real BEGIN+SELECT succeed; teardown is truly denied, exact nativeerror propagated, handle closed/reuse refused, fresh Store.open_reader sameDB returns original rows/query_only1 and still refuses writes.',
    'native_case_count': 44,
    'native_plan': 'FIRST freeze preservedA-v1 source221 with unchanged new rollback selector: it must expose closedFalse after nativeROLLBACK refusal; finally safely closes handle. This is a causal existingAPI baseline, unlike oldmain absentAPI. Then preciseV2 newcase and affected original43 plus originalStore reader scope on native x86/ARM via Root only; identities before/after. No native by author.',
    'Store_lifetime_note': 'Fresh recovery uses a new actual Store with same original Clock/path because existing Store grading retains closed reader entries and does not silently discard them. No change to Store lifecycle/grade under A lease.',
    'scope': 'A twofiles only; B_READY147/source unchanged; whole532/265consumer frozen. Finding remains OPEN for independent remedy disposition/native, no hardwall nativeclose/IO claim.',
    'static_history': 'Only new test nested-with Ruff error corrected; current Ruff/format2+strictmypy2 GREEN, native UNRUN.'
}
path.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'A_V2_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'source_test_total': packet['whole_source_plus_additional_test_add_delete'], 'whole_old_test_AST': 'EXACT'}))
