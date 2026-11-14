from pathlib import Path
from datetime import datetime,timezone
import json,ast
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal')
block='''


def _release_schema_method(source: str, owner: str, member: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    tree = ast.parse(source)
    kind = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == owner)
    return next(
        node for node in kind.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == member
    )


def _assert_release_schema_read_contract(sources: dict[str, str]) -> None:
    wire = ast.unparse(ast.parse(sources["wire"]))
    assert "RELEASE_SCHEMAS = 'release.schemas'" in wire
    assert "AdminVerb.RELEASE_SCHEMAS: _RELEASE_READ" in wire
    assert "_RELEASE_READ" in wire and "frozenset({ROOT_UID})" in wire
    request = _release_schema_method(sources["wire"], "ReleaseSchemasRequest", "__absent__") if False else None
    assert request is None  # No product import or request construction in this AST guard.
    tree = ast.parse(sources["wire"])
    kind = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ReleaseSchemasRequest")
    assert [n.target.id for n in kind.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)] == ["verb"]
    core = ast.unparse(_release_schema_method(sources["runtime"], "ExecutionStoreRuntime", "read_core_schema"))
    assert "await WriterThread.read_snapshot(owner, capture, timeout_ms=remaining_ms)" in core
    assert "observe_schema(reader, clock)" in core
    assert "core_schema_fact(" not in core and ".call(" not in core
    assert "deadline_ns - started" in core and "_RELEASE_READER_CHECK_ORIGIN" in core


def _assert_release_schema_retained_budget(sources: dict[str, str]) -> None:
    read = ast.unparse(_release_schema_method(sources["reads"], "SchemaReads", "read"))
    pair = ast.unparse(_release_schema_method(sources["reads"], "SchemaReads", "_pair"))
    market = ast.unparse(_release_schema_method(sources["reads"], "SchemaReads", "_market"))
    assert "started + budget * NS_PER_MS" in read
    assert "budget * NS_PER_MS" not in pair
    assert "self.runtime.read_core_schema(deadline_ns=deadline)" in pair
    assert "await self._market(deadline)" in pair
    assert "job.start(self.runtime.market_schema_fact, deadline_ns=deadline)" in market
    assert "await job.collect(deadline_ns=deadline)" in market
    assert "self.runtime.market_schema_fact()" not in market
    assert "asyncio.shield(self._cleanup)" in market
    assert "proof[0].__code__ is not proof[1]" in pair
    assert pair.index("proof[0].__code__") < pair.index("not proof[0]()")


def _assert_release_schema_native_retirement(sources: dict[str, str]) -> None:
    retire = ast.unparse(_release_schema_method(sources["composition"], "_AdminLifetime", "_retire"))
    constructor = ast.unparse(_release_schema_method(sources["composition"], "_AdminLifetime", "__init__"))
    close = ast.unparse(_release_schema_method(sources["app"], "_ResourceClose", "_run"))
    assert "(self._schemas, *self._jobs)" in retire
    assert "await job.reap()" in retire
    assert "constructor.__code__ is not code" in constructor
    assert constructor.index("constructor.__code__") < constructor.index("self._schemas = kind(store)")
    assert close.index("await factory.reap()") < close.index("self._ports.store.close")
    module = ast.parse(sources["reads"])
    line = {node.name: node.lineno for node in module.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))}
    assignments = {
        target.id: node.lineno
        for node in module.body if isinstance(node, ast.Assign)
        for target in node.targets if isinstance(target, ast.Name)
    }
    assert line["SchemaReads"] < assignments["_SCHEMA_OPERATIONS"]
    assert line["StoreAdminReads"] < assignments["_SCHEMA_OPERATIONS"]
    assert assignments["_SCHEMA_OPERATIONS_ORIGIN"] < assignments["_SCHEMA_CHECK"]
    assert line["_schema_operations_current"] < assignments["_SCHEMA_CHECK"]


def _release_schema_sources() -> dict[str, str]:
    paths = {
        "wire": "trader_domain/admin_wire.py",
        "runtime": "trader/store/runtime.py",
        "reads": "trader/sys/service/admin_reads.py",
        "composition": "trader/sys/service/admin_composition.py",
        "app": "trader/sys/service/app.py",
    }
    return {name: (SRC_ROOT / path).read_text(encoding="utf-8") for name, path in paths.items()}


def test_release_schema_uses_closed_root_read_and_original_bounded_retirement() -> None:
    original = _release_schema_sources()
    for sources in (original, {name: ast.unparse(ast.parse(text)) for name, text in original.items()}):
        _assert_release_schema_read_contract(sources)
        _assert_release_schema_retained_budget(sources)
        _assert_release_schema_native_retirement(sources)


@pytest.mark.parametrize("fault", ["peer", "writer", "deadline", "inline_market", "retirement", "checker_order"])
def test_release_schema_rejects_same_raw_causal_context_mutants(fault: str) -> None:
    sources = _release_schema_sources()
    _assert_release_schema_read_contract(sources)
    _assert_release_schema_retained_budget(sources)
    _assert_release_schema_native_retirement(sources)
    mutations = {
        "peer": ("wire", "frozenset({ROOT_UID})", "frozenset({ROOT_UID, PORTAL_UID})"),
        "writer": ("runtime", "await WriterThread.read_snapshot(owner, capture, timeout_ms=remaining_ms)", "owner.schema_fact()"),
        "deadline": ("reads", "await self._market(deadline)", "await self._market(deadline + budget * NS_PER_MS)"),
        "inline_market": ("reads", "job.start(self.runtime.market_schema_fact, deadline_ns=deadline)", "self.runtime.market_schema_fact()"),
        "retirement": ("composition", "(self._schemas, *self._jobs)", "tuple(self._jobs)"),
        "checker_order": ("reads", "or not proof[0]()", "or not True"),
    }
    key, before, after = mutations[fault]
    assert before in sources[key]
    sources[key] = sources[key].replace(before, after)
    with pytest.raises((AssertionError, ValueError)):
        _assert_release_schema_read_contract(sources)
        _assert_release_schema_retained_budget(sources)
        _assert_release_schema_native_retirement(sources)
'''
# No dead or synthetic product branch in the actual finite AST guard.
block=block.replace('    request = _release_schema_method(sources["wire"], "ReleaseSchemasRequest", "__absent__") if False else None\n    assert request is None  # No product import or request construction in this AST guard.\n','')
p=P/'target/tests/architecture/test_tripwires.py';raw=p.read_bytes();ast.parse(raw.decode('utf-8')+block);p.write_bytes(raw+block.encode('utf-8'))
(P/'ARCH_APPEND.txt').write_text(block,encoding='utf-8')
docs={
'docs/ARCHITECTURE.md':'''\n\n### L10 planned Core-owned schema export (cache proposal, 2026-11-14)\n\nThe proposed `release.schemas` is a NEW Root UID0-only READ on the existing Core1001 `core.sock`, using AdminWire v1. Its exact reply is ordered `core.db`, `market.db`, each with database_name, version, migration_name, checksum, schema_sha256 and observed_utc_ns. The values are original current SchemaFact observations, not source versions, SQLite PRAGMA epochs, paper.db substitutes, absent-file zeroes or manifest compatibility ranges. Missing or uncertain owners answer UNAVAILABLE; the current Native release path remains schemas=None/HOLD.\n\nThe Core observation borrows the existing async read_snapshot/ReaderThread. The original Market metadata getter runs through a service-owned RetainedJob. One registered outer Clock deadline bounds acceptance of the pair; existing relative native waits may leave late work, which stays retained and physically retired through the existing factory before Store disposal. No Root SQLite reader, Writer, financial operation or authority is introduced. The exact metadata10 dependency is a separate UNQUALIFIED cache overlay; conflicting current P5 retained startup/app tests are unapplied. This proposal is not a development merge, installed/native fact, default-PAPER proof or B12/L10/Phase6 acceptance.\n''',
'AGENTS.md':'''\n\n### 2026-11-14: bounded schema producer proposal\n\nBefore adding a release schema read, pin the actual P5 owner and its current Core migration history; never replace its Runtime/health/R17/collector with an older metadata branch. Keep the Meta dependency delta and startup conflicts explicit. Use the existing asynchronous reader and service-owned retained Market job with one outer result deadline. A timeout is not native worker retirement: preserve the exact job and join before Store disposal. Authenticate a selected verifier before its first call, including code/globals/closure and literal module bindings, then recheck after real suspensions. A cache/static pass never qualifies a mixed dependency, installed fact, native UID or phase closure.\n''',
'docs/spec/mistakes-ledger.md':'''\n\n### 2026-11-14 Phase6: retain schema work and separate its dependency join\n\nThe actual P5 owner 06ec (Core Runtime a130, diagnostic e9c byte-equal) differs from Meta202 e557 in retained startup, health and native PAPER provider code. A cache-only textual dependency preparation exposed Runtime/app/test conflicts; raw conflicts and both originals are retained. Only explicit lower metadata islands are proposed. App and test_app remain byte-held; their default Market startup join is still UNQUALIFIED and unapplied. Current Core migration5 stays registered.\n\nThe proposal adds a closed Root0-only release.schemas read of genuine Core/Market metadata. The original async ReaderThread and original service RetainedJob preserve financial ownership. One outer result deadline does not manufacture an absolute worker deadline: cancelled/late work remains retained and physically reaped before Store disposal. Expected read refusals do not falsely poison a healthy source or become cleanup failures once actual retirement is proved. Selected checker origin is checked before its first invocation and after suspension. Initial preparation/format/import/complexity refusals remain evidence; no lint waiver, product import, pytest/native run, acceptance or physical integration is claimed. Protected deployment/template aliases are unread; full snapshots/IMAGE/default/native/gates remain unqualified.\n'''}
for name,text in docs.items():
    p=P/'target'/name;before=p.read_bytes();p.write_bytes(before+text.encode('utf-8'));e=P/'doc-appends'/name;e.parent.mkdir(parents=True,exist_ok=True);e.write_text(text,encoding='utf-8')
(P/'ARCH_DOC_APPEND_RECEIPT.json').write_text(json.dumps({'at':datetime.now(timezone.utc).isoformat(),'status':'CACHE_ONLY_CONTEXTUAL_APPEND_NO_PHYSICAL_HYG_EDIT','architecture_append':'ARCH_APPEND.txt','source_tripwire_owner':'P5 HYG6402; old5c834 snapshot only; deliver contextual append and inverse, never replace physical latest file','docs_appended':list(docs),'Root_sync':'73287 TERMINAL1LOCK_HELD/d2e2d111/no mirrorcredit/no lockoverride','protected_alias_root_packet_sha256':'89a1da25c682d2237116b1d4e01092f36da612c37931e3702a33860dfa414367','protected_alias_access':'UNREAD_UNQUALIFIED; .py typedinputs only, no deploy/template/fullpack/archive access'},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Finite ARCH controls and exact contextual doc appends written; AST parse only')
