from pathlib import Path
p = Path(r"C:/Users/NSDAA/CRYPTO-brain/tests/unit/brain/test_ensemble.py")
t = p.read_text(encoding="utf-8")
def sub(old, new):
    global t
    assert t.count(old) == 1, old[:60]
    t = t.replace(old, new)
sub("from typing import Any\n", "from typing import Any, Final\n")
sub("""    view = result.view()
    assert sum(view["probs"], Decimal(0)) == 1  # type: ignore[call-overload]
    shares = [member["weight"] for member in view["members"]]  # type: ignore[attr-defined]
    assert sum([*shares, view["unweighted"]], Decimal(0)) == 1
""", """    view: dict[str, Any] = result.view()
    assert sum(view["probs"], Decimal(0)) == 1
    shares = [member["weight"] for member in view["members"]]
    assert sum([*shares, view["unweighted"]], Decimal(0)) == 1
""")
sub("def test_the_pool_refuses_inputs_that_do_not_belong_together(change: str, error: type) -> None:",
    "def test_the_pool_refuses_inputs_that_do_not_belong_together(\n    change: str, error: type[Exception]\n) -> None:")
p.write_text(t, encoding="utf-8", newline="\n")
