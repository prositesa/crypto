from pathlib import Path
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
P = R / "_wf/codex-01a187fc/startup_fixture1_source_event_20261113.json"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
review_raw = (B / "integrated-review-v1/DELTA_CORE_FIXTURE_SOURCE_REVIEW.json").read_bytes()
assert hashlib.sha256(review_raw).hexdigest() == "9ef259dada3b194d8aac04aeb7bae0714807d6b07999f477acd35f8c7283a8b9"
old = P.read_bytes()
assert hashlib.sha256(old).hexdigest() == "b40cebbaed69aac183bc9e87319dd8f76431b85ec9a7a9ccd38d0923688e79f0"
event = json.loads(old)
a = "Root bounded fixture-delta source review pending/sourceonly and not diagnostic blocking."
b = "Root bounded same-batch fixture delta9ef259dada3b194d8aac04aeb7bae0714807d6b07999f477acd35f8c7283a8b9 SOURCE_ONLY_C0 sealed on exact9afe candidate/unchanged other33 inputs; bind same hashes to this commit, no runtime acceptance."
assert event["now"].count(a) == 1 and "Rootfixture-deltapending" in event["row"]
event["now"] = event["now"].replace(a, b, 1)
event["row"] = event["row"].replace("Rootfixture-deltapending", "Rootfixture-delta9ef259C0SOURCE_ONLY", 1)
saved = B / "core-runner-author-v1/checkpoint-007-final-current10/actualfailed-fixture-repair-v1/ROOT_EVENT.before-review-bind.json"
assert not saved.exists()
saved.write_bytes(old)
assert P.read_bytes() == old
P.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(hashlib.sha256(P.read_bytes()).hexdigest())
