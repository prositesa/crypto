"""Read-only probe: which refusal does each target get on the pending MARKET source?"""

import sys

ROOT = sys.argv[1]
sys.path[:0] = [ROOT, ROOT + "/src"]

import trader_domain  # noqa: E402
from tests.unit.risk import test_paper_native_boundaries as b  # noqa: E402
from tests.unit.risk.test_paper_native_inputs import paper_native_case  # noqa: E402
from trader_domain.risk_book import BookError, book_exposures  # noqa: E402
from trader_domain.risk_evaluate import evaluate  # noqa: E402

print("trader_domain from", trader_domain.__file__)


def show(label, case):
    answer = evaluate(*case)
    v = answer.verdict
    data = v.model_dump(exclude_computed_fields=True)
    print(label, "codes=", data.get("reason_codes"), "approval=", answer.approval is not None)
    for key in ("notes", "binding_scope"):
        if key in data:
            print("   ", key, "=", data[key])
    try:
        book_exposures(case[1], case[5].book_terms)
        print("   book_exposures: no refusal")
    except BookError as error:
        print("   book_exposures refused:", error, error.code)


scenario, payload, pending, source = b._pending_market_source()
eth = scenario.cores[1].profile.key
show("pooled same-symbol (BTC pending MARKET)", paper_native_case(source))
show("pooled other-symbol (ETH, no order)", paper_native_case(source, target_key=eth))

core = scenario.cores[0]
core.cancel(pending.order_id)
cancelled = scenario.capture("CANCEL_ORDER")
show("after cancel, other-symbol (ETH)", paper_native_case(cancelled, target_key=eth))
show("after cancel, same-symbol (BTC)", paper_native_case(cancelled))
