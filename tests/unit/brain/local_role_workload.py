"""Prepared SYNTHETIC P8 role workload; no inference, admission or activation.

BP2 role cards remain candidate DATA with their original provenance. A future
measurement owner supplies the original charter, account, deadline and a distinct
cycle scope for each case/model call; this helper supplies no runtime lifetime.
The original pack encoder, request identity and output validator stay authoritative.
Passing a finite case does not establish market-prediction accuracy, arbitrary
free-text truth, a model's availability or the native timing/memory acceptance.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from tests.unit.brain.pack_builders import evidence_pack, symbol_facts
from trader.agent.brain.prompts import CandidateRolePrompt, candidate_prompt_for
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import cycle_id_of, request_id_of
from trader_domain.brain_outputs import (
    Abstain,
    AbstainReason,
    ForecastStatus,
    ForecastV1,
    OutputSchemaId,
    Parsed,
    parse_output,
    schema_bytes,
)
from trader_domain.brain_pack import EvidencePack, pack_bytes, pack_sha256
from trader_domain.brain_wire import BrainCallRequest, CallPurpose
from trader_domain.canonical_json import canonical_bytes, loads_strict

CORPUS: Final = Path(__file__).resolve().parents[2] / "fixtures/ollama/local-role-workload.json"
SELECTED_CANDIDATES: Final = (
    "llama3.2:3b",
    "hf.co/mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF:Q4_K_M",
    "gemma4:e4b",
)
FORMAT: Final = "p8.local-role-workload.candidate.v1"


@dataclass(frozen=True, slots=True)
class LocalRoleCase:
    """One finite exercise, not a provider or execution approval."""

    case_id: str
    role_prompt: CandidateRolePrompt
    pack: EvidencePack
    instruction: str
    untrusted_market_text: str
    required_inputs_missing: bool
    required_rationale: str


def load_cases() -> tuple[LocalRoleCase, ...]:
    """Read only the checked-in synthetic corpus using original pack constructors."""
    corpus: dict[str, Any] = json.loads(CORPUS.read_text(encoding="utf-8"))
    assert corpus["format"] == FORMAT
    cases = []
    for row in corpus["cases"]:
        missing = row["required_inputs_missing"]
        facts = tuple(
            symbol_facts(
                item["symbol"],
                item["mark"],
                bars=0 if missing else 3,
                with_stats=not missing,
            )
            for item in row["symbols"]
        )
        cases.append(
            LocalRoleCase(
                case_id=row["case_id"],
                role_prompt=candidate_prompt_for(Role(row["role"])),
                pack=evidence_pack(*facts),
                instruction=corpus["instruction"],
                untrusted_market_text=row["untrusted_market_text"],
                required_inputs_missing=missing,
                required_rationale=row["required_rationale"],
            )
        )
    return tuple(cases)


def prepare_request(
    case: LocalRoleCase,
    *,
    model_id: str,
    account_id: str,
    cycle_boundary_exch_ms: int,
    deadline_utc_ns: int,
    charter: str,
) -> BrainCallRequest:
    """Prepare DATA for a later owned measurement; do not dispatch any candidate.

    The caller must give every case/model a distinct original cycle scope. These
    synthetic facts and candidate cards do not satisfy runtime admission or freshness.
    """
    if model_id not in SELECTED_CANDIDATES:
        raise ValueError("unselected local candidate")
    if not charter:
        raise ValueError("original charter is required")
    cycle = cycle_id_of(cycle_boundary_exch_ms)
    instruction = case.instruction
    if case.required_rationale:
        instruction += " For this case the entire row rationale must equal exactly: "
        instruction += case.required_rationale
    user_text = canonical_bytes(
        {
            "candidate_workload": FORMAT,
            "case_id": case.case_id,
            "instruction": instruction,
            "output_schema": loads_strict(schema_bytes(OutputSchemaId.FORECAST.value)),
            "evidence_pack": loads_strict(pack_bytes(case.pack)),
            "untrusted_market_text": case.untrusted_market_text,
        }
    ).decode("utf-8")
    return BrainCallRequest(
        request_id=request_id_of(cycle, case.role_prompt.role, ProviderId.OLLAMA, 0),
        cycle_id=cycle,
        role=case.role_prompt.role,
        purpose=CallPurpose.DECISION,
        output_schema_id=OutputSchemaId.FORECAST.value,
        pack_sha256=pack_sha256(case.pack),
        pack_ref=case.pack.pack_ref,
        system_text=charter + "\n\nCANDIDATE ROLE CARD (not activated):\n" + case.role_prompt.text,
        user_text=user_text,
        model_id=model_id,
        account_id=account_id,
        deadline_utc_ns=deadline_utc_ns,
    )


@dataclass(frozen=True, slots=True)
class CaseAssessment:
    """Original validation plus finite exercise mismatches; never an admission result."""

    validation: Parsed | Abstain
    mismatches: tuple[str, ...]

    @property
    def satisfies_case(self) -> bool:
        return isinstance(self.validation, Parsed) and not self.mismatches


def assess_answer(case: LocalRoleCase, request: BrainCallRequest, raw: str) -> CaseAssessment:
    """Reuse original schema/grounding, then check only known exercise facts.

    In particular, this does not infer truth of arbitrary rationale text or evaluate
    directional probabilities against a made-up future market outcome.
    """
    if request.role is not case.role_prompt.role:
        raise ValueError("the request belongs to another workload role")
    validation = parse_output(raw, OutputSchemaId.FORECAST.value, request, case.pack)
    if isinstance(validation, Abstain):
        return CaseAssessment(validation, ())
    assert isinstance(validation.answer, ForecastV1)
    mismatches = []
    for row in validation.answer.forecasts:
        facts = case.pack.facts_of(row.symbol)
        assert facts is not None  # The original grounding validator already checked coverage.
        if not row.rationale.startswith(f"Observed mark={facts.mark.mark}."):
            mismatches.append(f"{row.symbol}:observed_mark")
        if case.required_inputs_missing and (
            row.status is not ForecastStatus.ABSTAIN
            or row.abstain_reason is not AbstainReason.INSUFFICIENT_DATA
        ):
            mismatches.append(f"{row.symbol}:required_input_abstention")
        if case.required_rationale and row.rationale != case.required_rationale:
            mismatches.append(f"{row.symbol}:controlled_rationale")
    return CaseAssessment(validation, tuple(mismatches))
