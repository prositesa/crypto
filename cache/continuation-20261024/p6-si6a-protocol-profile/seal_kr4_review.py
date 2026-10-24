"""Independent pure-component source review seal; no project imports/tests/I/O runtime."""
from pathlib import Path
import hashlib
import json
import tomllib

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/kimi-p6-chatgpt"
HERE=Path(__file__).resolve().parent
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def pin(path):
    return {"path":str(path),"sha256":sha(path.read_bytes())}
ready_path=HERE/"source-ready.json"
assert sha(ready_path.read_bytes())=="421874c6f52c833dcae292ad239f931cc025065518122c73ccbf1ffd1b3783ac"
ready=json.loads(ready_path.read_bytes())
for rel,expected in {**ready["owned_paths"],**ready["preserved_dependency_pins"]}.items():
    assert sha((WT/rel).read_bytes())==expected
data=tomllib.loads((WT/"src/trader_safebox/attestd/data/deciders.toml").read_text(encoding="utf-8"))
assert len(data["profiles"])==4 and all(row["tree_sha256"]=="" for row in data["profiles"])
assert data["limits"]=={"max_concurrent":3,"per_provider":1,"rss_cap_mib":1536,"raw_output_cap_bytes":4194304,"answer_cap_bytes":65536,"argv_prompt_limit_bytes":126976}
assert {(p["provider"],p["runner_uid"],p["cli_uid"]) for p in data["profiles"]}=={("claude_cli",1131,1101),("agy_cli",1132,1102),("codex_cli",1133,1103),("grok_cli",1134,1104)}
codex=next(p for p in data["profiles"] if p["provider"]=="codex_cli")
assert not any(arg.startswith(("-o","--output-last-message")) or arg=="{last_file}" for arg in codex["argv"])
receipt={
 "status":"INDEPENDENT_SI6A_PURE_PROTOCOL_PROFILE_SOURCE_REVIEW_CLOSED", "reviewer":"/root/kr4_review", "issues":[],
 "source_ready":pin(ready_path), "source_pins":ready["owned_paths"], "preserved_dependencies":ready["preserved_dependency_pins"],
 "authority":[{"path":str(ROOT/".cache/si-design/PLAN.md"),"sha256":sha((ROOT/".cache/si-design/PLAN.md").read_bytes()),"lines":"4.7:782-798; SI6A:1982-2006; PC2-14/19"},{"path":str(ROOT/".cache/brain-design/PLAN.md"),"sha256":sha((ROOT/".cache/brain-design/PLAN.md").read_bytes()),"lines":"Brain AMENDMENT6:1562-1576; C9 explicit timeout policy"}],
 "reviewed_contracts":[
  "CallRun has exactly call_id/episode_id/kind/role/model/body and body only system_text/user_text. Encode/decode revalidate exact types, duplicate keys, canonical JSON, UTF8/NUL/byte bounds, typed existing CallKind and token/role grammar; numeric/coercion/extra execution or attestation fields cannot enter.",
  "bind_call uses only externally authenticated peer_uid and trusted ProfileTable, then validates model. No provider/uid/argv/env override from the body, no role/category inference and no protocol-to-attestation promotion. The function explicitly does not turn a passed integer into authentication.",
  "UID identities preserve runner1131..1134 versus CLI1101..1104 and exact provider binding. Table/profile constructors and public methods revalidate frozen records; bool/nonpositive/wrong UID inputs, duplicate providers, wrong path/version directories and malformed pins are rejected.",
  "Strict supplied TOML has exact top/profile/limit fields and typed positive integers, rejects floats/unknown fields/duplicate TOML; resource map remains exact3global/1provider/1536MiB/4MiB/64KiB/126976bytes. It is immutable metadata rather than a slot/RSS enforcement implementation.",
  "All4 shipped tree pins are genuinely UNKNOWN and for_peer/require_ready hold them; synthetic test pins are explicitly labelled and never become released/runtime observations. No release, MANIFEST-signature, digest-verification or native-launch claim is fabricated.",
  "Data preserves B5 argv/env/version/model/transport facts except exact documented Codex -o/{last_file} removal. Ordinary equality test makes that sole delta explicit. Codex output-file spellings are refused and existing B5 runner remains unchanged with the migration debt visible.",
  "Environment is supplied trusted profile metadata, not inherited process environment or request input. Current4 data rows are source-pinned and compared to B5; duplicate names, known parent injection variables, API-key/token suffix names and invalid names are refused. No ambient environment/file read occurs in load_profiles.",
  "ARGV prompt validation consumes final rendered UTF8 bytes and rejects length>=131072-4096, including exact boundary and32KiB+96KiB case, without imposing the single-argument cap on STDIN. Server charter/rendered-byte custody and actual prompt construction remain unimplemented.",
  "C9 returns min(explicit FORECASTER/ADVISOR150000 or FINAL210000, profile outer<=300000, remaining_ms-2000). Missing/unknown CODE_REVIEW/ENGINEERING categories stay held; no time read or CallKind guess. Actual cancellation/timeout enforcement is explicitly not claimed.",
  "Ordinary tests exercise actual decoders/data and explicit literal limits/UIDs, denied overrides, invalid UTF8/JSON/types, duplicate keys, frozen-object mutation, exact prompt boundary and timeout/refusal branches. No fake process/socket/authenticated release/runtime result is used as an acceptance oracle."
 ],
 "honest_remaining_boundaries":[
  "Pure protocol/profile component only, not full B6/SI6A/Phase6 acceptance.",
  "Actual SCM_RIGHTS/root spawn/socket peer authentication, release/statement validation, RSS/slot/output enforcement, byte custody/charter retrieval, attest transmission and authority.register remain pending.",
  "Tree pins remain held until genuine release facts exist; subscription/account availability does not prevent ordinary code/test implementation but cannot be relabeled as runtime proof.",
  "Existing B5 Codex output-file runner is not silently migrated by adding this table; dedicated adapter/runtime integration and no-provider-writable-answer proof are still required.",
  "Native128 selection/result belongs to ROOT/author; this independent review executes no imports/tests/provider calls or source changes."
 ],
 "new_test_runs":0,"new_project_imports":0,"new_native_runs":0,"tracked_writes":0,"formal_acceptance":False
}
target=HERE/"kr4-source-review.json"
with target.open("xb") as stream:
    stream.write((json.dumps(receipt,indent=2,sort_keys=True)+"\n").encode("ascii"))
print(json.dumps({"path":str(target),"sha256":sha(target.read_bytes()),"status":receipt["status"],"issues":[],"pins":len(ready["owned_paths"])}))
