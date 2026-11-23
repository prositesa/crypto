import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
inventory = []


def change(path, old, new):
    target = ROOT / path
    source = target.read_text(encoding="utf-8")
    assert source.count(old) == 1, (path, old[:100], source.count(old))
    target.write_text(source.replace(old, new), encoding="utf-8", newline="\n")


def replace_node(path, name, replacement, reason):
    target = ROOT / path
    source = target.read_text(encoding="utf-8")
    node = next(n for n in ast.parse(source).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    lines = source.splitlines(keepends=True)
    start = min([node.lineno, *(d.lineno for d in node.decorator_list)]) - 1
    inventory.append({"path": path, "node": name, "line": node.lineno, "end_line": node.end_lineno, "ast_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest(), "source_sha256": hashlib.sha256("".join(lines[start:node.end_lineno]).encode()).hexdigest(), "disposition": "retired" if not replacement else "rewritten_preserving_real_controls", "reason": reason})
    lines[start:node.end_lineno] = [replacement + "\n"] if replacement else []
    target.write_text("".join(lines), encoding="utf-8", newline="\n")


path = "tests/unit/service/test_native_paper_economic_currentness.py"
change(path, "type _Rows = tuple[tuple[DispatchKey, str], ...]\ntype _Installed = tuple[NativePaperMachineSnapshot, str, str, _Rows, _Rows, _Rows]\n\n\n", "")
change(path, "    installed: list[tuple[NativePaperMachineSnapshot, _Installed, NativePaperMachineSnapshot]] = (\n        field(default_factory=list)\n    )", "    installed: list[tuple[NativePaperMachineSnapshot, NativePaperMachineSnapshot]] = field(default_factory=list)")
change(path, "        repository = self.repository\n        installations = native_module._NATIVE_PAPER_MACHINE_INSTALLATIONS\n        with repository._publication:\n            machine", "        repository = self.repository\n        with repository._publication:\n            machine")
change(path, "            prior = installations[repository]\n", "")
change(path, "            installations[repository] = (\n                successor,\n                successor.publication_id,\n                successor.risk_digest,\n                successor.dispatches,\n                successor.orders,\n                successor.dispatch_states,\n            )\n        self.installed.append((machine, prior, successor))", "        self.installed.append((machine, successor))")
change(path, "        installations = native_module._NATIVE_PAPER_MACHINE_INSTALLATIONS\n        with repository._publication:", "        with repository._publication:")
change(path, "                machine, prior, successor = self.installed.pop()", "                machine, successor = self.installed.pop()")
change(path, "                    installations[repository] = prior\n", "")

path = "tests/unit/service/test_native_paper_query_lifecycle.py"
replace_node(path, "test_genuine_final_census_refuses_donated_reservation_roles_and_original_unknown_math", '''def test_genuine_final_census_preserves_unknown_reservation_math_and_actual_debts(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _genuine_query(initial_inputs, monkeypatch) as query:
            case = query.case
            before = await physical_census(case)
            machine = case.owner.machine_snapshot()
            root = case.owner._capture_root()
            ledger = root.books[RiskBook.PAPER].ledger
            record = DispatchRecord.from_body(
                loads_strict(dict(machine.dispatches)[query.key].encode("ascii"))
            )
            order = TypeAdapter(OrderRecord).validate_json(
                dict(machine.orders)[query.key], strict=True
            )
            item = native_paper._primary_reservation(ledger, record, order)
            assert isinstance(item, ReservationItem)
            assert item.binding is not None
            # Exercise UNKNOWN financial math without publishing a fabricated Root.
            unknown = mark_unknown(
                ledger,
                item.spec.original.reservation_id,
                ReservationEvent(
                    ReservationEventKind.UNKNOWN,
                    "d" * 64,
                    item.binding,
                    None,
                    "e" * 64,
                ),
            )
            assert not unknown.faults
            unknown_item = native_paper._primary_reservation(unknown.ledger, record, order)
            assert isinstance(unknown_item, ReservationItem)
            assert unknown_item.phase is ReservationPhase.UNKNOWN
            assert unknown_item.spec.original == item.spec.original
            assert unknown_item.binding == item.binding
            debts, unknown_keys = await case.paper.owner.run(
                lambda writer: case.paper._native_primary_stage_debts(
                    writer, deadline_ns=query.deadline_ns
                )
            )
            assert debts
            assert unknown_keys == ()
            assert case.owner._capture_root() is root
            assert root.books[RiskBook.PAPER].ledger is ledger
            assert await physical_census(case) == before
            assert (await query.receiver.finish()).state == "HELD"

    asyncio.run(scenario())''', "Remove own-code reservation supplier/global/class donations; preserve UNKNOWN reservation transition and actual unchanged durable debt scan.")
replace_node(path, "_query_registry_cells", "", "Canceled closure-cell identity census only; actual per-repository debt map remains.")
replace_node(path, "_refuse_copied_query_registry", "", "Canceled dictionary-copy and donated Work.check authentication only.")
replace_node(path, "_original_query_registry_controls", '''@contextmanager
def _query_lifetime_controls(query: _GenuineQuery) -> Iterator[list[object]]:
    method = PaperRepository._publish_native_primary_query
    repository = query.case.owner
    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    observed: list[object] = []

    def started(code: CodeType, _offset: int) -> None:
        assert code is method.__code__
        frame = sys._getframe(1)
        assert frame.f_locals["self"] is query.case.paper
        work, captured = frame.f_locals["work"], frame.f_locals["captured"]
        assert isinstance(work, native_paper.NativePaperWork)
        assert isinstance(captured, native_paper.native_paper_query_input_type())
        handle = captured.lease
        cell = repository._query_dispositions[handle]
        assert cell.captured is captured
        assert cell.work is work
        assert work in repository._works
        assert not observed
        observed.append(handle)
        with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_QUERY_PHYSICAL_REAP_REQUIRED"):
            repository.release_primary_query_disposition(handle)
        assert repository._query_dispositions[handle] is cell
        assert work in repository._works
        disposition = repository.primary_query_disposition(handle)
        assert disposition is not None
        assert disposition.markers == ()
        assert disposition.work_created
        assert native_paper.native_paper_query_disposition_writer(work, captured) is cell

    sys.monitoring.use_tool_id(tool, "query-physical-debt-lifetime")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, method.__code__, sys.monitoring.events.PY_START)
        yield observed
    finally:
        sys.monitoring.set_local_events(tool, method.__code__, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before
        assert PaperRepository._publish_native_primary_query is method''', "Preserve real Work/capture/disposition debt and pre-reap release refusal with the actual owner map; remove donated globals/cells.")
change(path, "            registry = _query_registry_cells()[0].cell_contents\n            with _original_query_registry_controls(query, monkeypatch) as observed:", "            registry = query.case.owner._query_dispositions\n            with _query_lifetime_controls(query) as observed:")
replace_node(path, "test_flat_source_declaration_private_cells_reject_donation_before_original_use", "", "Canceled cold source-declaration code/global/closure-cell donation authentication only.")
change(path, "    ReservationItem,\n", "    ReservationItem,\n    ReservationPhase,\n")

path = "tests/unit/transport/test_paper_funding_provenance.py"
change(path, "async def _owner() -> AsyncIterator[tuple[HttpTransport, SystemClock]]:", "async def _owner() -> AsyncIterator[tuple[defining.Httpx2Transport, SystemClock]]:")
change(path, "    try:\n        yield owner, clock", "    assert isinstance(owner, defining.Httpx2Transport)\n    try:\n        yield owner, clock")
path = "tests/unit/ctl/test_native_guard_policy_binding.py"
change(path, "    assert load.producer.alive is False\n    assert load.producer.stage == \"ENDED\"", "    producer = load.producer\n    assert isinstance(producer, ctl_virtual._NativePaperConfiguration)\n    assert producer.alive is False\n    assert producer.stage == \"ENDED\"")
path = "tests/unit/service/test_native_paper_inputs.py"
change(path, "from trader_domain.risk_inputs import ReconciliationStatus", "from trader_domain.risk_inputs import NativePaperSourceV2, ReconciliationStatus")
change(path, "                assert packet.inputs.native_paper is not None\n                assert packet.inputs.native_paper.risk_revision", "                assert isinstance(packet.inputs.native_paper, NativePaperSourceV2)\n                assert packet.inputs.native_paper.risk_revision")
path = "tests/unit/store/test_paper_primary_effect_index.py"
change(path, '            assert journal._effect_index_state == "REPLAYING"', '            assert str(journal._effect_index_state) == "REPLAYING"')

renames = {
"tests/unit/ctl/test_market_source_wiring.py": {"test_a_caller_cannot_donate_a_backend_or_public_frame": "test_market_source_constructor_rejects_invalid_bundle_data", "test_native_market_binds_to_same_restored_durable_root_without_donating_frames": "test_native_market_binds_to_same_restored_durable_root"},
"tests/unit/service/test_native_paper_initial_state.py": {"test_actual_missing_actor_never_donates_reconciled_or_publishes_state": "test_actual_missing_actor_never_publishes_reconciled_state"},
"tests/unit/service/test_native_recon_adoption.py": {"test_native_protection_refuses_donated_cover_without_committed_plan_origin": "test_native_protection_refuses_cover_without_committed_plan_origin"},
"tests/unit/service/test_paper_runtime.py": {"test_legacy_direct_paper_runtime_cannot_donate_a_store_link": "test_legacy_direct_paper_runtime_requires_an_opened_configuration_store"},
"tests/unit/service/test_sbox_channel.py": {"test_completed_late_policy_data_is_not_donated_to_a_fresh_read": "test_completed_late_policy_data_is_not_reused_for_a_fresh_read"},
"tests/unit/service/test_sbox_write_profile.py": {"test_owner_change_or_expiry_during_native_observation_is_not_donated": "test_owner_change_or_expiry_during_native_observation_closes_profile"},
"tests/unit/store/test_paper_protection_checkpoint.py": {"test_cover_machine_cannot_donate_stop_coverage": "test_cover_machine_requires_current_stop_coverage", "test_complete_position_join_rejects_missing_or_donated_fill_data": "test_complete_position_join_rejects_missing_or_mismatched_fill_data"},
}
for path, names in renames.items():
    for old, new in names.items():
        change(path, "def " + old + "(", "def " + new + "(")

path = "src/trader/store/repos/order_machine.py"
change(path, "_ORIGINAL_TX1_REVISION = 1\n_FIRST_CLOSE_REVISION = _ORIGINAL_TX1_REVISION + 1", "_INITIAL_TX1_REVISION = 1\n_FIRST_CLOSE_REVISION = _INITIAL_TX1_REVISION + 1")
change(path, "            getattr(row, name) != value\n            for name, value in vars(expected).items()", "            getattr(row, name) != getattr(expected, name)\n            for name in DispatchRow.model_fields")
path = "src/trader/store/repos/risk_publication.py"
change(path, "        return _issue_native_financial_store(*methods)", "        return _issue_native_financial_store(*methods, source=self, writer=self.owner)")
(ROOT / ".cache/static-closure-store/retired-nodes.json").write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"inventory": inventory, "renamed_real_controls": renames}, indent=2))
