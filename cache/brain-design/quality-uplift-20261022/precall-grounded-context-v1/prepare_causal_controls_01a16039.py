"""Fresh limited ownership/lifetime/context controls, never an old suite rerun."""
from pathlib import Path
import json

here = Path(__file__).resolve().parent
source = (here / "source/src/trader_harness/providers/context.py").read_bytes().decode()
mutants = [
    {"id": "PC01-request-alias", "before": "held_request = _copy_request(request)", "after": "held_request = request", "tests": ["test_true_precall_owner_survives_caller_and_transport_mutation"]},
    {"id": "PC02-pack-alias", "before": "held_pack = EvidencePack.model_validate(tree, strict=True)", "after": "held_pack = pack", "tests": ["test_true_precall_owner_survives_caller_and_transport_mutation"]},
    {"id": "PC03-outbound-alias", "before": 'return "UNAVAILABLE", _copy_request(owner._request)', "after": 'return "UNAVAILABLE", owner._request', "tests": ["test_every_outbound_and_inspection_is_a_fresh_detached_value"]},
    {"id": "PC04-market-as-fullpack", "before": "hashlib.sha256(pack_bytes(pack)).hexdigest()", "after": "pack.content_sha256()", "tests": ["test_fullpack_hash_does_not_collapse_selfreview_into_market_hash"]},
    {"id": "PC05-context-check-omission", "before": "_checked_call(held_request.output_schema_id, held_request, held_pack, symbol)", "after": "pass", "tests": ["test_invalid_context_refuses_before_any_parser_or_transport[role]"]},
    {"id": "PC06-candidate-omission", "before": "if held_request.output_schema_id != OutputSchemaId.FORECAST.value and symbol is None:", "after": "if False:", "tests": ["test_invalid_context_refuses_before_any_parser_or_transport[candidate_missing]"]},
    {"id": "PC07-outbound-self-retained", "before": 'code, answer = _outbound_closed(self)\n        except Exception:  # noqa: BLE001 -- Outer shell never exports foreign failures.\n            answer = None\n        finally:\n            del self', "after": 'code, answer = _outbound_closed(self)\n        except Exception:  # noqa: BLE001 -- Outer shell never exports foreign failures.\n            answer = None\n        finally:\n            pass', "tests": ["test_all_public_copy_failures_clear_owned_frames_and_keep_owner_usable[outbound_request-_copy_request]"]},
    {"id": "PC08-inspection-self-retained", "before": 'code, answer = _inspection_closed(self)\n        except Exception:  # noqa: BLE001 -- Same lifetime boundary for inspection.\n            answer = None\n        finally:\n            del self', "after": 'code, answer = _inspection_closed(self)\n        except Exception:  # noqa: BLE001 -- Same lifetime boundary for inspection.\n            answer = None\n        finally:\n            pass', "tests": ["test_all_public_copy_failures_clear_owned_frames_and_keep_owner_usable[inspection-replace]"]},
    {"id": "PC09-factory-input-retained", "before": "del bound_provider, request, pack, mode, symbol, policy", "after": "pass", "tests": ["test_invalid_context_refuses_before_any_parser_or_transport[role]"]},
    {"id": "PC10-validation-self-retained", "before": "del self, result", "after": "del result", "tests": ["test_supplied_result_cannot_rebind_original_context[model-other-model-IDENTITY]"]},
]
collected = set(json.loads((here / "runs/run0006/receipt.json").read_bytes())["results"][0]["proof"]["collected"])
for row in mutants:
    assert source.count(row["before"]) == 1, row["id"]
    assert all("::" + n in collected for n in row["tests"]), row["id"]
template = here.parent / "original-record-cohort-v1/run_causal_controls_01a16039.py"
text = template.read_bytes().decode()
text = text.replace('folder = here / "mutation-run0002"', 'folder = here / "mutation-run0002"')

text = text.replace("trader_domain/brain_calibration_cohort.py", "trader_harness/providers/context.py").replace("trader_domain.brain_calibration_cohort", "trader_harness.providers.context")
text = text.replace('"unit/brain/test_calibration_cohort.py"', '"test_grounded_context.py"')
text = text.replace("original-record-cohort", "precall-grounded-context")
start, end = text.index("mutants = ["), text.index("baseline = ")
text = text[:start] + "mutants = " + repr(mutants) + "\n" + text[end:]
(here / "run_causal_controls_01a16039.py").write_bytes(text.encode())
