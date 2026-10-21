"""Cache-only finite startup oracle repair; never imports or executes product code."""

from pathlib import Path
import ast
import difflib
import hashlib
import json
import textwrap

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
REL = Path("tests/unit/ctl/test_market_loopback_hub.py")
original = (ROOT / REL).read_bytes()
text = original.decode("utf-8")
old_assert = '    assert set(first[("f", "/market/stream")]["params"]) == {"!markPrice@arr@1s", "tradingSession"}'
new_assert = '''    # The watch update may precede or follow the first subscriber batch.
    assert set(first[("f", "/market/stream")]["params"]) in (
        {"!markPrice@arr@1s", "tradingSession"},
        {"!markPrice@arr@1s", "tradingSession", "btcusdt@kline_1m"},
    )'''
assert text.count(old_assert) == 1
text = text.replace(old_assert, new_assert)
text = text.replace(
    "from trader.admin.ctl import app\n",
    "from trader.adapters.binance.stream_names import BinanceStreamCatalog\n"
    "from trader.admin.ctl import app\n",
)
text = text.replace(
    "from trader.admin.ctl.market_wiring import MarketContext\n",
    "from trader.admin.ctl.market_wiring import MarketContext\n"
    "from trader.marketdata.subscriptions import ControlLedger, ReplyVerdict\n",
)
text = text.replace(
    "from trader_domain.market_models import StreamHost\n",
    "from trader_domain.market_models import StreamHost\n"
    "from trader_domain.market_ports import ControlReply, ControlReplyKind\n"
    "from trader_domain.stream_seam import ControlMethod\n",
)
text += '''

def test_a_watch_update_after_the_first_batch_keeps_the_original_list_echo() -> None:
    """A base batch in flight and the later kline delta each retain their own LIST wish."""
    ledger = ControlLedger(BinanceStreamCatalog())
    base = ("!markPrice@arr@1s", "tradingSession")
    watched = (*base, "btcusdt@kline_1m")
    initial = ledger.plan_batch(base)
    assert [(item.method, item.params, item.request_id) for item in initial] == [
        (ControlMethod.SUBSCRIBE, base, 1),
        (ControlMethod.LIST_SUBSCRIPTIONS, (), 2),
    ]
    changed = ledger.plan_batch(watched)
    assert [(item.method, item.params, item.request_id) for item in changed] == [
        (ControlMethod.SUBSCRIBE, ("btcusdt@kline_1m",), 3),
        (ControlMethod.LIST_SUBSCRIPTIONS, (), 4),
    ]
    assert ledger.sent == frozenset(watched)
    assert ledger.pending == 4
    assert not ledger.settled(watched)
    acknowledged = ledger.on_reply(ControlReply(kind=ControlReplyKind.ACK, request_id=1))
    assert acknowledged.verdict is ReplyVerdict.ACKNOWLEDGED
    first_list = ledger.on_reply(
        ControlReply(kind=ControlReplyKind.LISTING, request_id=2, streams=base)
    )
    assert first_list.verdict is ReplyVerdict.LISTED
    assert first_list.failure is None
    assert not ledger.settled(watched)
    acknowledged = ledger.on_reply(ControlReply(kind=ControlReplyKind.ACK, request_id=3))
    assert acknowledged.verdict is ReplyVerdict.ACKNOWLEDGED
    final_list = ledger.on_reply(
        ControlReply(kind=ControlReplyKind.LISTING, request_id=4, streams=watched)
    )
    assert final_list.verdict is ReplyVerdict.LISTED
    assert final_list.failure is None
    assert ledger.settled(watched)
    assert ledger.pending == 0
    assert ledger.next_request_id == 5
    assert ledger.plan_batch(watched) == ()


def test_a_watch_update_before_the_first_batch_is_subscribed_together() -> None:
    """When the current wish already includes the kline, one exact initial batch carries it."""
    ledger = ControlLedger(BinanceStreamCatalog())
    watched = ("!markPrice@arr@1s", "tradingSession", "btcusdt@kline_1m")
    initial = ledger.plan_batch(watched)
    assert [(item.method, item.params, item.request_id) for item in initial] == [
        (ControlMethod.SUBSCRIBE, watched, 1),
        (ControlMethod.LIST_SUBSCRIPTIONS, (), 2),
    ]
    assert ledger.sent == frozenset(watched)
    assert ledger.pending == 2
    assert not ledger.settled(watched)
    acknowledged = ledger.on_reply(ControlReply(kind=ControlReplyKind.ACK, request_id=1))
    assert acknowledged.verdict is ReplyVerdict.ACKNOWLEDGED
    final_list = ledger.on_reply(
        ControlReply(kind=ControlReplyKind.LISTING, request_id=2, streams=watched)
    )
    assert final_list.verdict is ReplyVerdict.LISTED
    assert final_list.failure is None
    assert ledger.settled(watched)
    assert ledger.pending == 0
    assert ledger.next_request_id == 3
    assert ledger.plan_batch(watched) == ()
'''

target = HERE / "candidates-v1" / REL
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(text.encode("utf-8"))
preimage = HERE / "preimages" / REL
preimage.parent.mkdir(parents=True, exist_ok=True)
if preimage.exists():
    assert preimage.read_bytes() == original
else:
    preimage.write_bytes(original)
(HERE / "candidate-v1.patch").write_text(
    "".join(difflib.unified_diff(original.decode("utf-8").splitlines(keepends=True),
                                 text.splitlines(keepends=True), fromfile=str(REL), tofile=str(REL))),
    encoding="utf-8",
)
old = ast.parse(original)
new = ast.parse(text)
old_defs = {item.name: item for item in old.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
new_defs = {item.name: item for item in new.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
changed_name = "test_the_whole_check_runs_on_the_real_stack_over_loopback_and_leaves_nothing_behind"
for name, node in old_defs.items():
    if name != changed_name:
        assert ast.dump(node, include_attributes=False) == ast.dump(new_defs[name], include_attributes=False), name
old_test, new_test = old_defs[changed_name], new_defs[changed_name]
old_assert_ast = ast.parse(old_assert.strip()).body[0]
new_assert_ast = ast.parse(textwrap.dedent(new_assert)).body[0]
replaced = 0
for index, item in enumerate(new_test.body):
    if ast.dump(item, include_attributes=False) == ast.dump(new_assert_ast, include_attributes=False):
        new_test.body[index] = old_assert_ast
        replaced += 1
assert replaced == 1
assert ast.dump(old_test, include_attributes=False) == ast.dump(new_test, include_attributes=False)
old_assign = [ast.dump(item, include_attributes=False) for item in old.body if isinstance(item, (ast.Assign, ast.AnnAssign))]
new_assign = [ast.dump(item, include_attributes=False) for item in new.body if isinstance(item, (ast.Assign, ast.AnnAssign))]
assert old_assign == new_assign
receipt = {
    "schema": "same-r11-loopback-first-subscription-cache-candidate-v1",
    "tracked_relative_path": REL.as_posix(),
    "original_sha256": hashlib.sha256(original).hexdigest(),
    "candidate_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    "only_original_definition_delta": "Exactly the finite initial fstream market SUBSCRIBE-set assertion; restored AST equals original test.",
    "all_other_original_definitions_ast_exact": True,
    "all_original_constants_ast_exact": True,
    "added_test_definitions": sorted(set(new_defs) - set(old_defs)),
    "new_test_count": 2,
    "no_product_import_test_execution_or_tracked_edit": True,
}
(HERE / "candidate-v1-proof.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt, indent=2))
