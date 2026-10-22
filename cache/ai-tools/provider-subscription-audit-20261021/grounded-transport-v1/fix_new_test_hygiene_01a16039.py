"""Mechanical hygiene of unpublished new test only; no copied base changes."""
from pathlib import Path

here = Path(__file__).resolve().parent
path = here / "source/tests/test_grounded_transport.py"
text = path.read_bytes().decode()
for names in ("raw,reason", "schema,path,value", "field,value", "error_type,code"):
    text = text.replace('"' + names + '"', repr(tuple(names.split(","))))
text = text.replace("lambda *args, **kwargs: calls.append(args)", "lambda *args, **_kwargs: calls.append(args)")
text = text.replace("lambda *args, **kwargs: object()", "lambda *_args, **_kwargs: object()")
text = text.replace("def refuse(*args: object, **kwargs: object)", "def refuse(*_args: object, **_kwargs: object)")
text = text.replace("        from trader_domain.brain_wire import CallPurpose\n\n", "")
text = text.replace("    from trader_domain.brain_pack import SelfReview\n\n", "")
text = text.replace("    CallOutcome,\n", "    CallOutcome,\n    CallPurpose,\n    ProviderStatusReport,\n")
text = text.replace("from trader_domain.brain_pack import EvidencePack", "from trader_domain.brain_pack import EvidencePack, SelfReview")
text = text.replace("    structured_view,\n", "    parse_output as real_parse_output,\n    structured_view,\n")
text = text.replace("    real = grounding.parse_output\n", "")
text = text.replace("    def spy(raw, schema, held_request, held_pack, *, mode, symbol, policy):  # type: ignore[no-untyped-def]", "    def spy(raw: str | bytes, schema: str, held_request: BrainCallRequest, held_pack: EvidencePack, *, mode: SchemaMode, symbol: str | None, policy: GroundingPolicy) -> Parsed | Abstain:")
text = text.replace("return real(raw, schema, held_request, held_pack, mode=mode, symbol=symbol, policy=policy)", "return real_parse_output(raw, schema, held_request, held_pack, mode=mode, symbol=symbol, policy=policy)")
text = text.replace("def status(self):  # type: ignore[no-untyped-def]", "def status(self) -> ProviderStatusReport:")
text = text.replace("    assert (\n        type(result.answer)\n        is {FORECAST: ForecastV1, ADVISOR: AdvisorV1, DECISION: DecisionV1}[schema]\n    )", "    assert native_type(result.answer, {FORECAST: ForecastV1, ADVISOR: AdvisorV1, DECISION: DecisionV1}[schema])")
text = text.replace("def answer(req:", "def native_type(value: object, expected: type[object]) -> bool:\n    return type(value) is expected\n\n\ndef answer(req:")
path.write_bytes(text.encode())
formatter = here / "format_new_01a16039.py"
raw = formatter.read_bytes().decode()
raw = raw.replace('"--entrypoint", "/opt/venv/bin/ruff",', '"--workdir", "/source", "--entrypoint", "/opt/venv/bin/ruff",')
raw = raw.replace("copied25", "copied29")
formatter.write_bytes(raw.encode())
