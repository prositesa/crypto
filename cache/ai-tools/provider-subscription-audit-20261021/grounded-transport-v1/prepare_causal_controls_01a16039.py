"""Fresh focused causal plan only; original unchanged brain suites not executed."""
from pathlib import Path
import ast

here = Path(__file__).resolve().parent
source = (here / "source/src/trader_harness/providers/grounding.py").read_bytes().decode()
tree = ast.parse(source)
parse_assignment = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == "parse_output")
parse_text = ast.get_source_segment(source, parse_assignment)
mutants = [
    {"id": "G01-no-real-B2-parse", "before": parse_text, "after": "parsed = Parsed(OutputSchemaId.FORECAST, None)", "tests": ["test_b1_ok_does_not_mean_b2_valid[{}-PROV.INVALID_OUTPUT]"]},
    {"id": "G02-provider-rebind", "before": "held_result.provider_id is bound_provider", "after": "True", "tests": ["test_identity_checked_before_parser[provider_id-codex_cli]"]},
    {"id": "G03-B1-validation-bypass", "before": "held_request, held_result = _request(request), _result(result)", "after": "held_request, held_result = _request(request), result", "tests": ["test_full_b1_revalidation_precedes_parser[output_sha256-" + "0" * 64 + "]"]},
    {"id": "G04-nested-pack-revalidation-bypass", "before": "held_pack = EvidencePack.model_validate(tree, strict=True)", "after": "held_pack = pack", "tests": ["test_actual_mutated_nested_pack_refuses_before_parse[value0]"]},
    {"id": "G05-emitted-serialization-warning", "before": 'tree = pack.model_dump(mode="python", warnings="error")', "after": 'tree = pack.model_dump(mode="python", warnings=True)', "tests": ["test_actual_mutated_nested_pack_refuses_before_parse[PUBLIC_SYNTHETIC_GROUNDING_CANARY_01a16039]"]},
    {"id": "G06-required-candidate-bypass", "before": "held_request.output_schema_id == OutputSchemaId.FORECAST.value\n                        or symbol is not None", "after": "True", "tests": ["test_nonforecast_requires_explicit_candidate[brain.advisor.v1]"]},
    {"id": "G07-deadline-bypass", "before": "if held_result.received_utc_ns <= held_request.deadline_utc_ns:", "after": "if True:", "tests": ["test_held_deadline_is_not_extended[201]"]},
    {"id": "G08-owned-pack-retention", "before": "        held_request = held_result = held_pack = held_policy = tree = parsed = None", "after": "        held_request = held_result = held_policy = tree = parsed = None", "tests": ["test_original_context_errors_are_closed_caller_errors[pack]"]},
    {"id": "G09-foreign-context", "before": "except Exception as error:  # noqa: BLE001 -- No foreign text, warnings or context escape.\n        answer = None", "after": 'except Exception as error:\n        raise GroundingContractError("UNAVAILABLE")', "tests": ["test_parser_foreign_error_has_fixed_context_and_cleared_own_refs[RuntimeError-UNAVAILABLE]"]},
    {"id": "G10-candidate-substitution", "before": "symbol=symbol,", "after": "symbol=None,", "tests": ["test_nonforecast_requires_explicit_candidate[brain.decision.v1]"]},
]
for row in mutants:
    assert source.count(row["before"]) == 1, row["id"]
text = (here.parent / "provider-dispatch-v1/run_mutations_01a16039.py").read_bytes().decode()
text = text.replace('folder = here / "mutation-run0002"', 'folder = here / "mutation-run0001"')
text = text.replace("providers/dispatch.py", "providers/grounding.py").replace("providers.dispatch", "providers.grounding")
text = text.replace("test_provider_dispatch", "test_grounded_transport").replace("provider-dispatch", "grounded-transport")
start, end = text.index("mutants = ["), text.index("baseline = ")
text = text[:start] + "mutants = " + repr(mutants) + "\n" + text[end:]
(here / "run_causal_controls_01a16039.py").write_bytes(text.encode())
