"""Prepare original BACKTEST RuleRecords through the composition-owned RuleBook.

The composition root passes its bound RuleBook.prepare method. This module does
not import the plans service, mint identities, grant authority or build a substitute
rule engine. Registration and the original immutable request remain caller inputs.
An accepted RuleRecord is grammar/adaptation DATA, never a financial admission.
"""

from collections.abc import Callable
from hashlib import sha256
from typing import Protocol

from trader_domain.clock import NS_PER_MS
from trader_domain.lab_spec import JobSpec
from trader_domain.learn_adapt import AdaptationSet
from trader_domain.plan_records import RuleRecord, RuleRefusal, RuleRequest
from trader_domain.replay_merge import ReplayClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash


class PrepareRule(Protocol):
    """The original public Core RuleBook.prepare signature, injected at composition."""

    def __call__(
        self,
        request: RuleRequest,
        *,
        manifest: AdaptationSet,
        now_exch_ms: int,
    ) -> RuleRecord | RuleRefusal: ...


def prepare_backtest_rule(
    job: JobSpec,
    request: RuleRequest,
    *,
    rule_spec: bytes,
    manifest: AdaptationSet,
    clock: ReplayClock,
    prepare_rule: PrepareRule,
    checkpoint: Callable[[], None],
) -> RuleRecord | RuleRefusal:
    """Freshly prepare the actual request at the original replay clock.

    The caller supplies registered identity/spec bytes and the actual StrategyVersion
    separately; a RuleVersionId cannot stand in for that registration. This bounded
    seam checks the job's original parameter/spec bindings, without interpreting its
    opaque rule-code bytes or asserting the missing catalogue/economic-seed binding.
    The caller can retain RuleBook.records() if the post-call checkpoint expires.
    """
    checkpoint()
    if job.context.book is not RiskBook.BACKTEST or request.book is not RiskBook.BACKTEST:
        raise ValueError("rule preparation uses the actual BACKTEST job and request")
    if (
        sha256(rule_spec).hexdigest() != job.experiment.rule_spec_sha256
        or content_hash(request.registrations) != job.experiment.param_spec_sha256
        or content_hash(request.version.params) != job.parameters_sha256
    ):
        raise ValueError("original registered rule bytes, specs and parameters match this job")
    now_ns = clock.now_utc_ns()
    if not job.experiment.window.start_ns <= now_ns < job.experiment.window.end_ns:
        raise ValueError("the actual replay clock is inside the original job window")
    result = prepare_rule(request, manifest=manifest, now_exch_ms=now_ns // NS_PER_MS)
    checkpoint()
    return result
