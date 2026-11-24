"""Repair only the three measured Portal-context causes in the first Linux RED."""

import ast
import hashlib
import json
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OUT = ROOT / "context-repair-r2"
OUT.mkdir(exist_ok=False)
target = REPO / "tests/architecture/test_tripwires.py"
before = target.read_bytes()
if hashlib.sha256(before).hexdigest() != "216b15128e91234527aa647f1a8b9bcefbeda4a4d4ad8ea8352ae414c34163f0":
    raise RuntimeError("Preserve current source: expected exact original Linux RED input")
(OUT / "before.py").write_bytes(before)
source = before.decode("utf-8")

def replace(old, new):
    global source
    if source.count(old) != 1:
        raise RuntimeError("Expected exactly one measured Portal context anchor: " + old[:100])
    source = source.replace(old, new, 1)

replace('"channel = _MarketChannel(self, symbols)",', '"channel = _MarketChannel(self, symbols, details=details)",')
replace('"self._frame = hw.market_channel_request(symbols, self._request_id)",', '"self._frame = hw.market_channel_request(symbols, self._request_id, details=details)",')
replace('''        ),
    )
    current = _portal_core_function(channel, "_current")''', '''        ),
    )
    for selected in (subscribe, constructor):
        assert [arg.arg for arg in selected.args.kwonlyargs] == ["details"]
        assert [ast.dump(value) for value in selected.args.kw_defaults if value is not None] == [
            ast.dump(ast.Constant(False))
        ]
    current = _portal_core_function(channel, "_current")''')
replace('''    assert len(findings) == 6
    assert apply_grants(findings, PORTAL_CORE_GRANTS + PORTAL_DISABLE_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_core_network_context''', '''    assert len(findings) == 7
    assert apply_grants(findings, PORTAL_CORE_GRANTS + PORTAL_DISABLE_GRANTS) == []
    with pytest.raises(AssertionError):
        _assert_portal_core_network_context''')
replace('''        ("PortalCoreClient", "subscribe", "self._market_channel is None", "True"),''', '''        ("PortalCoreClient", "subscribe", "self._market_channel is None", "True"),
        ("PortalCoreClient", "subscribe", "details=details", "details=False"),
        ("_MarketChannel", "__init__", "details=details", "details=False"),''')
replace('''    wait = _portal_core_function(relay, "_wait")
    _portal_core_calls(''', '''    waits = [
        node for node in relay.body
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "_wait"
    ]
    assert len(waits) == 1
    wait = waits[0]
    assert not wait.decorator_list
    expected_wait = ast.parse(
        "async def _wait[T](self, operation: asyncio.Task[T]) -> T:\\n    pass"
    ).body[0]
    assert isinstance(expected_wait, ast.AsyncFunctionDef)
    assert [ast.dump(row) for row in wait.type_params] == [
        ast.dump(row) for row in expected_wait.type_params
    ]
    assert ast.dump(wait.args) == ast.dump(expected_wait.args)
    assert wait.returns is not None
    assert expected_wait.returns is not None
    assert ast.dump(wait.returns) == ast.dump(expected_wait.returns)
    _portal_core_calls(''')
replace('''@pytest.mark.parametrize("fault", ["post-send", "idle", "query-cap", "join"])''', '''@pytest.mark.parametrize("fault", ["post-send", "idle", "query-cap", "join", "wait-type"])''')
replace('''        query.body[-2] = ast.Pass()
    else:
        finish = _portal_core_function(relay, "_finish")''', '''        query.body[-2] = ast.Pass()
    elif fault == "wait-type":
        wait = next(
            node for node in relay.body
            if isinstance(node, ast.AsyncFunctionDef) and node.name == "_wait"
        )
        assert isinstance(wait.type_params[0], ast.TypeVar)
        wait.type_params[0].name = "Foreign"
    else:
        finish = _portal_core_function(relay, "_finish")''')
ast.parse(source)
new = source.encode("utf-8")
target.write_bytes(new)
(OUT / "prepared.py").write_bytes(new)
(OUT / "proof.json").write_text(json.dumps({"status": "MEASURED_CONTEXT_REPAIR_ONLY_STATIC_PENDING_RUNTIME_UNRUN", "before_sha256": hashlib.sha256(before).hexdigest(), "prepared_sha256": hashlib.sha256(new).hexdigest(), "source_changes": [], "pending_source_defect": "server.py207 actual ASCII read outside original source lease; not waived", "original_archive_sha256": "1ef3bcf5315336be5da123c0fd4fa29022a9074d0d3b76aca8a5c38f8621630b"}, indent=2) + "\n", encoding="utf-8")
print("Measured Portal context repairs prepared; no product source or shared helper relaxation")
