"""Prepare the exact existing generic checkpoint event; no source/HF/Git writes."""
from pathlib import Path
import ast
from datetime import UTC, datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-final007-preservation-preflight-v1"
CP = B / "core-runner-author-v1/checkpoint-007-final-current10/CHECKPOINT.json"
CP_SHA = "3dc5c2ac596d1fd0962460fae6ec9f3c328e34bca17d03296039bbcd8fcd55d5"
T = R / "_wf/codex-01a187fc/run_startup_vertical_healthy6_checked_20261113.py"
T_SHA = "ba2133318941c20fdd1a2f39fb70eff3ca0ff1902d91e4fb416ddc2bca7fa40a"
G = R / "_wf/codex-01a187fc/preserve_startup_author_checkpoint_20261113.py"
G_SHA = "1aa8610b60a21ddac0e27a5639361faf1d65bbba137988f508d5e2461b995ed1"
EVENT = R / "_wf/codex-01a187fc/startup_final_core007_event_20261113.json"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-c", "core.fsmonitor=false", *args], cwd=W, env=ENV)


def put(path: Path, value: object) -> None:
    with path.open("xb") as output:
        output.write((json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


assert not E.exists() and not EVENT.exists()
E.mkdir()
assert sha(T.read_bytes()) == T_SHA and sha(G.read_bytes()) == G_SHA
module = ast.parse(T.read_text(encoding="utf-8"))
sets = {node.targets[0].id: ast.literal_eval(node.value) for node in module.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id in {"CORE", "SAFEBOX", "RETAINED"}}
assert {key: len(value) for key, value in sets.items()} == {"CORE": 10, "SAFEBOX": 12, "RETAINED": 7}
assert sha(CP.read_bytes()) == CP_SHA
cp = json.loads(CP.read_bytes())
assert set(cp["sources"]) == sets["CORE"] and cp["literal_test_cases"] == 87 and cp["test_functions"] == 44
statics_raw = (R / cp["statics_path"]).read_bytes()
assert sha(statics_raw) == cp["statics_sha256"] == "33e1306e9eb1a77884cf2af21931107471758d868e4cffd64093a44d0ae0b9ac"
statics = json.loads(statics_raw)
assert set(statics["checks"]) == {"ruff", "format", "mypy"}
assert all(row["exit"] == 0 for row in statics["checks"].values()) and statics["source_before_after_held"] is True
assert git("branch", "--show-current").decode().strip() == "codex/p6-current-status-startup"
old_head = git("rev-parse", "HEAD").decode().strip()
assert old_head == "841f15dee50416bf280f0113a35f98d7685fb8e8"
assert not git("diff", "--cached", "--name-only").strip()
inventory = git("ls-tree", "-r", "-z", "HEAD")
names = [row.split(b"\t", 1)[1].decode("utf-8") for row in inventory.split(b"\0") if row]
assert len(names) == 2513 and "deploy/router/bootstrap.toml" not in names
source = {}
for name, row in cp["sources"].items():
    raw = (W / name).read_bytes()
    assert raw == (CP.parent / "SOURCE" / name).read_bytes()
    assert sha(raw) == row["sha256"] == statics["sources"][name] and len(raw) == row["bytes"]
    ast.parse(raw.decode("utf-8"), filename=name)
    source[name] = raw
sb_path = B / "safebox-author-v1/rpc2-denied-implementation-v1/final-source-v1/FROZEN.json"
assert sha(sb_path.read_bytes()) == "06a45f75d5552b0239f859b60e7e7d5fa996496b6dfdcc8f757adb62c1607123"
sb = json.loads(sb_path.read_bytes())
assert set(sb["sources"]) == sets["SAFEBOX"]
for name, expected in sb["sources"].items():
    raw = (W / name).read_bytes()
    assert sha(raw) == expected
    source[name] = raw
for name in sets["RETAINED"]:
    raw = (W / name).read_bytes()
    assert raw == git("show", old_head + ":" + name), name
    source[name] = raw
assert len(source) == 29
assert sha(source["src/trader_safebox/data/MANIFEST.toml"]) == "e43c5fe38b26f5c7341c583e20375b97a7ca744e8f3fc1994714db889ac91798"
claim = json.loads((B / "CLAIM.json").read_bytes())
assert claim["selected_contract_sha256"] == "c70a61bc14fdc9fbd1c919654ff2da10137a3d6cfd32c91aeaccbb5a2e16039e"
for name, expected in claim["plan_pins"].items():
    assert sha(((R if name.startswith(".cache/") else W) / name).read_bytes()) == expected, name
changed = git("diff", "--name-only").decode("utf-8").splitlines()
assert changed and set(changed) <= sets["CORE"]
status = git("status", "--porcelain", "-z").split(b"\0")
assert all(not row.startswith(b"??") for row in status if row)
hf = W / "docs/HANDOFF.md"
old_hf = hf.read_bytes()
text = old_hf.decode("utf-8")
assert len([p for p in text.split("\n\n") if p.startswith("ANSWER ") and "CURRENTSTARTUP" in p]) == 1
assert sum(line.startswith("| P6 genuine current-account STARTUP STATUS vertical |") for line in text.splitlines()) == 1
assert sum(line.startswith("- حُفظ تنفيذSTATUS عند الإقلاع") for line in text.splitlines()) == 1
(E / "HANDOFF.before.md").write_bytes(old_hf)
put(E / "SOURCE29.json", {name: {"sha256": sha(raw), "bytes": len(raw)} for name, raw in sorted(source.items())})
now = datetime.now(UTC).isoformat()
event = {
    "checkpoint": "core-runner-author-v1/checkpoint-007-final-current10/CHECKPOINT.json",
    "checkpoint_sha256": CP_SHA, "source_key": "sources", "sha_format": "row",
    "stage_sources": changed, "evidence": "root-final007-source-preservation-v1",
    "commit_message": "WIP: seal current startup status source and delegated Linux verification claim",
    "summary_prefix": "- حُفظ تنفيذSTATUS عند الإقلاع",
    "summary": "- حُفظ تنفيذSTATUS عند الإقلاع بمصدر Core النهائي وفحوصه الثابتة الناجحة:٨٧ حالة، مع١٠٠ للخزنة و٦٢ للجذر، وكلها غير مشغّلة. أُسند الفحص المجمّع ثم ست حالات للمسار السليم إلى مساعد Root على المصدر نفسه. المراجعة والراوتر والتشغيل الافتراضي والبوابة والنشر والقبول الكامل للمرحلة٦ باقية؛ طلب#193 مسودة.",
    "now": (
        "ANSWER " + now + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP THISCOMMIT seals final Core10 "
        "(8 production incl original AccountOperation companion +2 tests) from CHECKPOINT007 3dc5c2ac; exact raw SOURCE10/current working bytes held. "
        "Actual own static021 33e1306e Ruff/format/strictMypy10 PASS with all10 hashes before/after; 44 functions/87 literal cases ALLruntimeUNRUN "
        "(Core32/60 +Runner12/27), all old60 AST/assertions/payloads retained. Exact actual native Unix AccountStatusClient positive+cleanup-failure "
        "controls authored; role/endpoint/corpus leaves explicit DATA, no production/native-cohort approval. Earlier base9 a928/static5775 "
        "is HISTORICAL only; initial static failures/refusals and all prior evidence remain preserved. SBox final12 FROZEN06a45/static3ca58 "
        "retained, 22 functions100 cases old76+new24 ALLUNRUN; its dependency statics do not qualify current Core union. "
        "Root3+new62 and Timer a6e/oldcodec1d29 retained exact; MF321 e43c only5FILE hashes/PIN-INVARIANT/order/7locks held. "
        "All29 scope paths current-source preflight exact, effective c70+db4a/5plan pins held; no source rewritten by gate helper. "
        "Root DELEGATES exclusive same-task W Git/index/HANDOFF and current composed pre-gate/HEALTHY6 diagnostic/archive to "
        "p6_gate_orchestrator, same RootCodex01a1d35d-6f16/win-naji; owner authored10 held and Root does not concurrently stage/edit W. "
        "Gate tool ba213331/preparation46c8b141 AST-only ready; original3da/845/04a8/4ce1/da27 unchanged, fresh detached clean worktrees only, "
        "count2513/protected bootstrap ABSENT via Git metadata only. No tests launched in THISCOMMIT. ONE integrated nonauthor batch awaits final H/T, "
        "not a diagnostic blocker. Typed authenticated denial only owned CANCELLING/UNKNOWN; actual terminalEOF/HelperSession.close precedes "
        "outputstopCANCELLED with originalEXITED retained; generic proof loss HOLD unchanged. Timer c990 full4 LinuxA7755/488e remains old-input component only. "
        "DraftPR193 OPEN/DRAFT/noautoMerge, current source not accepted. STARTUP/default/native/Homes/cohort/portal/VERSION/release/final train/merge/deploy/full6 OPEN. "
        "NEXT unchanged canonical default pre-gate on sealed H/T, then exact frozen-AST five selectors/six healthy diagnostic cases incl native client, "
        "archive actual PASS/FAIL, stop on any nonzero/identity failure and report original owner; NO formal affected/whole gate until Root release. "
        "Evidence root-final007-preservation-preflight-v1/SOURCE29.json and gate-orchestration-preparation-v1/PREPARATION.json. "
        "Latest original sync LOCK_HELD/cache mirror UNCONFIRMED; no lock break/deletions, source/docs ordinary pushed."
    ),
    "row": (
        "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / CoreRunner author10 +SafeBox12 +Root7; "
        "delegated p6_gate_orchestrator same task / win-naji; codex/p6-current-status-startup | THISCOMMIT finalCore10 CHECKPOINT0073dc5/"
        "static02133e1 Ruff-format-strictMypy10PASS/44functions87ALLUNRUN; old60 exact. SBox06a45/100UNRUN +Root62UNRUN retained; "
        "source29 exact/MF321e43/5plan pins held, no source rewrite. Explicit exclusive W Git/index/HF+pre-gate/HEALTHY6 diagnostic owner "
        "p6_gate_orchestrator; original tools unchanged/fresh detached/count2513/bootstrap NAME absent metadata only. "
        "No runtime result yet; integrated batch finalH/T next. c9907755 bounded old scope only. Source scope UNACCEPTED; "
        "VERSION/default/native/cohort/portal/release/finaltrain/merge/deploy/full6OPEN. NEXT original composed pre-gate then six healthy cases/archive; "
        "formal affected scope waits Root. Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge. |"
    ),
}
assert hf.read_bytes() == old_hf and all((W / name).read_bytes() == raw for name, raw in source.items())
put(EVENT, event)
put(E / "PREPARATION.json", {"utc": now, "parent": old_head, "checkpoint_sha256": CP_SHA,
                            "source29_sha256": sha((E / "SOURCE29.json").read_bytes()), "changed_Core_paths": changed,
                            "event": str(EVENT), "event_sha256": sha(EVENT.read_bytes()), "generic_preserve_sha256": G_SHA,
                            "source_unchanged": True, "status": "PREPARED_NO_GIT_OR_HF_MUTATION"})
print(json.dumps({"event": str(EVENT), "event_sha256": sha(EVENT.read_bytes()), "changed_Core_count": len(changed),
                  "preparation_sha256": sha((E / "PREPARATION.json").read_bytes())}))
