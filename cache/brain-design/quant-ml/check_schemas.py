"""Scratch check (stdlib): the three brain schemas are valid JSON and use only the portable subset.

Portable subset = what every target CLI's schema mode is expected to accept (no $ref, oneOf, anyOf,
allOf, pattern, format; every object closed and every property required). Expected, not verified per
CLI: Claude --json-schema, Codex --output-schema, agy --json-schema, grok --json-schema, Ollama format.
"""

import json
import pathlib
import sys

ALLOWED = {
    "$schema", "title", "description", "type", "additionalProperties", "required", "properties",
    "items", "enum", "minimum", "maximum", "maxLength", "minItems", "maxItems",
}


def walk(node: object, path: str, errors: list[str]) -> None:
    if isinstance(node, dict):
        for key in node:
            if key not in ALLOWED and not path.endswith(".properties"):
                errors.append(f"{path}: keyword {key} outside the portable subset")
        if node.get("type") == "object":
            props = node.get("properties", {})
            if node.get("additionalProperties") is not False:
                errors.append(f"{path}: object not closed")
            if sorted(node.get("required", [])) != sorted(props):
                errors.append(f"{path}: required != properties")
        for key, value in node.items():
            walk(value, f"{path}.{key}", errors)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            walk(value, f"{path}[{i}]", errors)


def main() -> int:
    here = pathlib.Path(sys.argv[1])
    bad = 0
    for path in sorted(here.glob("brain.*.schema.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        errors: list[str] = []
        walk(doc, "$", errors)
        size = len(json.dumps(doc, separators=(",", ":")))
        print(f"{path.name}: {'OK' if not errors else 'FAIL'}; compact size {size} chars")
        for line in errors:
            print("   ", line)
        bad += bool(errors)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
