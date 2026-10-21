"""Build only unadopted fee app candidates from three exact held source preimages."""

from pathlib import Path
import ast
import hashlib
import json


ROOT = Path(__file__).resolve().parents[5]
TARGET = Path(__file__).resolve().parent / "app-candidates-v7"
PINS = {
    "src/trader/risk/paper_config.py": "861667cff9bb44c36bdfec56f1039972f95d7879520dc84589634c066636d911",
    "src/trader/risk/memory_store.py": "b001d96ca300ddda7427346b4326857bbc137c165a45bcc0f4e9d3ada357e34a",
    "src/trader/admin/ctl/virtual_account.py": "62508d11af72d04ef171a96eb9702122a0a6bb49b01b719d670bdcf0191ca84a",
}


def change(text: str, before: str, after: str) -> str:
    if text.count(before) != 1:
        raise ValueError(f"exact unique source anchor required: {before[:80]!r}")
    return text.replace(before, after, 1)


sources = {}
for name, digest in PINS.items():
    raw = (ROOT / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"held original source changed: {name}")
    sources[name] = raw.decode("utf-8").replace("\r\n", "\n")

name = "src/trader/risk/paper_config.py"
text = sources[name]
text = change(text, "\n    PaperConfigFinalTime,\n", "\n    PaperConfigFinalTime,\n    PaperConfigKeyOrigin,\n    PaperConfigRowOrigin,\n")
text = change(text, "    copy_paper_fee_selection,\n", "    copy_paper_fee_selection,\n    paper_fee_model_record,\n")
text = change(text, "from trader_domain.risk_intent import RiskBook\n", "from trader_domain.risk_inputs import FeeRates\nfrom trader_domain.risk_intent import RiskBook\n")
text = change(text, "from trader_domain.venues import VenueId\n", "from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment\n")
text = change(text, "_RISK_SELECTION_FIELDS = (\n", '''_FEE_SELECTION_FIELDS = (
    "book", "source_kind", "maker_rate", "taker_rate", "maker_origin", "taker_origin"
)

_RISK_SELECTION_FIELDS = (
''')
text = change(text, "            PaperRiskRowOrigin,\n", "            PaperRiskRowOrigin,\n            PaperFeeSelection,\n            PaperConfigKeyOrigin,\n            PaperConfigRowOrigin,\n            FeeRates,\n            InstrumentKey,\n")
text = change(text, '                    "capture",\n                    "close",\n', '                    "capture",\n                    "close",\n                    "fee_rates",\n                    "_check_fee_model",\n                    "_fee_current",\n')
text = change(text, '            "_RISK_SELECTION_FIELDS",\n', '            "_RISK_SELECTION_FIELDS",\n            "_FEE_SELECTION_FIELDS",\n            "_capture_fee_slots",\n            "PaperFeeSelection",\n            "PaperConfigKeyOrigin",\n            "PaperConfigRowOrigin",\n            "copy_paper_fee_selection",\n            "paper_fee_model_record",\n            "FeeRates",\n            "InstrumentKey",\n            "require_binance_segment",\n')
text = change(text, '''def _capture_risk_slots(selection: PaperRiskSelection) -> tuple[_RiskSlotSnapshot, ...]:
''', '''def _capture_fee_slots(selection: PaperFeeSelection) -> tuple[_RiskSlotSnapshot, ...]:
    """Fixed fee scalars/origins only; histories are held by tuple identity.

    Full row validation/copying stays off-lock. No history-length-dependent
    traversal is added to a final publication check.
    """
    selected = _risk_slot_rows(selection, PaperFeeSelection, _FEE_SELECTION_FIELDS)
    rows = list(selected)
    for origin in (selected[4].expected, selected[5].expected):
        rows.extend(_risk_slot_rows(origin, PaperConfigKeyOrigin, _RISK_ORIGIN_FIELDS))
    return tuple(rows)


def _capture_risk_slots(
    selection: PaperRiskSelection, fees: PaperFeeSelection | None = None
) -> tuple[_RiskSlotSnapshot, ...]:
''')
text = change(text, '''        rows.extend(original)
    return tuple(rows)


def _risk_slots_current''', '''        rows.extend(original)
    if fees is not None:
        rows.extend(_capture_fee_slots(fees))
    return tuple(rows)


def _risk_slots_current''')
text = change(text, "        _capture_risk_slots(load.risk_selection),\n", "        _capture_risk_slots(load.risk_selection, load.selection),\n")
anchor = '''    @_hold_owner_core
    def capture(self, core_check: Callable[[_CoreGuards], bool]) -> PaperConfigView:
'''
addition = '''    @_hold_owner_core
    def _fee_current(
        self,
        core_check: Callable[[_CoreGuards], bool],
        root: _Root,
        active: _ConfigActive,
        slots: tuple[_RiskSlotSnapshot, ...],
    ) -> bool:
        """Bounded original identities only; usable under the existing final CAS.

        The held private check operation constructs slots off-lock; callers
        cannot supply this table to commit or donate a positive source.
        """
        if not core_check(self._core_guards):
            return False
        binding = self._binding
        if (
            type(root) is not self._shells.root
            or type(active) is not _ConfigActive
            or self._repository._root is not root  # noqa: SLF001 - held same-root integration
            or self._repository._paper_configurations.get(self._book) is not self  # noqa: SLF001 - actual fixed owner
            or self._dispatch is not self._shells.dispatch
            or type(binding) is not _NativeBinding
            or type(self._load) is not _NativePaperConfigLoad
            or binding.load is not self._load
            or not _binding_current(binding)
            or not _risk_slots_current(slots)
        ):
            return False
        current = root.books.get(self._book)
        if current is None or type(current.virtual) is not self._shells.virtual_class:
            return False
        virtual = current.virtual
        association = active.prepared_association
        if (
            type(association) is not _PreparedAssociation
            or type(association.virtual) is not self._shells.virtual_class
        ):
            return False
        return (
            _state(virtual) is active
            and active.registration is self._load is binding.load
            and association.registration is self._load
            and association.binding is binding
            and binding.genesis is virtual.receipt
            and association.virtual.receipt is virtual.receipt
        )

    @_hold_owner_core
    def _check_fee_model(
        self,
        core_check: Callable[[_CoreGuards], bool],
        root: _Root,
        selection: PaperFeeSelection,
        effective_at_utc_ns: int,
        fees: tuple[FeeRates, ...],
    ) -> tuple[_ConfigActive, tuple[_RiskSlotSnapshot, ...]]:
        """Bind declared math to this actual source entirely outside the lock."""
        if not core_check(self._core_guards):
            raise PaperConfigurationUnavailable("owned fee source constructors changed")
        current = root.books.get(self._book)
        if (
            current is None
            or type(current.virtual) is not self._shells.virtual_class
            or type(_state(current.virtual)) is not _ConfigActive
        ):
            raise PaperConfigurationUnavailable("owned fee model has no active configuration")
        active = cast("_ConfigActive", _state(current.virtual))
        association = active.prepared_association
        if (
            type(association) is not _PreparedAssociation
            or type(association.virtual) is not self._shells.virtual_class
        ):
            raise PaperConfigurationUnavailable("owned fee model has no native activation association")
        activation = active.activation
        payload = activation.payload
        final_time = activation.final_time
        # Exact native fields are captured before copy/hash can run collaborators.
        slots = (
            *_risk_slot_rows(active, _ConfigActive, ("registration", "activation", "prepared_association")),
            *_risk_slot_rows(activation, PaperConfigActivation, ("payload", "final_time")),
            *_risk_slot_rows(payload, PaperConfigActivationPayload, ("selection",)),
            *_risk_slot_rows(final_time, PaperConfigFinalTime, ("activation_utc_ns",)),
            *_risk_slot_rows(association, _PreparedAssociation, ("registration", "binding", "virtual")),
            *_risk_slot_rows(association.virtual, self._shells.virtual_class, ("receipt",)),
            *_capture_fee_slots(payload.selection),
        )
        if not self._fee_current(root, active, slots):
            raise PaperConfigurationUnavailable("owned fee model original association changed")
        owned = copy_paper_fee_selection(payload.selection)
        if self._selection is None or self._binding is None:
            raise PaperConfigurationUnavailable("owned fee model original selection is absent")
        # These finite records validate and copy full histories off-lock only.
        original = paper_fee_model_record(self._selection, final_time.activation_utc_ns)
        if (
            paper_fee_model_record(owned, final_time.activation_utc_ns) != original
            or paper_fee_model_record(self._binding.selection, final_time.activation_utc_ns) != original
            or paper_fee_model_record(selection, effective_at_utc_ns) != original
        ):
            raise PaperConfigurationUnavailable("declared fees differ from the actual owned model")
        for row in fees:
            if type(row) is not FeeRates:
                raise PaperConfigurationUnavailable("owned fee model needs exact keyed fee rows")
            require_binance_segment(row.venue)
            if (
                row.maker_rate != owned.maker_rate
                or row.taker_rate != owned.taker_rate
                or row.as_of_utc_ns != final_time.activation_utc_ns
            ):
                raise PaperConfigurationUnavailable("fee table differs from the actual owned model")
        if not self._fee_current(root, active, slots):
            raise PaperConfigurationUnavailable("owned fee model changed during validation")
        return active, slots

    @_hold_owner_core
    def fee_rates(
        self, core_check: Callable[[_CoreGuards], bool], key: InstrumentKey
    ) -> FeeRates | None:
        """Read the original local model time, never refresh a clock or loader.

        The returned detached values are historical. Only a held native
        operation and the same-root commit can bind them to a current source.
        Changed native class/owner storage may raise the existing
        PaperConfigurationUnavailable during decorator preflight.
        """
        if not core_check(self._core_guards) or type(key) is not InstrumentKey:
            return None
        try:
            require_binance_segment(key.segment)
            InstrumentKey(key.segment, key.symbol)
            root = self._repository._capture_root()  # noqa: SLF001 - pointer capture only
            current = root.books[self._book]
            if type(current.virtual) is not self._shells.virtual_class:
                return None
            active = _state(current.virtual)
            if type(active) is not _ConfigActive:
                return None
            selection = copy_paper_fee_selection(active.activation.payload.selection)
            effective = active.activation.final_time.activation_utc_ns
            state, slots = self._check_fee_model(root, selection, effective, ())
            result = FeeRates(
                symbol=key.symbol,
                venue=key.segment,
                maker_rate=selection.maker_rate,
                taker_rate=selection.taker_rate,
                as_of_utc_ns=effective,
            )
            if not self._fee_current(root, state, slots):
                return None
        except (AttributeError, KeyError, TypeError, ValueError, PaperConfigurationUnavailable):
            return None
        else:
            return result

'''
text = change(text, anchor, addition + anchor)
sources[name] = text

name = "src/trader/risk/memory_store.py"
text = sources[name]
text = change(text, "from collections.abc import Mapping\n", "from collections.abc import Callable, Mapping\n")
text = change(text, "from trader.risk.paper_config import PaperConfigurationOwner\n", "from trader.risk.paper_config import PaperConfigurationOwner, _ConfigActive, _RiskSlotSnapshot\n")
text = change(text, "from trader_domain.risk_inputs import Count, ReservationView\n", "from trader_domain.paper_config import PaperFeeSelection\nfrom trader_domain.risk_inputs import Count, FeeRates, ReservationView\n")
anchor = "class MemoryRiskRepository:\n"
held = '''type _FeeMatch = Callable[
    [PaperConfigurationOwner, _Root, PaperFeeSelection, int, tuple[FeeRates, ...]],
    tuple[_ConfigActive, tuple[_RiskSlotSnapshot, ...]],
]
type _FeeCurrent = Callable[
    [PaperConfigurationOwner, _Root, _ConfigActive, tuple[_RiskSlotSnapshot, ...]], bool
]
type _FeeAssociate = Callable[
    [MemoryRiskRepository, _Root, _Root | None, RequestKey],
    tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...]] | None,
]
type _FeeOperation[Result] = Callable[
    [MemoryRiskRepository, _FeeAssociate, _FeeCurrent, PreparedDecision], Result
]


def _fee_association(
    repository: "MemoryRiskRepository",
    base: _Root,
    candidate: _Root | None,
    key: RequestKey,
    check_fees: _FeeMatch,
) -> tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...]] | None:
    """After full context validation, bind every virtual positive to the actual source."""
    if candidate is None or repository._capture_root() is not base:  # noqa: SLF001 - winner retained
        return None
    receipt = candidate.receipts[key]
    answer = receipt.answer
    executable = answer.verdict.effect is IntentEffect.RISK_INCREASING and (
        answer.approval is not None or answer.protection_approval is not None
    )
    if not executable:
        return None
    binding = receipt.context
    if binding is None:
        raise InvalidCommit("executable source binding requires its checked v2 context")
    context = DecisionContextV2.from_bytes(
        binding.context_bytes, expected_context_hash=binding.context_hash
    )
    policy = context.evaluation_policy()
    selection, effective = policy.paper_fee_selection, policy.paper_fee_effective_at_utc_ns
    book = base.books[key[0]]
    if key[0] not in (RiskBook.PAPER, RiskBook.SIMULATION) or book.virtual is None:
        if selection is not None or effective is not None:
            raise InvalidCommit("public configured fees cannot supply a native source")
        return None
    # Pending/lost/closed/unavailable sources never fall back to legacy.
    owner = repository._paper_configurations.get(key[0])  # noqa: SLF001 - fixed owner index
    if (
        type(owner) is not PaperConfigurationOwner
        or owner._repository is not repository  # noqa: SLF001 - exact fixed owner
        or owner._book is not key[0]  # noqa: SLF001 - exact fixed book
        or selection is None
        or effective is None
    ):
        raise InvalidCommit("virtual risk increase needs its actual configured fees")
    try:
        active, slots = check_fees(
            owner, base, selection, effective, context.payload.decision.inputs.fees
        )
    except (ValueError, TypeError, RiskStoreError) as exc:
        if repository._capture_root() is not base:  # noqa: SLF001 - existing final CAS decides Stale
            return None
        raise InvalidCommit("configured fees are not this actual source") from exc
    return owner, active, slots


def _hold_fee_operations[Result](
    operation: _FeeOperation[Result],
) -> "Callable[[MemoryRiskRepository, PreparedDecision], Result]":
    """Retain original private operations before callbacks; public commit ABI stays one unit."""
    check = PaperConfigurationOwner._check_fee_model  # noqa: SLF001 - original private operation
    current = PaperConfigurationOwner._fee_current  # noqa: SLF001 - original bounded identity check
    original_association = _fee_association

    def associate(
        repository: "MemoryRiskRepository", base: _Root, candidate: _Root | None, key: RequestKey
    ) -> tuple[PaperConfigurationOwner, _ConfigActive, tuple[_RiskSlotSnapshot, ...]] | None:
        return original_association(repository, base, candidate, key, check)

    def invoke(repository: MemoryRiskRepository, unit: PreparedDecision) -> Result:
        return operation(repository, associate, current, unit)

    return invoke


'''
text = change(text, anchor, held + anchor)
text = change(text, '''    def commit(self, unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
''', '''    @_hold_fee_operations
    def commit(
        self, associate: _FeeAssociate, fees_current: _FeeCurrent, unit: PreparedDecision
    ) -> Committed | Stale | CashBudgetRejected:
''')
text = change(text, '''        candidate, returned = self._prepare(base, unit, request, key, content, expected)
        with self._publication:
''', '''        candidate, returned = self._prepare(base, unit, request, key, content, expected)
        fee_association = associate(self, base, candidate, key)
        with self._publication:
''')
text = change(text, '''                and latest.head == expected.audit_head
            ):
''', '''                and latest.head == expected.audit_head
                and (
                    fee_association is None
                    or fees_current(fee_association[0], base, fee_association[1], fee_association[2])
                )
            ):
''')
sources[name] = text

name = "src/trader/admin/ctl/virtual_account.py"
text = sources[name]
text = change(text, "_GUARD_RECORD_KINDS = (\n", "_GUARD_RECORD_KINDS = (\n    PaperFeeSelection,\n    PaperConfigKeyOrigin,\n    PaperConfigRowOrigin,\n")
text = change(text, '''        PaperConfigurationOwner,
        (
            "__init__",
            "__dict__",
            "_registered_in",
''', '''        PaperConfigurationOwner,
        (
            "__init__",
            "__dict__",
            "fee_rates",
            "_check_fee_model",
            "_fee_current",
            "_registered_in",
''')
text = change(text, '''            "_RISK_SELECTION_FIELDS",
            "_RISK_CONTROL_FIELDS",
''', '''            "_RISK_SELECTION_FIELDS",
            "_FEE_SELECTION_FIELDS",
            "_capture_fee_slots",
            "PaperFeeSelection",
            "PaperConfigKeyOrigin",
            "PaperConfigRowOrigin",
            "copy_paper_fee_selection",
            "paper_fee_model_record",
            "FeeRates",
            "InstrumentKey",
            "require_binance_segment",
            "_RISK_CONTROL_FIELDS",
''')
text = change(text, '''        _risk_records_module.__dict__,
        (
            "content_hash",
''', '''        _risk_records_module.__dict__,
        (
            "content_hash",
            "plain_object",
''')
text = change(text, '''        _paper_domain_module.__dict__,
        (
            "_storage",
''', '''        _paper_domain_module.__dict__,
        (
            "PaperFeeSelection",
            "PaperConfigKeyOrigin",
            "PaperConfigRowOrigin",
            "copy_paper_fee_selection",
            "copy_paper_config_key_origin",
            "copy_paper_config_row",
            "_rate",
            "_fee_key",
            "_class_label",
            "_type_name",
            "paper_fee_selection_record",
            "paper_fee_model_record",
            "_fee_origin_record",
            "_fee_row_record",
            "plain_object",
            "MAX_INT64",
            "_storage",
''')
sources[name] = text

manifest = {"status": "CACHE_ONLY_UNADOPTED_NOT_TESTED", "originals": PINS, "candidates": {}}
for name, text in sources.items():
    ast.parse(text)
    relative = Path(name).relative_to("src")
    output = TARGET / relative
    output.parent.mkdir(parents=True, exist_ok=True)
    if not output.resolve().is_relative_to(TARGET.resolve()):
        raise ValueError("candidate path escaped existing cache")
    output.write_text(text, encoding="utf-8", newline="\n")
    manifest["candidates"][str(relative).replace("\\", "/")] = hashlib.sha256(output.read_bytes()).hexdigest()
manifest_path = TARGET / "source-candidates-01a15df5-v1.json"
manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps(manifest, indent=2))
