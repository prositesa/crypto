"""Author only the bounded H2 continuation; no product imports or execution."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
BASE = '4221eb49fec29243414b76d07c2a873914b7e6fb'
PATHS = ['tests/integration/execution/child_core.py',
         'tests/integration/execution/test_crash_kill.py',
         'tests/hardening/h2/test_real_child_kill_loop.py']
(OUT / 'ROOT-STATUS-BEFORE.txt').write_bytes(
    subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT))
for relative in PATHS:
    raw = subprocess.check_output(['git', 'show', BASE + ':' + relative], cwd=ROOT)
    assert (ROOT / relative).read_bytes() == raw
    for kind in ['before', 'candidate']:
        dest = OUT / kind / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        assert not dest.exists()
        dest.write_bytes(raw)
(OUT / 'AUTHORING.json').write_text(json.dumps({
    'baseline': BASE, 'paths': PATHS,
    'claim': 'P5-H2-SHARED-DB-200-20261126 at Root4221eb49',
    'owner': 'Root tracked; p5_static_closure_current CACHE only',
    'status': 'BOUNDED_SHARED_DB_IMPLEMENTATION; native absence/quarantine publisher missing',
    'scope': 'One DB and inode, current-key selection, initialize once, exact durable prefix and zero-retained acceptance; no invented settlement',
    'no_runtime_or_product_edits': True,
}, indent=2) + '\n', encoding='utf-8')

p = OUT / 'candidate' / PATHS[0]
s = p.read_text(encoding='utf-8')
s = s.replace('from trader.store.repos.native import intent_copy  # noqa: E402',
    'from trader.store.repos.native import intent_copy  # noqa: E402\n'
    'from trader.store.repos.reservations import ledger_data  # noqa: E402')
s = s.replace('from trader_domain.risk_records import canonical_json, plain_object  # noqa: E402',
    'from trader_domain.risk_records import (  # noqa: E402\n'
    '    canonical_json,\n    content_hash,\n    plain_object,\n)')
assert s.count('        if not restore:\n') == 1
s = s.replace('        if not restore:\n', '        if not runtime.journal.load_keys():\n'
    '            assert not restore, "restart must retain the original financial DB"\n', 1)
s = s.replace('    assert len(keys) == 1\n    record = journal.record(keys[0])',
    '    key = DispatchKey(risk.world.intents[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)\n'
    '    assert key in keys\n    record = journal.record(key)', 1)
s = s.replace('    assert len(financial.ledger.items) == 1\n    reservation = financial.ledger.items[0]',
    '    reservations = [\n        item\n        for item in financial.ledger.items\n'
    '        if item.spec.original.intent_id == key.intent_id\n    ]\n'
    '    assert len(reservations) == 1\n    reservation = reservations[0]', 1)
s = s.replace('"state": journal.dispatch_state(keys[0]),', '"state": journal.dispatch_state(key),', 1)
marker = '\n\nclass Hold:\n'
assert s.count(marker) == 1
addition = '''

def durable_history(risk: HandoffRig) -> dict[str, object]:
    """Observe real rows and the full native ledger; never settle or reset them.

    The complete item codec includes its original spec, binding, every event and
    conflicts. Prior cycles must keep exact tombstones, not merely zero totals.
    """
    journal = risk.runtime.journal
    financial = risk.durable.repository.read(RiskBook.LIVE)
    assert financial is not None
    items = {item.spec.original.intent_id: item for item in financial.ledger.items}
    assert len(items) == len(financial.ledger.items)

    def read(writer: WriterConnection) -> dict[str, object]:
        audit = AuditLog(writer, journal.clock).verify()
        rows: list[dict[str, object]] = []
        for key in journal.load_keys():
            record = journal.record(key)
            assert record is not None
            assert record.client_id is not None
            order = load_row(writer, OrderRow, (record.client_id,), journal.clock)
            assert order is not None
            item = items[key.intent_id]
            assert item.binding is not None
            assert item.binding.client_order_id == record.client_id
            assert item.spec.original.quantity == record.quantity
            rows.append(
                {
                    "intent_id": key.intent_id,
                    "purpose": key.purpose.value,
                    "attempt": key.attempt,
                    "slice": key.slice,
                    "client_id": record.client_id,
                    "record_sha256": content_hash(record.body()),
                    "order_sha256": content_hash(order),
                    "dispatch_state": journal.dispatch_state(key),
                    "order_state": order.state,
                    "reservation_sha256": content_hash(ledger_data(item)),
                    "retained": str(item.retained_units),
                    "phase": item.phase.value,
                    "cumulative_quantity": str(order.cum_qty),
                }
            )
        assert len(rows) == len(items)
        return {
            "rows": rows,
            "audit": writer.query("SELECT seq,row_hash FROM audit_log ORDER BY seq"),
            "financial": writer.query(
                "SELECT seq,snapshot_sha256,previous_snapshot_sha256 "
                "FROM risk_publication ORDER BY seq"
            ),
            "verified_audit_sequence": audit.sequence,
        }

    return journal.owner.call(read, wait_timeout_ms=journal.timeout_ms)
'''
s = s.replace(marker, addition + marker, 1)
s = s.replace('        restore = mode == "recover"\n        point = None if restore else CrashPoint(mode)',
    '        shared = mode.startswith("shared:")\n'
    '        selected = mode.removeprefix("shared:") if shared else mode\n'
    '        restore = selected == "recover"\n'
    '        point = None if restore else CrashPoint(selected)', 1)
s = s.replace('                asyncio.run(recover(risk, engine, gate))\n                return',
    '                asyncio.run(recover(risk, engine, gate))\n'
    '                if shared:\n                    emit({"shared_history": durable_history(risk)})\n'
    '                return', 1)
s = s.replace('            intake = engine._intake\n',
    '            if shared:\n'
    '                # A retained UNKNOWN/ABSENT reservation is real debt. The next\n'
    '                # cycle must not overwrite or silently release its ledger.\n'
    '                previous = durable_history(risk)\n'
    '                for old in cast("list[dict[str, object]]", previous["rows"]):\n'
    '                    assert old["retained"] == "0"\n'
    '                    assert old["phase"] == "RELEASED"\n'
    '            intake = engine._intake\n', 1)
p.write_text(s, encoding='utf-8', newline='\n')

p = OUT / 'candidate' / PATHS[1]
s = p.read_text(encoding='utf-8')
s = s.replace('The stress helper uses separate case directories: it does not claim one financial\njournal carried 20/200 unresolved CP2a reservations through absence repair.',
    'The original twenty-cycle helper keeps its separate case directories. The H2\n'
    'shared helper retains one financial DB and requires genuine settlement; the\n'
    'native absence/quarantine publisher is still missing, so it cannot claim200.')
s = s.replace('def run_real_case(directory: Path, venue: ParentVenue, point: CrashPoint, serial: int) -> None:\n    directory.mkdir()',
    'def run_real_case(\n    directory: Path,\n    venue: ParentVenue,\n'
    '    point: CrashPoint,\n    serial: int,\n    *,\n    shared: bool = False,\n'
    ') -> dict[str, object] | None:\n    directory.mkdir(exist_ok=shared)')
s = s.replace('    first = _start(directory, venue, point.value, serial)',
    '    first = _start(directory, venue, "shared:" + point.value if shared else point.value, serial)', 1)
s = s.replace('    later = _start(directory, venue, "recover", serial)',
    '    later = _start(directory, venue, "shared:recover" if shared else "recover", serial)', 1)
s = s.replace('        queried = _document(later.read_line())\n        later.release()',
    '        queried = _document(later.read_line())\n'
    '        history = _document(later.read_line()) if shared else None\n'
    '        later.release()', 1)
s = s.replace('    finally:\n        later.dispose()\n',
    '        return history\n    finally:\n        later.dispose()\n', 1)
s += '''

def _shared_rows(history: dict[str, object]) -> dict[str, dict[str, object]]:
    rows = cast("list[dict[str, object]]", history["rows"])
    indexed = {str(row["intent_id"]): row for row in rows}
    assert len(indexed) == len(rows)
    return indexed


def _assert_shared_history(
    previous: dict[str, object] | None, current: dict[str, object], *, cycles: int
) -> None:
    rows = _shared_rows(current)
    assert len(rows) == cycles
    assert len({row["client_id"] for row in rows.values()}) == cycles
    if previous is not None:
        for intent_id, original in _shared_rows(previous).items():
            assert rows[intent_id] == original
        for name in ("audit", "financial"):
            prefix = cast("list[object]", previous[name])
            actual = cast("list[object]", current[name])
            assert actual[: len(prefix)] == prefix
            assert len(actual) > len(prefix)
    audit = cast("list[object]", current["audit"])
    assert len(audit) == current["verified_audit_sequence"]
    for row in rows.values():
        assert row["purpose"] == "PRIMARY"
        assert row["attempt"] == row["slice"] == 0
        assert row["cumulative_quantity"] == "0"
        # These are the original financial acceptance facts, not a manufactured
        # settlement. A negative GET cannot satisfy them. The absent native
        # O17/quarantine publisher currently leaves CP2a legitimately RED here.
        assert Fraction(str(row["retained"])) == 0, "native financial settlement remains open"
        assert row["phase"] == "RELEASED"
        assert row["order_state"] in {"REJECTED", "ABSENT", "CANCELED", "EXPIRED"}
        assert row["dispatch_state"] in {"NOT_SENT", "OUTCOME"}


def run_shared_campaign(directory: Path, cycles: int) -> None:
    """Original H2 schedule on ONE FULL database; no reset or reservation leak.

    This intentionally cannot report success while the production absence /
    quarantine settlement path is absent. All original pair oracles still run.
    CP4/4s/repair/clock/power obligations remain separate and OPEN.
    """
    assert cycles >= len(POINTS)
    rng = random.Random(SEED)  # noqa: S311 -- Same original deterministic crash schedule.
    schedule = list(POINTS) + [rng.choice(POINTS) for _ in range(cycles - len(POINTS))]
    core = directory / "core"
    database: tuple[int, int] | None = None
    history: dict[str, object] | None = None
    with ParentVenue(directory / "venue") as venue:
        venue_log = venue.log_path.stat()
        for serial, point in enumerate(schedule):
            completed = run_real_case(core, venue, point, serial, shared=True)
            assert completed is not None
            current = cast("dict[str, object]", completed["shared_history"])
            _assert_shared_history(history, current, cycles=serial + 1)
            stat = (core / "core.db").stat()
            actual = (stat.st_dev, stat.st_ino)
            if database is None:
                database = actual
            assert actual == database
            assert (venue.log_path.stat().st_dev, venue.log_path.stat().st_ino) == (
                venue_log.st_dev,
                venue_log.st_ino,
            )
            history = current
        assert history is not None
        assert len(_shared_rows(history)) == cycles
        posts = [row.client_id for row in venue.snapshot() if row.method == "POST"]
        assert len(posts) == len(set(posts))
        assert len(posts) == sum(point in REACHED_VENUE for point in schedule)
        assert len(venue.venue.orders) == len(posts)
'''
p.write_text(s, encoding='utf-8', newline='\n')

p = OUT / 'candidate' / PATHS[2]
s = p.read_text(encoding='utf-8')
s = s.replace('its exact FULL database inode. Full H2 remains OPEN: one shared financial DB over\nall 200 cycles, CP4/4s/repair, real absence settlement, protect-first, clock-jump\nand power-loss durability are separate unmet obligations.',
    'the SAME FULL database inode throughout all200 cycles, with exact prior rows\n'
    'and financial/audit prefixes retained. Native absence/quarantine settlement is\n'
    'currently unavailable, so this original acceptance remains RED, not waived.\n'
    'Full H2 CP4/4s/repair/protect-first/clock/power obligations remain OPEN.')
s = s.replace('from tests.integration.execution.test_crash_kill import run_real_campaign',
    'from tests.integration.execution.test_crash_kill import run_shared_campaign')
s = s.replace('    run_real_campaign(tmp_path, cycles=200)', '    run_shared_campaign(tmp_path, cycles=200)')
p.write_text(s, encoding='utf-8', newline='\n')

config = OUT / 'candidate/pyproject.toml'
shutil.copyfile(ROOT / 'pyproject.toml', config)
for relative in PATHS:
    parent = Path(relative).parent
    while parent.parts:
        init = parent / '__init__.py'
        if (ROOT / init).exists():
            target = OUT / 'candidate' / init
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / init, target)
        parent = parent.parent
prepare = (ROOT / '.cache/p5-e19-original-campaign-current-20261125/prepare.py').read_text(encoding='utf-8')
prepare = prepare.replace('mypy-p5-e19-original-campaign-', 'mypy-p5-h2-shared-db-')
(OUT / 'prepare.py').write_text(prepare, encoding='utf-8')
print(json.dumps({'candidate_paths': PATHS, 'status': 'AUTHORED_NO_RUNTIME_NATIVE_SETTLEMENT_OPEN'}))
