"""Prepare three unadopted source candidates using stdlib text/AST only."""

import argparse
import ast
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
DEST = HERE / "candidates-v1"


def change(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"unique original required: {old[:100]!r}")
    return text.replace(old, new, 1)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def build_engine(text):
    text = change(text, "    evaluate,\n", "    evaluate,\n    evaluate_minimum,\n")
    text = change(text, "from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent", "from trader_domain.risk_intent import IntentAction, IntentEffect, RiskBook, TradeIntent")
    text = change(text, "from trader_domain.risk_verdict import GateReport, RiskVerdict, VerdictDecision", "from trader_domain.risk_verdict import FeasibilityAnswer, GateReport, RiskVerdict, VerdictDecision")
    text = change(text, '    """Preview facade only; evaluate/recheck/feasibility are not delivered here."""', '    """Historical dry-run/minimum previews; executable evaluate/recheck are not delivered."""')
    text = change(text, '    async def dry_run(self, intent: TradeIntent) -> GateAnswer:\n        """Read one coherent view, preserving minimal reductions and cancellation.', '''    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        """Judge the original request without effects or an executable payload."""
        return await self._preview(intent)

    async def feasibility(self, intent: TradeIntent) -> FeasibilityAnswer:
        """Check an ENTER opportunity at its exchange minimum, without effects."""
        return FeasibilityAnswer.of((await self._preview(intent, minimum_query=True)).verdict)

    async def _preview(self, intent: TradeIntent, *, minimum_query: bool = False) -> GateAnswer:
        """Read one coherent view, preserving minimal reductions and cancellation.''')
    text = change(text, '            request_hash = content_hash(original)\n            repository = self._repository', '''            if minimum_query and original.action not in {
                IntentAction.ENTER_LONG,
                IntentAction.ENTER_SHORT,
            }:
                return _fault(original, "minimum-action")
            request_hash = content_hash(original)
            repository = self._repository''')
    text = change(text, '''                answer = evaluate(
                    original, inputs, limits, state, _derived(packet, inputs), policy, prior=None
                )''', '''                if minimum_query:
                    answer = evaluate_minimum(
                        original, inputs, limits, state, _derived(packet, inputs), policy
                    )
                else:
                    answer = evaluate(
                        original, inputs, limits, state, _derived(packet, inputs), policy, prior=None
                    )''')
    return text


MINIMUM_EVALUATOR = '''def evaluate_minimum(
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet | None,
    state: RiskState | None,
    derived: DerivedInputs | None,
    policy: EvaluationPolicy | None,
) -> GateAnswer:
    """Historical ENTER minimum query, always stripped; the original size is no demand.

    Only this distinct query uses the configured hard risk request, retaining all
    ordinary working/Kelly/brake/reentry and pointwise financial constraints.
    It never returns an executable candidate, regardless of supplied policy flags.
    """
    try:
        inputs = inputs.canonical_snapshot()
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
        answer = _invalid_snapshot_answer(intent, inputs)
    else:
        try:
            policy = None if policy is None else replace(policy, dry_run=True, reservation_id=None)
        except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
            policy = None
        if intent.action not in {IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT}:
            answer = GateAnswer(
                verdict=_verdict(
                    intent, inputs, limits, effect=IntentEffect.RISK_INCREASING,
                    codes=(RiskCode.CALC_FAILURE,), policy=policy,
                ),
                approval=None,
            )
        else:
            answer = _minimum_increasing(intent, inputs, limits, state, derived, policy)
    return GateAnswer(
        verdict=RiskVerdict.model_validate({
            **answer.verdict.model_dump(exclude_computed_fields=True),
            "dry_run": True,
            "reservation_id": None,
        }),
        approval=None,
        protection_approval=None,
    )


'''


MINIMUM_INCREASING = '''def _minimum_increasing(
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet | None,
    state: RiskState | None,
    derived: DerivedInputs | None,
    policy: EvaluationPolicy | None,
) -> GateAnswer:
    gates: GateReport | None = None
    try:
        limits, state, policy = _present(limits), _present(state), _present(policy)
        gates = evaluate_gates(intent, inputs, limits, state, policy)
        codes = gates.codes if not gates.open else _early_codes(intent, inputs, limits, state, policy)
        if codes:
            return GateAnswer(
                verdict=_verdict(
                    intent, inputs, limits, effect=IntentEffect.RISK_INCREASING,
                    codes=codes, policy=policy, derived=derived, gates=gates,
                ),
                approval=None,
            )
        derived = _present(derived)
        case = _MinimumEntryCase(intent, inputs, limits, state, derived, policy, gates)
        return case.answer(case.minimum())
    except (_RefusedError, BookError, StatsError) as error:
        return GateAnswer(
            verdict=_verdict(
                intent, inputs, limits, effect=IntentEffect.RISK_INCREASING,
                codes=(error.code,), policy=policy, derived=derived, gates=gates,
            ),
            approval=None,
        )
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
        return GateAnswer(
            verdict=_verdict(
                intent, inputs, None, effect=IntentEffect.RISK_INCREASING,
                codes=(RiskCode.CALC_FAILURE,), policy=None, gates=gates,
            ),
            approval=None,
        )


'''


MINIMUM_SEARCH = '''    def minimum(self) -> _Sized:
        """Test exactly the least positive legal quantity at each allowed leverage."""
        _require(self.minimum_query and not self.management)
        spec = self.spec
        lower = Fraction(spec.min_qty)
        if self.intent.order_kind is OrderKind.MARKET:
            lower = max(lower, Fraction(spec.market_min_qty))
        if spec.min_notional is not None:
            price = self.mark if self.intent.order_kind is OrderKind.MARKET else self.price
            unit = (
                Fraction(spec.contract_size)
                if spec.contract_size is not None
                else Fraction(price) * Fraction(self.scale)
            )
            lower = max(lower, Fraction(spec.min_notional) / unit)
        quantity = _exact(max(1, (lower / Fraction(self.step)).__ceil__()) * Fraction(self.step))
        _require(
            quantity <= spec.max_qty
            and (self.intent.order_kind is not OrderKind.MARKET or quantity <= spec.market_max_qty),
            RiskCode.SIZE_BELOW_MINIMUM,
        )
        self.request_quantity = quantity
        family = self.limits.family_limits(spec.family)
        top = min(
            self.limits.max_leverage, family.max_leverage, self.bound.max_leverage,
            self.intent.leverage_request or self.limits.max_leverage, 50,
        )
        failure = RiskCode.SIZE_BELOW_MINIMUM
        for leverage in range(1, top + 1):
            try:
                caps, _, _ = self._caps(leverage, point_quantity=quantity)
                self._fences(quantity, leverage)
                sized = _Sized(quantity, leverage, *self._liquidation(quantity, leverage), caps, None)
                self._check_minimum(sized)
            except _RefusedError as error:
                failure = error.code
            else:
                return sized
        raise _RefusedError(failure)

'''


POINT_CAPS = '''        if point_quantity is not None:
            _require(self.minimum_query)
            _require(point_quantity <= quantity, binding or RiskCode.LIMIT_RISK_PER_TRADE)
            _require(
                abs(Fraction(self.metrics.net) + Fraction(point_quantity) * delta)
                <= Fraction(self.limits.max_net_exposure_fraction) * Fraction(self.scope_equity),
                RiskCode.LIMIT_ACCOUNT_EXPOSURE,
            )
            exposures = dict(self.metrics.cvar_exposures)
            coin = instrument_coin(self.inputs, self.spec)
            exposures[coin] = _exact(
                Fraction(exposures.get(coin, _ZERO)) + Fraction(point_quantity) * delta
            )
            used = cvar_used(
                self.derived.cvar_model.scenarios,
                self.derived.cvar_model.matrix,
                exposures,
                method=self.policy.method,
            )
            _require(
                Fraction(used.used)
                <= Fraction(self.limits.max_portfolio_cvar_fraction) * Fraction(self.scope_equity),
                RiskCode.LIMIT_CVAR,
            )
            return caps, quantity, binding
'''


def build_evaluate(text):
    text = change(text, "    correlation_matrix,\n", "    correlation_matrix,\n    cvar_used,\n")
    text = change(text, "def _evaluate_increasing(\n", MINIMUM_EVALUATOR + MINIMUM_INCREASING + "def _evaluate_increasing(\n")
    text = change(text, '    """One caller-owned snapshot and the deterministic inner size/leverage search."""\n', '    """One caller-owned snapshot and the deterministic inner size/leverage search."""\n\n    minimum_query: bool = False\n')
    text = change(text, "        if intent.sizing is not None:\n            request = Fraction(intent.sizing.value)", "        if intent.sizing is not None and not self.minimum_query:\n            request = Fraction(intent.sizing.value)")
    text = change(text, "        if self.management:\n            # No order-size request is fabricated:", "        if self.management or self.minimum_query:\n            # No order-size request is fabricated:")
    text = change(text, "    def _caps(self, leverage: int) -> tuple[tuple[CapHeadroom, ...], Decimal, RiskCode | None]:", "    def _caps(\n        self, leverage: int, *, point_quantity: Decimal | None = None\n    ) -> tuple[tuple[CapHeadroom, ...], Decimal, RiskCode | None]:")
    text = change(text, "        cvar = max_add_under_cvar(\n", POINT_CAPS + "        cvar = max_add_under_cvar(\n")
    text = change(text, "    def search(self) -> _Sized:\n", MINIMUM_SEARCH + "    def search(self) -> _Sized:\n")
    text = change(text, '''        result = GateAnswer(verdict=verdict, approval=approval)
        from trader_domain.risk_verify import verify_approval  # noqa: PLC0415

        _require(
            verify_approval(''', '''        result = GateAnswer(verdict=verdict, approval=approval)
        from trader_domain.risk_verify import (  # noqa: PLC0415
            verify_approval,
            verify_minimum_approval,
        )

        verify = verify_minimum_approval if self.minimum_query else verify_approval
        _require(
            verify(''')
    text = change(text, "def _entry(\n", '''class _MinimumEntryCase(_EntryCase):
    """Private fixed-quantity query context; the ordinary context remains default."""

    minimum_query = True


def _entry(
''')
    return text


VERIFY_MINIMUM_QUANTITY = '''    def _minimum_quantity(self) -> None:
        """Independently require the least positive legal native quantity."""
        spec, intent = self.spec, self.intent
        step = _f(spec.step)
        lower = _f(spec.min_qty)
        if intent.order_kind is OrderKind.MARKET:
            other = _f(spec.market_step)
            numerator = step.numerator * other.numerator // gcd(step.numerator, other.numerator)
            step = Fraction(numerator, gcd(step.denominator, other.denominator))
            lower = max(lower, _f(spec.market_min_qty))
        if spec.min_notional is not None:
            price = self.mark if intent.order_kind is OrderKind.MARKET else self.price
            unit = _native_notional(spec, Fraction(1), price)
            lower = max(lower, _f(spec.min_notional) / unit)
        _require(self.q == max(1, ceil(lower / step)) * step)

'''


MINIMUM_VERIFIER = '''

def verify_minimum_approval(
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet,
    state: RiskState,
    derived: DerivedInputs,
    policy: EvaluationPolicy,
    answer: GateAnswer,
) -> bool:
    """Independently check an internal minimum-query candidate; not commit authority.

    The caller must strip the candidate before returning a feasibility preview.
    Ordinary executable verification deliberately retains original-request budgets.
    """
    try:
        if intent.action not in {IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT}:
            return False
        if answer.verdict.effect is not IntentEffect.RISK_INCREASING:
            return False
        inputs = inputs.canonical_snapshot()
        _RawGates(intent, inputs, limits, policy).run()
        report = _known(answer.verdict.gates)
        _require(report.open and not report.codes and answer.protection_approval is None)
        _MinimumCheck(intent, inputs, limits, state, derived, policy, answer).run()
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError, StopIteration):
        return False
    return True
'''


def build_verify(text):
    start = text.index("class _Check:")
    prefix, body = text[:start], text[start:]
    body = change(body, "class _Check:\n", "class _Check:\n    minimum_query: bool = False\n\n")
    body = change(body, "        if not self.management:\n            sizing = _known(intent.sizing)", "        if not self.management and not self.minimum_query:\n            sizing = _known(intent.sizing)")
    body = change(body, "    def run(self) -> None:\n        self._shape()\n", VERIFY_MINIMUM_QUANTITY + "    def run(self) -> None:\n        self._shape()\n        if self.minimum_query:\n            self._minimum_quantity()\n")
    body = change(body, "def verify_approval(\n", '''class _MinimumCheck(_Check):
    """Independent query context; ordinary executable verification stays default."""

    minimum_query = True


def verify_approval(
''')
    return prefix + body + MINIMUM_VERIFIER


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refine-unfrozen", action="store_true")
    args = parser.parse_args()
    specs = {
        "src/trader/risk/engine.py": build_engine,
        "src/trader_domain/risk_evaluate.py": build_evaluate,
        "src/trader_domain/risk_verify.py": build_verify,
    }
    pins = {}
    prepared = {}
    for name, builder in specs.items():
        original = (ROOT / name).read_bytes()
        text = builder(original.decode("utf-8").replace("\r\n", "\n"))
        ast.parse(text)
        output = DEST / name
        if output.exists() and not args.refine_unfrozen:
            raise ValueError("preserve frozen candidates; never overwrite")
        prepared[name] = text
        pins[name] = {"preimage_sha256": sha(original), "preimage_bytes": len(original)}
    for name, text in prepared.items():
        output = DEST / name
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
        pins[name].update(candidate_sha256=sha(output.read_bytes()), candidate_bytes=len(output.read_bytes()))
    (HERE / "source-pins-v1.json").write_text(json.dumps({"status": "UNADOPTED CACHE ONLY; AST parsed, no product imports/tests", "files": pins}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(pins))


if __name__ == "__main__":
    main()
