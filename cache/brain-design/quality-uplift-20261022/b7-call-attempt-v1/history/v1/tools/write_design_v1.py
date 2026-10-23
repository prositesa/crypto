"""Write design-v1.json, goldens-v1.json and evidence-v1.json of DQ-B7-CALLATTEMPT-DESIGN.

Cache-only tool. Every sha256 and count below is computed from the files in this folder at write
time; nothing is typed in by hand except the design prose. Usage:

    python -I write_design_v1.py <b7-call-attempt-v1 folder>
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
B8_PROMPTS = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/brain-design/quality-uplift-20261022/"
    "actual-b8-owner-cache5-v1/frozen-source-v2/src/trader/agent/brain/prompts.py"
)
B8_CHECK = B8_PROMPTS.with_name("check.py")
ROUND2 = Path(
    "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/"
    "claude-85437152/takeover/round2.json"
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pytest_counts(text: str) -> dict[str, int]:
    found = re.findall(r"(\d+) (passed|failed|error|errors|skipped)", text)
    lines = [line for line in text.splitlines() if re.search(r"\d+ (passed|failed)", line)]
    last = lines[-1] if lines else ""
    return {kind: int(n) for n, kind in re.findall(r"(\d+) (passed|failed|errors?|skipped)", last)} or {
        kind: int(n) for n, kind in found[-1:]
    }


def failed_ids(text: str) -> list[str]:
    return sorted(set(re.findall(r"^FAILED (\S+)", text, flags=re.MULTILINE)))


def gate_result(text: str) -> dict[str, object]:
    marker = [line for line in text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    if not marker:
        return {}
    data = json.loads(marker[-1][len("LINUX-GATE-RESULT ") :])
    step = data["steps"].get("pytest-B", {})
    report = step.get("report", {})
    return {
        "started_utc": data["started_utc"],
        "machine": data["machine"],
        "python": data["python"],
        "snapshot_files": data["steps"]["snapshot"].get("files"),
        "pytest_exit": step.get("exit"),
        "outcomes": report.get("outcomes"),
        "failures": [
            {"id": item["id"], "fingerprint": item["fingerprint"]}
            for item in report.get("failures", [])
        ],
    }


def main() -> int:
    root = Path(sys.argv[1])
    rel = {
        "preimage_records": root / "preimage/src/trader_domain/brain_records.py",
        "preimage_tests": root / "preimage/tests/unit/brain/test_records.py",
        "candidate_records": root / "source/src/trader_domain/brain_records.py",
        "candidate_tests": root / "source/tests/unit/brain/test_records.py",
    }
    pins = {name: sha(path) for name, path in rel.items()}
    ledger = root / "scratch/scripts/linux_ledger.json"
    ledger_rows = json.loads(ledger.read_text(encoding="utf-8"))
    known = {
        (row.get("id"), row.get("fingerprint"))
        for row in ledger_rows.get("pytest", [])
        if isinstance(row, dict)
    }
    ev = root / "evidence"
    windows = {}
    for name in (
        "R1-preimage-tests-on-preimage.txt",
        "R2-candidate-tests-on-candidate.txt",
        "R3-preimage-tests-on-candidate.txt",
        "R5-candidate-brain-and-architecture.txt",
        "R5b-preimage-same-two-architecture-tests.txt",
    ):
        text = (ev / "windows" / name).read_text(encoding="utf-8", errors="replace")
        windows[name] = {"counts": pytest_counts(text), "failed": failed_ids(text)}
    linux = {}
    for path in sorted((ev / "linux").glob("*.txt")):
        text = path.read_text(encoding="utf-8", errors="replace")
        result = gate_result(text)
        result["failures_in_ledger"] = [
            (item["id"], item["fingerprint"]) in known for item in result.get("failures", [])
        ]
        linux[path.name] = result
    cross = json.loads((ev / "windows/R4-cross-version.json").read_text(encoding="utf-8"))
    inverse = json.loads((root / "inverse-proof-v1.json").read_text(encoding="utf-8"))
    mutants_x = json.loads((ev / "windows/R6-finite-causal-mutants.json").read_text(encoding="utf-8"))
    mutants_all = json.loads(
        (ev / "windows/R6b-finite-causal-mutants-all-failures.json").read_text(encoding="utf-8")
    )
    goldens_in = json.loads((root / "goldens-input-v1.json").read_text(encoding="utf-8"))
    static = {
        path.name: path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        for path in sorted((ev / "static").glob("*.txt"))
    }

    goldens = {
        "status": "PINNED_IN_CANDIDATE_TEST_FILE_ONLY_NOT_ADOPTED",
        "unchanged_existing": {
            "GOLDEN_TIP": "7e51f24378bc21a6e10fef32a4c516c93512ca41f22443f42998bb1fa46d72c5",
            "meaning": "tip of the 17-line first-vocabulary sample journal (record_builders, unchanged)",
            "constant_line_AST_exact": inverse["tests/unit/brain/test_records.py"]["declared"][
                "GOLDEN_TIP_exact"
            ],
            "observed_under_candidate_module": {
                "cross_version_v1_tip": cross["v1_tip_candidate"],
                "old_test_file_against_candidate_windows": "test_the_sample_journal_has_a_pinned_tip PASSED (R3)",
                "old_test_file_against_candidate_linux": "not among the 5 predicted failures (L3)",
                "candidate_test_asserts_it_at_line_17": True,
            },
        },
        "new": {
            "GOLDEN_TIP_WITH_ATTEMPT": {
                "value": goldens_in["GOLDEN_TIP_WITH_ATTEMPT"],
                "meaning": "tip of the 18-line sample journal: the 17 first-vocabulary lines plus "
                "the BEGIN of the cycle's forecast call to agy_cli",
            },
            "GOLDEN_ATTEMPT_TIP": {
                "value": goldens_in["GOLDEN_ATTEMPT_TIP"],
                "meaning": "tip of attempt_journal(): Claude BEGIN+AI_CALL, agy BEGIN+LOCAL_REFUSAL "
                "(RESPONSE/RESULT_REFUSED), codex LOCAL_REFUSAL at ADMISSION, Claude repair BEGIN "
                "left open",
            },
            "how_pinned": "first run with 64-zero placeholders failed with exactly these two "
            "observed values; the same values then pass on Windows and Linux leg B",
        },
        "goldens_input_sha256": sha(root / "goldens-input-v1.json"),
    }

    design = {
        "status": "CACHE_CANDIDATE_SOURCE_TESTS_GOLDENS_READY_FOR_ROOT_AND_INDEPENDENT_REVIEW_NOT_ADOPTED",
        "task": "DQ-B7-CALLATTEMPT-DESIGN",
        "writer": "Claude session 85437152 (Anthropic), machine win-naji, 2026-10-23",
        "same_task": "existing quality-uplift / B7 / B8 SAME root claim (lane dq); no new lane, "
        "phase, project or memory",
        "spec_sources": {
            "round2_json": {"path": str(ROUND2), "sha256": sha(ROUND2)},
            "contract": {
                "path": str(CONTRACT),
                "sha256": sha(CONTRACT),
                "section": "journal_gap_and_concrete_B7_followup (+ prompt_and_pack_binding.hashes)",
            },
            "b8_cache_owner_reference": {
                "prompts.py": sha(B8_PROMPTS),
                "check.py": sha(B8_CHECK),
                "use": "hash formulas and local stages compared, not imported",
            },
            "brain_plan_B7": ".cache/brain-design/PLAN.md, section B7 (line 946 at the time of "
            "the task); not edited by this task",
        },
        "files": {
            "preimage (worktree HEAD 8bf76011f, equal to main checkout)": {
                "src/trader_domain/brain_records.py": pins["preimage_records"],
                "tests/unit/brain/test_records.py": pins["preimage_tests"],
            },
            "candidate (source/)": {
                "src/trader_domain/brain_records.py": pins["candidate_records"],
                "tests/unit/brain/test_records.py": pins["candidate_tests"],
            },
            "unchanged, not owned": "tests/unit/brain/record_builders.py (96c8e815...), every "
            "other tracked file",
            "built_by": ["tools/build_candidate_records.py", "tools/build_candidate_tests.py"],
        },
        "decisions": {
            "D1_version_compatibility": {
                "choice": "APPEND: RecordKind gains exactly one member, CALL_ATTEMPT, after "
                "CHECKPOINT; RECORD_MODELS gains one row; the new model starts at v 1. "
                "RECORD_KINDS_V1 names the 17 kinds of the first vocabulary.",
                "kept": "every existing kind, value, order, field, record version, line format and "
                "chain formula; chain, JournalEntry, _record_of, read_entry, verify_chain and "
                "AiCallRecord are AST-exact (the v1 hash-chain readers are kept as they are)",
                "backward": "every v1 line reads back byte for byte with the same record_hash "
                "(cross-version proof R4)",
                "forward": "a reader older than this vocabulary refuses a CALL_ATTEMPT line as "
                "UNKNOWN_KIND at its position and never skips it (R4: old reader stops at line 17 "
                "of the 18-line sample journal and on every CALL_ATTEMPT line of the attempt "
                "journal)",
                "rejected_B_separate_family_with_v2_reader": "a kind outside RecordKind cannot be "
                "counted by CHECKPOINT.kind_counts (records must equal the sum), so it would also "
                "need a CHECKPOINT v2 and a duplicated reader; more surface for no gain",
                "rejected_C_record_version_2": "no existing shape changes, so no existing record "
                "gets a new v",
                "consumer_note": "brain_calibration_cohort (unchanged) uses verify_chain: on a "
                "journal holding CALL_ATTEMPT lines it now counts them under raw_lines_by_kind and "
                "otherwise ignores them; before, such a journal could not exist",
            },
            "D2_events": "one model per kind (module convention): CallAttemptRecord with event "
            "BEGIN | LOCAL_REFUSAL; BEGIN holds the binding only; LOCAL_REFUSAL holds the same "
            "binding, stage, reason, the handoff the stage implies and, for RESPONSE always and "
            "CLEANUP optionally, the SHA-256 of the complete response frame",
            "D3_binding_identity": "AttemptBinding = the AI_CALL identity (request_id, cycle_id, "
            "episode_id, symbol, role, purpose, round_no, attempt, output_schema_id; request_id and "
            "episode_id checked by the same formulas as AiCallRecord) + selected provider_id, "
            "account_id, model_id + the request's captured deadline_utc_ns",
            "D4_hashes": {
                "pack_sha256": "market pack = EvidencePack.content_sha256 = request.pack_sha256 "
                "(self-review excluded, original semantics)",
                "full_pack_sha256": "SHA-256(pack_bytes(pack)), self-review included",
                "system_text_sha256 / user_text_sha256": "SHA-256 of each exact text in UTF-8, no "
                "normalisation (test uses CRLF and a non-ASCII letter)",
                "text_pair_sha256": "core-text-pair-v1 = SHA-256(canonical_bytes({system_text, "
                "user_text})); field text_pair_scheme = 'core-text-pair-v1' makes the scheme "
                "explicit in the bytes",
                "request_frame_sha256": "SHA-256 of the exact frame handed to the link, 4-byte "
                "header included; AttemptBinding.of_call refuses a frame that is not "
                "encode_frame(call.request | probe.canary) of the request",
                "equal_to_b8_cache_owner": "same formulas as PromptBinding in the B8 cache owner "
                "prompts.py (_binding_for): full pack, both texts, core_text_pair_v1, request frame",
                "computed_not_supplied": "of_call computes every hash from the request, frame and "
                "pack it is given; a stored line is still validated by the model",
            },
            "D5_closed_stage_reason_vocabulary": {
                "stages": ["ADMISSION", "PRE_HANDOFF", "EXCHANGE", "RESPONSE", "CLEANUP"],
                "reasons_by_stage": {
                    "ADMISSION": ["DUPLICATE_REQUEST", "DEADLINE_EXHAUSTED"],
                    "PRE_HANDOFF": ["DEADLINE_EXHAUSTED"],
                    "EXCHANGE": ["LINK_FAILED", "NO_RESPONSE"],
                    "RESPONSE": ["RESPONSE_AFTER_DEADLINE", "FRAME_REFUSED", "RESULT_REFUSED"],
                    "CLEANUP": ["CLEANUP_FAILED"],
                },
                "handoff": "ADMISSION, PRE_HANDOFF -> NOT_ATTEMPTED; EXCHANGE, RESPONSE, CLEANUP "
                "-> ATTEMPTED (maybe sent)",
                "disjoint_from": "BrainReason (PROV.*), CallOutcome, CheckStatus values (tested)",
                "mapping_from_b8_cache_owner_stages": {
                    "CAPTURE": "no record (no binding exists; nothing begun)",
                    "DUPLICATE": "ADMISSION / DUPLICATE_REQUEST",
                    "TIMING before begin": "ADMISSION / DEADLINE_EXHAUSTED",
                    "BEGIN (journal begin raised)": "NO CALL_ATTEMPT event: a journal failure is "
                    "JOURNAL_BROKEN; the attempt stays what the journal holds (BEGIN present -> "
                    "OPEN_MAYBE_SENT, absent -> nothing). The B8 cache owner's "
                    "local_refusal(binding, 'BEGIN') has no record in this vocabulary; the future "
                    "B7 adapter must not write one (open item for the B7/B8 integration)",
                    "TIMING after begin": "PRE_HANDOFF / DEADLINE_EXHAUSTED",
                    "PORT (exchange raised)": "EXCHANGE / LINK_FAILED",
                    "TimeoutError": "EXCHANGE / NO_RESPONSE",
                    "TIMEOUT (exchange returned after the deadline)": "RESPONSE / "
                    "RESPONSE_AFTER_DEADLINE (response hash required)",
                    "VALIDATE (cap, frame codec, verb)": "RESPONSE / FRAME_REFUSED",
                    "VALIDATE (identity, chronology, checker contract)": "RESPONSE / RESULT_REFUSED",
                    "FINISH (cancel/finish failed)": "CLEANUP / CLEANUP_FAILED",
                    "terminal AI_CALL append failed": "JOURNAL_BROKEN, no event",
                    "parser ABSTAIN": "not a refusal: a checked answer, AI_CALL check=ABSTAIN",
                },
            },
            "D6_closure": "AttemptBinding.mismatches(AiCallRecord) lists the fields that differ "
            "among 16 (request, cycle, episode, symbol, role, purpose, round, attempt, schema, "
            "pack_sha256, pack_ref, deadline, result.provider_id, result.account_id, result.model, "
            "prompt_sha256 vs text_pair_sha256); empty = the real AI_CALL closes the BEGIN. A "
            "transport ABSTAIN result closes it too (it is a real runner result). The prompt_sha256 "
            "of an AI_CALL that closes a BEGIN is the core-text-pair-v1 hash from now on; an "
            "AI_CALL without a BEGIN keeps whatever it had (no historical reinterpretation)",
            "D7_replay": {
                "function": "attempt_states(records) -> AttemptStatus(request_id, state, positions)"
                " per request id in order of first record; other kinds passed over",
                "states": {
                    "REFUSED_BEFORE_BEGIN": "ADMISSION refusal, no BEGIN: not sent",
                    "OPEN_MAYBE_SENT": "BEGIN and nothing after it (crash/shutdown): maybe sent, "
                    "never 'not sent'",
                    "REFUSED_NOT_SENT": "BEGIN + PRE_HANDOFF refusal",
                    "REFUSED_MAYBE_SENT": "BEGIN + EXCHANGE/RESPONSE/CLEANUP refusal",
                    "RESULT": "BEGIN + the matching real AI_CALL",
                    "RESULT_WITHOUT_BEGIN": "AI_CALL with no BEGIN (first-vocabulary shape); "
                    "whether a CALL_ATTEMPT-era day may hold one is a B7 policy, not decided here",
                },
                "NOT_SENT_STATES": ["REFUSED_BEFORE_BEGIN", "REFUSED_NOT_SENT"],
                "faults (AttemptError position, fault)": [
                    "BEGIN_AFTER_USE",
                    "ADMISSION_AFTER_USE (only DUPLICATE_REQUEST may follow a used id)",
                    "REFUSAL_WITHOUT_BEGIN",
                    "ALREADY_CLOSED (a late or second result or refusal never reopens)",
                    "BINDING_MISMATCH",
                    "RESULT_MISMATCH",
                ],
            },
            "D8_no_fabrication": "no BrainCallResult, outcome, ABSTAIN, provider reason, answer, "
            "started/received/latency field; the only times are at_utc_ns (the writer's injected "
            "clock, like every record) and the captured request deadline (tested by field "
            "inventory, vocabulary disjointness and forged extra fields refused)",
            "D9_card_identity_not_recorded": "role-card version/hash of the B8 PromptBinding are "
            "not fields: the card bytes are inside system_text (bound by system_text_sha256 and "
            "text_pair_sha256), a PROBE has no card, and the card registry belongs to the B8 "
            "prompt set; reviewers may ask to add them (open question Q1)",
        },
        "not_in_scope": [
            "durable journal writer, fsync, daily files, replay at start, JOURNAL_BROKEN handling",
            "provider book / budget accounting of maybe-sent attempts",
            "cancel outcome facts and monotonic timing facts",
            "calibration-cohort or paired-evaluation use of BEGIN counts (debt (b) "
            "CASE_SET_UNQUALIFIED can later use it; not claimed now)",
            "attestd effective-prompt binding: hashes describe core bytes offered to the link, "
            "not provider-visible bytes",
            "any change to record_builders.py, brain_catalog, wire, pack, context, SAFE BOX or "
            "architecture rules",
        ],
        "open_questions_for_reviewers": {
            "Q1": "record role-card version/hash in AttemptBinding (D9)?",
            "Q2": "should B7 refuse RESULT_WITHOUT_BEGIN on CALL_ATTEMPT-era days?",
            "Q3": "the B8 cache owner's local_refusal after a failed begin: drop it in the B7 "
            "adapter (this design) or add a stage for it (it could not be durably recorded by the "
            "journal that failed)?",
        },
        "adoption": {
            "status": "DEFERRED until the B7 schedule is reconciled (phase order P4-V -> "
            "L6/L7/L8 -> LX-V -> B6 -> B7 -> B8 activation, M84/M85); needs root review plus "
            "independent review first; nothing here is in src/trader_safebox",
            "exact_scope": [
                "src/trader_domain/brain_records.py (preimage 17d0314b..., candidate as above)",
                "tests/unit/brain/test_records.py (preimage 49d73558..., candidate as above)",
            ],
            "no_architecture_or_scope_change": "pure L0 in trader_domain; new imports are "
            "hashlib (stdlib) and existing trader_domain names (brain_pack.EvidencePack, "
            "pack_bytes, brain_wire.BrainCallRequest, LinkFrame, LinkVerb, encode_frame)",
            "plan_text_for_root": "append to .cache/brain-design/PLAN.md under a dated section "
            "(this task did not edit it): 'B7 CALL_ATTEMPT record family: candidate "
            "b7-call-attempt-v1 (append-only RecordKind, BEGIN/LOCAL_REFUSAL, closed "
            "stage/reason, core-text-pair-v1, attempt_states); adoption after B7 reconciliation'",
            "gate_when_adopted": "C:/Python314/python.exe -I scripts/linux_gate.py gate --label "
            "<TASK> on the laptop's Docker, GREEN with known debts only",
        },
        "review_request": {
            "root_review": "design decisions D1-D9 against the contract section and the B8 cache "
            "owner; scope of the two files; open questions Q1-Q3",
            "independent_review": "another session or vendor re-derives: byte-exact inverse "
            "(tools/prove_inverse_static.py), cross-version proof (tools/prove_cross_version.py), "
            "candidate tests on Linux leg B, and reads the source for fabricated ABSTAIN/UTC, "
            "a reopenable attempt or a maybe-sent attempt read as not sent",
            "reproduce": [
                "python -I tools/build_candidate_records.py preimage/src/trader_domain/brain_records.py "
                "source/src/trader_domain/brain_records.py",
                "python -I tools/build_candidate_tests.py preimage/tests/unit/brain/test_records.py "
                "source/tests/unit/brain/test_records.py goldens-input-v1.json",
                "python -I tools/prove_inverse_static.py . inverse-proof-v1.json",
                "<venv python> -I tools/prove_cross_version.py scratch-pre scratch out.json",
                "cd scratch && C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- "
                "tests/unit/brain tests/architecture",
                "<venv python> -I tools/mutate_finite.py . out.json [--all-failures]",
            ],
            "status": "NOT_STARTED (requested; this engineer cannot review its own work)",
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

    evidence = {
        "status": "OBSERVED",
        "trees": {
            "scratch": "git archive of worktree HEAD 8bf76011f + the two candidate files",
            "scratch-pre": "git archive of the same HEAD, unmodified (preimage)",
            "scratch-r3": "scratch + the preimage test file as "
            "tests/unit/brain/test_records_preimage_inverse.py",
        },
        "static": static,
        "inverse_static": inverse["verdict"],
        "inverse_runtime_cross_version": {
            key: cross[key]
            for key in (
                "kinds_appended_only",
                "v1_lines_byte_identical",
                "v1_lines_equal_candidate_sample_prefix",
                "v1_tip_is_golden",
                "candidate_reads_old_lines_same_hashes",
                "old_reader_refuses_every_call_attempt_line",
                "old_reader_stops_at_line_17",
                "old_reader_first_17_tip_is_golden",
                "verdict",
            )
        },
        "windows_pytest": windows,
        "windows_note": "R5 has 2 failures that also fail on the clean preimage tree (R5b): "
        "fcntl import on Windows and one venue static check; Linux is the authority",
        "linux_leg_B": linux,
        "linux_note": "L3 is an expected-RED inverse observation: the unchanged old test file "
        "against the candidate module fails exactly the 5 predicted 'every kind' tests (its "
        "builders have no CALL_ATTEMPT sample) and passes the rest, the old golden included. "
        "L1 run1 snapshot held Windows pytest temp trees (pytest-of-NSDAA) and is kept; L1 is "
        "the clean rerun.",
        "finite_causal_mutants_windows": {
            "with_x": {k: mutants_x[k] for k in ("mutants", "killed", "survived")},
            "all_failures": {
                item["id"]: item["failed"] for item in mutants_all["results"] if item["id"] != "CM00"
            },
        },
    }
    for name, doc in (
        ("goldens-v1.json", goldens),
        ("design-v1.json", design),
        ("evidence-v1.json", evidence),
    ):
        (root / name).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        print(name, sha(root / name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
