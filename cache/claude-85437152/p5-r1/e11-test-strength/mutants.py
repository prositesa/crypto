"""E11 test-strength review: 25 hand-written mutants of PR20 production code (no product change).

Each mutant is a list of (old, new) text pairs; every old text must occur exactly once in the
original file. The drivers apply a mutant only to a scratch copy, never to the reviewed tree.
"""

INTAKE = "src/trader/execution/intake.py"
RATE = "src/trader/execution/rate.py"
OUTBOX = "src/trader/bus/outbox.py"
DISPATCH = "src/trader/execution/dispatch.py"
OMS = "src/trader/execution/oms.py"
WIRING = "src/trader/sys/service/trade_wiring.py"
PORTS = "src/trader/sys/service/production_ports.py"

T_RATE = ["tests/unit/execution/test_rate_governor.py"]
T_INTAKE = ["tests/unit/execution/test_intake.py"]
T_OWNER = ["tests/unit/execution/test_ownership_supplier.py"]
T_OUTBOX = ["tests/unit/bus/test_outbox.py"]
T_DISPATCH = ["tests/unit/execution/test_dispatch_runtime.py"]
T_STATIC = ["tests/architecture/test_exec_static.py"]
T_CONTEXT = ["tests/unit/execution/test_dispatch.py"]
T_OMS = [
    "tests/unit/execution/test_oms.py",
    "tests/unit/execution/test_oms_fills.py",
    "tests/unit/execution/test_native_oms_outcome.py",
]

MUTANTS = [
    # ---------------- rate.py (pure L0: Windows .venv) ----------------
    {
        "id": "E11-01", "file": RATE, "where": "windows",
        "desc": "order-cap refusal no longer refunds the weight admission",
        "pairs": [(
            "            except BudgetRefusal:\n"
            "                if ticket.weight:\n"
            "                    route.weight.refund(ticket)\n"
            "                raise\n",
            "            except BudgetRefusal:\n"
            "                raise\n",
        )],
        "primary": T_RATE, "secondary": [],
    },
    {
        "id": "E11-02", "file": RATE, "where": "windows",
        "desc": "PROTECT order admission returns before the 418 ban check",
        "pairs": [(
            "        if weight.banned_until_mono_ns is not None:\n"
            "            raise BudgetRefusal(RefusalReason.BAN_ACTIVE, weight.banned_until_mono_ns - now)\n"
            "        if lane is Lane.PROTECT:\n"
            "            return\n",
            "        if lane is Lane.PROTECT:\n"
            "            return\n"
            "        if weight.banned_until_mono_ns is not None:\n"
            "            raise BudgetRefusal(RefusalReason.BAN_ACTIVE, weight.banned_until_mono_ns - now)\n",
        )],
        "primary": T_RATE, "secondary": [],
    },
    {
        "id": "E11-03", "file": RATE, "where": "windows",
        "desc": "an older (out-of-order) ORDER-COUNT response overwrites a newer observation",
        "pairs": [(
            "            or ticket.number >= held.ticket_number\n",
            "            or True\n",
        )],
        "primary": T_RATE, "secondary": [],
    },
    # ---------------- intake.py (pure L0, but a store test also imports it) ----------------
    {
        "id": "E11-04", "file": INTAKE, "where": "linux-heavy",
        "desc": "plan mutation 'the manual lock ignored': AI on a MANUAL symbol is not locked",
        "pairs": [(
            "    if intent.origin is IntentOrigin.AI and owner is IntentOrigin.MANUAL:\n"
            "        return RiskCode.SYMBOL_LOCKED_MANUAL\n",
            "",
        )],
        "primary": T_INTAKE, "secondary": T_OWNER,
    },
    {
        "id": "E11-05", "file": INTAKE, "where": "linux-heavy",
        "desc": "manual lock applied only to new-trade actions (AI management intent passes)",
        "pairs": [(
            "    if intent.origin is IntentOrigin.AI and owner is IntentOrigin.MANUAL:\n",
            "    if (\n"
            "        intent.origin is IntentOrigin.AI\n"
            "        and owner is IntentOrigin.MANUAL\n"
            "        and intent.action in NEW_TRADE_ACTIONS\n"
            "    ):\n",
        )],
        "primary": T_INTAKE, "secondary": T_OWNER,
    },
    {
        "id": "E11-06", "file": INTAKE, "where": "linux-heavy",
        "desc": "MANUAL intent on an AI-owned symbol no longer refused by the one-way rule",
        "pairs": [(
            "    if intent.origin is IntentOrigin.MANUAL and owner is IntentOrigin.AI:\n"
            "        return RiskCode.POSITION_CONFLICT\n",
            "",
        )],
        "primary": T_INTAKE, "secondary": T_OWNER,
    },
    {
        "id": "E11-07", "file": INTAKE, "where": "linux-heavy",
        "desc": "a RiskGate answer for another intent/book/venue is accepted",
        "pairs": [(
            "        if (answer.verdict.intent_id, answer.verdict.book, answer.verdict.venue) != (\n"
            "            intent.intent_id,\n"
            "            intent.book,\n"
            "            intent.venue,\n"
            "        ):\n"
            "            raise ValueError(\"the risk answer belongs to another intent\")\n",
            "",
        )],
        "primary": T_INTAKE, "secondary": T_OWNER,
    },
    {
        "id": "E11-08", "file": INTAKE, "where": "linux-heavy",
        "desc": "per-intent lock removed: identical concurrent intents each reach the RiskGate",
        "pairs": [(
            "        async with record.lock:\n"
            "            if record.result is not None:\n",
            "        if True:\n"
            "            if record.result is not None:\n",
        )],
        "primary": T_INTAKE, "secondary": T_OWNER,
    },
    # ---------------- bus/outbox.py (store) ----------------
    {
        "id": "E11-09", "file": OUTBOX, "where": "linux-light",
        "desc": "delivery no longer refuses a sequence gap",
        "pairs": [(
            "                if sequence != after + 1:\n"
            "                    raise RepositoryConflictError(\"OUTBOX_DELIVERY_SEQUENCE_GAP\")\n",
            "",
        )],
        "primary": T_OUTBOX, "secondary": [],
    },
    {
        "id": "E11-10", "file": OUTBOX, "where": "linux-light",
        "desc": "cursor acknowledged before the consumer commits (ack-before-effect)",
        "pairs": [(
            "                consume(event)\n"
            "                after, revision = self._outbox.acknowledge(\n"
            "                    self._consumer_id, through=sequence, expected_revision=revision\n"
            "                )\n",
            "                after, revision = self._outbox.acknowledge(\n"
            "                    self._consumer_id, through=sequence, expected_revision=revision\n"
            "                )\n"
            "                consume(event)\n",
        )],
        "primary": T_OUTBOX, "secondary": [],
    },
    # ---------------- execution/dispatch.py (store) ----------------
    {
        "id": "E11-11", "file": DISPATCH, "where": "linux-light",
        "desc": "a False TX2 claim (already handed) still sends",
        "pairs": [(
            "    if not claimed:\n"
            "        return DispatchObservation(record.key, DispatchStage.ALREADY_HANDED, None)\n",
            "",
        )],
        "primary": T_DISPATCH, "secondary": T_STATIC,
    },
    {
        "id": "E11-12", "file": DISPATCH, "where": "linux-light",
        "desc": "exchange write happens before the durable TX2 claim (effect before journal)",
        "pairs": [
            (
                "    claimed = journal.claim_sent(record)\n",
                "    early = await _write(writes, operation, DispatchToken(record.key), command, deadline)\n"
                "    claimed = journal.claim_sent(record)\n",
            ),
            (
                "        result = await _write(writes, operation, token, command, deadline)\n",
                "        result = early\n",
            ),
        ],
        "primary": T_DISPATCH, "secondary": T_STATIC,
    },
    {
        "id": "E11-13", "file": DISPATCH, "where": "linux-light",
        "desc": "price/stop envelope of the command no longer bound to the stored gate wire",
        "pairs": [(
            "    if (\n"
            "        isinstance(copied, OrderRequest | AlgoRequest | AmendRequest)\n"
            "        and wire.envelope != copied.envelope\n"
            "    ):\n"
            "        raise DispatchBindingError(\"DISPATCH_ENVELOPE_CHANGED\")\n",
            "",
        )],
        "primary": T_DISPATCH, "secondary": T_STATIC,
    },
    {
        "id": "E11-14", "file": DISPATCH, "where": "linux-light",
        "desc": "client order id of the command no longer bound to the journal record",
        "pairs": [(
            "    if isinstance(copied, OrderRequest | AlgoRequest) and copied.client_id != record.client_id:\n"
            "        raise DispatchBindingError(\"DISPATCH_CLIENT_BINDING_CHANGED\")\n",
            "",
        )],
        "primary": T_DISPATCH, "secondary": T_STATIC,
    },
    {
        "id": "E11-15", "file": DISPATCH, "where": "linux-light",
        "desc": "side and reduce_only of a new order no longer bound to the journal record",
        "pairs": [(
            "        copied.side is not record.side\n"
            "        or copied.quantity != record.quantity\n"
            "        or record.kind is not JournalOrderKind.ORDER\n"
            "        or copied.reduce_only is not record.reduce_only\n"
            "    ):\n"
            "        raise DispatchBindingError(\"DISPATCH_ORDER_BINDING_CHANGED\")\n",
            "        copied.quantity != record.quantity\n"
            "        or record.kind is not JournalOrderKind.ORDER\n"
            "    ):\n"
            "        raise DispatchBindingError(\"DISPATCH_ORDER_BINDING_CHANGED\")\n",
        )],
        "primary": T_DISPATCH, "secondary": T_STATIC,
    },
    {
        "id": "E11-16", "file": DISPATCH, "where": "linux-light",
        "desc": "record horizon ignored; only the caller deadline bounds the send",
        "pairs": [(
            "    deadline = min(deadline_ns, record.horizon_local_ns)\n",
            "    deadline = deadline_ns\n",
        )],
        "primary": T_DISPATCH, "secondary": T_STATIC,
    },
    # ---------------- execution/oms.py (store) ----------------
    {
        "id": "E11-17", "file": OMS, "where": "linux-heavy",
        "desc": "ACK commit skips its ORDER_SUBMITTED outbox event (dropped write)",
        "pairs": [(
            "                outbox_pending(\n"
            "                    writer,\n"
            "                    self._owner.clock,\n"
            "                    context,\n"
            "                    \"ORDER_SUBMITTED\",\n"
            "                    payload,\n"
            "                    sequence,\n"
            "                )\n",
            "",
        )],
        "primary": T_OMS, "secondary": T_OWNER,
    },
    {
        "id": "E11-18", "file": OMS, "where": "linux-heavy",
        "desc": "legacy fill path no longer refuses a store with native financial publication",
        "pairs": [(
            "            if writer.query(\"SELECT seq FROM risk_publication LIMIT 1\"):\n"
            "                raise OmsConflictError(\"OMS_NATIVE_FINANCIAL_PUBLISHER_REQUIRED\")\n",
            "",
        )],
        "primary": T_OMS, "secondary": T_OWNER,
    },
    {
        "id": "E11-19", "file": OMS, "where": "linux-heavy",
        "desc": "fill side no longer checked against the order side and reservation direction",
        "pairs": [(
            "        or previous.side != event.side.value\n"
            "        or (original.direction is PositionDirection.LONG and event.side is not Side.BUY)\n"
            "        or (original.direction is PositionDirection.SHORT and event.side is not Side.SELL)\n",
            "",
        )],
        "primary": T_OMS, "secondary": T_OWNER,
    },
    {
        "id": "E11-20", "file": OMS, "where": "linux-heavy",
        "desc": "duplicate-fill identity ignores the fill price",
        "pairs": [(
            "        \"qty\",\n"
            "        \"price\",\n"
            "        \"commission\",\n",
            "        \"qty\",\n"
            "        \"commission\",\n",
        )],
        "primary": T_OMS, "secondary": T_OWNER,
    },
    # ---------------- sys/service/trade_wiring.py (store) ----------------
    {
        "id": "E11-21", "file": WIRING, "where": "linux-heavy",
        "desc": "an UNKNOWN order is treated as terminal (stops occupying the symbol)",
        "pairs": [(
            "        OrderState.ABSENT,\n"
            "    }\n",
            "        OrderState.ABSENT,\n"
            "        OrderState.UNKNOWN,\n"
            "    }\n",
        )],
        "primary": T_OWNER, "secondary": [],
    },
    {
        "id": "E11-22", "file": WIRING, "where": "linux-heavy",
        "desc": "conflicting AI/MANUAL owners on one instrument: last writer wins, no refusal",
        "pairs": [(
            "    previous = owners.get(key)\n"
            "    _require(\n"
            "        value=previous is None or previous is origin, reason=\"OWNERSHIP_CONFLICTING_NATIVE_ORIGINS\"\n"
            "    )\n"
            "    owners[key] = origin\n",
            "    owners[key] = origin\n",
        )],
        "primary": T_OWNER, "secondary": [],
    },
    {
        "id": "E11-23", "file": WIRING, "where": "linux-heavy",
        "desc": "restored risk-state freshness (last_observed_ns age) no longer checked",
        "pairs": [(
            "                    and 0 <= now - state.last_observed_ns <= self._max_age_ns\n",
            "",
        )],
        "primary": T_OWNER, "secondary": [],
    },
    {
        "id": "E11-24", "file": WIRING, "where": "linux-heavy",
        "desc": "owners on a venue without an account observation are returned",
        "pairs": [(
            "            _require(\n"
            "                value={key.venue for key in result.owners} <= covered,\n"
            "                reason=\"OWNERSHIP_EXPOSURE_ACCOUNT_SCOPE_UNAVAILABLE\",\n"
            "            )\n",
            "",
        )],
        "primary": T_OWNER, "secondary": [],
    },
    # ---------------- sys/service/production_ports.py (store) ----------------
    {
        "id": "E11-25", "file": PORTS, "where": "linux-light",
        "desc": "a SENT context whose horizon passes during the Store read is still returned",
        "pairs": [(
            "        if finished >= horizon_ns:\n"
            "            raise DispatchContextError(\"DISPATCH_CONTEXT_STALE_TX2\")\n",
            "",
        )],
        "primary": T_CONTEXT, "secondary": T_DISPATCH,
    },
]
