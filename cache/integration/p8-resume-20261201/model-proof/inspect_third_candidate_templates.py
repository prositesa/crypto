"""Read verified local GGUF metadata and trace two text-only template inputs.

Run with Python 3.14 and the offline model cache directory as the argument.
Output is JSON. This reads vendor data and does not load any model or interpreter
for Jinja, Go templates, Ollama or the trading application.
"""

import ast
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import sys


MODEL_MANIFESTS = {
    "qwen3.5-2b-q4_K_M": "1e2d21a4f03ab9e4a9c1976a4b7e88f21de61d65f2c5485d8fde8942be73f1e7",
    "llama3.2-3b": "a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72",
    "deepseek-v4-pro-qwen3.5-4b-q4_k_m": "97774855e4614551cafba03a44076b4982f17a0eaa1da866e944597bfb62d331",
}
THIRD = "deepseek-v4-pro-qwen3.5-4b-q4_k_m"
EMBEDDED_SHA = "02d01fc2955dfad64d469780ae92245461a06f467dde7d3d157f823eda681abc"
GO_SHA = "f40af5231eaf9930131fc0c9247322211dac401cf3ae2f5232b958a3bf79c5a8"
PREFIX_LIMIT = 16 * 1024**2
SCALAR_SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def gguf_directory(path):
    with path.open("rb") as stream:
        prefix = stream.read(PREFIX_LIMIT)
    data = io.BytesIO(prefix)

    def read(n):
        require(0 <= n <= len(prefix) - data.tell(), "GGUF directory outside metadata window")
        return data.read(n)

    def u32():
        return struct.unpack("<I", read(4))[0]

    def u64():
        return struct.unpack("<Q", read(8))[0]

    def string():
        return read(u64())

    def skip(n):
        require(0 <= n <= len(prefix) - data.tell(), "Metadata exceeds bounded prefix")
        data.seek(n, 1)

    def skip_value(kind):
        if kind in SCALAR_SIZES:
            skip(SCALAR_SIZES[kind])
        elif kind == 8:
            skip(u64())
        elif kind == 9:
            element, count = u32(), u64()
            require(count <= 2_000_000, "Array exceeds inspected provenance contract")
            if element in SCALAR_SIZES:
                skip(count * SCALAR_SIZES[element])
            else:
                require(element == 8, "Unsupported metadata array element")
                for _ in range(count):
                    skip(u64())
        else:
            raise ValueError("Unknown GGUF metadata type")

    magic, version, tensors, entries = struct.unpack("<4sIQQ", read(24))
    require(magic == b"GGUF" and version == 3, "Expected GGUF version 3")
    require(0 < tensors <= 4096 and 0 < entries <= 512, "Directory counts out of bounds")
    alignment = 32
    template = None
    template_offset = None
    file_type = None
    for _ in range(entries):
        key, kind = string(), u32()
        if key == b"tokenizer.chat_template":
            require(kind == 8 and template is None, "Expected a single string chat template")
            size = u64()
            template_offset = data.tell()
            template = read(size)
        elif key == b"general.alignment":
            require(kind == 4, "Unexpected alignment type")
            alignment = u32()
        elif key == b"general.file_type":
            require(kind == 4, "Unexpected file type metadata")
            file_type = u32()
        else:
            skip_value(kind)
    require(0 < alignment <= 4096 and alignment & (alignment - 1) == 0, "Invalid alignment")
    offsets = []
    for _ in range(tensors):
        string()
        dims = u32()
        require(1 <= dims <= 4, "Invalid tensor dimension count")
        skip(dims * 8 + 4)
        offsets.append(u64())
    start = ((data.tell() + alignment - 1) // alignment) * alignment
    region = path.stat().st_size - start
    require(min(offsets) == 0 and max(offsets) < region, "Tensor bounds exceed object")
    require(len(set(offsets)) == tensors, "Unexpected aliased tensor directory")
    return {
        "gguf_version": version,
        "tensor_count": tensors,
        "alignment_bytes": alignment,
        "first_tensor_file_offset": start,
        "tensor_region_bytes_including_alignment": region,
        "general.file_type": file_type,
    }, template, template_offset


def jinja_text_fragment(line, values):
    """Read a vendor text expression containing only strings, fields and '+'."""
    expression = line.strip().removeprefix("{{-").removesuffix("}}").strip()

    def trace(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return trace(node.left) + trace(node.right)
        if isinstance(node, (ast.Name, ast.Attribute)) and ast.unparse(node) in values:
            return values[ast.unparse(node)]
        raise ValueError("Expression is outside the fixed text trace")

    return trace(ast.parse(expression, mode="eval").body)


def go_prefix(template, system, prompt):
    """Trace literal text and the limited fields before the .Response expression."""
    before, split, after = template.partition("{{ .Response }}")
    require(split and after == "<|im_end|>\n", "Unexpected Go response boundary")
    output = []
    active = [True]
    fields = {".System": system, ".Prompt": prompt}
    for token in re.split(r"({{.*?}})", before):
        if token.startswith("{{"):
            action = token[2:-2].strip()
            if action.startswith("if ") and action[3:] in fields:
                active.append(active[-1] and bool(fields[action[3:]]))
            elif action == "end" and len(active) > 1:
                active.pop()
            elif action in fields:
                if active[-1]:
                    output.append(fields[action])
            else:
                raise ValueError("Go action is outside the fixed text trace")
        elif active[-1]:
            output.append(token)
    require(len(active) == 1, "Unclosed Go conditional")
    return "".join(output)


def text_record(text):
    raw = text.encode("utf-8")
    return {"text": text, "utf8_bytes": len(raw), "sha256": sha256(raw)}


def inspect(root):
    sections = []
    totals = Counter()
    third_template = None
    vendor_go = None
    embedded_offset = None
    for model, manifest_sha in MODEL_MANIFESTS.items():
        folder = root / model
        manifest = (folder / "manifest.json").read_bytes()
        require(sha256(manifest) == manifest_sha, "Immutable model manifest differs")
        for layer in json.loads(manifest)["layers"]:
            kind = layer["mediaType"].split(".")[-1]
            if kind not in ("model", "projector") and not (model == THIRD and kind == "template"):
                continue
            digest = layer["digest"].removeprefix("sha256:")
            path = folder / "blobs" / ("sha256-" + digest)
            require(path.stat().st_size == layer["size"], "Blob size differs")
            with path.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == digest, "Blob SHA256 differs")
            if kind == "template":
                vendor_go = path.read_bytes()
                require(digest == GO_SHA, "Registry Go template differs")
                continue
            directory, embedded, offset = gguf_directory(path)
            sections.append({"model": model, "role": kind, "sha256": digest,
                             "file_bytes": layer["size"], **directory})
            totals[kind] += directory["tensor_region_bytes_including_alignment"]
            if model == THIRD and kind == "model":
                third_template, embedded_offset = embedded, offset
    require(third_template is not None and sha256(third_template) == EMBEDDED_SHA, "Embedded Jinja identity differs")
    require(vendor_go is not None, "Registry template missing")
    lines = third_template.decode("utf-8").splitlines()
    expressions = (74, 92, 190, 192)
    traces = []
    for prompt in ("user-only", "user-alternate"):
        system = "system-only"
        variables = {"merged_system": system, "message.role": "user", "content": prompt}
        reference = "".join(jinja_text_fragment(lines[n - 1], variables) for n in expressions)
        registry = go_prefix(vendor_go.decode("utf-8"), system, prompt)
        require(reference.count(prompt) == 1 and prompt not in registry, "Unexpected prompt handling")
        traces.append({"system": system, "user": prompt, "embedded_static_reference": text_record(reference),
                       "registry_static_pre_response": text_record(registry)})
    require(traces[0]["embedded_static_reference"] != traces[1]["embedded_static_reference"], "Embedded trace ignored input")
    require(traces[0]["registry_static_pre_response"] == traces[1]["registry_static_pre_response"], "Registry trace varied with user text")
    return {
        "result": "OFFLINE_FIXED_INPUT_TEMPLATE_DIVERGENCE",
        "quantized_repository": "mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF",
        "distribution_commit": "3b746d1e068211efd0c7e0481ecb3bafe1616101",
        "vendor_manifest_sha256": MODEL_MANIFESTS[THIRD],
        "comparison_inputs": {"messages": ["one system string", "one user string"], "tools": [],
                              "add_generation_prompt": True, "enable_thinking": False, "response": "absent"},
        "embedded_template": {"metadata_key": "tokenizer.chat_template", "utf8_bytes": len(third_template),
                              "gguf_value_offset": embedded_offset, "sha256": EMBEDDED_SHA,
                              "selected_branch_source_lines": [4, 5, 48, 49, 55, 56, 59, 73, 74, 89, 90, 91, 92, 189, 190, 191, 192],
                              "text_expression_lines": {str(i): lines[i-1].strip() for i in expressions}},
        "registry_template": {"sha256": GO_SHA, "utf8_bytes": len(vendor_go), "response_boundary": "{{ .Response }}",
                              "prefix_method": "Limited literal and field trace before the response action."},
        "fixed_inputs_and_results": traces,
        "tensor_sections": sections,
        "tensor_section_bytes": {"three_text_weights": totals["model"], "two_projectors": totals["projector"],
                                 "combined": totals["model"] + totals["projector"]},
        "recorded_test3_limits": {"source": "crypto/docs/evidence/phase-8/report.md lines 29-31",
                                  "memory_max": 4294967296, "memory_high": 3758096384},
        "analysis": [
            "Changing only the user text changes the authenticated embedded reference. Both registry prefixes are identical and contain the literal .Prompt }}.",
            "The loopback adapter supplies ordinary separate system/prompt fields, with think false, and does not supply raw or template overrides.",
            "The extracted model template is Jinja; the registry template is Go. Pinned Ollama 0.40.3 API types document a template override and raw mode, but do not establish rendering equivalence or runtime behavior.",
            "The on-disk tensor sections include alignment. Their byte counts describe artifacts, not observed RSS. Three full text tensor sections alone exceed the recorded 4 GiB test3 maximum. The loaded working set, KV cache, bot/CLI overhead and required headroom remain unmeasured.",
            "Scope is two fixed text-only inputs under the selected branches. No model load, template engine, inference, provider invocation or project test was performed.",
        ],
    }


if __name__ == "__main__":
    print(json.dumps(inspect(Path(sys.argv[1])), indent=2, ensure_ascii=True))
