"""Writes mutations.json for task B2 (brain plan section 9: M05-M13, M47, M58)."""

import json
from pathlib import Path

OUT = "src/trader_domain/brain_outputs.py"
PACK = "src/trader_domain/brain_pack.py"
T_OUT = "tests/unit/brain/test_outputs.py"
T_PACK = "tests/unit/brain/test_pack.py"
T_PROP = "tests/unit/brain/test_output_properties.py"

MUTATIONS = [
    ("M05", "NaN and Infinity accepted by the JSON reader", OUT,
     "parse_constant=_refuse_constant", "parse_constant=Decimal", [T_OUT, T_PROP]),
    ("M06", "the duplicate-key check removed", OUT,
     "object_pairs_hook=_unique_pairs", "object_pairs_hook=dict", [T_OUT, T_PROP]),
    ("M07", "extra=ignore on the answer models", OUT,
     'extra="forbid", strict=True, allow_inf_nan=False)',
     'extra="ignore", strict=True, allow_inf_nan=False)', [T_OUT, T_PROP]),
    ("M08", "a JSON number accepted (as text) in a price or ratio field", OUT,
     '    """A price or a ratio travels as a decimal STRING; a JSON number is refused (P4 D-26)."""\n'
     "    if not isinstance(value, str):\n",
     '    """A price or a ratio travels as a decimal STRING; a JSON number is refused (P4 D-26)."""\n'
     "    if isinstance(value, int | float):\n        return str(value)\n"
     "    if not isinstance(value, str):\n", [T_OUT, T_PROP]),
    ("M09a", "a percent of a triplet allowed up to 99", OUT,
     "Pct98 = Annotated[StrictInt, Field(ge=1, le=98)]",
     "Pct98 = Annotated[StrictInt, Field(ge=1, le=99)]", [T_OUT, T_PROP]),
    ("M09b", "confidence_pct allowed up to 101", OUT,
     "Pct100 = Annotated[StrictInt, Field(ge=0, le=PERCENT)]",
     "Pct100 = Annotated[StrictInt, Field(ge=0, le=PERCENT + 1)]", [T_OUT, T_PROP]),
    ("M09c", "a triplet sum of 103 accepted", OUT,
     "PERCENT_SUM_HIGH: Final = 102", "PERCENT_SUM_HIGH: Final = 103", [T_OUT, T_PROP]),
    ("M09d", "valid_for_min allowed to 241", OUT,
     "valid_for_min: Annotated[StrictInt, Field(ge=0, le=MAX_VALID_FOR_MIN)]",
     "valid_for_min: Annotated[StrictInt, Field(ge=0, le=MAX_VALID_FOR_MIN + 1)]",
     [T_OUT, T_PROP]),
    ("M10", "the pack_hash echo not compared with the request's pack_ref", OUT,
     "    if answer.pack_hash != request.pack_ref:\n",
     '    if answer.pack_hash == "never":\n', [T_OUT, T_PROP]),
    ("M11a", "the forecast's symbol set not compared with the pack's", OUT,
     "    if answered != expected:\n", "    if not answered:\n", [T_OUT, T_PROP]),
    ("M11b", "an advisor or decision symbol not checked against the pack", OUT,
     "    if (symbol is not None and answered != symbol) or pack.facts_of(answered) is None:\n",
     "    if symbol is not None and answered != symbol:\n", [T_OUT, T_PROP]),
    ("M12a", "the 64 KiB cap on an answer removed", OUT,
     "    return _too_large(size) if size > MAX_OUTPUT_BYTES else raw\n",
     "    return raw\n", [T_OUT, T_PROP]),
    ("M12b", "the 2000-character cap on a thesis removed", OUT,
     "ThesisText = Annotated[StrictStr, Field(max_length=THESIS_MAX), BeforeValidator(_clean_text)]",
     "ThesisText = Annotated[StrictStr, BeforeValidator(_clean_text)]", [T_OUT, T_PROP]),
    ("M12c", "the nesting cap removed before parsing", OUT,
     "    if nesting_depth(body) > MAX_OUTPUT_NESTING:\n",
     "    if nesting_depth(body) > 10**9:\n", [T_OUT, T_PROP]),
    ("M12d", "the 64 KiB cap on a pack doubled", PACK,
     "        if size > MAX_PACK_BYTES:\n", "        if size > 2 * MAX_PACK_BYTES:\n",
     [T_PACK]),
    ("M12e", "the 2 KiB cap on a self-review removed", PACK,
     "        if size > SELF_REVIEW_MAX_BYTES:\n", "        if size < 0:\n", [T_PACK]),
    ("M13a", "prose before the JSON skipped by scanning for a brace", OUT,
     "    body = text.strip()\n    if mode is SchemaMode.EXTRACT and body.startswith(_FENCE):\n",
     "    body = text.strip()\n"
     '    body = body[body.find("{") :] if "{" in body else body\n'
     "    if mode is SchemaMode.EXTRACT and body.startswith(_FENCE):\n", [T_OUT, T_PROP]),
    ("M13b", "text after the JSON object accepted", OUT,
     "    if body[end:].strip():\n", "    if False:\n", [T_OUT, T_PROP]),
    ("M47a", "a free-text field (rationale) read as a decision field", OUT,
     '{"thesis", "bull_case", "bear_case", "rationale", "key_risks", "reasons_not_to_trade"}',
     '{"thesis", "bull_case", "bear_case", "key_risks", "reasons_not_to_trade"}',
     [T_OUT, T_PROP]),
    ("M47b", "the structured view (what a decision reads) includes the thesis", OUT,
     "        if name not in kind.free_text\n",
     '        if name not in kind.free_text or name == "thesis"\n', [T_OUT, T_PROP]),
    ("M58a", "a secret-named field added to the pack", PACK,
     "    clim_4h: ClassCounts\n",
     "    clim_4h: ClassCounts\n    api_token: StrictStr | None = None\n", [T_PACK]),
    ("M58b", "a balance field added to the pack", PACK,
     "    account: None\n", "    account: None\n    balance: PackAmount | None = None\n",
     [T_PACK]),
]

documents = [
    {"id": ident, "edit": edit, "file": path, "old": old, "new": new, "tests": tests}
    for ident, edit, path, old, new, tests in MUTATIONS
]
here = Path(__file__).resolve().parent
(here / "mutations.json").write_text(json.dumps(documents, indent=1), encoding="utf-8")
root = here.parents[2]
for item in documents:
    count = (root / item["file"]).read_text(encoding="utf-8").count(item["old"])
    print(item["id"], count)
