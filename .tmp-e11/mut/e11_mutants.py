"""E11 mutation catalogue (scratch): each mutant is one exact, once-only source replacement."""

D = "src/trader/execution/dispatch.py"
O = "src/trader/execution/oms.py"
R = "src/trader/execution/rate.py"
I = "src/trader/execution/intake.py"  # noqa: E741
T = "src/trader/sys/service/trade_wiring.py"
P = "src/trader/sys/service/production_ports.py"
X = "src/trader/sys/service/trade_rates.py"
B = "src/trader/bus/outbox.py"

MUTANTS = [
    {
        "id": "M01",
        "label": "dispatch: handoff exactly at the send cutoff is allowed",
        "file": D,
        "old": "    if started >= cutoff or deadline <= started:\n",
        "new": "    if started > cutoff or deadline <= started:\n",
    },
    {
        "id": "M02",
        "label": "dispatch: no cutoff re-check after the tx2 claim",
        "file": D,
        "old": "    if after >= cutoff or after >= deadline:\n",
        "new": "    if after >= deadline:\n",
    },
    {
        "id": "M03",
        "label": "dispatch: write deadline runs to the stored horizon",
        "file": D,
        "old": "    deadline = min(deadline_ns, latest_sign)\n",
        "new": "    deadline = min(deadline_ns, record.horizon_local_ns)\n",
    },
    {
        "id": "M04",
        "label": "dispatch: order quantity binding dropped",
        "file": D,
        "old": (
            "        copied.side is not record.side\n"
            "        or copied.quantity != record.quantity\n"
            "        or record.kind is not JournalOrderKind.ORDER\n"
        ),
        "new": (
            "        copied.side is not record.side\n"
            "        or record.kind is not JournalOrderKind.ORDER\n"
        ),
    },
    {
        "id": "M05",
        "label": "dispatch: an unclassified write failure is called NOT_SENT",
        "file": D,
        "old": (
            "                OutcomeClass.INDETERMINATE,\n"
            '                "dispatch:unclassified_write_failure",\n'
        ),
        "new": (
            "                OutcomeClass.NOT_SENT,\n"
            '                "dispatch:unclassified_write_failure",\n'
        ),
    },
    {
        "id": "M06",
        "label": "oms: an UNKNOWN outcome closes the SENT dispatch",
        "file": O,
        "old": "    if kind is OrderOutcomeKind.UNKNOWN:\n        return\n",
        "new": "    if kind is None:\n        return\n",
    },
    {
        "id": "M07",
        "label": "oms: never-sent fact accepted on a non-CREATED order",
        "file": O,
        "old": (
            "            evidence.action not in NEVER_SENT_ACTIONS"
            " or order.state is not OrderState.CREATED\n"
        ),
        "new": "            evidence.action not in NEVER_SENT_ACTIONS\n",
    },
    {
        "id": "M08",
        "label": "oms: a partial fill closes the dispatch",
        "file": O,
        "old": (
            "        if request.updated.state is OrderState.FILLED:\n"
            "            self._journal.close_pending(\n"
        ),
        "new": (
            "        if request.updated.state in {OrderState.FILLED, OrderState.PARTIALLY_FILLED}:\n"
            "            self._journal.close_pending(\n"
        ),
    },
    {
        "id": "M09",
        "label": "oms: stale-order CAS ignores the cumulative quantity",
        "file": O,
        "old": "        and row.cum_qty == order.cumulative_quantity\n",
        "new": "",
    },
    {
        "id": "M10",
        "label": "rate: CORE_REDUCE refuses at exactly its cap",
        "file": R,
        "old": "        if self.used() + weight > CORE_REDUCE_WEIGHT_PER_MINUTE:\n",
        "new": "        if self.used() + weight >= CORE_REDUCE_WEIGHT_PER_MINUTE:\n",
    },
    {
        "id": "M11",
        "label": "rate: a refunded admission keeps its CORE_REDUCE charge",
        "file": R,
        "old": (
            "            if ticket.core_reduce:\n"
            "                route.reduce.refund(ticket.budget_ticket.number)\n"
        ),
        "new": "",
    },
    {
        "id": "M12",
        "label": "rate: the exchange order counter is ignored",
        "file": R,
        "old": "        return max(own, observation.value + newer)\n",
        "new": "        return own\n",
    },
    {
        "id": "M13",
        "label": "intake: MANUAL may move the stop of an AI position",
        "file": I,
        "old": "    {IntentAction.CLOSE, IntentAction.REDUCE, IntentAction.CANCEL_ENTRY}\n",
        "new": (
            "    {IntentAction.CLOSE, IntentAction.REDUCE, IntentAction.CANCEL_ENTRY,"
            " IntentAction.MOVE_PROTECTION}\n"
        ),
    },
    {
        "id": "M14",
        "label": "intake: a stale prior answer can be rechecked",
        "file": I,
        "old": "            if record.result is None or record.result.answer is not prior.answer:\n",
        "new": "            if record.result is None:\n",
    },
    {
        "id": "M15",
        "label": "ownership: a foreign position on the intent's own symbol is ignored",
        "file": T,
        "old": "            if position.owned_trade_id is None and _key(position) != subject:\n",
        "new": "            if position.owned_trade_id is None:\n",
    },
    {
        "id": "M16",
        "label": "ownership: a REJECTED order still occupies its symbol",
        "file": T,
        "old": "        OrderState.REJECTED,\n        OrderState.ABSENT,\n    }\n",
        "new": "        OrderState.ABSENT,\n    }\n",
    },
    {
        "id": "M17",
        "label": "context: a closed dispatch row is still handed to the face",
        "file": P,
        "old": '            if row is None or row.state != "SENT":\n',
        "new": '            if row is None or row.state not in {"SENT", "OUTCOME", "NOT_SENT"}:\n',
    },
    {
        "id": "M18",
        "label": "context: SENT data readable until the horizon itself",
        "file": P,
        "old": (
            "            if record.tx2_boot_id != self._boot_id or latest_sign <= before:\n"
        ),
        "new": (
            "            if record.tx2_boot_id != self._boot_id"
            " or record.horizon_local_ns <= before:\n"
        ),
    },
    {
        "id": "M19",
        "label": "rates: a READ fault is refunded as if zero bytes left",
        "file": X,
        "old": "reply.fault_phase is not FaultPhase.CONNECT:\n",
        "new": "reply.fault_phase is FaultPhase.WRITE:\n",
    },
    {
        "id": "M20",
        "label": "outbox: a sequence gap is delivered",
        "file": B,
        "old": "                if sequence != after + 1:\n",
        "new": "                if sequence <= after:\n",
    },
]
