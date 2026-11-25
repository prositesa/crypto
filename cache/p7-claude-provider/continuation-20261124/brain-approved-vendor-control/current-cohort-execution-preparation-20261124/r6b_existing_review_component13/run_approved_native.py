"""One official approved-vendor component; default PLANONLY and no product imports.

--execute additionally needs the actual Root-supplied exact-head source review
and official x86 B/required A delivery. No credential/sign-in/provider execution.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
import traceback
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from types import ModuleType

    from trader_domain.clock import Clock

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).resolve().parent
QUALIFY = CANON / "_wf/claude-85437152/qualify.py"
APPROVED_CASE = "brain-cli-approved-installed"
SYNTHETIC_CASE = "brain-cli-installed"
CASES = (APPROVED_CASE,)
OBSERVED_HEAD = "a7300bcf79398162ae9bd8bac1044736d1ebcb3c"
CONTRACT_PINS = {
    "scripts/linux_gate.py": ("133d7f7dafd29374e51dd48941449ae5c1f112a6a832c2e9aedb75d275cc6702"),
    "scripts/linux_si9_root_control.py": (
        "57a64c85ed328502a1b0abe2a058958baf2dbfe8e60203408fd201394d8ba1cb"
    ),
    "scripts/deploy/build_claude_bundle.py": (
        "bc758690a3ecc75e810e8436bd288501e59a83c6d6b0ec2ebd7d86a269d318ef"
    ),
    "scripts/deploy/verify_claude_bundle.py": (
        "7df1eac3f6ffe53c398053ec51b0b9a34b5bc867dbaef2b442d4edb8a41a5a1a"
    ),
    "deps/locks/safebox.lock": ("3543514eb79cd5cc7a8631efc1b71f93b0e33c3cee69e63886ca13f76944f98d"),
    "deploy/router/supervisor.py": (
        "6be4cdd907fe52eb545dc6dd3cb790f10fa7831f8f8e89d17c639c59d4d05c65"
    ),
    "deploy/router/supervisor_image.py": (
        "582ccd7eb011a3248f7b78ee3d4311f7bac83e210898829a2c9f9063b5ab50af"
    ),
    "deploy/router/trader_release.py": (
        "18fa2f70f7ccbbe121882b379676633b6b994a434497131da4cdcce76eefd678"
    ),
    "deploy/router/release_manifest.py": (
        "6cda1dd2ead52f852dfda20119e8307bddb205f0b1cdda5cb6bfc227be4d10bb"
    ),
    "deploy/router/brain_cli_install.py": (
        "00c29b13e4c6425e1fa4fd2ea0d2003cf543d35e92d07a7b9929c10036da271a"
    ),
    "deploy/router/brain_root_policy.py": (
        "d767df33e093fedd70660a5eacad77f2ef79f5e374dfa4beebb5dc2c2362087c"
    ),
    "deploy/router/brain_spawn_helper.py": (
        "dcd65b336a05a743b04a49bf26120e6c4677eaf475b716b66a711d7d7dec50e1"
    ),
    "deploy/router/brain_account_homes.py": (
        "1764b7a80251c7f4c377bcf7128c2201ee29dfbf349fc2fe5c4cd714a9aac9e8"
    ),
}
CURRENT_REVIEW_SHA = "85860e4da35a17abff45a3796133b8e802f0545482200f9d53d1313f00ab973b"
CURRENT_REVIEW_HEAD = "c5933442f8b356c61652927e8dc1d6df5204de99"
CURRENT_REVIEW_TREE = "56780093a8f1d5b71975b69339eb937ad0537c44"

OBSERVED_TREE = "afeb2b84f2418df553762948d85c1c93b46c800f"
ACTUAL31_SHA = "31bd616dc92b6a01d88e10e93d98735d95d2dab63c6047ea03eed494b2fe9a2d"
ACTUAL34_SHA = "24e5621548b49881c1b32155124a025f823006da3140b685f0e03a7f93f6b54f"
ACTUAL34_HEAD = "cbb989809095b26db73045fee5e2ad928f3392a9"
CSR_ISSUER_SHA = "0f5eb03fc6709b53981843f4ec8317f784fdde64eb1dac5b9e034cb40a294b35"
APPLICABILITY_SHA = "44ceac6164a7f948a74961b270b991f302cfdea060d78170583b723ef38f0479"
LEGACY_B21_SPEC = {
    "path": str(
        CANON
        / ".cache/integration/p6-phase-join-01a20b61"
        / "returned-default-join-v1/independent-context-review-84e3.json"
    ),
    "sha256": "b21a59195d83e64e6e7043d1e82fa13ae1688d213e0a4f83c669b02333cae97c",
}
ACTUAL31_SPEC = {
    "path": str(
        CANON
        / ".cache/p7-claude-provider/continuation-20261124"
        / "b6-ttl-actual-adoption-01a20b62/independent-integrated-review-24aff.json"
    ),
    "sha256": ACTUAL31_SHA,
}
ACTUAL34_SPEC = {
    "path": str(
        CANON
        / ".cache/integration/p6-phase-join-01a20b61"
        / "primary-runtime-final-join-v1/independent-integrated-review-cbb98980.json"
    ),
    "sha256": ACTUAL34_SHA,
}


E0_HEAD = "e0c10669109c7e1dc6a8dc187b2ff7910f46bac0"
E0_LABEL = "DIAG-P7-NATIVE55-E0C1-TEST2-20261124"
E0_AREA = (
    CANON
    / ".cache/p7-claude-provider/continuation-20261124/native55-execution"
    / "e0c1-prepared-20261124"
    / E0_LABEL
)
E0_RESULT_SHA = "aab277f87fddc10086373c66b663d31ff327bd92acfa511b5dd60e36b7ea38a9"
E0_INSPECTION_SHA = "fa264dcca00d80d30aebb75e888ff77fbc315cad1c9d99e667fe679fb5c098f3"
E0_ARCHIVE_SHA = "ffd1874660c6446d514a84ea4f41af3206996652ed30deb5b80a8d0f829bd9c8"
VENDOR_NAME = "claude-cli-2.1.292-approved.tar.gz"
VENDOR_BYTES = 110_318_926
VENDOR_SHA = "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"
REASON = (
    "Actual approved aarch64 vendor install/reconcile through original Root/IMAGE channel; "
    "namespace-only, no vendor ELF execution."
)
SYNTHETIC_REASON = "Original synthetic physical-channel component only; no approved-vendor proof."


def require(ok: bool, message: str) -> None:  # noqa: FBT001 -- Tool precondition.
    if not ok:
        raise RuntimeError(message)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    body = json.loads(path.read_bytes())
    require(type(body) is dict, "external record must be a JSON object: " + str(path))
    return cast("dict[str, Any]", body)


def text(body: dict[str, Any], key: str) -> str:
    value = body.get(key)
    require(type(value) is str and bool(value), "missing text field: " + key)
    return cast("str", value)


def pinned(spec: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    path, expected = Path(text(spec, "path")), text(spec, "sha256")
    require(re.fullmatch(r"[0-9a-f]{64}", expected) is not None, "full artifact digest required")
    require(digest(path) == expected, "external artifact bytes differ: " + str(path))
    return path, read_json(path)


def legacy_4c_cohort_review(spec: dict[str, Any], head: str, tree: str) -> dict[str, Any]:
    """Read original b21 component Source0 and actual test-only applicability.

    The original reviewer covers source84e. Actual4c23 adds only one CSR test
    assertion and docs; its13 approved inputs and all production bytes are held.
    Exact current B/requiredA remain separate, mandatory qualification receipts.
    No descriptive status or historical5cc schema becomes an approval grant.
    """
    require(
        head == "4c2399027f0b965601146b8a547e6bbeddbb40fd"
        and tree == "e0c208a4597ad8a13b8fafb3a07f2a096d94cfa3",
        "actual prepared test-only applicability changed; read new source delta",
    )
    require(
        spec.get("sha256") == "b21a59195d83e64e6e7043d1e82fa13ae1688d213e0a4f83c669b02333cae97c",
        "actual review producer record changed; read its contract before binding",
    )
    _, body = pinned(spec)
    require(
        body.get("reviewer") == "/root/p6_integrated_review"
        and type(body.get("review_identity")) is str
        and bool(body["review_identity"]),
        "actual current integrated component reviewer identity unavailable",
    )
    text(body, "status")  # Original descriptive field, not a status-token permit.
    text(body, "current_component_source_disposition")
    require(
        body.get("literal_current_component_source") == "Source0"
        and body.get("head") == "84e3b971d5864ccd61c4b4152a40ae9f27331a75"
        and body.get("tree") == "45e22258d4b8b537682d4bdd39a2a4736e7a0527",
        "actual reviewed component source HEAD/tree differs",
    )
    require(
        re.fullmatch(r"[0-9a-f]{40}", text(body, "base")) is not None,
        "actual source review comparison base unavailable",
    )
    # Review base is not required to equal the independent qualification base.
    worktree = body.get("worktree_at_read")
    require(
        type(worktree) is dict
        and worktree.get("head") == body["head"]
        and worktree.get("status_porcelain") == [],
        "actual reviewed source clean identity differs",
    )
    require(
        type(body.get("ordinary_merge_edges")) is dict
        and bool(body["ordinary_merge_edges"])
        and body.get("outside_10_all_source_test_bytes_held") is True,
        "actual ordinary join/source provenance unavailable",
    )
    proofs = body.get("proofs")
    require(type(proofs) is dict and bool(proofs), "actual contextual join proofs missing")
    for proof in cast("dict[str, Any]", proofs).values():
        require(type(proof) is dict, "actual contextual join proof row differs")
        pinned(proof)
    rows = body.get("actual_current_source_pins")
    require(type(rows) is dict and bool(rows), "actual reviewed source pin rows missing")
    require(
        all(
            type(name) is str
            and bool(name)
            and type(value) is str
            and re.fullmatch(r"[0-9a-f]{64}", value) is not None
            for name, value in cast("dict[str, Any]", rows).items()
        ),
        "actual reviewed source digest rows differ",
    )
    acceptance = body.get("acceptance")
    require(
        type(acceptance) is dict
        and type(acceptance.get("actual_current_component_source0")) is bool
        and type(body.get("new_contextual_findings")) is list,
        "actual published component SOURCE disposition fields missing",
    )
    # Existing owner guard records the actual assertion-only descendant; it is
    # applicability evidence, not a new review/grant or whole-source acceptance.
    _, delta = pinned(
        {
            "path": str(
                CANON
                / ".cache/integration/p6-phase-join-01a20b61"
                / "csr-literal-pin-84e-v1/SOURCE-GUARD.json"
            ),
            "sha256": "cc9c2e883f7810fdd5baec6f8dc920ec8f382f5e95cea6d7b551aac104239533",
        }
    )
    require(
        delta.get("before_head") == body["head"]
        and delta.get("path") == "tests/unit/service/default_ca_native_issuer.py"
        and delta.get("after_sha256")
        == "0f5eb03fc6709b53981843f4ec8317f784fdde64eb1dac5b9e034cb40a294b35"
        and delta.get("exact_only_one_direct_literal_assertion") is True
        and delta.get("all_original_AST_body_FD_stat_read_cleanup_contracts_held") is True,
        "actual prepared test-only strict delta evidence differs",
    )
    # Return the original owner record; no synthesized SOURCE0/APPROVED body.
    return body


def current_review_context(spec: dict[str, Any]) -> dict[str, Any]:
    """Read the actual SAME context record, without granting whole-source closure."""
    require(
        spec.get("sha256") == CURRENT_REVIEW_SHA,
        "unread review bytes differ from the actual published SAME context contract",
    )
    _, body = pinned(spec)
    require(
        body.get("reviewer") == "/root/p6_integrated_review"
        and body.get("review_identity")
        == "SAME_ONE_INTEGRATED_PHASE6_REVIEW_CONTEXT_EXTENSION_RETAINING_31BD_24E",
        "actual SAME current review identity differs",
    )
    require(
        body.get("actual_scoped_context_source_closed0") is True
        and body.get("findings") == []
        and body.get("open_source_findings_in_stated_scope") == 0,
        "actual scoped source review is not its published closed context",
    )
    actual = body.get("final_actual")
    retained = body.get("retained_context_read")
    require(
        type(actual) is dict
        and actual.get("head") == CURRENT_REVIEW_HEAD
        and actual.get("tree") == CURRENT_REVIEW_TREE
        and actual.get("all_f810_source_other_than_script1_held") is True,
        "actual current review source/context differs",
    )
    require(
        type(retained) is dict
        and retained.get("actual31_review_sha256")
        == "31bd616dc92b6a01d88e10e93d98735d95d2dab63c6047ea03eed494b2fe9a2d"
        and retained.get("actual_R8_primary_Runtime_review_sha256")
        == "24e5621548b49881c1b32155124a025f823006da3140b685f0e03a7f93f6b54f",
        "actual current retained review context differs",
    )
    text(body, "scope")
    text(body, "status")  # Descriptive, not a positive authorization token.
    return body  # Preserve the original owner body; no synthesized approval.


def existing_review_lineage() -> tuple[dict[str, Any], dict[str, Any]]:
    """Read accepted b21 inheritance plus actual31/34; never synthesize a grant."""
    legacy = legacy_4c_cohort_review(
        LEGACY_B21_SPEC,
        "4c2399027f0b965601146b8a547e6bbeddbb40fd",
        "e0c208a4597ad8a13b8fafb3a07f2a096d94cfa3",
    )
    inherited = legacy["DEFAULT9_exact_previous_source0"]
    require(
        legacy["acceptance"]["actual_current_component_source0"] is True
        and legacy["new_contextual_findings"] == []
        and inherited["all9_byte_identical_actual_current"] is True
        and inherited["source17_src_deploy_current_c7f2_Kernel_IMAGE_None_budgets_held"] is True,
        "original b21 component/Source17 inheritance differs",
    )
    _, baseline = pinned({"path": inherited["review_path"], "sha256": inherited["review_sha256"]})
    _, reviewed31 = pinned(ACTUAL31_SPEC)
    _, reviewed34 = pinned(ACTUAL34_SPEC)
    for reviewed in (baseline, reviewed31, reviewed34):
        require(reviewed.get("reviewer") == "/root/p6_integrated_review", "SAME reviewer differs")
    require(
        reviewed31.get("actual_source_closed0") is True
        and reviewed31.get("findings") == []
        and reviewed31.get("open_source_findings_in_this_scope") == 0
        and reviewed31["actual_source"]["head"] == "24aff872867c54de2dac716a019acb1b28ce0272"
        and reviewed31["actual_ordinary_join"]["head"]
        == "17bf27b677050d2cad122af024bd452a0dfe43f0",
        "actual source31 scoped disposition/context differs",
    )
    require(
        reviewed34.get("actual_source_closed0_in_stated_scope") is True
        and reviewed34.get("findings") == []
        and reviewed34.get("open_source_findings_in_stated_scope") == 0
        and reviewed34["final_actual"]["head"] == ACTUAL34_HEAD
        and reviewed34["final_actual"]["tree"] == "2187fd68860a2c5dca14140b00c119d2c134cfd2"
        and reviewed34["review_continuity"]["prior_actual31_review_sha256"] == ACTUAL31_SHA,
        "actual source34 scoped disposition/retained31 differs",
    )
    actual34_pins = {row["path"]: row["sha256"] for row in reviewed34["final_actual"]["pins"]}
    for name in (
        "scripts/linux_gate.py",
        "scripts/linux_si9_root_control.py",
        "deploy/router/brain_spawn_helper.py",
    ):
        require(actual34_pins.get(name) == CONTRACT_PINS[name], "actual changed13 review differs")
    return baseline, reviewed31


def source_applicability_witness(
    baseline: dict[str, Any], reviewed31: dict[str, Any], context: dict[str, Any]
) -> None:
    """Bind real Git bytes to published coverage; this DATA is not a certificate."""
    _, witness = pinned(
        {"path": str(AREA / "SOURCE_APPLICABILITY.json"), "sha256": APPLICABILITY_SHA}
    )
    require(
        witness.get("head") == OBSERVED_HEAD and witness.get("tree") == OBSERVED_TREE,
        "prepared applicability head/tree differs",
    )
    rows = witness["component13"]
    require(
        len(rows) == len(CONTRACT_PINS) and {row["path"] for row in rows} == set(CONTRACT_PINS),
        "actual13 witness closure differs",
    )
    changed = {
        "scripts/linux_gate.py",
        "scripts/linux_si9_root_control.py",
        "deploy/router/brain_spawn_helper.py",
    }
    for row in rows:
        values = row["sha256_by_head"]
        require(
            all(
                values[head] == CONTRACT_PINS[row["path"]]
                for head in (ACTUAL34_HEAD, CURRENT_REVIEW_HEAD, OBSERVED_HEAD)
            ),
            "actual component13 review-to-delivery bytes differ",
        )
        old = values["4c2399027f0b965601146b8a547e6bbeddbb40fd"]
        require(
            (old != CONTRACT_PINS[row["path"]]) == (row["path"] in changed),
            "actual ten-held/three-changed source relation differs",
        )
    pins31 = {row["path"]: row["sha256"] for row in reviewed31["actual_source"]["source31"]}
    originals = baseline["adoption_context_proof"]["original_Source17_src_deploy_bytes_held"]
    inherited = witness["inherited_Source17_rows"]
    require(
        len(inherited) == len(originals) and {row["path"] for row in inherited} == set(originals),
        "inherited Source17 witness closure differs",
    )
    for row in inherited:
        require(row["before_R5_sha256"] == originals[row["path"]], "original Source17 pin differs")
        expected = originals[row["path"]] if row["held"] else pins31.get(row["path"])
        require(row["current_sha256"] == expected, "changed Source17 input lacks actual31 coverage")
    for row in witness["Source17_Harness_changed_paths"]:
        require(
            pins31.get(row["path"]) == row["current_sha256"],
            "changed inherited package input lacks actual31 review",
        )
    changes = {
        "scripts/linux_gate.py": CONTRACT_PINS["scripts/linux_gate.py"],
        "scripts/linux_default_ca_control.py": context["final_actual"][
            "actual_script_after_sha256"
        ],
        "tests/unit/service/default_ca_native_issuer.py": CSR_ISSUER_SHA,
    }
    for row in witness["inherited_DEFAULT9_H3_rows"]:
        require(
            row["prepared_sha256"] == changes.get(row["path"], row["reviewed84e_sha256"]),
            "inherited default/static input change lacks published coverage",
        )


def current_cohort_review(spec: dict[str, Any], head: str, tree: str) -> dict[str, Any]:
    """Apply existing SAME scoped source review to the measured current component.

    The original b21 Source0 was component-scoped, not whole-phase closure.
    Actual31/34 cover the changed inputs and 858 retains their exact source
    context. Original exact-head full-preGate B/requiredA remain mandatory.
    This prepared applicability is bounded to the real measured a730 HEAD/tree;
    another source delta needs its actual input/context read, not a new format.
    """
    require(
        head == OBSERVED_HEAD and tree == OBSERVED_TREE,
        "prepared source applicability differs; read actual new source/context delta",
    )
    context = current_review_context(spec)
    baseline, reviewed31 = existing_review_lineage()
    source_applicability_witness(baseline, reviewed31, context)
    # The source17 producer's three-literal dependency fix was actually closed
    # by this SAME record. None/HOLD production budgets are not an added gate.
    require(
        context["closed_dependency"]["disposition"]
        == (
            "CLOSED_SOURCE_DEPENDENCY on exact actualc593; "
            "no native or courier execution acceptance."
        )
        and context["closed_dependency"]["source_inputs174_previous_SHA_verified_git_objects_held"]
        is True,
        "actual inherited bootstrap source dependency lacks published closure",
    )
    return context  # The original 858 body, not a legacy-shaped approval object.


def load_tool(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("official tool unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def native55_prerequisite() -> dict[str, Any]:
    """The actual terminal result, receipt and parent-inspected archive; no permit bool."""
    result_path, inspection_path = (
        E0_AREA / "result.json",
        E0_AREA / "PARENT_COMPONENT_INSPECTION.json",
    )
    require(digest(result_path) == E0_RESULT_SHA, "actual E0C1 terminal result changed")
    require(digest(inspection_path) == E0_INSPECTION_SHA, "actual parent E0C1 inspection changed")
    result = read_json(result_path)
    require(
        result.get("head") == E0_HEAD
        and result.get("label") == E0_LABEL
        and result.get("status") == "COMPONENT_GREEN"
        and result.get("exit") == 0
        and result.get("gate_exit") == 0
        and result.get("worktree_removed") is True
        and result.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED",
        "E0C1 terminal/archive/owned-cleanup prerequisite is not proven",
    )
    archive = Path(result["archive"])
    require(
        result.get("archive_sha256") == E0_ARCHIVE_SHA and digest(archive) == E0_ARCHIVE_SHA,
        "actual E0C1 archived bytes differ",
    )
    # The old E0C1 worktrees and live log leaves may be cleaned. The immutable
    # official archive owns these records; never require their old paths alive.
    with zipfile.ZipFile(archive) as saved:
        receipt = json.loads(saved.read("receipts/" + E0_LABEL + ".json"))
        summary_names = [name for name in saved.namelist() if name.endswith("/summary.json")]
        require(len(summary_names) == 1, "actual E0C1 archived summary ambiguous")
        summary = json.loads(saved.read(summary_names[0]))
    require(
        receipt.get("state") == "TERMINAL"
        and receipt.get("exit") == 0
        and receipt.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
        and receipt.get("before", {}).get("head") == E0_HEAD
        and receipt.get("after", {}).get("head") == E0_HEAD,
        "actual E0C1 receipt is not terminal clean",
    )
    require(
        summary.get("complete") is True
        and summary.get("namespace_removed") is True
        and summary.get("verdict") == "GREEN"
        and summary.get("pytest_leg_accepted") is False
        and summary.get("phase_accepted") is False,
        "actual E0C1 namespace retirement unproven",
    )
    # Parent already performed archive CRC18 and exact report readback. Reuse it
    # at the pinned archive bytes; no duplicate CRC or old-worktree requirement.
    return {
        "result": str(result_path),
        "result_sha256": E0_RESULT_SHA,
        "parent_inspection_sha256": E0_INSPECTION_SHA,
        "archive": str(archive),
        "archive_sha256": E0_ARCHIVE_SHA,
        "scope": "original native55 component only; no phase acceptance",
    }


def x86_leg(q: ModuleType, spec: dict[str, Any], head: str, base: str, leg: str) -> dict[str, Any]:
    path, body = pinned(spec)
    require(
        body.get("status") == "GREEN"
        and body.get("leg") == leg
        and body.get("target") == "x86"
        and body.get("head") == head
        and body.get("base") == base
        and body.get("exit") == 0
        and body.get("gate_exit") == 0,
        "actual exact-head official x86 " + leg + " is not GREEN",
    )
    require(
        body.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
        and body.get("worktree_removed") is True
        and body.get("before", {}).get("head") == head
        and body.get("after", {}).get("head") == head,
        "actual qualification source/cleanup unproven",
    )
    archive = Path(body["archive"])
    require(digest(archive) == body.get("archive_sha256"), "qualification archive differs")
    with zipfile.ZipFile(archive) as saved:
        pre = saved.read("workflow/pregate.stdout.txt").decode("utf-8")
        receipt_raw = saved.read("receipts/" + body["label"] + ".json")
    require(
        any(line.startswith("PREGATE GREEN ") for line in pre.splitlines()),
        "official full pre-gate is not GREEN",
    )
    require(
        body.get("required") == q.receipt.selected_scope(pre, leg),
        "qualification scope differs from original selector",
    )
    receipt = json.loads(receipt_raw)
    require(
        receipt.get("state") == "TERMINAL"
        and receipt.get("exit") == 0
        and receipt.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
        and receipt.get("before", {}).get("head") == head
        and receipt.get("after", {}).get("head") == head,
        "qualification actual receipt differs",
    )
    return {
        "path": str(path),
        "sha256": spec["sha256"],
        "archive_sha256": body["archive_sha256"],
        "required": body["required"],
        "A_required": q.receipt.selected_scope(pre, "A"),
    }


def delivery(q: ModuleType, path: Path) -> tuple[Path, str, dict[str, Any]]:
    record = read_json(path)
    require(
        record.get("format") == "p7.approved-brain-cli-native-delivery.v1",
        "delivery format differs",
    )
    head, base = text(record, "head"), text(record, "base")
    require(
        all(re.fullmatch(r"[0-9a-f]{40}", value) for value in (head, base)),
        "full actual heads required",
    )
    source = Path(text(record, "source")).resolve(strict=True)
    require(q.common_dir(source) == q.common_dir(CANON), "source is outside canonical repository")
    source_id = q.receipt.ident(source)
    require(
        source_id["head"] == head and not source_id["status_porcelain"],
        "source not exact clean delivery",
    )
    for name, expected in CONTRACT_PINS.items():
        require(
            digest(source / name) == expected,
            "current closed-case contract changed; reprepare: " + name,
        )
    require(type(record.get("review")) is dict, "HELD: actual current SOURCE review required")
    review = current_cohort_review(record["review"], head, source_id["tree"])
    require(
        type(record.get("x86_B")) is dict,
        "NOT_READY: MISSING_ACTUAL_CURRENT_GREEN_B_AND_REQUIRED_A_SELECTION",
    )
    # The review's historical runtime/native/static flags are not test permits.
    # Official B/A must independently prove the actual same HEAD and selected scope.
    b = x86_leg(q, record["x86_B"], head, base, "B")
    a: dict[str, Any] = {"status": "NOT_REQUIRED_BY_OFFICIAL_SELECTOR"}
    if b["A_required"]:
        require(type(record.get("x86_A")) is dict, "official selector requires actual A")
        a = x86_leg(q, record["x86_A"], head, base, "A")
        require(a["required"] == b["A_required"], "actual required A scope differs")
    else:
        require(record.get("x86_A") is None, "A is not selected; do not invent an A run")
    return (
        source,
        head,
        {
            "source": source_id,
            "review": record["review"],
            "review_scope": review["scope"],
            "retained_actual31_sha256": ACTUAL31_SHA,
            "retained_actual34_sha256": ACTUAL34_SHA,
            "B": b,
            "A": a,
        },
    )


def observe(gate: ModuleType, clock: Clock, output: Path, phase: str) -> dict[str, Any]:
    link = gate.RouterLink.default("test2")
    started = clock.now_utc().isoformat()
    primary: BaseException | None = None
    try:
        code, raw = link.remote("cat /proc/loadavg /proc/meminfo", cwd=output, timeout_s=15)
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            ended = clock.now_utc().isoformat()
        except BaseException as error:
            if primary is not None:
                primary.add_note("read-ended Clock metadata unavailable")
                raise primary from error
            raise
    value = {
        "scope": "OUTSIDE_PRODUCT_HORIZON_PUBLIC_LOAD_NOT_PEAK_OR_PERFORMANCE_ACCEPTANCE",
        "phase": phase,
        "read_started_utc": started,
        "read_ended_utc": ended,
        "target": gate.target_record(link.target),
        "exit": code,
        "raw": raw,
    }
    (output / ("load-memory-" + phase + ".json")).write_text(
        json.dumps(value, indent=2) + "\n", encoding="utf-8"
    )
    require(code == 0, "bounded public load/memory observation failed")
    return value


def main() -> int:  # noqa: PLR0915 -- One original freeze/receipt/archive/cleanup lifecycle.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    parser.add_argument("--case", choices=CASES, default=APPROVED_CASE)
    parser.add_argument("--delivery", type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    require(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", args.label) is not None,
        "fresh original label grammar required",
    )
    command = [
        "router-pytest",
        "--leg",
        "B",
        "--root-control",
        args.case,
        "--target",
        "test2",
        "--label",
        args.label,
    ]
    if not args.execute:
        sys.stdout.write(
            json.dumps(
                {
                    "status": "PLANONLY_NOT_READY_NO_JOB",
                    "observed_cohort_head": OBSERVED_HEAD,
                    "command": [
                        "C:/Python314/python.exe",
                        "-I",
                        "-B",
                        "scripts/linux_gate.py",
                        *command,
                    ],
                    "held": [
                        (
                            "NOT_READY: real exact-tested-head official B/requiredA "
                            "delivery not supplied"
                        ),
                    ],
                    "native55": {"result_sha256": E0_RESULT_SHA, "archive_sha256": E0_ARCHIVE_SHA},
                    "vendor": {
                        "file": VENDOR_NAME,
                        "bytes": VENDOR_BYTES,
                        "sha256": VENDOR_SHA,
                        "live_byte_read_owner": "unchanged official courier; not this driver",
                    }
                    if args.case == APPROVED_CASE
                    else {"fixture_only": True, "actual_vendor_proof": False},
                    "case_scope": REASON if args.case == APPROVED_CASE else SYNTHETIC_REASON,
                    "case": args.case,
                    "target": "test2",
                    "execute": False,
                    "current13_binding": CONTRACT_PINS,
                    "Source0_positive_codec_available": True,
                    "review_reader_scope": (
                        "existing b21/31bd/24e/858 component source applicability; "
                        "B/A still mandatory"
                    ),
                },
                indent=2,
            )
            + "\n"
        )
        return 0
    require(
        args.delivery is not None,
        "HELD: actual current SOURCE review and exact-head GREEN B/requiredA delivery required",
    )
    q = load_tool(QUALIFY, "p7_approved_native_official_qualify")
    r = q.receipt
    source, head, prerequisites = delivery(q, args.delivery)
    previous = native55_prerequisite()
    output, parent = AREA / args.label, (CANON / ".cache/integration/frozen").resolve()
    frozen = parent / args.label
    require(
        not r.present(frozen)
        and not r.present(output)
        and not r.present(CANON / ".cache/linux-gate" / args.label),
        "label already exists; preserve",
    )
    output.mkdir(parents=True, exist_ok=False)
    record: dict[str, Any] = {
        "format": "p7.approved-brain-cli-native-orchestration.v1",
        "head": head,
        "label": args.label,
        "target": "test2",
        "source": str(source),
        "frozen": str(frozen),
        "scope": "DIAGNOSTIC_NOT_QUALIFYING",
        "case": args.case,
        "router_reason": REASON if args.case == APPROVED_CASE else SYNTHETIC_REASON,
        "prerequisites": prerequisites,
        "actual_native55_terminal": previous,
        "status": "PREPARING",
        "pytest_leg_accepted": False,
        "phase_accepted": False,
        "leg_launched": False,
        "worktree_removed": False,
    }
    created = terminal = False
    before: dict[str, Any] | None = None
    code = 3
    try:
        parent.mkdir(parents=True, exist_ok=True)
        r.git(CANON, "worktree", "add", "--detach", str(frozen), head)
        created = True
        before = r.ident(frozen)
        require(
            before["head"] == head and before["detached"] and not before["status_porcelain"],
            "frozen source differs",
        )
        record["before"] = before
        gate = load_tool(frozen / "scripts/linux_gate.py", "p7_approved_native_official_gate")
        clock = cast("Clock", gate.source_clock(frozen))
        record["load_before"] = observe(gate, clock, output, "before")
        record.update(status="NATIVE_COMPONENT_RUNNING", leg_launched="POSSIBLE_UNTIL_RECEIPT")
        r.write_json(output / "source.json", record)
        primary: BaseException | None = None
        run: dict[str, Any] = {}
        try:
            code, run = r.run_receipted(
                frozen, args.label, command, diagnostic=True, expected=before
            )
            record["leg_launched"] = True
        except BaseException as error:  # noqa: BLE001 -- Preserve uncertain child/lock.
            primary = error
        try:
            record["load_after"] = observe(gate, clock, output, "after")
        except BaseException as error:  # noqa: BLE001 -- Preserve first error and native uncertainty.
            if primary is None:
                primary = error
            else:
                primary.add_note("after-load metadata: " + repr(error))
        if primary is not None:
            raise primary  # noqa: TRY301 -- Keep original first exception.
        rows = list((CANON / ".cache/linux-gate" / args.label).glob("run-*/summary.json"))
        require(len(rows) == 1, "one official closed-case summary required")
        summary = read_json(rows[0])
        terminal = (
            run.get("state") == "TERMINAL"
            and run.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
            and summary.get("complete") is True
            and summary.get("namespace_removed") is True
            and summary.get("target", {}).get("name") == "test2"
        )
        require(terminal, "actual terminal namespace cleanup unproven; retain frozen")
        validator = (
            gate.brain_cli_approved_native_findings
            if args.case == APPROVED_CASE
            else gate.brain_cli_native_findings
        )
        findings = validator(summary, summary["pack"]["role_inputs"], Path(summary["run"]).name)
        require(
            summary.get("root_control", {}).get("source_head") == head
            and summary.get("pytest_leg_accepted") is False
            and summary.get("phase_accepted") is False,
            "closed component source/scope differs",
        )
        record.update(
            summary=str(rows[0]),
            receipt=str(CANON / ".cache/integration/receipts" / (args.label + ".json")),
            native_findings=findings,
            qualification=summary.get("qualification"),
            gate_exit=run["exit"],
            status="COMPONENT_GREEN"
            if code == 0 and not findings and summary.get("verdict") == "GREEN"
            else "COMPONENT_RED",
        )
        if record["status"] != "COMPONENT_GREEN":
            code = 3
    except BaseException as error:  # noqa: BLE001 -- Never infer a live namespace/child is dead.
        record.update(status="PRESERVED_UNCERTAINTY", error=repr(error))
        (output / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        code = 3
    if created:
        try:
            record["after"] = r.ident(frozen)
            record["identity"] = (
                "PROVEN_CLEAN_AND_UNCHANGED"
                if before is not None
                and r.unchanged(before, record["after"])
                and not record["after"]["status_porcelain"]
                else "IDENTITY_UNPROVEN"
            )
            require(
                record["identity"] == "PROVEN_CLEAN_AND_UNCHANGED",
                "final source identity unproven; retain frozen",
            )
        except Exception as error:  # noqa: BLE001 -- Archive actual uncertainty.
            terminal = False
            code = 3
            record.update(status="PRESERVED_UNCERTAINTY", identity="IDENTITY_UNPROVEN")
            record["identity_error"] = repr(error)
    r.write_json(output / "source.json", record)
    try:
        archive, pin = q.archive_logs(output, CANON, args.label)
        record.update(archive=str(archive), archive_sha256=pin)
        if (
            created
            and terminal
            and before is not None
            and record.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
        ):
            q.cleanup(frozen, parent, source, before)
            record["worktree_removed"] = True
    except Exception as error:  # noqa: BLE001 -- No cleanup retry or alternate deletion.
        record["preservation_error"] = repr(error)
        code = 3
    record["exit"] = code
    r.write_json(output / "result.json", record)
    sys.stdout.write(json.dumps(record, indent=2) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
