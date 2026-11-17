from pathlib import Path

P = Path(__file__).parent
text = (P / "QUALIFY_INPUT_BEFORE4.py").read_text(encoding="utf-8")
for old, new in (
    ("INPUT_BEFORE4", "INPUT_BEFORE5"),
    ("ce91ab8f78d9f9d7a9848380b66743137a4f66d3253916af286f45f9aec8102b", "6f377657426ce8e1e18f8af5522b2de60eb1e384a5e7d51be46f54b08989116d"),
    ("b223deafde71d882046cd435b6daa7a1c1695db48439e8f469a8320a2e7a8798", "914464f1110abd0df389aab21dabd7ea216d0ae7e473032c5a27f7d45cb8428c"),
    ("TAIL_CONTRACT.json", "ORPHAN_TAIL_CONTRACT.json"),
    ("delegated-inputs-rsrc-tail-v1/root-independent-review-v1/RESULT.json", "delegated-inputs-orphan-rsrc-v1/root-independent-review-v1/RESULT.json"),
):
    assert old in text
    text = text.replace(old, new)
target = P / "QUALIFY_INPUT_BEFORE5.py"
assert not target.exists()
compile(text, str(target), "exec")
target.write_bytes(text.encode("utf-8"))
print("PREPARED_ONLY_BEFORE5_QUALIFIER")
