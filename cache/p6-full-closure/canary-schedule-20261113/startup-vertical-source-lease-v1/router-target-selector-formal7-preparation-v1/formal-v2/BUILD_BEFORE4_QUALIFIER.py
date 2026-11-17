from pathlib import Path

P = Path(__file__).parent
text = (P / "QUALIFY_INPUT_BEFORE.py").read_text(encoding="utf-8")
text = text.replace("INPUT_BEFORE3", "INPUT_BEFORE4")
text = text.replace("5347bd1b854a9a53531984b6f14e5bf2ee0fc134667ae48d36d37bf112b6f3ff",
                    "ce91ab8f78d9f9d7a9848380b66743137a4f66d3253916af286f45f9aec8102b")
old = '''assert actual["reuse"]["static_packages"] == 61 and actual["reuse"]["prior_compiled_facts"] == 1160
assert actual["reuse"]["prior_journal_sha256"] == "5ed155fd89c0c23bbb037d9fc2808bfd9fe9fa7333b9fb9f0bda85adb415a149"
assert actual["reuse"]["contract_sha256"] == pin(D / "RESUME_CONTRACT.json")["sha256"]'''
new = '''namespace = actual["bytecode_namespaces"]
assert len(namespace["all_static_distributions"]) == 61
assert namespace["completed_journal_sha256"] == "ec1b658ecc1019bf191a519a3f00027b00b175269db3a76b093f8ea0e22ba460"
assert namespace["tail_contract_sha256"] == pin(D / "TAIL_CONTRACT.json")["sha256"]
assert namespace["current_cache_sha_matches"] + len(namespace["reauthenticated_current_caches"]) == 1160
assert captured["driver_sha256"] == "b223deafde71d882046cd435b6daa7a1c1695db48439e8f469a8320a2e7a8798"'''
assert text.count(old) == 1
text = text.replace(old, new)
old = 'P / "delegated-inputs-resume-v1/root-independent-review-v1/RESULT.json"'
assert text.count(old) == 1
text = text.replace(old, 'P / "delegated-inputs-rsrc-tail-v1/root-independent-review-v1/RESULT.json"')
text = text.replace("static facts reused under body lease; every reused bytecode SHA rechecked and changed bytecode authenticated.",
                    "static facts reused under body lease; every reused bytecode SHA rechecked and changed bytecode authenticated; only tagged flags0 stale timestamp caches classified inactive through pinned current CPython SourceLoader.")
path = P / "QUALIFY_INPUT_BEFORE4.py"
assert not path.exists()
compile(text, str(path), "exec")
path.write_bytes(text.encode("utf-8"))
print("PREPARED_ONLY_BEFORE4_QUALIFIER")
