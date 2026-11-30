"""Shared final-train delta evidence validation; no runner or product imports.

The official qualifier owns all test, freeze, lock, archive and cleanup effects.
This module validates their original records and associates unchanged successes;
it never turns an old receipt into a new-head run or a whole/BATCH_GREEN verdict.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import fnmatch
import re
import subprocess
import zipfile
from pathlib import Path
from typing import Any

BASELINE_SCHEMA = "final-train-delta-baseline-v1"
COMPOSITION_SCHEMA = "final-train-delta-composition-v1"
MEMBERS = ("x86_A", "x86_B", "native_A", "native_B")
# Exact existing linux_gate/sync_state secret-name policy, plus AGENTS bootstrap*.
SECRET_NAMES = (
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p8", "*.p12", "*.pfx", "*.der", "*.crt",
    "*.cer", "*.jks", "*.kdbx", "id_rsa*", "id_ed25519*", "id_ecdsa*", "*.ppk",
    "credentials*.json", "auth.json", "token*.json", "*.token", "*.secret", "*.keystore",
    "*secret*.[jtyic]*", "*api_key*.[jtyic]*", "*api-key*.[jtyic]*", "*apikey*.[jtyic]*",
    "*password*.[jtyic]*", "*passwd*.[jtyic]*", "*credential*.[jtyic]*", "token.[jtyic]*",
    "tokens.[jtyic]*", "bootstrap*.toml",
)
EVIDENCE_ROOTS = (
    Path("C:/Users/NSDAA/CRYPTO/.cache"),
    Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache"),
)


class DeltaRefused(RuntimeError):
    """A missing or contradictory evidence/input fact; never test success."""


def need(value: object, message: str) -> None:
    if not value:
        raise DeltaRefused("FINAL_DELTA: " + message)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def workflow_text(raw: bytes) -> str:
    """Rebuild qualify.run_logged Path.read_text UTF-8/universal-newline text."""
    with io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8", errors="replace", newline=None) as stream:
        return stream.read()


def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        need(key not in result, "duplicate JSON key: " + key)
        result[key] = value
    return result


class Reader:
    """Read each pinned local/archive input once during this validation job."""

    def __init__(self, roots: tuple[Path, ...] = EVIDENCE_ROOTS) -> None:
        self.files: dict[str, tuple[str, bytes | None]] = {}
        self.references: list[dict[str, Any]] = []
        self.roots = roots

    def path(self, value: str | Path) -> Path:
        path = Path(value)
        pieces = str(value).replace("\\", "/").split("/")
        need(not any(p.lower() in {"secret", "secrets"} for p in pieces), "protected evidence directory")
        need(not any(fnmatch.fnmatchcase(pieces[-1].lower(), pattern) for pattern in SECRET_NAMES), "protected evidence name")
        need(".." not in pieces and path.is_absolute(), "evidence path must be absolute")
        need(any(path.is_relative_to(root) for root in self.roots), "evidence outside owned cache roots")
        need(not path.is_symlink() and not path.is_junction(), "linked original evidence path")
        resolved = path.resolve(strict=True)
        need(any(resolved.is_relative_to(root.resolve()) for root in self.roots), "evidence resolves outside owned cache roots")
        return resolved

    def read(self, ref: dict[str, Any], *, json_data: bool | None = True) -> Any:
        need(isinstance(ref, dict), "pinned reference object required")
        path = self.path(ref["path"])
        need(re.fullmatch(r"[0-9a-f]{64}", ref["sha256"]), "invalid evidence digest")
        # Evidence grammar accepts only metadata/log/archive formats, never credentials.
        need(path.suffix.lower() in {".json", ".jsonl", ".txt", ".log", ".zip"}, "not an evidence file")
        key = str(path)
        if key not in self.files:
            if path.suffix.lower() == ".zip":
                checksum = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        checksum.update(chunk)
                self.files[key] = (checksum.hexdigest(), None)
            else:
                raw = path.read_bytes()
                self.files[key] = (digest(raw), raw)
        actual, raw = self.files[key]
        need(actual == ref["sha256"], "evidence bytes changed: " + key)
        if "member" in ref:
            member = ref["member"]
            need(isinstance(member, str) and not member.startswith(("/", "\\")) and ".." not in member.split("/"), "invalid archive member")
            need(not any(p.lower() in {"secret", "secrets"} for p in member.split("/")) and not any(fnmatch.fnmatchcase(member.rsplit("/", 1)[-1].lower(), pattern) for pattern in SECRET_NAMES), "protected archive member")
            with zipfile.ZipFile(path) as archive:
                need(archive.namelist().count(member) == 1, "archive member not unique")
                raw = archive.read(member)
            need(digest(raw) == ref["member_sha256"], "archive member bytes changed")
        self.references.append(dict(ref))
        if json_data is None:
            return None
        need(raw is not None, "archive metadata needs an explicit member")
        if not json_data:
            return raw
        result = json.loads(raw, object_pairs_hook=object_pairs)
        need(isinstance(result, dict), "evidence JSON object required")
        return result


def api_or_default(api: Any = None) -> Any:
    if api is not None:
        return api
    spec = importlib.util.spec_from_file_location("final_delta_receipt", Path(__file__).with_name("run_with_receipt.py"))
    need(spec is not None and spec.loader is not None, "official receipt API unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def covered(node: str, paths: list[str]) -> bool:
    file = node.partition("::")[0]
    return any(node == path or node.startswith(path + "::") or node.startswith(path + "[") or file == path or file.startswith(path + "/") for path in paths)


def paths(value: object) -> list[str]:
    need(isinstance(value, list), "explicit path list required")
    need(all(isinstance(p, str) and p.startswith("tests/") and "\\" not in p and "::" not in p and not any(s in {"", ".", ".."} for s in p.split("/")) for p in value), "canonical tests/ paths required")
    need(len(value) == len(set(value)), "duplicate paths")
    return value


def nodes(value: object) -> set[str]:
    need(isinstance(value, list), "explicit Linux node collection required")
    need(all(isinstance(n, str) and n.startswith("tests/") and "::" in n and "\\" not in n.partition("::")[0] and ".." not in n.partition("::")[0].split("/") for n in value), "invalid collected node ID")
    need(len(value) == len(set(value)), "duplicate collected node IDs")
    return set(value)


def source_record(source: dict[str, Any], api: Any, wt: Path) -> None:
    for key in ("head", "tree", "base"):
        need(re.fullmatch(r"[0-9a-f]{40}", source[key]), "unresolved source " + key)
    need(api.git(wt, "rev-parse", source["head"] + "^{tree}").stdout.strip() == source["tree"], "Git source tree differs")
    need(api.git(wt, "merge-base", "--is-ancestor", source["base"], source["head"], check=False).returncode == 0, "source base not included")


def blob_digest(wt: Path, revision: str, relative: str, api: Any) -> str | None:
    rows = api.git(wt, "ls-tree", "-z", revision, "--", relative).stdout
    if not rows:
        return None
    metadata, found = rows.rstrip("\0").split("\t", 1)
    need(found == relative and metadata.split()[1] == "blob", "changed input is not an exact Git blob")
    completed = subprocess.run(["git", "-C", str(wt), "cat-file", "blob", revision + ":" + relative], capture_output=True, check=True, env=api.ENV)
    return digest(completed.stdout)


def clean_receipt(record: dict[str, Any], source: dict[str, Any], api: Any) -> None:
    before, after = record.get("before", {}), record.get("after", {})
    need(record.get("state") == "TERMINAL" and type(record.get("exit")) is int, "receipt not terminal")
    need(record.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED", "receipt source unproved")
    need(before.get("head") == source["head"] and before.get("tree") == source["tree"] and before.get("detached") is True and before.get("status_porcelain") == [], "receipt source differs/dirty/attached")
    need(api.unchanged(before, after), "receipt before/after identity differs")


def report_facts(report: dict[str, Any], selected: set[str]) -> dict[str, Any]:
    """Infer only unaffected pass IDs from complete official collection + report.

    A teardown error can coexist with a call PASS; all such nodes remain failed
    obligations. No individual failed/unknown item is inferred healthy by counts.
    """
    counts = report.get("outcomes", {})
    need(report.get("exit_status") in (0, 1), "pytest interrupted/not a complete test result")
    need(isinstance(counts, dict) and all(k in {"passed", "failed", "error", "skipped"} and type(v) is int and v >= 0 for k, v in counts.items()), "unknown/nonterminal pytest outcomes")
    failed = report.get("failures", [])
    need(isinstance(failed, list), "actual failure diagnostics missing")
    need(all(f.get("id") in selected and f.get("kind") in {"failed", "error"} and re.fullmatch(r"[0-9a-f]{64}", f.get("fingerprint", "")) for f in failed), "unmapped failure diagnostic")
    for kind in ("failed", "error"):
        need(sum(f["kind"] == kind for f in failed) == counts.get(kind, 0), "failure count/diagnostic mismatch")
    skipped = [n for values in report.get("skip_ids", {}).values() for n in values]
    need(len(skipped) == len(set(skipped)) == counts.get("skipped", 0) and set(skipped) <= selected, "unaccounted skipped nodes")
    failed_nodes = {f["id"] for f in failed}
    need(not failed_nodes & set(skipped), "failure/skip overlap")
    passed = selected - failed_nodes - set(skipped)
    errors = {f["id"] for f in failed if f["kind"] == "error"}
    need(len(passed) <= counts.get("passed", 0) <= len(passed) + len(errors), "complete collection/report coverage differs")
    need((report["exit_status"] == 0) == (not failed), "report exit/failure contradiction")
    return {"counts": counts, "passed": passed, "skipped": set(skipped), "failed": failed_nodes, "failures": failed}


def ready(reader: Reader, ref: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    data = reader.read(ref)
    need(data.get("schema") == "p5-native-final-batch-v1" and data.get("state") == "READY" and data.get("source_head") == source["head"] and data.get("source_tree") == source["tree"], "actual READY collection/source differs")
    collection = data.get("collection", {})
    need(collection.get("source_head") == source["head"] and collection.get("source_tree") == source["tree"] and collection.get("linux_evidence"), "Linux collection provenance missing")
    for leg in ("A", "B"):
        need(nodes(collection["selected"][leg]), "empty full collection")
        need(not nodes(collection["selected"][leg]) & nodes(collection["default_deselected"][leg]), "collection selected/default overlap")
    return data


def delta_a_collection(reader: Reader, ref: dict[str, Any], source: dict[str, Any], api: Any) -> set[str]:
    """One original Linux collect-only result for the actual changed A subset."""
    data = reader.read(ref)
    need(data.get("schema") == "p5-delta-a-collection-v1", "actual delta A collection still pending")
    run = reader.read(data["receipt"])
    clean_receipt(run, source, api)
    command = run["command"]
    need(command[:2] == ["scripts/linux_gate.py", "pytest"] and command[command.index("--leg") + 1] == "A" and "--collect-only" in command and run["scope"] == "DIAGNOSTIC_NOT_QUALIFYING", "A collection is not original Linux data-only command")
    output = reader.read(data["stdout"], json_data=False).decode("utf-8")
    selected = nodes([line.strip() for line in output.splitlines() if line.startswith("tests/") and "::" in line])
    summary = reader.read(data["summary"])
    report = summary.get("steps", {}).get("pytest-A", {}).get("report", {})
    need(summary.get("head") == source["head"] and summary.get("label") == run["label"] and report.get("exit_status") == 0 and report.get("failures") == [] and selected, "A node IDs not proven by actual completed collection")
    return selected


def expected_native(manifest: dict[str, Any], part: str) -> set[str]:
    selected = nodes(manifest["collection"]["selected"]["A" if part == "A" else "B"])
    if part == "A":
        return selected
    index = int(part[1:]) - 1
    shard = manifest["shards"][index]
    generic = nodes(manifest["mutation_policy"]["generic_nodeids"])
    policy_files = set(manifest["mutation_policy"].get("file_policy_exclusions", []))
    # Existing official policy is the exact h3 tripwire file; no guessed exclusions.
    policy_files |= {"tests/hardening/h3/test_tripwire_mutations.py"}
    return {n for n in selected if covered(n, shard["paths"]) and n not in generic and n.partition("::")[0] not in policy_files}


def old_evidence(proof: dict[str, Any], reader: Reader, api: Any) -> dict[str, Any]:
    old = proof["old_source"]
    manifest = ready(reader, proof["old_ready"], old)
    results = {name: reader.read(proof[name]) for name in ("old_whole_x86", "old_native")}
    for result in results.values():
        need(result.get("worktree_removed") is True and result.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED", "old run cleanup/source incomplete")
        archive = {"path": result["archive"], "sha256": result["archive_sha256"]}
        # Streaming digest only; every retained archive remains at its original identity.
        reader.read(archive, json_data=None)
    need(results["old_whole_x86"].get("status") in {"GREEN", "RED"}, "old whole x86 not completed")
    need(results["old_whole_x86"].get("base") == old["base"], "original whole phase base differs")
    need(len(results["old_native"].get("native_parts", [])) == 4 and results["old_native"].get("native_status") in {"GREEN", "RED"}, "all original native members must be terminal before reuse")
    runs = proof["old_runs"]
    need([r["name"] for r in runs] == ["x86_A", "x86_B", "native_A", "native_B1", "native_B2", "native_B3"], "complete whole x86/native original members required")
    facts: dict[str, Any] = {}
    for spec in runs:
        name = spec["name"]
        native = name.startswith("native_")
        part = name.split("_", 1)[1]
        leg = "A" if part == "A" else "B"
        selected = expected_native(manifest, part) if native else nodes(manifest["collection"]["selected"][leg])
        run, summary = reader.read(spec["receipt"]), reader.read(spec["summary"])
        clean_receipt(run, old, api)
        need(summary.get("head") == old["head"] and summary.get("label") == run["label"], "old summary/source differs")
        need(summary.get("verdict") == ("GREEN" if run["exit"] == 0 else "RED"), "old receipt/summary verdict differs")
        if native:
            need(summary.get("complete") is True and summary.get("router", {}).get("removed") is True, "old native terminal cleanup incomplete")
            need(run["command"][:2] == ["scripts/linux_gate.py", "router-pytest"] and run["command"][run["command"].index("--target") + 1] == "test3", "old native target differs")
            canonical = digest(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8"))
            need(run.get("scope", {}).get("batch_manifest_sha256") == canonical, "original native receipt/READY association differs")
            index = ("A", "B1", "B2", "B3").index(part)
            declared = results["old_native"]["native_batch_plan"]["parts"][index]
            need(declared["name"] == part and declared["leg"] == leg, "original native part declaration differs")
            expected_command = ["scripts/linux_gate.py", "router-pytest", "--leg", leg, "--label", run["label"], "--target", "test3", "--", *declared["pytest_args"]]
            need(run["command"] == expected_command and run["scope"].get("batch_part") == index and run["scope"].get("base") == old["base"], "original native part argv/index/phase base differs")
            report = summary["steps"]["pytest-" + leg]["report"]
        else:
            need(run["command"] == ["scripts/linux_gate.py", "gate", "--serial", "--label", run["label"]] and run.get("scope") is None, "old x86 not original serial whole")
            need(summary.get("schedule") == "serial" and summary.get("selections", {}).get("B") == [], "old whole scope incomplete")
            report = reader.read(spec["report"])
            need(summary["counts"]["pytest-" + leg] == report["outcomes"], "whole summary/report counts differ")
        facts[name] = report_facts(report, selected)
    failures = {(name, f["id"], f["kind"], f["fingerprint"]) for name, fact in facts.items() for f in fact["failures"]}
    causes = proof["failure_causes"]
    need({(c["member"], c["nodeid"], c["kind"], c["fingerprint"]) for c in causes} == failures, "every actual failure needs its measured cause")
    for cause in causes:
        need(cause.get("facts") and all(isinstance(f, str) and f.strip() for f in cause["facts"]), "measured cause facts absent")
        reader.read(cause["evidence"], json_data=False)
    return {"facts": facts, "results": results, "ready": manifest}


def baseline(path: Path, wt: Path, pre: Any, api: Any, *, execution: bool = True) -> dict[str, Any]:
    reader = Reader()
    raw = reader.path(path).read_bytes()
    proof = json.loads(raw, object_pairs_hook=object_pairs)
    need(proof.get("schema") == BASELINE_SCHEMA, "unknown baseline schema")
    old, new = proof["old_source"], proof["new_source"]
    need(new["base"] == old["head"], "new delta base must be the actual original train head; old phase base stays separate")
    need(re.fullmatch(r"[0-9a-f]{40}", new["main"]), "bound main must be an actual commit identity")
    source_record(old, api, wt)
    source_record(new, api, wt)
    if execution:
        current = api.ident(wt)
        need(current["head"] == new["head"] and current["tree"] == new["tree"] and not current["status_porcelain"], "current source differs/dirty")
        need(api.git(wt, "merge-base", "--is-ancestor", "origin/main", new["head"], check=False).returncode == 0, "actual current main not included before execution")
    need(api.git(wt, "merge-base", "--is-ancestor", old["head"], new["head"], check=False).returncode == 0, "old source not retained/included")
    need(api.git(wt, "merge-base", "--is-ancestor", new["main"], new["head"], check=False).returncode == 0, "bound current main not included")
    need(api.git(wt, "rev-list", "--reverse", old["head"] + ".." + new["head"]).stdout.splitlines() == proof["repair_commits"], "carrier contains unlisted composition changes")
    impact = reader.read(proof["impact"])
    review = reader.read(proof["review"])
    need(impact.get("old_head") == old["head"] and impact.get("new_head") == new["head"] and impact.get("bounds") == "REVIEWED_COMPLETE", "actual input/consumer impact bounds unresolved")
    need(review.get("schema") == "p5-integrated-final-source-association-v1" and review.get("status") == "CLOSED0_SOURCE_REVIEW_ONLY" and review.get("findings") == [] and review.get("head") == new["head"] and review.get("tree") == new["tree"] and review.get("delta_impact_sha256") == proof["impact"]["sha256"], "same integrated review does not cover actual delta impact")
    need(isinstance(proof["unresolved_observations"], list), "original observation uncertainty must be explicit")
    for observation in proof["unresolved_observations"]:
        need(observation.get("status") in {"UNKNOWN", "OBSERVED_ONLY", "NOT_APPLICABLE"} and observation.get("acceptance_impact"), "unknown observation cannot be relabelled GREEN")
        if observation.get("reference") is not None:
            reader.read(observation["reference"], json_data=False)
    changed = api.git(wt, "diff", "--name-only", old["head"], new["head"]).stdout.splitlines()
    rows = impact["changes"]
    need(sorted(row["path"] for row in rows) == sorted(changed) and len(rows) == len(changed), "actual changed path classification differs")
    consumer_scope: list[str] = []
    pins = {p["path"]: p["sha256"] for p in review["source_pins"]}
    for row in rows:
        relative = row["path"]
        need(not relative.startswith("/") and "\\" not in relative and ".." not in relative.split("/"), "changed path invalid")
        need(not any(p.lower() in {"secret", "secrets"} for p in relative.split("/")) and not any(fnmatch.fnmatchcase(relative.rsplit("/", 1)[-1].lower(), pattern) for pattern in SECRET_NAMES), "protected changed input is never read or hashed")
        need(row["actual_use"] in {"prose_only", "test_or_source", "runtime_input"} and row.get("facts") and row.get("consumer_basis"), "actual path use/consumer proof absent")
        for key, revision in (("before_sha256", old["head"]), ("after_sha256", new["head"])):
            expected = blob_digest(wt, revision, relative, api)
            need(row[key] == expected, "actual changed blob hash differs: " + relative)
        if row["actual_use"] != "prose_only":
            need(pins.get(relative) == row["after_sha256"], "repair omitted from same source review")
        consumer_scope.extend(paths(row["required_tests"]))
    need(pre.returncode == 0 and any(line.startswith("PREGATE GREEN ") for line in pre.stdout.splitlines()), "current full pre-gate not GREEN")
    affected = api.selected_scope(pre.stdout, "B")
    need("tests" not in affected and impact.get("affected_whole") is False, "actual affected scope is whole/unbounded")
    old_data = old_evidence(proof, reader, api)
    current_ready = ready(reader, proof["current_ready"], new)
    current_a = delta_a_collection(reader, proof["delta_a_collection"], new, api)
    current_nodes = nodes(current_ready["collection"]["selected"]["B"]) | current_a
    need(all(fact["failed"] <= current_nodes for fact in old_data["facts"].values()), "an original failure disappeared; actual acceptance/rename evidence required, never silently retire it")
    native = api.native_batch_plan(wt, pre.stdout, current_ready, revision=None if execution else new["head"])
    failed_files = {n.partition("::")[0] for fact in old_data["facts"].values() for n in fact["failed"]}
    new_files = {n.partition("::")[0] for leg in ("A", "B") for n in nodes(current_ready["collection"]["selected"][leg]) - nodes(old_data["ready"]["collection"]["selected"][leg])}
    unproven = paths(impact["unproven_tests"])
    safety = {leg: paths(impact["safety_scope"][leg]) for leg in ("A", "B")}
    need(impact.get("reuse_basis") and impact.get("safety_reuse_basis"), "source/environment/dependency/spec/safety reuse proof absent")
    encoding_scope = paths(impact["encoding_scope"])
    need(impact.get("encoding_basis"), "actual encoding/file-I/O impact or explicit unchanged-input reuse proof absent")
    old_a_failed = {n.partition("::")[0] for name, fact in old_data["facts"].items() if name.endswith("_A") for n in fact["failed"]}
    required = {
        "A": sorted(set(encoding_scope + api.selected_scope(pre.stdout, "A") + list(old_a_failed) + safety["A"])),
        "B": sorted(set(affected + list(failed_files | new_files) + consumer_scope + unproven + safety["B"])),
    }
    need(all(covered(n, required["A"]) for n in current_a), "A collection exceeds reviewed actual encoding scope")
    need(all(any(covered(n, [path]) for n in current_a) for path in required["A"]), "actual delta A collection misses required encoding/input-mode path")
    return {"proof": proof, "proof_sha256": digest(raw), "reader": reader, "old": old_data, "ready": current_ready, "a_nodes": current_a, "native": native, "required": required, "review": review, "impact": impact}


def member_plan(wt: Path, proof_path: Path, pre: Any, target: str, leg: str, receipt_api: Any = None, *, prepared: dict[str, Any] | None = None) -> dict[str, Any]:
    api = api_or_default(receipt_api)
    need(target in {"x86", "test3"} and leg in {"A", "B"}, "delta requires x86 or dedicated test3 / ordinary A or B")
    context = baseline(proof_path, wt, pre, api) if prepared is None else prepared
    native = target == "test3"
    selected_paths, original_scope = api.scope_plan(wt, pre.stdout, leg, native=native, extra_paths=context["required"][leg], revision=context["proof"]["new_source"]["head"])
    collected = context["a_nodes"] if leg == "A" else nodes(context["ready"]["collection"]["selected"][leg])
    chosen = {n for n in collected if covered(n, selected_paths)}
    excluded: set[str] = set()
    filters: list[str] = []
    if native:
        policy = {n for n in chosen if n.partition("::")[0] in api.X86_ONLY_MUTATION_TESTS}
        chosen -= policy
        excluded |= policy
        if leg == "B":
            generic = nodes(context["ready"]["mutation_policy"]["generic_nodeids"])
            clauses = [terms for shard in context["ready"]["shards"] for terms in shard["exclude_clauses"]]
            def matches(node: str) -> bool:
                return any(all(term.lower() in node.lower() for term in terms) for terms in clauses)
            removed = chosen & generic
            need({n for n in chosen if matches(n)} == removed, "native delta exclusion differs from existing reviewed classification")
            if removed:
                expression = "not (" + " or ".join("(" + " and ".join(terms) + ")" for terms in clauses) + ")"
                filters = ["-k", expression]
            chosen -= removed
            excluded |= removed
    need(chosen, "empty delta member")
    return {"schema": "final-train-delta-member-v1", "qualification": "FINAL_DELTA_MEMBER_ONLY", "baseline": {"path": str(proof_path.resolve()), "sha256": context["proof_sha256"]}, "old_source": context["proof"]["old_source"], "new_source": context["proof"]["new_source"], "target": target, "leg": leg, "paths": selected_paths, "pytest_args": selected_paths + filters, "selected_nodeids": sorted(chosen), "excluded_nodeids": sorted(excluded), "scope_plan": original_scope, "current_ready": context["proof"]["current_ready"]}


def validate_composition(proof_path: Path, head: str, tree: str, base: str, *, receipt_api: Any = None) -> dict[str, Any]:
    api = api_or_default(receipt_api)
    reader = Reader()
    composition = json.loads(reader.path(proof_path).read_bytes(), object_pairs_hook=object_pairs)
    need(composition.get("schema") == COMPOSITION_SCHEMA, "unknown composition schema")
    baseline_proof = reader.read(composition["baseline"])
    new = baseline_proof["new_source"]
    need((head, tree, base) == (new["head"], new["tree"], new["base"]), "composition requested for different source")
    wt = Path(composition["source"])
    from types import SimpleNamespace
    need(set(composition["members"]) == set(MEMBERS), "exact four Linux delta legs required")
    first_result = reader.read(composition["members"]["x86_A"])
    def actual_pre(result: dict[str, Any]) -> Any:
        refs = result["final_delta_pregate"]
        process = reader.read(refs["process"])
        need(process.get("terminal") is True and process.get("exit") == 0 and result.get("pregate_exit") == 0, "actual original pre-gate did not finish exit0")
        output = workflow_text(reader.read(refs["stdout"], json_data=False))
        return SimpleNamespace(returncode=process["exit"], stdout=output)
    pre = actual_pre(first_result)
    context = baseline(Path(composition["baseline"]["path"]), wt, pre, api, execution=False)
    need(context["proof_sha256"] == composition["baseline"]["sha256"], "baseline pin differs")
    current: dict[str, Any] = {}
    delta_counts: dict[str, Any] = {}
    for name in MEMBERS:
        result = reader.read(composition["members"][name])
        native = name.startswith("native_")
        leg = name.rsplit("_", 1)[1]
        member_pre = actual_pre(result)
        need(all(api.selected_scope(member_pre.stdout, side) == api.selected_scope(pre.stdout, side) for side in ("A", "B")), "actual same-source pre-gates disagree on semantic affected scope")
        plan = member_plan(wt, Path(composition["baseline"]["path"]), member_pre, "test3" if native else "x86", leg, api, prepared=context)
        need(result.get("status") == "FINAL_DELTA_MEMBER_GREEN" and result.get("exit") == 0 and result.get("worktree_removed") is True and result.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED" and result.get("pregate_exit") == 0, "delta member not actual GREEN/cleaned")
        need(result.get("base") == new["base"], "delta owner result actual comparison base differs")
        reader.read({"path": result["archive"], "sha256": result["archive_sha256"]}, json_data=None)
        need(result.get("final_delta_plan") == plan, "delta member exact plan differs")
        run = reader.read(result["final_delta_receipt_ref"])
        summary = reader.read(result["final_delta_summary_ref"])
        clean_receipt(run, new, api)
        command = ["scripts/linux_gate.py", "router-pytest" if native else "pytest", "--leg", leg, "--label", result["label"]]
        command += ["--target", "test3"] if native else []
        need(run["exit"] == 0 and run["command"] == command + ["--", *plan["pytest_args"]], "delta actual command/result differs")
        need(run.get("scope", {}).get("qualification") == "FINAL_DELTA_MEMBER_ONLY" and run["scope"].get("final_delta_baseline_sha256") == context["proof_sha256"], "delta receipt scope association differs")
        need(run["scope"].get("base") == new["base"] and run["scope"].get("delta") is True, "actual delta receipt base differs")
        need(summary.get("head") == head and summary.get("label") == result["label"] and summary.get("verdict") == "GREEN", "delta summary differs")
        if native:
            need(summary.get("complete") is True and summary.get("router", {}).get("removed") is True, "delta native cleanup incomplete")
            seconds = summary.get("steps", {}).get("pytest-" + leg, {}).get("seconds")
            need(type(seconds) in (int, float) and 0 <= seconds < 21600, "native delta exceeds original six-hour member bound")
        report = summary["steps"]["pytest-" + leg]["report"]
        facts = report_facts(report, set(plan["selected_nodeids"]))
        need(not facts["failed"], "delta still has actual failed tests")
        old_skip = set().union(*(f["skipped"] for old_name, f in context["old"]["facts"].items() if old_name.startswith("native_" if native else "x86_")))
        need(facts["skipped"] <= old_skip, "new/unproved skip cannot become acceptance")
        current[name] = facts
        delta_counts[name] = facts["counts"]
    tools_result = reader.read(composition["tools"])
    reader.read({"path": tools_result["archive"], "sha256": tools_result["archive_sha256"]}, json_data=None)
    tools = tools_result.get("final_delta_tools", tools_result)
    run = reader.read(tools["receipt_ref"])
    summary = reader.read(tools["summary_ref"])
    clean_receipt(run, new, api)
    need(run["exit"] == 0 and run["command"] == ["scripts/linux_gate.py", "tool", "all", "--label", tools["label"]] and tools_result.get("worktree_removed") is True, "whole-tree official tools not actual GREEN/cleaned")
    need(summary.get("head") == head and summary.get("verdict") == "GREEN", "whole-tree tools summary differs")
    association: dict[str, Any] = {"reused_old_passed": {}, "reused_old_allowed_skip": {}, "rerun_current": {}, "retired_old_nodes": {}}
    for name, fact in context["old"]["facts"].items():
        platform, part = name.split("_", 1)
        leg = "A" if part == "A" else "B"
        key = platform + "_" + leg
        selected_now = nodes(context["ready"]["collection"]["selected"][leg]) | (context["a_nodes"] if leg == "A" else set())
        passed_now = current[key]["passed"]
        failed_old = fact["failed"] & selected_now
        need(failed_old <= passed_now, "an original failure did not actually PASS on repaired source")
        must_run = {n for n in selected_now if covered(n, context["required"][leg])}
        if platform == "native":
            must_run -= set(context["native"]["excluded_generic_nodeids"]) | set(context["native"]["excluded_policy_nodeids"])
        need(must_run <= passed_now | current[key]["skipped"], "new/changed/affected/unproved item not covered")
        reused = fact["passed"] & selected_now - must_run
        association["reused_old_passed"][name] = sorted(reused)
        association["reused_old_allowed_skip"][name] = sorted(fact["skipped"] & selected_now - must_run)
        association["rerun_current"][name] = sorted(passed_now)
        association["retired_old_nodes"][name] = sorted((fact["passed"] | fact["failed"] | fact["skipped"]) - selected_now)
    old_results = context["old"]["results"]
    review = context["review"]
    return {"status": "DELTA_COMPOSED_GREEN", "old_source": baseline_proof["old_source"], "new_source": new, "old_statuses": {"x86": old_results["old_whole_x86"]["status"], "native": old_results["old_native"]["status"]}, "old_counts": {"x86": {p: context["old"]["facts"]["x86_" + p]["counts"] for p in ("A", "B")}, "native": {p: context["old"]["facts"]["native_" + p]["counts"] for p in ("A", "B1", "B2", "B3")}}, "delta_counts": delta_counts, "source_review": {"reference": baseline_proof["review"], "status": review["status"], "head": head, "tree": tree, "findings": review["findings"]}, "evidence_refs": {"baseline": composition["baseline"], "old_whole_x86": baseline_proof["old_whole_x86"], "old_native": baseline_proof["old_native"], "current_ready": baseline_proof["current_ready"], "delta_A_collection": baseline_proof["delta_a_collection"], "members": composition["members"], "tools": composition["tools"], "review": baseline_proof["review"], "impact": baseline_proof["impact"]}, "association": association, "unresolved_observations": baseline_proof["unresolved_observations"], "acceptance_scope": "Delta plus explicitly associated unaffected evidence only; no whole/BATCH run retag, no all-exit or missing-load inference."}
