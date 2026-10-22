"""Read source and save an explicit cutset design; never import product code."""

from pathlib import Path
import ast
import builtins
import hashlib
import json
import symtable


ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
OLD = HERE / "contract-worker-v1.json"
OUT = HERE / "contract-worker-v2.json"
REVIEW = HERE / "contract-pregrant-root-review-v1.json"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def symbol_inventory(old: dict) -> tuple[list, dict]:
    """Inventory lexical roots, not runtime values or an absolute dispatch theorem."""
    inventory, anchors = [], {}
    for path, pin in old["preimage_pins"].items():
        raw = (ROOT / path).read_bytes()
        assert sha(raw) == pin["sha256"], path
        text = raw.decode("utf-8")
        tree = ast.parse(text)
        symbols = symtable.symtable(text, path, "exec")
        imports, top_functions, definitions, nodes = {}, {}, {}, {}
        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports[alias.asname or alias.name.split(".")[0]] = alias.name
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    imports[alias.asname or alias.name] = (node.module or "") + "." + alias.name
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                definitions[node.name] = node
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                top_functions[node.name] = node

        def visit_ast(items, prefix=""):
            for item in items:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = prefix + item.name
                    nodes[name] = item
                    visit_ast(item.body, name + ".")

        def visit_symbols(parent, prefix=""):
            for table in parent.get_children():
                name = prefix + table.get_name()
                yield name, table
                yield from visit_symbols(table, name + ".")

        visit_ast(tree.body)
        tables = dict(visit_symbols(symbols))
        selected = set()
        for name in old["ast_anchors"].get(path, {}):
            node = nodes[name]
            if isinstance(node, ast.ClassDef):
                if name == "Clock":
                    continue
                if name == "SystemClock":
                    selected.add("SystemClock.monotonic_ns")
                    continue
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if name == "PatternScrubber" and child.name == "register":
                            continue  # First native slice uses the original empty-extra scrubber.
                        selected.add(name + "." + child.name)
            else:
                selected.add(name)
        todo = list(selected)
        while todo:
            name = todo.pop()
            table = tables.get(name)
            if table is None:
                continue
            for symbol in table.get_symbols():
                other = symbol.get_name()
                if symbol.is_global() and symbol.is_referenced() and other in top_functions:
                    if other not in selected:
                        selected.add(other)
                        todo.append(other)
        for name in sorted(selected):
            node, table = nodes[name], tables.get(name)
            if table is None:
                continue
            globals_ = [s.get_name() for s in table.get_symbols() if s.is_global() and s.is_referenced()]
            roots = []
            for key in sorted(globals_):
                if key in imports:
                    kind, origin = "IMPORTED_BINDING", imports[key]
                elif key in definitions:
                    kind, origin = "SAME_OWNER_DEFINITION", path + ":" + key
                elif hasattr(builtins, key):
                    kind, origin = "BUILTIN_IF_NOT_SHADOWED", "original builtin; module-global absence required"
                else:
                    kind, origin = "SAME_OWNER_DATA_OR_ALIAS", path + "::globals[" + key + "]"
                roots.append({"name": key, "kind": kind, "origin": origin})
            chains = set()
            for sub in ast.walk(node):
                if not isinstance(sub, ast.Attribute):
                    continue
                parts, base = [sub.attr], sub.value
                while isinstance(base, ast.Attribute):
                    parts.append(base.attr)
                    base = base.value
                if isinstance(base, ast.Name) and base.id in globals_:
                    chains.add(base.id + "." + ".".join(reversed(parts)))
            anchor = {"line": node.lineno, "end_line": node.end_lineno,
                      "ast_sha256": sha(ast.dump(node, include_attributes=False).encode())}
            anchors.setdefault(path, {})[name] = anchor
            inventory.append({"path": path, "function": name, **anchor,
                              "referenced_roots": roots, "global_attribute_chains": sorted(chains),
                              "existing_free_cells": [s.get_name() for s in table.get_symbols() if s.is_free()],
                              "required_contract": "G2 before every next callback-free segment; imported function roots recursively anchored in their defining owner, not freshly captured from current graph."})
    return inventory, anchors


def policy_support() -> dict:
    """Read original scanner/precedent metadata without running any scanner."""
    selected = {
        "tests/architecture/rules/hygiene.py": ["scan_import_time_state", "_statement_findings", "_module_containers"],
        "tests/architecture/rules/clock.py": ["scan_host_clock"],
        "src/trader/risk/memory_store.py": ["_make_guard_operation_binding"],
        "src/trader_domain/market_source.py": ["_make_native_quality_operation_binding"],
    }
    support = {}
    for path, names in selected.items():
        raw = (ROOT / path).read_bytes()
        tree = ast.parse(raw.decode("utf-8"))
        nodes = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
        support[path] = {"sha256": sha(raw), "anchors": {
            name: {"line": nodes[name].lineno, "end_line": nodes[name].end_lineno,
                   "ast_sha256": sha(ast.dump(nodes[name], include_attributes=False).encode())}
            for name in names}}
    return support


def boundary(number, source, hold, roots, callback, effects, cleanup, oracle):
    return {"id": f"B{number:02}", "source_boundary": source, "protected_next_and_hold_point": hold,
            "defining_roots_and_storage": roots, "callback_boundary": callback,
            "sent_refund_fault_effect": effects, "cleanup_owner": cleanup, "meaningful_oracle": oracle}


BOUNDARIES = [
    boundary(1, "market_real_wiring.runtime -> clock_service.Bundle.__init__ -> market_source.__init__/bind",
             "Original private factory, Clock, actual transport/read/market/budget refs retained BEFORE external bind/construction callbacks; direct original handoff only.",
             "Defining immutable metadata, original constructor/class/raw storage, selected kind and optional-backend branch; current slot/type/hash is not birth.",
             "Generic construction/bind hooks cannot supply an authority table.",
             "Origin/preseed/storage failure refuses native availability before admission; generic legacy construction remains legal.",
             "Held original close action for resources actually created, outside locks.",
             "Original nonempty fetch+secondfetch; pre-constructor alias/data-descriptor and foreign-genuine binding attacks fired/donor0."),
    boundary(2, "market_client request operands -> ReadClient._request/_origin/_cap/_admit -> WeightBudget.admit",
             "Hold request/endpoint/query/error helpers and original budget at-reading operation before admission.",
             "Exact COIN-M endpoint/weight1/cap, settings/deadlines/budget storage and lane/window helpers; G2 globals and exception roots.",
             "No caller-supplied event timestamps, duplicate budget or admission; subsequent I/O starts a new checked segment.",
             "Pre-send refusal only; exactly one admission and GET. Preserve original ticket/refund ownership.",
             "No transport on initial refusal; original not-sent-only refund.",
             "Admission1/GET1, unchanged cap/weight/params; before-send donor0, actual no-send/refund facts."),
    boundary(3, "HTTPX _guarded -> _exchange -> _new_client, timeout/semaphore/client context enter",
             "Hold _exchange/_new_client/_send_on and EXCEPT/FINALLY actions BEFORE await.",
             "Application httpx2/asyncio aliases and original AsyncClient/Limits/Timeout attrs; actual slots/idle/in_flight/context/tracker raw storage.",
             "Semaphore/timeout/client context may yield; never reload self.child or application exception alias on resume.",
             "Original deadlines/semaphore order/cancellation and in_flight semantics.",
             "Actual client exit plus original idle/in_flight finalization even when current methods change.",
             "After gate/client enter replace _send_on or httpx2 alias: descriptor0/no native success; cancellation still fixes idle/in_flight."),
    boundary(4, "HTTPX _send_on await client.send and PhaseTracker trace callbacks",
             "Hold original _collect/response cleanup before send; trace callback closes over original phase operation.",
             "Timeout alias, tracker class/method/storage and helper globals, actual receiver; original exception/fault refs local before await.",
             "client.send and trace callback allow scheduled app-global/class/instance mutations.",
             "After dispatch actual tracker/conservative sent phase; no late RequestRefusedError/NOT_SENT or refund.",
             "Response.aclose plus fresh client exit retained before I/O.",
             "Real send hook donates collector/global/descriptor, attack1/donor0; charge and close once."),
    boundary(5, "HTTPX _collect each aiter_raw yield -> bounded body end",
             "Recheck/hold head/body/oversize/freeze/Clock/HttpResponse operations after EACH await, not just initial collector entry.",
             "ResponseHead/ascii_reason/check_response_head/oversize/check_body_length/HttpResponse/NS_PER_MS plus transitive G2 and builtin shadows.",
             "aiter_raw yields; pure original head/length segment must contain no unchecked Python hook.",
             "Original cap/head/length, frozen bytes BEFORE one existing end read reused elapsed and K_body.",
             "Response/client actions already held at B04.",
             "Last yield changes Clock time alias/check_body_length/HttpResponse; donor0, exact body/hash/endread1, no extra probe."),
    boundary(6, "STDLIB _run schedules _execute in executor -> worker entry",
             "Capture worker, child functions and fault/abort/finally actions before scheduling.",
             "asyncio, actual executor/slots/jobs/Job/holder storage, deadline and exception roots; _connection_for/_connect/_write/_read/_finish.",
             "Executor handoff/worker start is a boundary even when worker has no Python await.",
             "This actual Job only; cancellation stays cancellation; no aborted result attached to a later request.",
             "Fixed abort, actual Job-set discard and worker finish.",
             "Pre-worker _execute/abort donation0; actual lingering DNS worker never starts writing after abort."),
    boundary(7, "STDLIB _new_connection/_connect/getresponse -> response_class/begin/_read_status",
             "Original connection constructors plus private PER-CALL actual HTTPResponse class with fixed status callback before connection/getresponse.",
             "Application http/http.client chain, shared _WireResponse/interim/version roots; stock descriptors, actual connection/Job; no shared callback-class authority.",
             "connect/getresponse and stock begin callback happen before _collect; a check inside collector is too late.",
             "Original TLS/head/interim/version protocol and deadlines; no copied HTTP parser or fake response proxy.",
             "Hold actual response/socket close owner before creation; unknown ownership is conservative.",
             "At getresponse donate shared response callback/collector: donor0; original interim/version positives and malformed-head refusal."),
    boundary(8, "STDLIB _Job.begin_write/abort and _write last not-sent point",
             "Fixed original Job primitive over held raw descriptors/storage, Event/Lock before either entry.",
             "Actual phase/start/deadline/aborted/sock and original enum roots; no current Job method/descriptor.",
             "Under original write/abort lock ONLY original tiny state transition; no validation/scrub/log/socket callbacks.",
             "Successful begin_write fixes WRITE may-have-sent; pre-write aborted CONNECT may refund; after WRITE no fabricated refund.",
             "shutdown/fault/log outside lock using held actions.",
             "Genuine concurrent abort/write plus late donation; donor0, exact phase/refund, no donor execution under lock."),
    boundary(9, "STDLIB _receive/_collect/_remaining_s, each blocking read -> final body",
             "Hold remaining/head/body and same Clock operation before each I/O; recheck after blocking read.",
             "Actual connection/response/Job storage, global helper/READ_CHUNK_BYTES/constants, no mutable class/global dispatch on resume.",
             "getresponse/read1/settimeout can permit another thread mutation; next original action is separately guarded.",
             "Original deadline/chunk/cap/length; freeze then ONE original end read reused elapsed/K_body.",
             "Original response.close and worker _finish, never current donated cleanup.",
             "Final read donates helper/Clock/descriptor: donor0; incomplete/cap faults and exact endread count preserved."),
    boundary(10, "clock.py:SystemClock.monotonic_ns and every original transport/budget/page event",
             "Clock-owner fixed SAME host-monotonic operation closes over defining original primitive; it is NOT a raw callable exported into adapters.",
             "Original SystemClock type/method/code/defining globals, time module/raw primitive identity; same actual receiver through original composition.",
             "No yield/callback between checked segment and host read. Earlier body/budget/log callback may taint qualification.",
             "One read per original event, none for qualification. After alias failure original safe operation completes real418/429 effects but qualification stays invalid.",
             "No UTC, read_bracket, probe, source change, calibration, origin, Clock lifetime or deadline reset.",
             "Rebind clock.time to descriptor donor after await: donor0, same event count, no native result, known ban/throttle still applies."),
    boundary(11, "ReadClient return from _send BEFORE _interpret budget callbacks",
             "Original raw native snapshot of this actual response/body; interpreter/status/budget actions already held before await.",
             "Original HttpResponse class/Pydantic metadata/raw storage; no current model_copy/body getter; freeze body/K_body/status/headers first.",
             "Interpretation callbacks may mutate original donated response.body and namespaces.",
             "ONE GET/admit/interpret; hash SAME immutable body as decoder; missing observation refusal AFTER status effects.",
             "No HttpRequest.target/raw body/header/query saved in public carrier/repr/errors.",
             "Budget hook changes donated response.body: original decoder bytes hash-bound, missing K_body refusal preserves effects, no second send."),
    boundary(12, "ReadClient status/header/decode/classification and WeightBudget consequences",
             "Fixed original status/header/decoder/classifier/budget at-reading math and exception/error refs; next operation checked after each callback.",
             "Original status/outcome/HTTP constants, actual all-host budgets/storage/Clock, decoder/error helper aliases and SAME frozen response.",
             "record_response/record_throttle/on_clock_refused are explicit boundaries, not pure segments.",
             "Preserve known418/429 bans/headers/charges before withholding favourable native data. No late NOT_SENT/refund/secondGET.",
             "Held actual owner/fault actions; cancellation and first fault remain original.",
             "Late helper/Clock donation0 plus real next ordinary request denied by budget; sent charge and first-fault truth remain."),
    boundary(13, "Original history known_wire_projection and DTO construction",
             "Hold original parser/required/decimal/integer/text and actual immutable DTO constructors/post_init/helpers before parse segment.",
             "Parser aliases plus exact FundingHistoryRequest/Row/Page/Observation class/validator namespaces and transitive application globals; L0 DTO is not a capability.",
             "Unknown values ignored unevaluated; native keys checked first; any Python constructor/helper callback ends claimed pure segment.",
             "Rows/order/duplicates/signedDecimal/opaque rateType/settlement UTC remain original facts, no current/predicted reduction.",
             "Fixed no-raw diagnostics; no retained decoded/response/request secrets.",
             "After interpreter donate parser helper/DTO constructor: donor0; original nonempty duplicates/opaque optionals retained."),
    boundary(14, "MarketClient accepted parse -> K_page -> final native return",
             "One same Clock owner operation after parse; original Observation constructor and final receiver/namespace check.",
             "Actual request/page/bodySHA from SAME fetch, source Clock receiver, original result/error/endpoint/prepared binding metadata.",
             "DTO/parser may execute accepted validation; recheck before K_page and final data return.",
             "K_body<=K_page only after original SAME Clock lineage. No UTC/freshness/current/FundingSample/risk/source-family permission.",
             "Original transport lifetime action held off publication locks.",
             "Post-await clock/parser/result alias donation0/unavailable; foreign genuine DTO/request/body cannot replace this fetch."),
    boundary(15, "Fault mapping/log/scrub/response cleanup after any async/I/O callback",
             "EXCEPT types and FINALLY/fault/scrub/close actions held before callback, not reloaded from changed globals on error.",
             "Original application fault/classifier/logger aliases, pattern scrubber fields/regex with empty extra, actual response/client/Job refs.",
             "Trusted library closes and existing host log handlers may run; next protected action rechecked after return. Logs never prove provenance.",
             "Original first fault/cancellation and no-raw errors; cleanup cannot authorize data, trigger retry or fabricate unsent.",
             "Owned original actions outside Job lock/risk CAS; no metadata/donor scan under lock.",
             "Fault/log/close hook donation0 for protected next calls; first-fault/no-raw/idle/job/close-count oracles retained."),
    boundary(16, "Original admin acquisition entry final result; no financial publication",
             "Fixed original entry, current source/invocation/request binding before return; no externally accepted Page/Observation/table as proof.",
             "Actual source/Bundle/transport/read/market/budget/Clock identities/raw state and defining metadata; alive/current owner.",
             "No callback between final check and detached historical result. Subsequent caller owns supplied facts only.",
             "No SourceOps/NQ/funding source-family/Root CAS or current/predicted FundingSample fields; old generic APIs unqualified.",
             "Original outer aclose lifetime; no takeover/retry or global latest-result store.",
             "Genuine original nonempty+second acquisition and unbound/foreign/stale/closed/late-rebound negatives, donors0."),
]


def main() -> None:
    assert not OUT.exists()
    oldraw = OLD.read_bytes()
    old = json.loads(oldraw)
    assert sha(oldraw) == "f5f32290b9f250e9a8badfac25a210565c100ce46fbbd613184e2bf5758debc5"
    assert sha(REVIEW.read_bytes()) == "e43fdfe7192718ceffc7c1a4d90513439247701d4ac57498aef6a1fcb3c55b92"
    inventory, anchors = symbol_inventory(old)
    clock = {
        "proposed_choice": "Inside clock.py ONLY a private immutable metadata/reader closure holds the SAME original time.monotonic_ns operation. Public SystemClock/default Clock APIs stay unchanged; raw host primitive never escapes the clock owner. Native route calls that fixed owner operation, not the held old function with live globals reload.",
        "why": "Held old SystemClock function reloads globals[time]. Refusing to read after complete418/429 can suppress real budget effects. Exporting a held raw primitive into adapters would create an unlawful Clock alias. Fixed same-operation owner-private dispatch is proposed to avoid both.",
        "read_count": "No reads at metadata creation/bind/qualification. Existing start/remaining/budget events each keep one original read; collector end ONE read reused elapsed/K_body; K_page ONE after accepted parse. No UTC/bracket/calibration/probe/deadline renewal.",
        "invalid_metadata": "A late app alias/class/storage mismatch permanently withholds qualification for this call. Fixed original event read may still service required real status/budget/cleanup consequences, without donor calls, a replacement source, retry, false NOT_SENT or fabricated refund.",
        "root_review_required": "Proposed source form only, no grant/scannerPASS. If root declines same-operation private Clock owner form, original-function-only checks do not justify both no-donor and complete real penalty preservation; native slice remains blocked.",
    }
    g2 = {
        "functions": "Hold identity/code/defaults/kwdefaults shape/defining globals identity and every referenced root at original defining birth; imported helper functions recursively require their defining globals/free cells, not a fresh request-time current alias.",
        "builtins": "For original LOAD_GLOBAL builtin require module-global shadow absence plus original trusted function builtins mapping. Merely holding len/type while the original body still reloads a donated module shadow is insufficient.",
        "module_chains": "Check original application module binding and raw original module namespaces/attributes before segment; clock.time is expressly inside scope. Never getattr a donor to test whether it is original. Route to same-operation source-owned fixed closure where necessary.",
        "closures": "Every NEW native function lists exact local cells. Capture next callable, EXCEPT types and FINALLY actions BEFORE yield; a closure still reading current self.child or a mutable permission table is not closed.",
        "checks": "Checker itself uses held intrinsic references/C descriptors. Exact original dict/storage, bounded namespace cardinality with only named literal metadata additions, exact native-string keys BEFORE lookup; no donor hash/eq/iter/getattr/descriptor and no validation callback under Job lock/CAS.",
        "segments": "Every await/blocking-I/O/decoder/model/log/scrub/budget callback ends the segment. Check immediately before the next protected original synchronous part. No promise against arbitrary concurrent code/cell/interpreter rewriting between instructions.",
        "unknown": "Any unanchored imported helper/DTO validator application root blocks closure; do not relabel it trusted-library/pure or silently expand20. Request exact root owner scope if a new defining-source edit is genuinely necessary.",
    }
    forms = [
        {"id": "M1", "source_form": "Assigned immutable tuple/metadata-factory-returned closure after original definitions before external callbacks; function-local captured code/types/C descriptors/raw namespace refs. No bare module bindercall, mutable global container, global statement, module cache/registry/latest-result or caller table.", "precedent": "Original memory_store and domain.market_source assigned metadata factories. This per-owner design does NOT add their mutable once-cell registry."},
        {"id": "M2", "source_form": "Pure defining metadata factory executes no I/O/Clock read/model registration/global mutation or callbacks. Hold once at canonical source initialization, not first request. Imported function roots need original defining owner anchors.", "birth_limit": "Trusted canonical package initialization remains premise; loader/sys.modules/import machinery rewriting before canonical source executes and arbitrary code/cell/trusted CPython/locked-library rewriting are outside claim. Ordinary app globals/class/instance/alias donation AFTER defining birth remains INSIDE cutset."},
        {"id": "M3", "source_form": "Each original factory makes private immutable callable metadata/context over ACTUAL owner storage, passed directly factory->wiring->Bundle->Source before callbacks. No ambient ContextVar, source token, DTO authority, arbitrary callable input or copied business receiver."},
        {"id": "M4", "source_form": "All host primitive identity capture and same original operation stay inside approved clock.py. Adapters receive typed owner operation only; no host reader alias outside clock module, no scanner-resolution evasion/exemption or eligibility probe."},
        {"id": "M5", "source_form": "Read/validate exact raw original storage using held CPython FunctionType/ModuleType/class/slot/dict primitives and finite cardinalities. Every new closure/root named. Original HYG/import/CLK/docs/strict checks mandatory; passing scanner alone does not prove absence of registry disguise."},
    ]
    payload = {
        "schema": "r11.native_funding.provenance_cutset.source_contract.v2",
        "status": "REFINED_READ_ONLY_DESIGN_NCR_G01_C02_NOT_IMPLEMENTATION_OR_NATIVE_CLEARANCE",
        "author": "worker_failure_review / SAME R11 /01a16039",
        "immutable_v1": {"path": OLD.relative_to(ROOT).as_posix(), "sha256": sha(oldraw)},
        "root_pregrant_review": {"path": REVIEW.relative_to(ROOT).as_posix(), "sha256": sha(REVIEW.read_bytes()), "implementation_grant": False},
        "epoch": "After parent a81f checkpoint/focus167+union3387. Actual982/SAME2/983/currentwhole frozen; original15 still raw-exact at source read. Historical v1 epoch remains unchanged; this report accepts no current whole.",
        "findings_closed_in_design_only": {"NCR-G01": "Accepted; G2+B10 cover mutable application clock.time and primitive chain; original function identity alone insufficient.", "NCR-C02": "Accepted; B01..B16 include source, hold point/roots/callback/sent-refund/fault/cleanup/oracle; M1..M5 concrete prospective source forms, not executable closure proof."},
        "G2_per_segment_roots": g2,
        "Clock_owner_choice_requires_root_review": clock,
        "finite_boundary_table": BOUNDARIES,
        "HYG_CLK_source_forms": forms,
        "unchanged_proposed_scope_not_grant": {"production": old["exact_proposed_production_scope"], "new_tests": old["new_test_scope"], "counts": old["scope_counts"], "limits": "20 is conservative proposed bound, not theorem/minimum/grant. Any extra owner/helper/path or old-test edit needs exact root review. No reverse admin imports, capability registry, protocol/permission flag or broad exemption.", "old_AST": "Unaffected public/default bodies/asserts exact. Shared optional-native-context refactors are explicit inverse-proof exceptions, never falsely all-old-methods-ASTexact. Preserve original budgets/protocol/phase/cancellation/caps/serialization/repr semantics."},
        "specific_new_oracles_without_execution": [
            {"id": "G01A", "attack": "Last actual body yield rebinds trader_domain.clock.time to a data-descriptor donor", "oracle": "Attack reached/donor0, original event-read count, no bracket/UTC/probe, no favourable native result, body/hash binding intact where available."},
            {"id": "G01B", "attack": "Clock alias donation after complete real418/429 or actual record_response", "oracle": "Donor0 plus real next ordinary request sees original ban/throttle; same existing read event, charged ticket, no false NOT_SENT/refund or secondGET."},
            {"id": "G02", "attack": "Each named helper/global/builtin shadow/namespace key/descriptor late boundary with genuine original factory positive prerequisite", "oracle": "Stage reached/donor0/no foreign hash/eq/iter/getattr, correct first-fault/cancellation/close/phase oracles; never an early-refusal-only green matrix."},
            {"id": "C02", "attack": "Actual nonempty loopback and second acquisition, real fault/cancellation cases", "oracle": "ONE GET/admission/interpret, same decoder/bodySHA, exact original start/end/page event order/count, no suppliedDTO/native authority donation."},
        ],
        "preimage_pins15_reused_raw_exact": old["preimage_pins"],
        "old_anchors76_retained": old["ast_anchors"],
        "protected_function_symbol_inventory": inventory,
        "inventory_counts": {"functions": len(inventory), "raw_source_paths": len(old["preimage_pins"]), "referenced_root_bindings": sum(len(i["referenced_roots"]) for i in inventory)},
        "inventory_method": "Local ast.parse/symtable only; selected original76 anchors expanded into class methods and directly referenced same-owner helper functions. Lexical roots are not runtime values or a proof all dynamic member dispatch is safe. Future NEW closures/constructor/helper transitive roots still require source closure review.",
        "additional_AST_anchors": anchors,
        "read_only_policy_precedent_support": policy_support(),
        "external_dependency_limit": "Accepted pure domain.funding_history DTOs, parsing/encoding/fault/TLS/locked-library owners remain read-only. Used original constructors/validators and transitive application globals must be anchored/checkable; imported application globals get NO blanket exemption. If defining-source edits beyond20 become necessary, root must decide before expansion.",
        "open_before_candidate": [
            "Root+differentpeer review exact B10/M1..M5 Clock operation/metadata/source forms; no implementation grant in this report.",
            "Candidate enumerates all NEW closure/default/global/EXCEPT/FINALLY roots and original storage/cardinalities; unknown claimed pure segment blocks source closure.",
            "Original HYG/CLK/import/docs/strict and inverse AST/assert proofs are future checks, not designPASS.",
            "Fresh real positive/late-boundary causal/fault/cancellation controls only after separate source/static and runtime releases.",
            "KCF01 actual remains unresolved. Facts9/union3387 do not donate native Clock lineage, UTC/currentness, prediction, FundingSample/B2/source-family/RootCAS/risk/polling/financial authority.",
        ],
        "preserved_preparation_stop": "First long inline writer command was rejected by Windows CreateProcess206 BEFORE process creation; no source/import/runtime or draft output ran. This short-file writer preserves that stop, not a product/static failure.",
        "performed": "Read-only local source/AST/symtable/hash and writing this cache design plus its metadata-only author helper. No product import/compile/collect/runtime/network/API/git/ref/sync/actual/HF/SAME2/memory/manifest/router/account/model changes.",
        "author_helper_sha256": sha(Path(__file__).read_bytes()),
    }
    OUT.write_bytes((json.dumps(payload, indent=2, ensure_ascii=True) + "\n").encode())
    print(json.dumps({"path": OUT.relative_to(ROOT).as_posix(), "sha256": sha(OUT.read_bytes()),
                      "bytes": OUT.stat().st_size, "inventory": payload["inventory_counts"],
                      "boundary_count": len(BOUNDARIES), "old_v1_unchanged_sha256": sha(OLD.read_bytes())}))


if __name__ == "__main__":
    main()
