"""CACHE source authoring only; no product import or runtime."""
from pathlib import Path
import json
import shutil
import subprocess

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
BASE = 'ade1e069855b8c2af3dc8d2112b9b02fb0338f4f'
PATHS = ['tests/integration/execution/child_core.py', 'tests/integration/execution/test_crash_kill.py', 'tests/hardening/h2/test_real_child_kill_loop.py']
for rel in PATHS:
    raw = subprocess.check_output(['git', 'show', BASE + ':' + rel], cwd=ROOT)
    assert raw == (ROOT/rel).read_bytes()
    for kind in ['before', 'candidate']:
        target = OUT/kind/rel
        target.parent.mkdir(parents=True, exist_ok=True)
        assert not target.exists()
        target.write_bytes(raw)
(OUT/'AUTHORING.json').write_text(json.dumps({'baseline': BASE, 'paths': PATHS,
    'claim': 'H2-KEEP-UNKNOWN-NO-PER-CYCLE-SETTLEMENT-20261126',
    'owner': 'Root tracked; p5_static_closure_current CACHE only',
    'scope': 'Same DB/inode200 real kills: original native CP1 then execution-only SENT stress; no invented settlement, no financial200 qualification',
    'prior_manifest_held': '124c6d52cae8aa8a89e7d6519725ede904aaabe232defef74f96e70caac0b825',
    'no_runtime_or_product_edits': True}, indent=2)+'\n', encoding='utf-8')

p = OUT/'candidate'/PATHS[0]
s = p.read_text(encoding='utf-8')
s = s.replace('from tests.unit.execution.e11_support import CrashPoint, RowOrders, Vacant  # noqa: E402', '''from tests.unit.execution.e11_support import (  # noqa: E402
    AnsweringGate,
    Crash,
    CrashPoint,
    Publisher,
    RowOrders,
    SimAdmission,
    SimPlans,
    Vacant,
)
from tests.unit.execution.face_support import face_entry  # noqa: E402''')
s = s.replace('from trader.store.repos.native import intent_copy  # noqa: E402', 'from trader.store.repos.native import intent_copy  # noqa: E402\nfrom trader.store.repos.reservations import ledger_data  # noqa: E402')
s = s.replace('from trader_domain.risk_intent import RiskBook, parse_intent_json  # noqa: E402', 'from trader_domain.risk_intent import (  # noqa: E402\n    RiskBook,\n    TimeInForce,\n    TradeIntent,\n    parse_intent_json,\n)\nfrom trader_domain.risk_ports import GateAnswer  # noqa: E402\nfrom trader_domain.risk_verdict import ApprovedOrderIntent  # noqa: E402')
s = s.replace('from trader_domain.risk_records import canonical_json, plain_object  # noqa: E402', 'from trader_domain.risk_records import (  # noqa: E402\n    UNSEALED,\n    canonical_json,\n    content_hash,\n    plain_object,\n)')
marker = '\n\ndef main() -> None:\n'
assert s.count(marker) == 1
new = '''

def execution_entry(serial: int) -> tuple[TradeIntent, ApprovedOrderIntent, GateAnswer]:
    """Reuse the original declared execution-only approval fixture, never Risk.

    Even face serials choose BTC. Only IOC -> GTC changes so the parent keeps a
    working zero-fill order for the original actual QUERY/FULL ACK CP-C boundary.
    Every monetary/provenance field stays the original sealed fixture's DATA.
    This grants no SafeBox, LIVE venue, native financial or risk acceptance.
    """
    original = face_entry(serial * 2)
    approved = ApprovedOrderIntent.model_validate(
        {
            **original.approved.model_dump(),
            "time_in_force": TimeInForce.GTC,
            "approval_hash": UNSEALED,
        },
        strict=True,
    ).sealed()
    assert original.intent.time_in_force is TimeInForce.GTC
    return original.intent, approved, GateAnswer(verdict=original.answer.verdict, approval=approved)


def execution_history(risk: HandoffRig) -> dict[str, object]:
    """Read actual verified rows and all existing finances, with no mutation."""
    journal = risk.runtime.journal
    financial = risk.durable.repository.read(RiskBook.LIVE)
    assert financial is not None

    def read(writer: WriterConnection) -> dict[str, object]:
        audit = AuditLog(writer, journal.clock).verify()
        rows: list[dict[str, object]] = []
        for key in journal.load_keys():
            record = journal.record(key)
            assert record is not None and record.client_id is not None
            order = load_row(writer, OrderRow, (record.client_id,), journal.clock)
            assert order is not None
            rows.append(
                {
                    "intent_id": key.intent_id,
                    "client_id": record.client_id,
                    "record_sha256": content_hash(record.body()),
                    "order_sha256": content_hash(order),
                    "state": journal.dispatch_state(key),
                    "order_state": order.state,
                    "reservation_id": order.reservation_id,
                    "cumulative_quantity": str(order.cum_qty),
                }
            )
        return {
            "rows": rows,
            "ledger_sha256": content_hash(ledger_data(financial.ledger)),
            "audit": writer.query("SELECT seq,row_hash FROM audit_log ORDER BY seq"),
            "financial": writer.query(
                "SELECT seq,snapshot_sha256,previous_snapshot_sha256 "
                "FROM risk_publication ORDER BY seq"
            ),
            "verified_audit_sequence": audit.sequence,
        }

    return journal.owner.call(read, wait_timeout_ms=journal.timeout_ms)


def execution_facts(risk: HandoffRig, serial: int) -> dict[str, object]:
    intent = execution_entry(serial)[0]
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    journal = risk.runtime.journal
    record = journal.record(key)
    assert record is not None and record.client_id is not None
    order = journal.owner.call(
        lambda writer: load_row(writer, OrderRow, (record.client_id,), journal.clock)
    )
    assert order is not None
    pragmas = journal.owner.call(
        lambda writer: (
            writer.query("PRAGMA synchronous"),
            writer.query("PRAGMA journal_mode"),
            writer.query("PRAGMA integrity_check"),
        )
    )
    assert pragmas == ([(2,)], [("wal",)], [("ok",)])
    return {
        "pid": os.getpid(),
        "session": os.getsid(0),
        "boot": read_boot_id(),
        "client_id": record.client_id,
        "record_sha256": record.gate_request_sha256,
        "quantity": str(record.quantity),
        "state": journal.dispatch_state(key),
        "order_state": order.state,
        "full_wal_integrity": True,
        "scope": "EXECUTION_ONLY; no native Risk/financial200 or SafeBox authority",
        "history": execution_history(risk),
    }


class ExecutionHold(Hold, Crash):
    """Same actual kill boundary; original native pair Hold remains unchanged."""

    def __init__(self, risk: HandoffRig, point: CrashPoint | None, serial: int) -> None:
        Hold.__init__(self, risk, point)
        self.serial = serial

    def hit(self, point: CrashPoint) -> None:
        if point is self.point:
            emit(execution_facts(self.risk, self.serial))
            sys.stdout.write(f"REACHED {point.value}\\nREADY {os.getpid()}\\n")
            sys.stdout.flush()
            sys.stdin.read()
            raise AssertionError("parent released a child that must be SIGKILLed")


def execution_engine(risk: HandoffRig, gate: LoopbackGate, hold: ExecutionHold) -> ExecEngine:
    """Original execution fixture over real DbJournal and actual loopback TLS.

    No PRIMARY O2 is delegated to the SYSTEM-only journal.never_sent leaf. The
    sole CREATED row of the shared campaign was already settled by the genuine
    native Risk/OMS first CP1 pair. This branch only kills SENT rows before any
    outcome publication. Existing fixture Publisher supplies the CP3 hook only.
    """
    intent, approved, answer = execution_entry(hold.serial)
    journal = risk.runtime.journal
    row = row_for(intent.venue, WriteOperation.ORDER_NEW)
    face = compose_trade_face(
        VenueScope(book=intent.book, venue_id=VenueId.BINANCE, segment=intent.venue),
        journal.clock,
        gate=gate,
        registry=RegistryInput(RegistryData(RegistryBinding(row, PIN)), PIN),
        contexts=StoreDispatchContexts(journal, boot_id=read_boot_id(), bounds=BOUNDS),
        governor=RateGovernor(
            {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, journal.clock, WeightBudget
        ),
    )
    admission = SimAdmission(journal)
    admission.override = {intent.intent_id: approved}
    writes: VenueWrites = face
    if hold.point is CrashPoint.CPC:

        async def after_ack(_transition: OrderTransition, _deadline_ns: int) -> None:
            hold.hit(CrashPoint.CPC)

        writes = QueryAcknowledgedWrites(face, gate, risk, after_ack)
    return ExecEngine(
        clock=journal.clock,
        journal=KillingJournal(journal, hold),
        writes=writes,
        rows=WRITE_TABLE,
        admission=admission,
        plans=SimPlans(),
        uncertainty=Uncertainty(),
        orders=RowOrders(journal),
        oms=OMS(journal),
        outcomes=Publisher(journal, hold),
        occupancy=Vacant(),
        intake=IntentIntake(AnsweringGate({intent.intent_id: answer})),
        timing=TIMING,
        boot_id=read_boot_id(),
    )


async def execution_recover(
    risk: HandoffRig, engine: ExecEngine, gate: LoopbackGate, serial: int
) -> None:
    before = execution_facts(risk, serial)
    first = await engine.resume()
    second = await engine.resume()
    expected = {
        row["intent_id"]
        for row in cast("list[dict[str, object]]", cast("dict[str, object]", before["history"])["rows"])
        if row["state"] == "SENT"
    }
    for reports in (first, second):
        assert len(reports) == len(expected)
        assert {item.intent_id for item in reports} == expected
        assert all(item.status.value == "UNKNOWN_OUTCOME" for item in reports)
    repeated = await engine.submit(execution_entry(serial)[0], deadline_ns=DEADLINE)
    assert repeated.status.value == "DUPLICATE"
    assert repeated.code is not None and repeated.code.value == "RISK.DUPLICATE_INTENT"
    assert execution_facts(risk, serial) == before
    emit({"resumed_all_sent": sorted(expected), "duplicate": repeated.status.value, "facts": before})
    key = DispatchKey(execution_entry(serial)[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)
    record = risk.runtime.journal.record(key)
    assert record is not None and record.client_id is not None
    result = await BinanceReconReads(
        record.scope, reader=gate, clock=gate.clock, listing=LISTING
    ).order_by_client_id(record.instrument, record.client_id, deadline_ns=DEADLINE)
    if result.snapshot is None:
        assert result.outcome.exchange_code == -2013
    else:
        assert result.outcome.data_trustworthy
        assert result.snapshot.client_id == record.client_id
        assert result.snapshot.quantity == record.quantity
        assert result.snapshot.executed_quantity == 0
        assert result.snapshot.status.value == "NEW"
    after = execution_facts(risk, serial)
    assert after == before  # read truth, never convert SENT to NOT_SENT or release money
    emit({"query_found": result.snapshot is not None, "facts": after})


def execution_child(directory: Path, port: int, ca_file: Path, mode: str, serial: int) -> None:
    assert mode == "recover" or CrashPoint(mode) is not CrashPoint.CP1
    # Native CP1 already created this exact financial DB. Preserve that owner,
    # state and real tombstone; never reinitialize or fund a later fake account.
    with open_risk(directory, 0, restore=True) as risk:
        hold = ExecutionHold(risk, None if mode == "recover" else CrashPoint(mode), serial)
        gate = LoopbackGate(cast("ManualClock", risk.runtime.journal.clock), port, ca_file, hold)
        engine = execution_engine(risk, gate, hold)
        if mode == "recover":
            asyncio.run(execution_recover(risk, engine, gate, serial))
            return
        answer = asyncio.run(engine._intake.evaluate(execution_entry(serial)[0], OccupiedInstruments({})))
        assert answer.answer is not None and answer.answer.approval is not None
        asyncio.run(engine.submit(execution_entry(serial)[0], deadline_ns=DEADLINE))
        raise AssertionError("shared execution-only crash point was not reached")
'''
s = s.replace(marker, new+marker, 1)
s = s.replace('    try:\n        restore = mode == "recover"', '    try:\n        if mode.startswith("h2:"):\n            execution_child(Path(directory), int(port), Path(ca_file), mode.removeprefix("h2:"), int(serial))\n            return\n        restore = mode == "recover"', 1)
p.write_text(s, encoding='utf-8', newline='\n')

p = OUT/'candidate'/PATHS[1]
s = p.read_text(encoding='utf-8')
s += '''

def _history_rows(facts: dict[str, object]) -> dict[str, dict[str, object]]:
    history = cast("dict[str, object]", facts["history"])
    rows = cast("list[dict[str, object]]", history["rows"])
    indexed = {str(row["intent_id"]): row for row in rows}
    assert len(indexed) == len(rows)
    return indexed


def _history_prefix(previous: dict[str, object], current: dict[str, object]) -> None:
    for intent_id, original in _history_rows(previous).items():
        assert _history_rows(current)[intent_id] == original
    old = cast("dict[str, object]", previous["history"])
    new = cast("dict[str, object]", current["history"])
    assert new["ledger_sha256"] == old["ledger_sha256"]
    for name in ("audit", "financial"):
        prefix = cast("list[object]", old[name])
        assert cast("list[object]", new[name])[: len(prefix)] == prefix
    assert len(cast("list[object]", new["audit"])) == new["verified_audit_sequence"]


def _shared_sent_case(
    core: Path, venue: ParentVenue, point: CrashPoint, serial: int,
    previous: dict[str, object] | None,
) -> dict[str, object]:
    """One actual SENT kill/restart, all previous rows and money still retained."""
    assert point is not CrashPoint.CP1
    original_stat = (core / "core.db").stat()
    prefix, rows_before = venue.log_path.read_bytes(), len(venue.snapshot())
    replies = venue.reply_count
    venue.arm(hold_reply=point is CrashPoint.CP2B)
    first = _start(core, venue, "h2:" + point.value, serial)
    try:
        before = _held(first, venue, point)
        if previous is not None:
            _history_prefix(previous, before)
        assert len(_history_rows(before)) == serial + 1
        assert before["state"] == "SENT"
        assert before["order_state"] == ("ACKED" if point is CrashPoint.CPC else "SENT")
        assert HolderInfo.model_validate_json(lock_path_for(core / "core.db").read_text(encoding="utf-8")).pid == first.real_pid
        if point is CrashPoint.CP2B:
            assert venue.reply_count == replies
            assert not venue.release.is_set()
        first.kill()
        assert first.process.returncode == -signal.SIGKILL
    finally:
        first.dispose()
        venue.release.set()
    later = _start(core, venue, "h2:recover", serial)
    try:
        resumed, queried = _document(later.read_line()), _document(later.read_line())
        later.release()
        assert later.process.returncode == 0
        after = cast("dict[str, object]", resumed["facts"])
        assert after["pid"] == after["session"] == later.process.pid
        assert after["pid"] != before["pid"]
        _same_dispatch(before, after)
        assert after["history"] == before["history"]
        assert cast("dict[str, object]", queried["facts"]) == after
        assert resumed["duplicate"] == "DUPLICATE"
        rows = _history_rows(after)
        assert len(rows) == serial + 1
        assert sum(row["state"] == "NOT_SENT" for row in rows.values()) == 1
        assert sum(row["state"] == "SENT" for row in rows.values()) == serial
        assert len(cast("list[object]", resumed["resumed_all_sent"])) == serial
        assert queried["query_found"] is (point in REACHED_VENUE)
        current_stat = (core / "core.db").stat()
        assert (current_stat.st_dev, current_stat.st_ino) == (original_stat.st_dev, original_stat.st_ino)
        _assert_request_log(venue, rows_before, prefix, int(point in REACHED_VENUE), before["client_id"], point)
        return after
    finally:
        later.dispose()


def run_shared_campaign(directory: Path, cycles: int) -> None:
    """Original real200 journal loop, bounded execution-only stress after real O2.

    One genuine native Risk/OMS CP1 pair proves CREATED -> NOT_SENT and financial
    release. All later kills stress SENT/UNKNOWN without admission through a Risk
    rule that correctly forbids another entry on a reserved symbol. Explicit
    fixture approvals cover execution only; no native financial200 credit.
    Repeated native CP1, CP4/repair, clock/power/host-boot variants remain OPEN.
    """
    sent_points = tuple(point for point in POINTS if point is not CrashPoint.CP1)
    assert cycles > len(sent_points)
    rng = random.Random(SEED)  # noqa: S311 -- Original reproducible schedule seed.
    schedule = list(sent_points) + [rng.choice(sent_points) for _ in range(cycles - 1 - len(sent_points))]
    core, previous = directory / "core", None
    with ParentVenue(directory / "venue") as venue:
        run_real_case(core, venue, CrashPoint.CP1, serial=0)
        database, log = (core / "core.db").stat(), venue.log_path.stat()
        for serial, point in enumerate(schedule, 1):
            previous = _shared_sent_case(core, venue, point, serial, previous)
            actual = (core / "core.db").stat()
            assert (actual.st_dev, actual.st_ino) == (database.st_dev, database.st_ino)
            assert (venue.log_path.stat().st_dev, venue.log_path.stat().st_ino) == (log.st_dev, log.st_ino)
        assert previous is not None
        assert len(_history_rows(previous)) == cycles
        posts = [row.client_id for row in venue.snapshot() if row.method == "POST"]
        assert len(posts) == len(set(posts)) == sum(point in REACHED_VENUE for point in schedule)
        assert len(venue.venue.orders) == len(posts)
'''
p.write_text(s, encoding='utf-8', newline='\n')

p = OUT/'candidate'/PATHS[2]
s = p.read_text(encoding='utf-8')
s = s.replace('from tests.integration.execution.test_crash_kill import run_real_campaign', 'from tests.integration.execution.test_crash_kill import run_shared_campaign')
s = s.replace('    run_real_campaign(tmp_path, cycles=200)', '    run_shared_campaign(tmp_path, cycles=200)')
start = s.index('"""')
end = s.index('"""', start+3)+3
s = '''"""H2 same-DB real200 journal stress; broader original H2 remains OPEN.

One genuine native Risk/OMS CP1 kill/restart, then199 execution-only SENT kills,
each via actual pidfd and a fresh interpreter on the SAME FULL database/inode.
The parent venue/log survive all200. All SENT stay SENT/UNKNOWN; real prior
financial rows are retained, never reset or released to permit the next cycle.
Preapproved execution fixtures are not native Risk or financial200 acceptance.
Repeated native CP1/CP4/repair/protect-first/clock/power/host-boot remain OPEN.
"""''' + s[end:]
p.write_text(s, encoding='utf-8', newline='\n')
shutil.copyfile(ROOT/'pyproject.toml', OUT/'candidate/pyproject.toml')
for rel in PATHS:
    parent = Path(rel).parent
    while parent.parts:
        init = parent/'__init__.py'
        if (ROOT/init).exists():
            target = OUT/'candidate'/init
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/init, target)
        parent = parent.parent
prepare = (OUT.parent/'prepare.py').read_text(encoding='utf-8').replace('mypy-p5-h2-shared-db-', 'mypy-p5-h2-keep-unknown-')
(OUT/'prepare.py').write_text(prepare, encoding='utf-8')
print(json.dumps({'authored': PATHS, 'no_runtime': True, 'scope': 'Native CP1 plus execution-only SENT; broad H2 OPEN'}))
