"""SHADOW whole-pipeline control; never a live recorder or a transport benchmark.

The accepted replay function is imported by exact hash and adapted at six explicit
AST sites. Its feed/decode/semantic audit, pacing, tasks, DayFile and acceptance
predicates are reused. All output is an owned temporary directory. Each invocation
selects one exact source and one arm; no source copy, network or live lock is used.
"""
from __future__ import annotations

import argparse
import ast
import asyncio
from collections import Counter
import copy
import hashlib
import importlib.util
import inspect
import json
import math
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
REPLAY_PATH = ROOT / ".cache/recorder/xv_replay.py"
REPLAY_SHA = "500c869ff85cc09b2b12a67e298313e22831fbeef09c7c7f338409c6a089c634"
MODEL_SHA = "58129235a99efbdd6dffe00ffba65e6693828812b1757bce51906d7d1f305855"
SOURCE_SHAS = {
    "baseline": "11fcb86edca074988715b1220c178aac3abe9f1ad88d878cbeb4aa7d50a5001a",
    "observed": "1879524f441f9e323f61a8b791be750a81bd73d82b9caab42419f736639d878d",
}


def load_pinned(path: Path, expected: str, name: str):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("reviewed input SHA256 differs: " + str(path))
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError("cannot load reviewed input: " + str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_inputs(arm: str, source: Path, frames: Path):
    model = load_pinned(HERE.parent / "websockets_callback_model.py", MODEL_SHA, "whole_path_ws_model")
    api = model.load_package()  # the exact52 reviewed real17.2 module variants
    base = load_pinned(REPLAY_PATH, REPLAY_SHA, "whole_path_accepted_replay")
    xv = load_pinned(source, SOURCE_SHAS[arm], "whole_path_production_" + arm)
    if xv.websockets.__version__ != "17.2":
        raise ValueError("requires real reviewed websockets17.2")
    return base, xv, base.load_bundle(frames), api


def storage_facts(path: Path) -> dict:
    """Read filesystem facts, including unknowns, without testing writes."""
    facts = {"path": str(path), "statvfs_ok": False, "mountinfo": None}
    try:
        facts["device"] = path.stat().st_dev
        value = os.statvfs(path)
        facts.update(statvfs_ok=True, total_bytes=value.f_blocks * value.f_frsize,
                     available_bytes=value.f_bavail * value.f_frsize)
    except (OSError, AttributeError) as exc:
        facts["statvfs_error"] = type(exc).__name__ + ": " + str(exc)
    try:
        with open("/proc/self/mountinfo", "r", encoding="utf-8") as handle:
            raw = handle.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError("mountinfo exceeds bounded read")
        resolved = str(path.resolve())
        matches = []
        for line in raw.splitlines():
            left, right = line.split(" - ", 1)
            fields, fs = left.split(), right.split()
            mount = fields[4].replace("\\040", " ").replace("\\134", "\\")
            if resolved == mount or resolved.startswith(mount.rstrip("/") + "/"):
                matches.append((len(mount), {"mount": mount, "filesystem": fs[0],
                                             "mount_options": fields[5], "super_options": fs[2]}))
        if matches:
            facts["mountinfo"] = max(matches, key=lambda item: item[0])[1]
    except (OSError, ValueError, IndexError) as exc:
        facts["mountinfo_error"] = type(exc).__name__ + ": " + str(exc)
    return facts


class ReplayContext:
    def __init__(self, base, xv, bundle: dict, arm: str, duration: float, observations=None):
        self.base, self.xv, self.arm = base, xv, arm
        self.observations = (xv.BinanceObservations() if observations is None else observations) if arm == "observed" else None
        self.sink_base = xv.ObservedBinanceSink if arm == "observed" else xv.Sink
        self.sink_options = {"observations": self.observations} if self.observations is not None else {}
        self.real_connect = xv.websockets.connect
        self.symbols = sorted(row["binance"] for row in xv.NAME_TABLE.values())
        self.expected_url = xv.BinanceFeed(self.symbols).url
        self.connect_checks = []
        self.top_digest = hashlib.sha256()
        self.top_counts = Counter()
        self.terminal = None
        self.terminal_top_calls = None
        self.storage = None
        self.guard_state = None
        frames = [json.loads(row["raw"]) for row in bundle["venues"]["binance"]["frames"]]
        count = math.ceil(3000 * duration)
        cycles, tail = divmod(count, len(frames))
        whole = Counter(base.expected_symbol("binance", row) for row in frames)
        remainder = Counter(base.expected_symbol("binance", row) for row in frames[:tail])
        self.expected_tops = {symbol: whole[symbol] * cycles + remainder[symbol] for symbol in self.symbols}

    def connector(self, wire):
        def checked(url, **options):
            expected = dict(self.xv.WS_OPTIONS)
            cls = options.get("create_connection")
            if self.observations is not None:
                from websockets.asyncio.client import ClientConnection
                if not isinstance(cls, type) or not issubclass(cls, ClientConnection):
                    raise ValueError("missing supported observed create_connection subclass")
                expected["create_connection"] = cls
            if url != self.expected_url or options != expected:
                raise ValueError("production URL/options changed in replay")
            # Public constructor/factory only: no handshake, await, socket or callback.
            factory = self.real_connect(url, **options)
            connection = factory.factory(factory.ws_uri)
            if cls is not None and not isinstance(connection, cls):
                raise ValueError("real17.2 constructor ignored create_connection")
            if (connection.protocol.max_message_size != self.xv.WS_OPTIONS["max_size"]
                    or connection.protocol.available_extensions is not None
                    or connection.max_queue_high != 16
                    or (connection.ping_interval, connection.ping_timeout, connection.close_timeout)
                    != (20, 20, 5)):
                raise ValueError("real17.2 options disagree with production")
            self.connect_checks.append({"url_matches": True, "options_match": True,
                                        "real_factory_constructed": True,
                                        "observed_factory": cls is not None,
                                        "max_queue_high": connection.max_queue_high})
            return wire
        return checked

    def top_event(self, venue, symbol, state, exchange_ts):
        # An independent audit, identical in both arms; never a reconstructed feed.
        self.top_counts[symbol] += 1
        self.top_digest.update(json.dumps((venue, symbol, state, exchange_ts), separators=(",", ":")).encode())
        self.top_digest.update(b"\n")

    def capture_terminal(self, sink, guard, files):
        # Called after task join, Sink.close and executor join, BEFORE accepted CPU snapshot.
        self.terminal = self.xv._observation_snapshot(self.observations) if self.observations is not None else None
        self.terminal_top_calls = dict(sink.top_calls)
        self.guard_state = {"paused": guard.paused, "paused_from_ms": guard.paused_from,
                            "checked": guard.checked, "first": guard.first}
        self.storage = {"temporary_output": storage_facts(files.folder),
                        "reserve_guard_target": storage_facts(guard.path_of())}

    def extend(self, result, audit, wire):
        result.update(arm=self.arm, accepted_replay_sha256=REPLAY_SHA,
                      semantic_top_sha256=self.top_digest.hexdigest(),
                      audited_top_calls=dict(self.top_counts), expected_top_calls=self.expected_tops,
                      terminal_top_calls=self.terminal_top_calls,
                      terminal_partial_window=self.terminal,
                      connection_option_checks=self.connect_checks,
                      transport_observer_exercised=False,
                      reserve_guard_state=self.guard_state, storage_facts=self.storage,
                      semantic_audit_overhead="Both arms hash each unchanged Sink.top input; this audit overhead is included in CPU/loop measurement.",
                      model_scope="direct-message real production whole pipeline; callback/framing/TLS/network remain unexercised")
        result["missing_symbols"] = sorted(set(self.symbols) - set(result["recorded_symbols"]))
        result["observation_windows"] = [row["diag_v1"] for row in result["lag_rows"] if "diag_v1" in row]
        if self.observations is not None:
            windows = result["observation_windows"] + [self.terminal]
            result["receivedtops_totals"] = {s: sum(w.get("receivedtops", {}).get(s, 0) for w in windows if isinstance(w, dict)) for s in self.symbols}
        else:
            result["receivedtops_totals"] = None

    def assess(self, result):
        problems = self.base.assess(result)  # original 3000/120/.7/20/120.05 checks unchanged
        if not result.get("lag_terminal_sample_after_delivery"):
            problems.append("independent terminal lag tail was omitted")
        if len(result.get("connection_option_checks", [])) != 1:
            problems.append("connection option/factory checks were not exactly once")
        if result.get("decoded_frames") != result["frames_required"]:
            problems.append("not every required raw frame was decoded")
        if set(result.get("recorded_symbols", [])) != set(self.symbols):
            problems.append("actual DayFile readback did not publish exactly all13 expected symbols")
        if result.get("audited_top_calls") != result.get("terminal_top_calls"):
            problems.append("independent top audit differs from production AuditedSink")
        if any(result.get("audited_top_calls", {}).get(s, 0) != n for s, n in self.expected_tops.items()):
            problems.append("semantic top counts differ from genuine expected book frames")
        guard = result.get("reserve_guard_state") or {}
        storage = result.get("storage_facts") or {}
        if guard.get("paused") or not storage.get("reserve_guard_target", {}).get("statvfs_ok"):
            problems.append("real reserve guard was paused or filesystem observation is unknown")
        if self.observations is not None:
            windows = result.get("observation_windows", []) + [result.get("terminal_partial_window")]
            if len(result.get("observation_windows", [])) != len(result.get("lag_rows", [])):
                problems.append("a production lag row lacks observer diagnostics")
            if any(not isinstance(w, dict) or not w.get("valid") or w.get("diag_errors") != 0
                   or w.get("unexpected_top_symbol_calls") != 0 for w in windows):
                problems.append("observer fault or unknown symbol in a persisted/terminal window")
            recomputed = {s: sum(w.get("receivedtops", {}).get(s, 0) for w in windows if isinstance(w, dict)) for s in self.symbols}
            if (result.get("receivedtops_totals") != recomputed
                    or recomputed != {s: result.get("audited_top_calls", {}).get(s, 0) for s in self.symbols}):
                problems.append("persisted plus terminal receivedtops do not equal independent top counts")
            if any(w.get("callback", {}).get("calls", 0) != 0 for w in windows if isinstance(w, dict)):
                problems.append("direct-message replay unexpectedly claimed transport callbacks")
            if any(w.get("flusher", {}).get("errors", 0) != 0 for w in windows if isinstance(w, dict)):
                problems.append("a production flusher call raised an exception")
            if not sum(w.get("flusher", {}).get("calls", 0) for w in windows if isinstance(w, dict)):
                problems.append("actual observed flusher was not exercised")
            if all(isinstance(w, dict) for w in windows):
                if [w.get("window_index") for w in windows] != list(range(len(windows))):
                    problems.append("observer windows were omitted, duplicated or reordered")
                if not windows[0].get("first_window_includes_initialization_prefix"):
                    problems.append("observer initialization prefix was omitted")
                if any(left.get("window_end_mono_ns") != right.get("window_start_mono_ns")
                       for left, right in zip(windows, windows[1:])):
                    problems.append("observer window boundary continuity failed")
        return problems


def adapted_replay(base, context):
    """Reuse the pinned function; reject a baseline that doesn't match exact hook sites."""
    tree = ast.parse(inspect.getsource(base.replay))
    changes = Counter()

    class Adapt(ast.NodeTransformer):
        def visit_ClassDef(self, node):
            if node.name == "AuditedSink":
                assert ast.unparse(node.bases[0]) == "xv.Sink"
                node.bases[0] = ast.parse("_context.sink_base", mode="eval").body
                for method in node.body:
                    if isinstance(method, ast.FunctionDef) and method.name == "top":
                        method.body.insert(0, ast.parse("_context.top_event(own_venue, symbol, state, exchange_ts)").body[0])
                        changes["top_audit"] += 1
                changes["sink_base"] += 1
            return self.generic_visit(node)

        def visit_Assign(self, node):
            self.generic_visit(node)
            target = ast.unparse(node.targets[0])
            if target == "xv.websockets.connect" and isinstance(node.value, ast.Lambda):
                node.value = ast.parse("_context.connector(wire)", mode="eval").body
                changes["connect"] += 1
            elif target == "sink" and isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "AuditedSink":
                node.value.keywords.append(ast.keyword(arg=None, value=ast.parse("_context.sink_options", mode="eval").body))
                changes["sink_options"] += 1
            elif target == "result" and isinstance(node.value, ast.Dict):
                changes["extend"] += 1
                return [node, ast.parse("_context.extend(result, audit, wire)").body[0]]
            return node

        def visit_Expr(self, node):
            self.generic_visit(node)
            if ast.unparse(node) == "await asyncio.get_running_loop().shutdown_default_executor()":
                changes["terminal"] += 1
                return [node, ast.parse("_context.capture_terminal(sink, guard, files)").body[0]]
            return node

    tree = Adapt().visit(tree)
    if changes != Counter(dict.fromkeys(("sink_base", "top_audit", "connect", "sink_options", "extend", "terminal"), 1)):
        raise ValueError("accepted replay hook sites differ: " + str(changes))
    namespace = dict(vars(base), _context=context, assess=context.assess, SOURCE_SHA256=SOURCE_SHAS[context.arm])
    exec(compile(ast.fix_missing_locations(tree), str(REPLAY_PATH) + "::observability_hooks", "exec"), namespace)
    function = namespace["replay"]
    function.adapted_ast = tree  # inspect source semantics, without Python3.14 implicit line-number constants
    return function


async def replay(base, xv, bundle, arm, duration, *, guard_root=None, observations=None):
    if arm not in SOURCE_SHAS or not math.isfinite(duration) or not 0 < duration <= 120:
        raise ValueError("one known arm, finite seconds in (0,120] required")
    context = ReplayContext(base, xv, bundle, arm, duration, observations)
    old_root = xv.ROOT
    if guard_root is not None:
        xv.ROOT = Path(guard_root)
    try:
        cpu_start = xv.cpu_seconds()
        result = await adapted_replay(base, context)(xv, bundle, "binance", duration)
        result["accepted_inner_cpu_s"] = result["cpu_s"]
        result["accepted_inner_cpu_cores"] = result["cpu_cores"]
        # Conservative boundary: the old inner sample excludes readback and temporary
        # directory deletion. Include them and the terminal audit for both arms.
        result["cpu_s"] = round(max(result["cpu_s"], xv.cpu_seconds() - cpu_start), 6)
        result["cpu_cores"] = round(result["cpu_s"] / result["elapsed_s"], 6)
        result["cpu_measurement_scope"] = "outer replay including adaptation, task/force-sync/executor join, terminal observer/storage audit, JSON readback and temporary-directory cleanup; source/package/bundle loading excluded"
        result["problems"] = context.assess(result)
        result["pipeline_pass"] = not result["problems"]
        return result
    finally:
        xv.ROOT = old_root


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=SOURCE_SHAS, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--frames", type=Path, default=ROOT / ".cache/recorder/xv_replay_frames.json")
    parser.add_argument("--seconds", type=float, default=120)
    parser.add_argument("--guard-root", type=Path, help="read-only filesystem observation override; always reported")
    args = parser.parse_args(argv)
    if not math.isfinite(args.seconds) or not 0 < args.seconds <= 120:
        parser.error("seconds must be finite in (0,120]")
    base, xv, bundle, api = load_inputs(args.arm, args.source, args.frames)
    sys.addaudithook(base.deny_network)
    result = asyncio.run(replay(base, xv, bundle, args.arm, args.seconds, guard_root=args.guard_root))
    result["real_ws_module_variants"] = api["validated_sources"]
    result["short_control_only"] = args.seconds != 120
    print(json.dumps(result, separators=(",", ":")))
    return 0 if result["pipeline_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
