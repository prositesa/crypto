"""Bounded AB/BA real17.2 parser/Assembler observation overhead, without sockets."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import statistics
import sys
import time
import types

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
SOURCE_PIN = "1879524f441f9e323f61a8b791be750a81bd73d82b9caab42419f736639d878d"
MODEL_PIN = "58129235a99efbdd6dffe00ffba65e6693828812b1757bce51906d7d1f305855"


def load_bytes(raw: bytes, name: str, filename: str, expected: str):
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("paired-model input hash mismatch: " + name)
    mod = types.ModuleType(name)
    mod.__file__ = filename
    sys.modules[name] = mod
    exec(compile(raw, filename, "exec"), mod.__dict__)
    return mod


async def paired(model, api, xv, options, texts):
    records = []
    for chunk in model.CHUNK_SIZES:
        for trial, order in enumerate((("base", "observed"), ("observed", "base"))):
            for kind in order:
                obs = xv.BinanceObservations()
                variant = dict(api)
                if kind == "observed":
                    variant["ClientConnection"] = xv.observed_binance_connection(obs)
                result = await model.case(variant, options, texts, chunk, 1)
                if kind == "observed":
                    diagnostic = obs.take()
                    expected = result["trials"][0]
                    if not diagnostic["valid"] or diagnostic["callback"]["calls"] != expected["callbacks"]:
                        raise AssertionError("observed callback count/validity differs")
                    if diagnostic["callback"]["bytes_sum"] != result["wire_bytes"]:
                        raise AssertionError("observed callback byte count differs")
                    result["observation"] = diagnostic
                records.append({"chunk_bytes": chunk, "trial": trial, "order": list(order), "kind": kind, "result": result})
    summary = []
    for chunk in model.CHUNK_SIZES:
        by = {kind: [r for r in records if r["chunk_bytes"] == chunk and r["kind"] == kind] for kind in ("base", "observed")}
        cpus = {kind: statistics.mean(r["result"]["trials"][0]["cpu_s"] for r in rows) for kind, rows in by.items()}
        summary.append({"chunk_bytes": chunk, "mean_trial_cpu_s": cpus,
                        "mean_cpu_difference_s": cpus["observed"] - cpus["base"],
                        "observed_over_base_cpu_ratio": cpus["observed"] / cpus["base"]})
    return {"runs": records, "summary": summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", choices=("local", "router"), default="local")
    args = parser.parse_args()
    model_raw = globals().get("EMBEDDED_MODEL") if args.layout == "router" else (HERE.parent / "websockets_callback_model.py").read_bytes()
    candidate_raw = globals().get("EMBEDDED_CANDIDATE") if args.layout == "router" else (HERE / "xv_tops.py").read_bytes()
    if not isinstance(model_raw, bytes) or not isinstance(candidate_raw, bytes):
        raise ValueError("native stdin requires literal reviewed embedded source bytes")
    model = load_bytes(model_raw, "callback_model_overhead", "<pinned callback model>", MODEL_PIN)
    sys.addaudithook(model.deny_mutation)
    api = model.load_package()
    xv = load_bytes(candidate_raw, "observed_xv_overhead", "<pinned shadow xv>", SOURCE_PIN)
    xv.log.disabled = True
    root = Path("/data/recorder") if args.layout == "router" else Path.cwd() / ".cache/recorder"
    actual = model.read_pinned(root / "xv_tops.py", model.SOURCE_SHA)
    bundle = model.read_pinned(root / "xv_replay_frames.json", model.FRAME_SHA)
    options = model.source_options(actual)
    texts = model.captured_texts(bundle)
    start = time.time_ns()
    result = asyncio.run(paired(model, api, xv, options, texts))
    result.update({"schema": "binance-observer-paired-callback-model-v1", "started_rt_ns": start,
                   "finished_rt_ns": time.time_ns(), "python": sys.version, "machine": platform.machine(),
                   "candidate_source_sha256": SOURCE_PIN, "baseline_runtime_source_sha256": model.SOURCE_SHA,
                   "callback_model_sha256": MODEL_PIN, "frame_bundle_sha256": model.FRAME_SHA,
                   "loaded_websockets_modules": model.loaded_modules(),
                   "scope": "Two paired AB/BA trials per four modelled4/16/64/256KiB chunks; genuine13781frames per run, original base17.2 callback versus observed delegate. No live socket/network/TLS/file writes.",
                   "limitations": ["Chunk sizes are modeled; no actual live callback distribution or causal attribution.",
                                   "Measurement harness timer/recv overhead is shared by both arms; two pairs are not a statistical overhead guarantee.",
                                   "The model exercises observation callback counters, not the extra receivedtops/flusher/lag JSON costs.",
                                   "Nativepaced and live validation remain required, with original .7core/20ms thresholds."]})
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
