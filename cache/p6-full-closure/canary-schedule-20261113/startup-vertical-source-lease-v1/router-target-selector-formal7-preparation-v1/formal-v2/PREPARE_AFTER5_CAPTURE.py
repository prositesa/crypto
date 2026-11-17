from pathlib import Path

P = Path(__file__).parent
text = (P / "RUN_INPUT_CAPTURE_V3.py").read_text(encoding="utf-8")
text = text.replace('choices=("INPUT_BEFORE3", "INPUT_AFTER3")', 'choices=("INPUT_AFTER5",)')
text = text.replace("5347bd1b854a9a53531984b6f14e5bf2ee0fc134667ae48d36d37bf112b6f3ff",
                    "6f377657426ce8e1e18f8af5522b2de60eb1e384a5e7d51be46f54b08989116d")
target = P / "RUN_INPUT_AFTER5.py"
assert not target.exists()
compile(text, str(target), "exec")
target.write_bytes(text.encode("utf-8"))
print("PREPARED_FULL_AFTER_CAPTURE_NOT_EXECUTED")
