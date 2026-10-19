from pathlib import Path
p = Path(r"C:/Users/NSDAA/CRYPTO-brain/tests/unit/brain/test_ensemble_properties.py")
t = p.read_text(encoding="utf-8")
def sub(old, new):
    global t
    assert t.count(old) == 1, old[:60]
    t = t.replace(old, new)
sub("""from trader_domain.brain_ensemble import (
    OutcomeKind,""", """from trader_domain.brain_ensemble import (
    DecisionSource,
    OutcomeKind,""")
sub("from trader_domain.brain_outputs import AdvisorV1, DecisionSource, ObjectionLevel, Stance",
    "from trader_domain.brain_outputs import AdvisorV1, ObjectionLevel, Stance")
sub("""        names = type(given_answer).free_text
        changed = given_answer.model_copy(update=dict.fromkeys(names & {"thesis"}, text))""",
"""        names = type(given_answer).free_text & TEXT_FIELDS
        changed = given_answer.model_copy(update=dict.fromkeys(names, text))""")
sub("""MODES: Final = ("ok", "ok", "ok", "missing", "old")""", """MODES: Final = ("ok", "ok", "ok", "missing", "old")
TEXT_FIELDS: Final = frozenset({"thesis", "bull_case", "bear_case", "rationale"})
\"\"\"The free-text fields of the answers that hold one text (lists and nested parts aside).\"\"\"""")
p.write_text(t, encoding="utf-8", newline="\n")
