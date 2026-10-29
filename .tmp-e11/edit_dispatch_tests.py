from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

p = ROOT / "tests/unit/execution/test_dispatch_runtime.py"
s = p.read_text(encoding="utf-8")
old = '''async def handoff(
    current: ContextRig, ports: ObservedWrites, *, record: DispatchRecord | None = None
) -> DispatchObservation:
    return await dispatch(
        current.journal,
        cast("VenueWrites", ports),
        WriteOperation.ORDER_NEW,
        native_row(current),
        command(current),
        current.record if record is None else record,
        current.clock,
        boot_id=current.record.tx2_boot_id,
        deadline_ns=1_000_000_000,
        bounds=BOUNDS,
    )
'''
new = '''async def handoff(
    current: ContextRig,
    ports: ObservedWrites,
    *,
    record: DispatchRecord | None = None,
    deadline_ns: int = 1_000_000_000,
) -> DispatchObservation:
    return await dispatch(
        current.journal,
        cast("VenueWrites", ports),
        WriteOperation.ORDER_NEW,
        native_row(current),
        command(current),
        current.record if record is None else record,
        current.clock,
        boot_id=current.record.tx2_boot_id,
        deadline_ns=deadline_ns,
        bounds=BOUNDS,
    )
'''
assert s.count(old) == 1
s = s.replace(old, new)
anchor = "def test_actual_slow_tx2_expires_before_any_native_write(tmp_path: Path) -> None:\n"
new_tests = '''def test_send_window_keeps_the_stored_horizon_after_any_possible_acceptance() -> None:
    record = make_record()
    cutoff, latest_sign = send_window(record, BOUNDS)
    assert latest_sign - cutoff == BOUNDS.gate_timeout_ns
    assert (
        latest_sign
        + record.recv_window_ms * 1_000_000
        + BOUNDS.clock_uncertainty_ns
        + BOUNDS.acceptance_margin_ns
        == record.horizon_local_ns
    )
    assert cutoff + record.recv_window_ms * 1_000_000 < record.horizon_local_ns
    assert (cutoff, latest_sign) == (2_500_000_000, 4_500_000_000)


@pytest.mark.parametrize(
    "fields",
    [
        {"clock_uncertainty_ns": -1},
        {"acceptance_margin_ns": True},
        {"gate_timeout_ns": 1.0},
    ],
)
def test_acceptance_bounds_must_be_explicit_non_negative_integers(
    fields: dict[str, object],
) -> None:
    values: dict[str, object] = {
        "clock_uncertainty_ns": 0,
        "acceptance_margin_ns": 0,
        "gate_timeout_ns": 0,
        **fields,
    }
    with pytest.raises(DispatchBindingError, match="DISPATCH_ACCEPTANCE_BOUNDS_REFUSED"):
        AcceptanceBounds(**cast("dict[str, int]", values))
    with pytest.raises(DispatchBindingError, match="DISPATCH_ACCEPTANCE_BOUNDS_REFUSED"):
        send_window(make_record(), cast("AcceptanceBounds", object()))


@pytest.mark.parametrize("offset_ns", [0, 1, 1_000_000_000])
def test_handoff_at_or_after_the_send_cutoff_is_not_sent_without_tx2(
    tmp_path: Path, offset_ns: int
) -> None:
    """The horizon is not the send deadline: a handoff at the cutoff could still be accepted
    after the horizon, so nothing is claimed and no byte is offered."""
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        cutoff, _ = send_window(current.record, BOUNDS)
        assert cutoff < current.record.horizon_local_ns
        current.clock.advance_ns(cutoff + offset_ns)
        ports = ObservedWrites(current)
        result = asyncio.run(handoff(current, ports, deadline_ns=current.record.horizon_local_ns))
        assert result.stage is DispatchStage.NOT_SENT
        assert result.result is not None
        assert result.result.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert ports.calls == []
        assert stored(current).state == "CREATED"


def test_handoff_before_the_cutoff_writes_with_a_deadline_inside_the_signing_window(
    tmp_path: Path,
) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        cutoff, latest_sign = send_window(current.record, BOUNDS)
        current.clock.advance_ns(cutoff - 1)
        seen: list[int] = []

        class Recording(ObservedWrites):
            async def observed(
                self, verb: str, token: DispatchToken, command: NativeWrite, deadline_ns: int
            ) -> NativeResult:
                seen.append(deadline_ns)
                return await super().observed(verb, token, command, deadline_ns)

        ports = Recording(current)
        result = asyncio.run(handoff(current, ports, deadline_ns=current.record.horizon_local_ns))
        assert result.stage is DispatchStage.OBSERVED
        assert len(ports.calls) == 1
        assert seen == [latest_sign]
        assert seen[0] < current.record.horizon_local_ns - current.record.recv_window_ms * 1_000_000
        assert stored(current).state == "SENT"


def test_claim_that_ends_at_the_cutoff_offers_no_byte(tmp_path: Path) -> None:
    with context_rig(tmp_path) as original:
        current = ready(original)
        current.journal.reserve(current.record)
        cutoff, _ = send_window(current.record, BOUNDS)
        ports = ObservedWrites(current)

        class SlowClaim:
            def claim_sent(self, value: DispatchRecord) -> bool:
                result = current.journal.claim_sent(value)
                current.clock.advance_ns(cutoff)
                return result

        result = asyncio.run(
            dispatch(
                SlowClaim(),
                cast("VenueWrites", ports),
                WriteOperation.ORDER_NEW,
                native_row(current),
                command(current),
                current.record,
                current.clock,
                boot_id=current.record.tx2_boot_id,
                deadline_ns=current.record.horizon_local_ns,
                bounds=BOUNDS,
            )
        )
        assert result.stage is DispatchStage.NOT_SENT
        assert ports.calls == []


'''
assert s.count(anchor) == 1
s = s.replace(anchor, new_tests + anchor)
imp = "from tests.unit.execution.test_dispatch import ContextRig, context_rig\n"
assert s.count(imp) == 1
s = s.replace(imp, imp + "from tests.unit.execution.test_journal_model import make_record\n")
p.write_text(s, encoding="utf-8", newline="\n")

p = ROOT / "tests/unit/execution/test_dispatch.py"
s = p.read_text(encoding="utf-8")
old = '''@pytest.mark.parametrize("fault", ["boot", "horizon"])
def test_old_boot_and_expired_horizon_refuse_committed_sent_data(
    tmp_path: Path, fault: str
) -> None:
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        if fault == "boot":
            source = StoreDispatchContexts(current.journal, boot_id="next-boot")
        else:
            current.clock.advance_ns(current.record.horizon_local_ns)
            source = current.source
'''
new = '''@pytest.mark.parametrize("fault", ["boot", "horizon", "signing"])
def test_old_boot_and_expired_horizon_refuse_committed_sent_data(
    tmp_path: Path, fault: str
) -> None:
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        if fault == "boot":
            source = StoreDispatchContexts(current.journal, boot_id="next-boot")
        elif fault == "horizon":
            current.clock.advance_ns(current.record.horizon_local_ns)
            source = current.source
        else:
            # Signed now, it could still be accepted after the stored horizon.
            window = current.record.recv_window_ms * 1_000_000
            current.clock.advance_ns(current.record.horizon_local_ns - window)
            source = current.source
'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
