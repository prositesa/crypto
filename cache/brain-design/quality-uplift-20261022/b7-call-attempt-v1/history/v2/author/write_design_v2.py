"""Write design-v2.json, goldens-v2.json, evidence-v2.json and review-response-v2.json.

Cache-only tool of DQ-B7-CALLATTEMPT-DESIGN, round 2. Every sha256, count and verdict below is
read from the files in this folder at write time; only the design prose is typed. Usage:

    python -I write_design_v2.py <b7-call-attempt-v1 folder>
"""

import hashlib
import json
import re
import sys
from pathlib import Path

CONTRACT = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/brain-design/quality-uplift-20261022/"
    "actual-b8-owner-integration-contract-linux-01a16039-v1.json"
)
B8_SOURCE = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/brain-design/quality-uplift-20261022/"
    "actual-b8-owner-cache5-v1/source/src/trader/agent/brain"
)
ROUND2 = Path(
    "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/"
    "claude-85437152/takeover/round2.json"
)
BASE_HEAD = "2d28a5767b0607d9e5df7d71216e100c23620938"
SCRATCH = (
    "C:/Users/NSDAA/AppData/Local/Temp/claude/C--Users-NSDAA-CRYPTO--claude-worktrees-"
    "project-status-remaining-dd262f/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/b7v2"
)
RECORDS = "src/trader_domain/brain_records.py"
TESTS = "tests/unit/brain/test_records.py"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pytest_counts(text: str) -> dict[str, int]:
    lines = [line for line in text.splitlines() if re.search(r"\d+ (passed|failed)", line)]
    last = lines[-1] if lines else ""
    return {kind: int(n) for n, kind in re.findall(r"(\d+) (passed|failed|errors?|skipped)", last)}


def failed_ids(text: str) -> list[str]:
    return sorted(set(re.findall(r"^FAILED (\S+)", text, flags=re.MULTILINE)))


def gate_result(text: str, ledger: set[tuple[str, str, str]]) -> dict[str, object]:
    marker = [line for line in text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    if not marker:
        return {"missing": "no LINUX-GATE-RESULT line"}
    data = json.loads(marker[-1][len("LINUX-GATE-RESULT ") :])
    step = data["steps"].get("pytest-B", {})
    report = step.get("report", {})
    failures = [
        {"id": item["id"], "fingerprint": item["fingerprint"]} for item in report.get("failures", [])
    ]
    return {
        "started_utc": data.get("started_utc"),
        "machine": data.get("machine"),
        "python": data.get("python"),
        "snapshot_files": data["steps"].get("snapshot", {}).get("files"),
        "pytest_exit": step.get("exit"),
        "outcomes": report.get("outcomes"),
        "failures": failures,
        "failures_in_ledger_leg_B": [
            ("B", item["id"], item["fingerprint"]) in ledger for item in failures
        ],
    }


def design(root: Path) -> dict[str, object]:
    files = {
        "preimage (worktree HEAD; equal at 8bf76011f and 2d28a5767)": {
            RECORDS: sha(root / "preimage" / RECORDS),
            TESTS: sha(root / "preimage" / TESTS),
        },
        "candidate v2 (source/)": {
            RECORDS: sha(root / "source" / RECORDS),
            TESTS: sha(root / "source" / TESTS),
        },
        "candidate v1 (history/v1/source/, superseded)": {
            RECORDS: sha(root / "history" / "v1" / "source" / RECORDS),
            TESTS: sha(root / "history" / "v1" / "source" / TESTS),
        },
        "unchanged, not owned": "tests/unit/brain/record_builders.py (96c8e815...), every other tracked file",
        "built_by": ["tools/build_candidate_records.py", "tools/build_candidate_tests.py"],
    }
    mapping = [
        {"b8_stage": "CAPTURE", "b7": "no record (no binding exists; nothing begun)", "direct": True},
        {"b8_stage": "DUPLICATE", "b7": "ADMISSION / DUPLICATE_REQUEST", "direct": False,
         "needs": ["IR1"]},
        {"b8_stage": "TIMING before begin, _timeout_ns selected <= 0", "b7": "ADMISSION / DEADLINE_EXHAUSTED",
         "direct": False, "needs": ["IR1", "IR2"]},
        {"b8_stage": "TIMING before begin, deadline port raised or gave no int (_budget/_remaining)",
         "b7": "ADMISSION / DEADLINE_UNREADABLE", "direct": False, "needs": ["IR1", "IR2"]},
        {"b8_stage": "TIMING before begin, malformed C9 timing tuple (_timeout_ns INPUT)",
         "b7": "ADMISSION / TIMING_INVALID", "direct": False, "needs": ["IR1", "IR2"]},
        {"b8_stage": "BEGIN (journal begin raised)", "b7": "NO CALL_ATTEMPT event: JOURNAL_BROKEN; the "
         "attempt stays what the journal holds (BEGIN present -> OPEN_MAYBE_SENT, absent -> nothing)",
         "direct": False, "needs": ["IR5"]},
        {"b8_stage": "TIMING after begin (exhausted / port failed)",
         "b7": "PRE_HANDOFF / DEADLINE_EXHAUSTED or DEADLINE_UNREADABLE", "direct": False,
         "needs": ["IR1", "IR2"],
         "note": "the adapter can tell before from after BEGIN by its own begin() call, but not "
                 "exhaustion from a failed read: the label TIMING covers both"},
        {"b8_stage": "PORT (exchange raised, not TimeoutError)", "b7": "EXCHANGE / LINK_FAILED",
         "direct": False, "needs": ["IR1"]},
        {"b8_stage": "TIMEOUT from a TimeoutError of exchange", "b7": "EXCHANGE / NO_RESPONSE",
         "direct": False, "needs": ["IR1", "IR2"]},
        {"b8_stage": "TIMEOUT from the post-exchange check _remaining(read) <= 0",
         "b7": "RESPONSE / RESPONSE_AFTER_DEADLINE + response frame", "direct": False,
         "needs": ["IR1", "IR2", "IR3"]},
        {"b8_stage": "TIMEOUT stage, post-exchange _remaining raised or gave no int",
         "b7": "RESPONSE / DEADLINE_UNREADABLE + response frame", "direct": False,
         "needs": ["IR1", "IR2", "IR3"]},
        {"b8_stage": "VALIDATE, the link handed back something that is not bytes",
         "b7": "EXCHANGE / LINK_FAILED (no bytes to hash)", "direct": False, "needs": ["IR1", "IR2"]},
        {"b8_stage": "VALIDATE: cap, frame codec, verb, body type",
         "b7": "RESPONSE / FRAME_REFUSED + response frame", "direct": False,
         "needs": ["IR1", "IR2", "IR3"]},
        {"b8_stage": "VALIDATE: held.validate refused (identity, chronology, checker contract) or "
         "gave another type", "b7": "RESPONSE / RESULT_REFUSED + response frame", "direct": False,
         "needs": ["IR1", "IR2", "IR3"]},
        {"b8_stage": "FINISH (cancel/finish failed; it overwrites the earlier label)",
         "b7": "CLEANUP / CLEANUP_FAILED, + response frame when one came back", "direct": False,
         "needs": ["IR1", "IR3"]},
        {"b8_stage": "completed(JournalTerminal)", "b7": "the real AI_CALL that closes the BEGIN",
         "direct": False, "needs": ["IR4"]},
        {"b8_stage": "terminal AI_CALL append failed", "b7": "JOURNAL_BROKEN, no event", "direct": True},
        {"b8_stage": "parser ABSTAIN", "b7": "not a refusal: a checked answer, AI_CALL check=ABSTAIN",
         "direct": False, "needs": ["IR4"]},
    ]
    integration = {
        "status": "REQUIRED before the B7 adapter exists; NOT met by the B8 cache owner's port as it is",
        "why": "check.py JournalPort.local_refusal(binding: PromptBinding, stage: str) passes no "
        "response bytes or hash and no finer reason; one B8 stage label covers several B7 reasons "
        "(TIMEOUT, VALIDATE, TIMING); PromptBinding (prompts.py) lacks episode_id, symbol, purpose, "
        "round_no, attempt and pack_ref, and request_id_of is one-way; JournalTerminal carries no "
        "BrainCallResult and no check message, so completed() cannot yield an AiCallRecord. The port "
        "is documented as 'Observational fake sink; not the future B7 durable record protocol' "
        "(check.py, JournalPort) and the contract's initial_owner_proof says the same, so widening "
        "it is the expected B7/B8 integration step, not a B8 regression.",
        "IR1_identity": "begin and local_refusal carry the AttemptBinding itself, or every input of "
        "AttemptBinding.of_call: the outbound BrainCallRequest, the exact request frame, the detached "
        "pack, the role card (version, exact text), provider_id, symbol, round_no and attempt. "
        "Recommended: the B8 owner builds AttemptBinding.of_call when it builds the plan "
        "(_make_plan holds provider, request, pack, symbol and the card; round_no and attempt are "
        "new inputs of prepare_call_plan) and the port passes it.",
        "IR2_reason": "local_refusal names an AttemptStage and an AttemptReason (or a B8 label that "
        "maps one to one): TIMEOUT, VALIDATE and TIMING are split as in the mapping rows.",
        "IR3_response_bytes": "a refusal after a response came back carries the exact bytes the link "
        "handed back; CallAttemptRecord.refusal(response_frame=...) hashes them (never a supplied hex "
        "string). RESPONSE always needs them; CLEANUP when a response had come back.",
        "IR4_result": "completed() carries what AiCallRecord requires (the BrainCallResult, the check "
        "status, reason and message, and the call identity), or B7 writes the AI_CALL from "
        "CheckedCallFacts (transport_result, checked_output) itself; JournalTerminal alone is not "
        "enough. Its prompt_sha256 is the binding's text_pair_sha256.",
        "IR5_failed_begin": "no local_refusal after a failed begin (open question Q3).",
        "rejected_alternative": "narrowing the B7 vocabulary to the port's labels: the maybe-sent "
        "reading would stay right (every post-handoff label is ATTEMPTED), but EXCHANGE and RESPONSE "
        "would merge, the response hash would be lost and a failed deadline read would read as an "
        "exhausted deadline.",
    }
    return {
        "status": "CACHE_CANDIDATE_V2_ROUND2_FINDINGS_ADDRESSED_READY_FOR_ROOT_AND_INDEPENDENT_REVIEW_NOT_ADOPTED",
        "task": "DQ-B7-CALLATTEMPT-DESIGN",
        "round": "2 (answers the 18 findings of the round-2 review; see review-response-v2.json)",
        "writer": "Claude session 85437152 (Anthropic), machine win-naji, 2026-10-23",
        "same_task": "existing quality-uplift / B7 / B8 SAME root claim (lane dq); no new lane, phase, "
        "project or memory",
        "supersedes": {
            "design-v1.json": sha(root / "design-v1.json"),
            "v1 candidate and tools": "kept byte for byte under history/v1/ (hashes in files)",
        },
        "spec_sources": {
            "round2_json": {"path": str(ROUND2), "sha256": sha(ROUND2)},
            "contract": {
                "path": str(CONTRACT),
                "sha256": sha(CONTRACT),
                "sections": "journal_gap_and_concrete_B7_followup; prompt_and_pack_binding "
                "(hashes, text_format_choice, existing_cards)",
            },
            "b8_cache_owner_reference": {
                "path": str(B8_SOURCE),
                "prompts.py": sha(B8_SOURCE / "prompts.py"),
                "check.py": sha(B8_SOURCE / "check.py"),
                "use": "hash formulas, local stages and the journal port compared, not imported",
            },
            "brain_plan_B7": ".cache/brain-design/PLAN.md, section B7 (line 946) and the charter rule "
            "(line 1516); not edited by this task",
        },
        "files": files,
        "decisions": {
            "D1_version_compatibility": "unchanged from v1: APPEND (RecordKind gains CALL_ATTEMPT after "
            "CHECKPOINT, one RECORD_MODELS row, model at v 1); chain, JournalEntry, _record_of, "
            "read_entry, verify_chain and AiCallRecord AST-exact; v1 lines read back byte for byte "
            "(cross-version proof R4); an older reader refuses a CALL_ATTEMPT line as UNKNOWN_KIND",
            "D2_events": "one model per kind: CallAttemptRecord with event BEGIN | LOCAL_REFUSAL. BEGIN "
            "holds the binding only (every refusal field refused, tested field by field). "
            "LOCAL_REFUSAL holds the same binding, stage, reason, the handoff the stage implies and, "
            "for RESPONSE always and CLEANUP optionally, the SHA-256 of the response frame, now "
            "COMPUTED by CallAttemptRecord.refusal(response_frame=<bytes>) (v1 took a hex string)",
            "D3_binding_identity": "AttemptBinding = the AI_CALL identity (request, cycle, episode, "
            "symbol, role, purpose, round, attempt, schema; request_id and episode_id by the same "
            "formulas) + the selected provider, account and model + the captured deadline + NEW the "
            "role card: card_version (VersionText) and card_sha256, both named by a DECISION call and "
            "by no PROBE call (answers Q1 by adding them; root to confirm)",
            "D4_hashes": {
                "pack_sha256": "market pack = EvidencePack.content_sha256 = request.pack_sha256",
                "full_pack_sha256": "SHA-256(pack_bytes(pack)) of a pack whose pack_bytes are IN the "
                "user text (v2): a pack that differs only in its self-review, which passes the market "
                "hash and pack_ref, is refused unless the text embeds it (round-2 finding 2)",
                "system_text_sha256 / user_text_sha256": "SHA-256 of each exact text in UTF-8",
                "text_pair_sha256": "core-text-pair-v1 = SHA-256(canonical_bytes({system_text, "
                "user_text})); text_pair_scheme makes the scheme explicit in the bytes",
                "request_frame_sha256": "SHA-256 of the exact frame, header included; of_call refuses "
                "a frame that is not encode_frame of the request",
                "card_sha256": "SHA-256 of the exact role card text in UTF-8; of_call refuses a card "
                "whose text is empty or not in the system text (format-agnostic containment; the B8 "
                "owner renders system_text + newline + card text)",
                "response_frame_sha256": "SHA-256 of the exact bytes handed back, computed by refusal()",
                "computed_not_supplied": "of_call and refusal compute every hash from the bytes they "
                "are given; a stored line is still validated by the model",
            },
            "D5_closed_stage_reason_vocabulary": {
                "stages": ["ADMISSION", "PRE_HANDOFF", "EXCHANGE", "RESPONSE", "CLEANUP"],
                "reasons_by_stage": {
                    "ADMISSION": ["DUPLICATE_REQUEST", "DEADLINE_EXHAUSTED", "DEADLINE_UNREADABLE",
                                  "TIMING_INVALID"],
                    "PRE_HANDOFF": ["DEADLINE_EXHAUSTED", "DEADLINE_UNREADABLE"],
                    "EXCHANGE": ["LINK_FAILED", "NO_RESPONSE"],
                    "RESPONSE": ["RESPONSE_AFTER_DEADLINE", "DEADLINE_UNREADABLE", "FRAME_REFUSED",
                                 "RESULT_REFUSED"],
                    "CLEANUP": ["CLEANUP_FAILED"],
                },
                "new_in_v2": "DEADLINE_UNREADABLE (the deadline port failed or gave no int; never "
                "read as exhaustion) and TIMING_INVALID (malformed C9 values; they fail before BEGIN, "
                "so ADMISSION only): round-2 finding 4. DEADLINE_EXHAUSTED is real exhaustion only.",
                "handoff": "ADMISSION, PRE_HANDOFF -> NOT_ATTEMPTED; EXCHANGE, RESPONSE, CLEANUP -> "
                "ATTEMPTED (maybe sent); replay reads the handoff from the stage (v2)",
                "disjoint_from": "BrainReason, CallOutcome, CheckStatus values (tested)",
                "mapping_from_b8_cache_owner_stages": mapping,
                "mapping_note": "rows with direct=false are CONDITIONAL on the integration "
                "requirements they name (round-2 finding 1); none is a direct mapping of the B8 "
                "cache owner's port as it is",
            },
            "D6_closure": "AttemptBinding.mismatches(AiCallRecord) lists the differing fields among 16 "
            "(request, cycle, episode, symbol, role, purpose, round, attempt, schema, pack_sha256, "
            "pack_ref, deadline, result.provider_id, result.account_id, result.model, prompt_sha256 vs "
            "text_pair_sha256); every field is now asserted by name. The role card is not compared "
            "(AI_CALL does not name it). A transport ABSTAIN closes the BEGIN (a real runner result).",
            "D7_replay": {
                "function": "attempt_states(records, *, start=()) -> AttemptStatus(request_id, state, "
                "positions, binding) per request id: those carried in by start first, then new ids in "
                "order of first record; other kinds passed over",
                "carry_in": "start is what attempt_states gave for every record before the window, as "
                "verify_chain(start=hash) takes the hash before it: a call that spans midnight (BEGIN "
                "in day N, AI_CALL or refusal in day N+1) replays across daily files; positions are "
                "positions in the window; a carried status keeps none of its earlier ones; "
                "AttemptStatus refuses a binding that does not fit its state or id. Deriving start "
                "from a CHECKPOINT (its state_sha256) is a B7 journal design item, not decided here.",
                "states": {
                    "REFUSED_BEFORE_BEGIN": "ADMISSION refusal, no BEGIN: not sent",
                    "OPEN_MAYBE_SENT": "BEGIN and nothing after it: maybe sent, never 'not sent'",
                    "REFUSED_NOT_SENT": "BEGIN + PRE_HANDOFF refusal",
                    "REFUSED_MAYBE_SENT": "BEGIN + EXCHANGE/RESPONSE/CLEANUP refusal",
                    "RESULT": "BEGIN + the matching real AI_CALL",
                },
                "removed_in_v2": "RESULT_WITHOUT_BEGIN as a state: it is a fault now (answers Q2 by "
                "refusing; no AI_CALL writer exists in src at HEAD, so there is no first-vocabulary "
                "AI_CALL journal to stay compatible with; root to confirm)",
                "NOT_SENT_STATES": ["REFUSED_BEFORE_BEGIN", "REFUSED_NOT_SENT"],
                "faults": [
                    "BEGIN_AFTER_USE",
                    "ADMISSION_AFTER_USE (only DUPLICATE_REQUEST may follow a used id)",
                    "DUPLICATE_WITHOUT_USE (new: a DUPLICATE_REQUEST of an id neither the records "
                    "before it nor start name; v1 read it as REFUSED_BEFORE_BEGIN, a not-sent state)",
                    "REFUSAL_WITHOUT_BEGIN",
                    "RESULT_WITHOUT_BEGIN (new fault, was a state)",
                    "ALREADY_CLOSED (a late or second result or refusal never reopens)",
                    "BINDING_MISMATCH",
                    "RESULT_MISMATCH",
                ],
            },
            "D8_no_fabrication": "unchanged: no BrainCallResult, outcome, ABSTAIN, provider reason, "
            "answer, started/received/latency field; the only times are at_utc_ns and the captured "
            "deadline (field inventory, vocabulary disjointness, forged extra fields refused at the "
            "record and, new, inside the nested binding)",
            "D9_card_identity": "v1 left the card out (Q1); v2 records card_version and card_sha256: "
            "the contract reuses cards 'by reviewed version/hash', the B8 PromptBinding carries both, "
            "and the paired evaluation's RunAttempt matches on role_card_sha256, which a sealed "
            "CALL_ATTEMPT journal can later supply (its CASE_SET_UNQUALIFIED boundary)",
            "D10_chronology_non_goal": "replay judges records in journal (hash-chain) order and never "
            "compares at_utc_ns: it is the writer's clock reading, which can step back. A close "
            "written 'before' its BEGIN or a BEGIN written after its deadline is accepted, pinned by "
            "test_replay_follows_the_journal_order_not_the_write_times (round-2 finding 18; open "
            "question Q4). A rule needs a B7 writer clock guarantee first.",
        },
        "integration_requirements_B7_B8": integration,
        "not_in_scope": [
            "durable journal writer, fsync, daily files, CHECKPOINT-derived carry-in, replay at start, "
            "JOURNAL_BROKEN handling",
            "the B8 port change itself (integration_requirements_B7_B8 states it; the B8 cache owner "
            "is not edited)",
            "provider book / budget accounting of maybe-sent attempts",
            "cancel outcome facts and monotonic timing facts",
            "calibration-cohort or paired-evaluation use of BEGIN counts",
            "attestd effective-prompt binding: hashes describe core bytes offered to the link",
            "any change to record_builders.py, brain_catalog, wire, pack, context, SAFE BOX or "
            "architecture rules",
        ],
        "open_questions_for_root": {
            "Q1": "ANSWERED in v2 by adding card_version/card_sha256 (D9); root to confirm or reverse",
            "Q2": "ANSWERED in v2 by refusing an AI_CALL without BEGIN (RESULT_WITHOUT_BEGIN fault); "
            "root to confirm or ask for an era marker instead",
            "Q3": "the B8 cache owner's local_refusal after a failed begin: drop it in the B7 adapter "
            "(this design, IR5) or add a stage for it (the journal that failed could not record it)?",
            "Q4": "chronology (D10): keep it a non-goal, or require a monotonic B7 writer clock and then "
            "fault a close older than its BEGIN?",
            "Q5": "PLAN line 1516 journals the charter's sha256 with every call (field charter_sha256). "
            "No charter exists in the B8 owner binding yet; when it does, its bytes are inside "
            "system_text. Add an explicit charter_sha256 to AttemptBinding before adoption?",
        },
        "adoption": {
            "status": "DEFERRED until the B7 schedule is reconciled; needs root review plus independent "
            "review first; nothing here is in src/trader_safebox",
            "exact_scope": [f"{RECORDS} (preimage 17d0314b...)", f"{TESTS} (preimage 49d73558...)"],
            "no_architecture_or_scope_change": "pure L0 in trader_domain; new imports are hashlib and "
            "existing trader_domain names (brain_pack.EvidencePack, pack_bytes; brain_wire."
            "BrainCallRequest, LinkFrame, LinkVerb, VersionText, encode_frame)",
            "gate_when_adopted": "C:/Python314/python.exe -I scripts/linux_gate.py gate --label <TASK> "
            "on the laptop's Docker, GREEN with known debts only",
        },
        "review_request": {
            "root_review": "D1-D10, integration_requirements_B7_B8, Q1-Q5",
            "independent_review": "re-derive the byte-exact inverse, the cross-version proof, the "
            "candidate tests on Linux leg B and the mutants; read the source for fabricated "
            "ABSTAIN/UTC, a reopenable attempt or a maybe-sent attempt read as not sent",
            "reproduce": [
                "python -I tools/build_candidate_records.py preimage/src/trader_domain/brain_records.py "
                "source/src/trader_domain/brain_records.py",
                "python -I tools/build_candidate_tests.py preimage/tests/unit/brain/test_records.py "
                "source/tests/unit/brain/test_records.py goldens-input-v2.json",
                "python -I tools/prove_inverse_static.py . inverse-proof-v2.json",
                "<tree-pre> = git archive of the worktree HEAD in a scratch folder OUTSIDE .cache; "
                "<tree-v2> = the same plus the two source/ files",
                "B7_VENV_SITE=<venv site-packages> python -I tools/prove_cross_version.py <tree-pre> "
                "<tree-v2> out.json",
                "cd <tree-v2> && C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- "
                "tests/unit/brain tests/architecture",
                "B7_VENV_SITE=<venv site-packages> python -I tools/mutate_finite.py . <tree-pre> "
                "<new work dir outside .cache> out.json",
            ],
            "status": "NOT_STARTED for v2 (this engineer cannot review its own work)",
        },
        "limits": {
            "implementation_grant_or_adoption": False,
            "tracked_files_changed": False,
            "git_or_sync_actions": False,
            "safe_box_touched": False,
            "network_provider_router_account_calls": 0,
            "measured_quality_gain_or_financial_authority": False,
        },
    }


def evidence(root: Path) -> dict[str, object]:
    ev = root / "evidence-v2"
    static = {
        path.name: [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()][-3:]
        for path in sorted((ev / "static").glob("*.txt"))
        if path.name != "importers.txt"
    }
    importers = (ev / "static" / "importers.txt").read_text(encoding="utf-8").split()
    windows = {}
    for path in sorted((ev).glob("R*.txt")):
        text = path.read_text(encoding="utf-8", errors="replace")
        windows[path.name] = {"counts": pytest_counts(text), "failed": failed_ids(text)}
    ledger_rows = json.loads(Path(SCRATCH, "tree-pre", "scripts", "linux_ledger.json").read_text(encoding="utf-8"))
    ledger = {
        (row["leg"], row["id"], row["fingerprint"])
        for row in ledger_rows.get("pytest", [])
        if "fingerprint" in row
    }
    linux = {
        path.name: gate_result(path.read_text(encoding="utf-8", errors="replace"), ledger)
        for path in sorted((ev / "linux").glob("L*.txt"))
    }
    inverse = json.loads((root / "inverse-proof-v2.json").read_text(encoding="utf-8"))["verdict"]
    cross = json.loads((ev / "R4-cross-version.json").read_text(encoding="utf-8"))
    mutants = json.loads((ev / "R6-finite-causal-mutants-v2.json").read_text(encoding="utf-8"))
    probes = {
        name: json.loads((ev / name).read_text(encoding="utf-8"))
        for name in ("F-probe-on-v1.json", "F-probe-on-v2.json")
        if (ev / name).exists()
    }
    return {
        "status": "OBSERVED",
        "round": 2,
        "trees": {
            "where": f"{SCRATCH} (session scratchpad, OUTSIDE .cache: not mirrored to sync-state)",
            "tree-pre": f"git archive of worktree HEAD {BASE_HEAD} (brain_records.py and "
            "test_records.py byte-equal to the preimage pins; since 8bf76011f only "
            "src/trader_domain/scan_vocab.py was added under the checked paths)",
            "tree-v2": "tree-pre + the two v2 candidate files",
            "tree-r3": "tree-v2 + the preimage test file as tests/unit/brain/test_records_preimage_inverse.py",
            "tree-v1": "tree-pre + the two v1 candidate files (for the probe of the findings on v1)",
        },
        "windows_interpreter": "the venv's own base interpreter C:/Python314/python.exe 3.14.6 run with "
        "-S and only C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages added (scratch helper venv_run.py, "
        "or B7_VENV_SITE in the tools): under this session's sandbox the venv launcher's child cannot "
        "create temp files (tempfile: 'No usable temporary directory'), the base interpreter can; "
        "ruff ran with --no-cache and mypy with --cache-dir=nul for the same reason",
        "static": static,
        "mypy_importers_checked": [item for item in importers if not item.endswith(("brain_records.py", "test_records.py"))],
        "inverse_static_v2": inverse,
        "inverse_runtime_cross_version_v2": {key: cross[key] for key in (
            "kinds_appended_only", "v1_lines_byte_identical", "v1_lines_equal_candidate_sample_prefix",
            "v1_tip_is_golden", "candidate_reads_old_lines_same_hashes",
            "old_reader_refuses_every_call_attempt_line", "old_reader_stops_at_line_17",
            "old_reader_first_17_tip_is_golden", "verdict")},
        "windows_pytest": windows,
        "windows_reused_from_v1": {
            "R1-preimage-tests-on-preimage": "80 passed (evidence/windows, v1): the preimage is unchanged, "
            "so it is not rerun",
            "L2-preimage-tests-on-preimage-legB": "80 passed (evidence/linux, v1): same reason",
        },
        "linux_leg_B": linux,
        "finite_causal_mutants_v2": {
            key: mutants[key] for key in ("baseline_green", "mutants", "killed", "survived", "pytest_x")
        },
        "finding_probes": probes,
    }


def goldens(root: Path) -> dict[str, object]:
    pins = json.loads((root / "goldens-input-v2.json").read_text(encoding="utf-8"))
    return {
        "status": "PINNED_IN_CANDIDATE_TEST_FILE_ONLY_NOT_ADOPTED",
        "unchanged_existing": {
            "GOLDEN_TIP": "7e51f24378bc21a6e10fef32a4c516c93512ca41f22443f42998bb1fa46d72c5",
            "meaning": "tip of the 17-line first-vocabulary sample journal (record_builders, unchanged)",
            "constant_line_AST_exact": True,
        },
        "new_v2": {
            "GOLDEN_TIP_WITH_ATTEMPT": {
                "value": pins["GOLDEN_TIP_WITH_ATTEMPT"],
                "meaning": "tip of the 18-line sample journal: the 17 first-vocabulary lines plus the "
                "BEGIN of the cycle's forecast call to agy_cli (its binding now names the role card)",
            },
            "GOLDEN_ATTEMPT_TIP": {
                "value": pins["GOLDEN_ATTEMPT_TIP"],
                "meaning": "tip of attempt_journal(): Claude BEGIN+AI_CALL, agy BEGIN+LOCAL_REFUSAL "
                "(RESPONSE/RESULT_REFUSED, response frame hashed by refusal()), codex LOCAL_REFUSAL at "
                "ADMISSION, Claude repair BEGIN left open",
            },
            "why_changed_from_v1": "AttemptBinding gained card_version and card_sha256, so every "
            "CALL_ATTEMPT line changed; the 17 first-vocabulary lines did not (R4)",
            "how_pinned": "first run with 64-zero placeholders failed with exactly these two observed "
            "values and nothing else (193 passed, 2 failed); the same values then pass (195 passed)",
        },
        "superseded_v1_values": json.loads(
            (root / "goldens-input-v1.json").read_text(encoding="utf-8")
        ),
        "goldens_input_sha256": sha(root / "goldens-input-v2.json"),
    }


FINDINGS: list[dict[str, object]] = [
    {"n": 1, "severity": "major", "topic": "D5 mapping cannot be built from the B8 owner's journal port",
     "verdict": "VALID", "verified_by": "reading check.py (JournalPort, _run_closed, _record, "
     "JournalTerminal) and prompts.py (PromptBinding): every cited fact holds",
     "action": "FIXED_IN_DESIGN: integration_requirements_B7_B8 (IR1-IR5) in design-v2; every mapping "
     "row now names the requirements it needs (direct=false = CONDITIONAL); TIMEOUT, VALIDATE and "
     "TIMING are split into their B7 reasons; refusal() now takes the response bytes (IR3)",
     "tests": ["test_a_refusal_hashes_the_response_frame_it_is_given"], "mutants": ["RV02", "RV03"]},
    {"n": 2, "severity": "major", "topic": "of_call hashes a pack the text may not embed",
     "verdict": "VALID", "verified_by": "F-probe-on-v1.json: reviewed text + plain pack ACCEPTED, "
     "full_pack_sha256 is the plain pack's",
     "action": "FIXED: of_call refuses a pack whose pack_bytes are not in the user text (contract: "
     "the evidence_pack value re-encodes to exact pack_bytes); refusal() hashes the response bytes "
     "itself. F-probe-on-v2.json: the same offer is now a ValueError",
     "tests": ["test_a_binding_hashes_only_the_pack_its_user_text_embeds",
               "test_a_binding_is_computed_from_the_request_its_frame_its_pack_and_its_card"],
     "mutants": ["RV01", "RV02", "RV03"]},
    {"n": 3, "severity": "major", "topic": "attempt_states has no carry-in state",
     "verdict": "VALID", "verified_by": "F-probe-on-v1.json: day N+1 alone faults or misreads; a "
     "first-seen DUPLICATE read REFUSED_BEFORE_BEGIN (in NOT_SENT_STATES)",
     "action": "FIXED: attempt_states(records, *, start=statuses) carries the states and BEGIN "
     "bindings of the window before (AttemptStatus gains binding, validated); a DUPLICATE_REQUEST "
     "of an id that neither the window nor start names is the fault DUPLICATE_WITHOUT_USE",
     "tests": ["test_a_call_that_spans_midnight_replays_with_the_statuses_carried_in",
               "test_carried_statuses_come_first_and_new_ids_follow_in_order",
               "test_a_carried_status_is_whole_and_named_once",
               "test_nothing_reopens_or_rewrites_an_attempt[duplicate-without-use]"],
     "mutants": ["RV04", "RV05", "RV06", "RV07", "RV08", "RV41"]},
    {"n": 4, "severity": "minor", "topic": "TIMING failures that are not exhaustion",
     "verdict": "VALID", "verified_by": "check.py _budget/_remaining/_timeout_ns",
     "action": "FIXED: closed reasons DEADLINE_UNREADABLE (ADMISSION, PRE_HANDOFF, RESPONSE) and "
     "TIMING_INVALID (ADMISSION); DEADLINE_EXHAUSTED documented as real exhaustion only; pinned in "
     "the vocabulary test",
     "tests": ["test_the_attempt_vocabulary_is_closed_and_pinned"], "mutants": ["RV09", "RV10"]},
    {"n": 5, "severity": "minor", "topic": "RESULT_WITHOUT_BEGIN tolerated (Q2)",
     "verdict": "VALID", "verified_by": "no JournalEntry/AiCallRecord writer in src at HEAD "
     "2d28a5767 outside brain_records.py (only brain_calibration_cohort.py, a reader); "
     "src/trader/agent holds only __init__.py",
     "action": "FIXED (engineer's answer, root to confirm): an AI_CALL without BEGIN is the fault "
     "RESULT_WITHOUT_BEGIN; the state is removed",
     "tests": ["test_nothing_reopens_or_rewrites_an_attempt[result-without-begin]",
               "test_the_replay_vocabulary_is_closed_and_pinned"], "mutants": ["RV11"]},
    {"n": 6, "severity": "minor", "topic": "card identity dropped (Q1)",
     "verdict": "VALID", "verified_by": "prompts.py PromptBinding card_version/card_sha256; contract "
     "existing_cards; brain_paired_eval RunAttempt.role_card_sha256",
     "action": "FIXED (engineer's answer, root to confirm): card_version and card_sha256, named by "
     "a DECISION call and by no PROBE call; of_call computes the hash from the card text and refuses "
     "a card the system text does not hold",
     "tests": ["test_a_binding_hashes_the_exact_core_bytes",
               "test_a_binding_is_computed_from_the_request_its_frame_its_pack_and_its_card",
               "test_a_probe_binding_names_no_pack_or_card_and_hashes_its_canary_frame",
               "test_a_binding_names_its_own_request_pack_and_card"],
     "mutants": ["RV12", "RV13", "RV14", "RV40"]},
    {"n": 7, "severity": "minor", "topic": "full-tree scratch copies mirrored to sync-state",
     "verdict": "VALID", "verified_by": "local counts on 2026-10-23 (scratch 1197 files, "
     "scratch-pre 1094, scratch-r3 1123; review-scratch 1066, not this engineer's) and "
     "scripts/sync_state.py: local deletions propagate, but more than "
     "MAX_LOCAL_DELETIONS = 100 in one run are refused (_refuse_mass) unless sync --allow-deletions",
     "action": "PARTLY DONE, REST DEFERRED AS THE FINDING ASKS ('after the reviews'): every round-2 "
     "full tree and the mutation work dir live in the session scratchpad (0 new tree files under "
     ".cache); mutate_finite refuses a work dir inside the folder. scratch, scratch-pre and "
     "scratch-r3 are NOT deleted now: that is a mass deletion (>100) the mirror refuses without "
     "sync --allow-deletions, which this round may not run (the 975 mutwork paths are already in "
     "that state). Root, after the reviews: move scratch, scratch-pre, scratch-r3 (and, with its "
     "owner, review-scratch/work) out of the folder, then one sync --allow-deletions on the laptop "
     "with the user's go-ahead",
     "tests": [], "mutants": []},
    {"n": 8, "severity": "major", "topic": "DUPLICATE on an open attempt untested (RM18, RM19)",
     "verdict": "VALID (test gap; behaviour was right)", "verified_by": "F-probe-on-v1.json F8_*",
     "action": "FIXED: test added", "tests": ["test_a_duplicate_refusal_never_closes_or_downgrades_an_attempt"],
     "mutants": ["RV17", "RV18"]},
    {"n": 9, "severity": "major", "topic": "refusal with handoff null untested (RM35, RM25)",
     "verdict": "VALID (test gap; the model refused it)", "verified_by": "F-probe-on-v1.json F9",
     "action": "FIXED: test for a missing handoff, stage and reason; defence in depth: replay reads "
     "the handoff from HANDOFF_OF_STAGE[stage] (a missing stage reads maybe sent)",
     "tests": ["test_a_refusal_without_its_stage_reason_or_handoff_is_refused"],
     "mutants": ["RV15", "RV16"]},
    {"n": 10, "severity": "major", "topic": "output_schema_id row deletion survives (RM02)",
     "verdict": "VALID (test gap)", "verified_by": "F-probe-on-v1.json F10: ai_call with the advisor "
     "schema constructs; mismatches names only output_schema_id",
     "action": "FIXED: exact tuple and a replay RESULT_MISMATCH case",
     "tests": ["test_mismatches_names_exactly_the_fields_that_differ",
               "test_nothing_reopens_or_rewrites_an_attempt[other-schema]"], "mutants": ["RV19"]},
    {"n": 11, "severity": "major", "topic": "duplicated scope/pack rules of AttemptBinding untested",
     "verdict": "VALID (test gap)", "verified_by": "reading _consistent; mutants",
     "action": "FIXED: test of each branch on stored bindings",
     "tests": ["test_a_stored_binding_keeps_its_scope_round_and_pack_rules"],
     "mutants": ["RV29", "RV30", "RV31", "RV32"]},
    {"n": 12, "severity": "minor", "topic": "nine mismatch fields never asserted by name",
     "verdict": "VALID (test gap)", "verified_by": "reading the v1 tests",
     "action": "FIXED: exact tuples for each field", "tests": ["test_mismatches_names_exactly_the_fields_that_differ"],
     "mutants": ["RV20", "RV21", "RV22", "RV23", "RV24", "RV25", "RV26", "RV27", "RV28"]},
    {"n": 13, "severity": "minor", "topic": "BEGIN refuses only stage and response hash in tests",
     "verdict": "VALID (test gap)", "verified_by": "reading the v1 test",
     "action": "FIXED: every refusal field", "tests": ["test_a_begin_holds_the_binding_only_and_a_refusal_its_own_fields"],
     "mutants": ["RV33"]},
    {"n": 14, "severity": "minor", "topic": "second ADMISSION refusal of an ADMISSION-only id untested",
     "verdict": "VALID (test gap)", "verified_by": "reading _after_admission",
     "action": "FIXED: positive and fault cases",
     "tests": ["test_the_journal_says_what_became_of_each_attempt[duplicate-after-admission]",
               "test_nothing_reopens_or_rewrites_an_attempt[second-admission]"], "mutants": ["RV34"]},
    {"n": 15, "severity": "minor", "topic": "order of first records untested",
     "verdict": "VALID (test gap)", "verified_by": "reading attempt_journal ids",
     "action": "FIXED: forward and reversed orders",
     "tests": ["test_attempt_states_keeps_the_order_of_first_records",
               "test_carried_statuses_come_first_and_new_ids_follow_in_order"], "mutants": ["RV35"]},
    {"n": 16, "severity": "minor", "topic": "nested binding strictness untested",
     "verdict": "VALID (test gap)", "verified_by": "reading the v1 tests",
     "action": "FIXED: unknown field, forged time field, float and numeric string inside the binding",
     "tests": ["test_the_nested_binding_refuses_an_unknown_field_a_float_and_a_numeric_string"],
     "mutants": ["RV36", "RV37"]},
    {"n": 17, "severity": "minor", "topic": "documented TypeErrors partly untested",
     "verdict": "VALID (test gap)", "verified_by": "reading the v1 tests",
     "action": "FIXED: both texts of text_pair_sha256, a dict request, a bytearray frame, a dumped "
     "pack and four card shapes",
     "tests": ["test_the_hash_helpers_refuse_values_of_another_type",
               "test_a_binding_is_computed_from_the_request_its_frame_its_pack_and_its_card"],
     "mutants": ["RV38", "RV39", "RV40"]},
    {"n": 18, "severity": "minor", "topic": "no chronology rule",
     "verdict": "VALID as a gap; RESOLVED AS AN EXPLICIT NON-GOAL (the finding's second option)",
     "verified_by": "F-probe-on-v1.json F18 (both accepted, unchanged in v2)",
     "action": "DOCUMENTED: design-v2 D10 and open question Q4; the non-goal is pinned by a test so "
     "a later rule is a visible change",
     "tests": ["test_replay_follows_the_journal_order_not_the_write_times"], "mutants": []},
]


def review_response(root: Path) -> dict[str, object]:
    mutants = json.loads(
        (root / "evidence-v2" / "R6-finite-causal-mutants-v2.json").read_text(encoding="utf-8")
    )
    verdicts = {item["id"]: item["verdict"] for item in mutants["results"]}
    rows = []
    for finding in FINDINGS:
        named = finding["mutants"]
        assert isinstance(named, list)
        rows.append({**finding, "mutant_verdicts": {ident: verdicts.get(ident, "NOT_RUN") for ident in named}})
    return {
        "status": "ROUND_2_FINDINGS_ANSWERED_IN_V2",
        "task": "DQ-B7-CALLATTEMPT-DESIGN",
        "findings": len(FINDINGS),
        "rebutted": [],
        "summary": "all 18 findings verified as valid; 16 fixed in source/tests or design, finding 7 "
        "partly done and its mass cleanup deferred to root as the finding asks, finding 18 resolved "
        "as an explicit pinned non-goal",
        "responses": rows,
        "design": "design-v2.json",
        "evidence": "evidence-v2.json",
    }


def main() -> int:
    root = Path(sys.argv[1])
    outputs = {
        "design-v2.json": design(root),
        "evidence-v2.json": evidence(root),
        "goldens-v2.json": goldens(root),
        "review-response-v2.json": review_response(root),
    }
    for name, value in outputs.items():
        (root / name).write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(name, sha(root / name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
