from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-current-integration'
expected = sys.argv[1]

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W)

current_head = git('rev-parse', 'HEAD').decode().strip()
assert current_head in (expected, '503e00250') or current_head.startswith('503e00250')
assert not git('status', '--porcelain')
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
packet_bytes = (O / 'FUNDING_UNION_PACKET.json').read_bytes()
assert hashlib.sha256(packet_bytes).hexdigest() == '1f8d265304db7489d56057b7e4d199dff0eff4c51b1bd417ae280313b5a24fa4'
packet = json.loads(packet_bytes)
assert expected == '7307604d8f95cb285c48d468d74a5dcb69f6adae'
assert expected in json.dumps(packet)
print('EXACT_FUNDING_UNION_PACKET', json.dumps(packet)[:5000])
hf = W / 'docs/HANDOFF.md'
before_hf = hf.read_bytes()
text = before_hf.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
newline = '\r\n' if b'\r\n' in before_hf else '\n'
anchor = '## Now (current entries only)' + newline
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO ROOT/E11/UID/RECON/CLAUDE: Root resumes EXACT existing consumer integration after immutable funding union {expected}; E11 integration file lease ends. BEFORE test source edits, Root claims default test plus finite NEW tests/support/native_paper_cold.py only; actuale4 ARM26PASS15FAIL/CLEAN retained. Fix helper import boundary without deleting sys.modules/asserts and declare test-only plaintext at validated HTTP/stream settings construction before original factories. Product/source/config/permissions/functional waits and all original donor0/restore oracles held. Failed15 only after current affected qualification; no26 replay, first native40 funding/37copy still queued, no wholephase acceptance.\n'
text = text.replace(anchor, anchor + newline + entry.replace('\n', newline), 1)
if current_head == expected:
    assert hf.read_bytes() == before_hf
    hf.write_bytes(text.encode('utf-8'))
    for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim native default fixture repair after funding integration']):
        subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
else:
    assert git('rev-parse', 'HEAD^').decode().strip() == expected
    assert git('diff', '--name-only', expected, 'HEAD').decode().splitlines() == ['docs/HANDOFF.md']

test_path = W / 'tests/unit/service/test_default_paper_bootstrap.py'
old_test = test_path.read_bytes()
source = old_test.decode('utf-8').replace('\r\n', '\n')
pair = 'from tests.unit.service.test_native_paper_financial_source import (\n    actual_core,actual_unstarted_public_source)'
def replace_child(name: str, before: str, after: str) -> None:
    global source
    tree = ast.parse(source)
    matches = [n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    assert len(matches) == 1
    node = matches[0]
    assert isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
    lines = source.splitlines(keepends=True)
    section = ''.join(lines[node.lineno - 1:node.end_lineno])
    assert section.count(before) == 1
    lines[node.lineno - 1:node.end_lineno] = [section.replace(before, after, 1)]
    source = ''.join(lines)

replace_child('_COLD_CONSUMER', pair, 'from tests.support.native_paper_cold import (\n    actual_core,actual_unstarted_public_source)')
single = 'from tests.unit.service.test_native_paper_financial_source import actual_core\n'
replace_child('_MODULE_CONSUMER', single, 'from tests.support.native_paper_cold import actual_core\n')
typing_anchor = '    from trader.admin.ctl.market_source import BinanceMarketSource\n'
assert source.count(typing_anchor) == 1
source = source.replace(typing_anchor, '    from trader.adapters.binance.settings import BinanceReadSettings\n' + typing_anchor, 1)
start = '    original_http = create_transport\n    original_stream = create_stream_transport\n'
assert source.count(start) == 1
source = source.replace(start, start + '    original_read_settings = type(owner._read).transport_settings\n', 1)
marker = '    with monkeypatch.context() as patch:\n        patch.setattr(bootstrap_module, "create_transport", http)\n'
assert source.count(marker) == 1
wrapper = '''    def read_transport_settings(
        actual: BinanceReadSettings,
        *,
        trust_anchor_file: Path | None = None,
        allow_plaintext_loopback: bool = False,
    ) -> TransportSettings:
        assert actual is owner._read
        assert type(allow_plaintext_loopback) is bool
        return original_read_settings(
            actual, trust_anchor_file=trust_anchor_file, allow_plaintext_loopback=True
        )

    def declared_stream_settings(
        *,
        allowed_origins: frozenset[str],
        allow_plaintext_loopback: bool,
        compression: bool,
    ) -> StreamSettings:
        assert allowed_origins == frozenset(streams.origins.values())
        assert allow_plaintext_loopback is False
        return StreamSettings(
            allowed_origins=allowed_origins,
            allow_plaintext_loopback=True,
            compression=compression,
        )

'''
source = source.replace(marker, wrapper + marker + '        patch.setattr(type(owner._read), "transport_settings", read_transport_settings)\n        patch.setattr(bootstrap_module, "StreamSettings", declared_stream_settings)\n', 1)
helper = W / 'tests/support/native_paper_cold.py'
assert not helper.exists()
template = (R / '_wf/codex-01a187fc/templates/native_paper_cold.py').read_bytes()
for data in (source.encode('utf-8'), template):
    ast.parse(data.decode('utf-8'))
assert test_path.read_bytes() == old_test
test_path.write_text(source, encoding='utf-8')
helper.write_bytes(template)
record = {'base_union': expected, 'claim_head': git('rev-parse', 'HEAD').decode().strip(), 'prior_test_sha256': hashlib.sha256(old_test).hexdigest(), 'new_test_sha256': hashlib.sha256(test_path.read_bytes()).hexdigest(), 'new_helper_sha256': hashlib.sha256(template).hexdigest(), 'status': 'AUTHORING_TEST_FIXTURE_ONLY_NATIVE_FAILED15_UNRUN', 'product_unchanged': not git('diff', '--name-only', '--', 'src')}
assert record['product_unchanged']
(O / 'ROOT_FAILED15_FIXTURE_PREPARATION.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print('FAILED15_TEST_FIXTURE_PREPARED', json.dumps(record))
