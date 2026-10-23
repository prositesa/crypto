"""SB-SI3-CONS step 1: re-verify the sha256 closure pins of every closed SI3 cache part.

Read-only toward every part folder and every tracked file. Writes one JSON record:
.cache/si-impl/SI3/candidate/evidence/part-pins.json (refuses to overwrite).

For each part it checks, in this order:
  A. every closure document (packet, root review, peer review) exists and its sha256 starts with
     the prefix the HANDOFF records (the HANDOFF line numbers holding that prefix are recorded);
  B. every cross reference between closure documents (packet_sha256, author_packet_sha256, ...)
     equals the full sha256 of the document it names;
  C. the part's source pins (the frozen file set the closure names) equal the bytes of the part's
     frozen tree, and the tree holds no file outside the pins;
  D. every other pin in the closure documents (evidence, receipts, nested pins files) that resolves
     inside the cache: equal / different / missing. Pins of tracked repository paths that do not
     exist inside the cache are preimages of the tracked tree at that time: collected for the
     rebase map, not judged here.
Run: C:/Python314/python.exe -I verify_part_pins.py
"""

import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
CRYPTO = CANDIDATE.parents[3]
assert CRYPTO.name == "CRYPTO", CRYPTO
BASE = CRYPTO / ".cache" / "si-design" / "linux-vault-key-20261021"
HANDOFF = CRYPTO / "docs" / "HANDOFF.md"
OUT = CANDIDATE / "evidence" / "part-pins.json"
HEX = re.compile(r"^[0-9a-f]{64}$")
TRACKED_ROOTS = ("src/", "tests/", "scripts/", "docs/", "config/", "deps/", "pyproject.toml")

_cache: dict[Path, str] = {}


def sha(path: Path) -> str:
    if path not in _cache:
        _cache[path] = hashlib.sha256(path.read_bytes()).hexdigest()
    return _cache[path]


def load(path: Path) -> object:
    return json.loads(path.read_bytes())


HANDOFF_LINES = HANDOFF.read_text(encoding="utf-8").splitlines()


def handoff_lines(prefix: str) -> list[int]:
    return [i + 1 for i, line in enumerate(HANDOFF_LINES) if prefix in line]


# name, part folder, closure documents (role, relative path, recorded prefix), cross references
# (document role, dotted field, target role), file links (role, field, file), source pins
# (document role, dotted key or "@key" for a {"path", "sha256"} pins file, frozen tree folder).
PARTS = [
    {
        "name": "secret-masker",
        "dir": "secret-masker-v1",
        "docs": [
            ("packet", "packet.json", "de8b92c6"),
            ("root", "root-review-01a16039.json", "1299f27f"),
        ],
        "links": [("root", "packet_sha256", "packet")],
        "source_pins": [("packet", "candidate_pins", "source")],
        "tree_pins_also": [
            ("runtime-reuse-final.json", "production_raw_exact", "source"),
            ("runs/run0003/receipt.json", "source_before", "source"),
        ],
    },
    {
        "name": "keyintake",
        "dir": "keyintake-v1",
        "docs": [
            ("packet", "packet.json", "9cc5d4e0"),
            ("peer", "peer-review-01a16039-keyintake.json", "be4fa02c"),
            ("correction_packet", "retained-wipe-oracle-v2/correction-packet.json", "647b7e85"),
            ("root", "retained-wipe-oracle-v2/root-review-01a16039.json", "052c6ad0"),
            ("peer_addendum", "retained-wipe-oracle-v2/peer-addendum-01a16039.json", "7260d1a3"),
        ],
        "links": [
            ("peer", "packet_sha256", "packet"),
            ("correction_packet", "predecessor_packet_unchanged_sha256", "packet"),
            ("correction_packet", "predecessor_peer_unchanged_sha256", "peer"),
            ("root", "packet_sha256", "correction_packet"),
            ("peer_addendum", "correction_packet_sha256", "correction_packet"),
        ],
        "source_pins": [
            ("packet", "current_candidate_pins", "source"),
            ("peer", "candidate_pins", "source"),
            ("correction_packet", "final_candidate_pins", "retained-wipe-oracle-v2/final/source"),
            ("peer_addendum", "final_pins", "retained-wipe-oracle-v2/final/source"),
        ],
    },
    {
        "name": "vault-contract",
        "dir": "vault-contract-v1",
        "docs": [
            ("packet", "packet.json", "b3bcdf4e"),
            ("root", "root-review-01a16039.json", "489b8645"),
        ],
        "links": [("root", "packet_sha256", "packet")],
        "source_pins": [("packet", "current_candidate_pins", "source")],
    },
    {
        "name": "file-header",
        "dir": "file-header-v1",
        "docs": [
            ("packet", "packet.json", "ba21da59"),
            ("root", "root-review-01a16039.json", "db8b531e"),
        ],
        "links": [("root", "packet_sha256", "packet")],
        "source_pins": [("packet", "candidate_pins", "source")],
    },
    {
        "name": "subkeys",
        "dir": "subkeys-v1",
        "docs": [
            ("packet", "packet.json", "887b03a1"),
            ("root", "root-review-01a16039.json", "e32d25c8"),
        ],
        "links": [("root", "packet_sha256", "packet")],
        "source_pins": [("packet", "source_pins", "source")],
    },
    {
        "name": "envelope (authenticated-payload, nonce-callback-v2)",
        "dir": "authenticated-payload-v1/nonce-callback-v2",
        "docs": [
            ("packet", "packet.json", "5b73876c"),
            ("root", "root-review-01a16039.json", "2328941f"),
        ],
        "links": [("root", "packet_sha256", "packet")],
        "file_links": [("root", "source_sha256", "source/src/trader_safebox/vault/envelope.py")],
        "source_pins": [("packet", "source_pins", "source")],
    },
    {
        "name": "entry-payload",
        "dir": "entry-payload-v1",
        "docs": [
            ("packet", "packet.json", "11a08393"),
            ("root", "root-review-01a16039.json", "6249f127"),
        ],
        "links": [("root", "packet_sha256", "packet")],
        "file_links": [
            ("root", "source_sha256", "source/src/trader_safebox/vault/entry_payload.py"),
            ("root", "test_sha256", "source/tests/safebox/vault/test_entry_payload.py"),
        ],
        "source_pins": [("packet", "source_pins", "source")],
    },
    {
        "name": "index-codec",
        "dir": "index-codec-v1",
        "docs": [
            ("packet", "packet.json", "041aac7a"),
            ("root", "root-review-01a16039.json", "9e8699f0"),
            ("peer", "index-codec-peer-review-worker-01a16039.json", "4864945e"),
        ],
        "links": [("root", "packet_sha256", "packet")],
        "file_links": [
            ("root", "source_sha256", "source/src/trader_safebox/vault/index_codec.py"),
            ("root", "test_sha256", "source/tests/safebox/vault/test_index_codec.py"),
        ],
        "source_pins": [("packet", "source_pins", "source"), ("peer", "source", "source")],
    },
    {
        "name": "composition (incl. memory.py)",
        "dir": "composition-v1",
        "docs": [
            ("packet", "packet.json", "1452ef2c"),
            ("root", "root-review-01a16039.json", "bbb0e939"),
        ],
        "links": [("root", "packet_sha256", "packet")],
        "file_links": [
            ("root", "source_sha256", "source/src/trader_safebox/vault/composition.py"),
            ("root", "test_sha256", "source/tests/safebox/vault/test_composition.py"),
        ],
        "source_pins": [("packet", "source_pins", "source")],
    },
    {
        "name": "authenticated-reader",
        "dir": "authenticated-reader-v1",
        "docs": [
            ("packet", "packet.json", "4b72cd96"),
            ("root", "root-review-01a16039.json", "b60ebbf4"),
        ],
        "links": [("root", "packet_sha256", "packet")],
        "source_pins": [("packet", "source_pins", "source")],
    },
    {
        "name": "atomic-writer",
        "dir": "atomic-writer-v1",
        "docs": [
            ("static_packet", "source-static-preparation-packet-01a16039.json", "2d145530"),
            ("static_root", "source-static-completed-root-review.json", "76340f2d"),
            ("static_peer", "final-source-static-independent-peer-r11-v1.json", "54a56a69"),
            ("runtime_packet", "fresh-runtime-union-packet-01a16039.json", "fa3583e9"),
            ("root", "runtime53-four-union-completed-root-audit.json", "d13a3fbd"),
            ("peer", "completed-runtime-packet-independent-peer-r11-v1.json", "d01503ad"),
        ],
        "links": [
            ("static_root", "packet_sha256", "static_packet"),
            ("static_peer", "packet_sha256", "static_packet"),
            ("runtime_packet", "source_static_packet_sha256", "static_packet"),
            ("root", "packet_sha256", "runtime_packet"),
            ("peer", "packet_sha256", "runtime_packet"),
        ],
        "file_links": [
            ("static_root", "source_sha256", "source/src/trader_safebox/vault/filevault.py"),
            ("static_root", "test_sha256", "source/tests/safebox/vault/test_atomic_file_replace.py"),
        ],
        "source_pins": [
            ("static_packet", "source21_pins", "source"),
            ("runtime_packet", "source21_pins", "source"),
        ],
    },
    {
        "name": "held-auth-reader",
        "dir": "held-auth-reader-v1",
        "docs": [
            ("static_packet", "source-static-preparation-packet-r11-v1.json", "5539fd98"),
            ("static_root", "source-static-completed-root-review-v1.json", "09362920"),
            ("static_peer", "source-static-independent-peer-linux-01a16039-v2.json", "df1a2837"),
            ("packet", "runtime-four-completed-packet-linux-01a16039-v1.json", "9302d1d2"),
            ("root", "runtime-four-completed-root-v1.json", "cebe7ab9"),
            ("peer", "runtime-four-completed-execution-peer-r11-v1.json", "08182048"),
        ],
        "links": [
            ("static_root", "packet_sha256", "static_packet"),
            ("root", "author_packet_sha256", "packet"),
            ("root", "execution_peer_sha256", "peer"),
            ("peer", "packet_sha256", "packet"),
            ("peer", "original_source_independent_peer_sha256", "static_peer"),
            ("peer", "root_source_static_sha256", "static_root"),
            ("packet", "source_static_packet.sha256", "static_packet"),
            ("packet", "root_source_static_review.sha256", "static_root"),
            ("packet", "independent_source_static_review.sha256", "static_peer"),
        ],
        "source_pins": [
            ("packet", "source22_pins", "source"),
            ("static_packet", "candidate2", "source"),
            ("static_peer", "candidate2", "source"),
            ("static_packet", "@source22_pins", "source"),
        ],
    },
    {
        "name": "native-duration (_duration.py)",
        "dir": "native-duration-prerequisite-v1",
        "docs": [
            ("packet", "packet.json", "bc92858b"),
            ("root", "source-static-completed-root-review-v1.json", "3845e8d6"),
            ("peer", "source-static-completed-independent-peer-r11-v1.json", "2c554ad5"),
            ("runtime_red_packet", "runtime-red-completed-packet-linux-01a16039.json", "604aec56"),
            ("runtime_red_root", "runtime-stopped-RED-completed-root-v1.json", "bd3cbc35"),
            ("runtime_red_peer", "runtime-stopped-RED-independent-peer-r11-v2.json", "af5b5b58"),
        ],
        "links": [
            ("root", "packet_sha256", "packet"),
            ("root", "independent_peer_sha256", "peer"),
            ("peer", "packet_sha256", "packet"),
            ("runtime_red_root", "author_packet_sha256", "runtime_red_packet"),
            ("runtime_red_root", "independent_review_sha256", "runtime_red_peer"),
            ("runtime_red_peer", "author_packet_sha256", "runtime_red_packet"),
        ],
        "source_pins": [
            ("packet", "candidate6_pins", "frozen-candidate6"),
            ("peer", "candidate_pins", "frozen-candidate6"),
        ],
    },
]


def dotted(document: object, key: str) -> object:
    value = document
    for part in key.split("."):
        assert isinstance(value, dict), key
        value = value[part]
    return value


def pins_of(value: object) -> dict[str, str]:
    """A flat {path: sha} dict, or a {path: {"sha256": sha}} dict."""
    assert isinstance(value, dict)
    result = {}
    for key, item in value.items():
        if isinstance(item, str) and HEX.match(item):
            result[key] = item
        elif isinstance(item, dict) and isinstance(item.get("sha256"), str):
            result[key] = item["sha256"]
    return result


def walk_pins(value: object, path: str = ""):
    """Yield (json path, relative file path, sha) for every pin in a document. A dict with
    "path" and "sha256" is one pin; a {name: sha} item is a pin named by its key."""
    if isinstance(value, dict):
        if isinstance(value.get("path"), str) and isinstance(value.get("sha256"), str):
            yield path + "#", value["path"], value["sha256"]
        for key, item in value.items():
            here = f"{path}/{key}"
            if isinstance(item, str) and HEX.match(item):
                if key != "sha256" or "path" not in value:
                    yield here, key, item
            elif (isinstance(item, dict) and isinstance(item.get("sha256"), str)
                  and "path" not in item):
                yield here, key, item["sha256"]
                yield from walk_pins({k: v for k, v in item.items() if k != "sha256"}, here)
            else:
                yield from walk_pins(item, here)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk_pins(item, f"{path}[{index}]")


CACHE_ROOT = CRYPTO / ".cache"


_CACHE_PREFIX = os.path.normcase(os.path.normpath(str(CACHE_ROOT))) + os.sep


def candidate(base: Path, relative: str) -> Path | None:
    """``base/relative`` when it is a file inside .cache (never the tracked tree)."""
    relative = relative.replace("\\", "/")
    if relative.startswith("/") or ":" in relative:
        return None
    joined = os.path.normpath(os.path.join(str(base), relative))
    if not os.path.normcase(joined).startswith(_CACHE_PREFIX) or not os.path.isfile(joined):
        return None
    return Path(joined)


def search_bases(part_dir: Path, doc_dir: Path) -> list[Path]:
    """The folders a pin may be relative to: the document's folder, the part, the vault-key base,
    the CRYPTO root (only .cache/... keys can resolve there), then every folder of the part down
    to depth 3 (frozen trees, runtime epochs, statics snapshots)."""
    bases = [doc_dir, part_dir, BASE, CRYPTO]
    deeper = sorted(
        d for d in part_dir.rglob("*")
        if d.is_dir() and len(d.relative_to(part_dir).parts) <= 3
    )
    return bases + [d for d in deeper if d not in bases]


def all_part_bases() -> list[Path]:
    """Every part's folder and frozen trees: a "base" pin set names the predecessor's tree."""
    result: list[Path] = []
    for spec in PARTS:
        part_dir = BASE / spec["dir"]
        result.append(part_dir)
        result.extend(part_dir / t for _, _, t in spec["source_pins"])
        result.append(part_dir.parent)
    return list(dict.fromkeys(result))


def tree_files(tree: Path) -> dict[str, str]:
    return {p.relative_to(tree).as_posix(): sha(p) for p in sorted(tree.rglob("*")) if p.is_file()}


def looks_like_path(name: str) -> bool:
    return "/" in name or bool(re.search(r"\.[A-Za-z0-9]+$", name))


def check_part(spec: dict) -> dict:
    part_dir = BASE / spec["dir"]
    problems: list[str] = []
    docs: dict[str, dict] = {}
    loaded: dict[str, object] = {}
    for role, relative, prefix in spec["docs"]:
        path = part_dir / relative
        entry: dict[str, object] = {"path": path.relative_to(CRYPTO).as_posix(),
                                    "recorded_prefix": prefix}
        if not path.is_file():
            problems.append(f"{role}: closure document missing {relative}")
            entry["exists"] = False
        else:
            digest = sha(path)
            document = load(path)
            entry.update(
                exists=True,
                sha256=digest,
                prefix_matches=digest.startswith(prefix),
                handoff_lines=handoff_lines(prefix),
                status=document.get("status") if isinstance(document, dict) else None,
            )
            loaded[role] = document
            if not digest.startswith(prefix):
                problems.append(f"{role}: sha256 {digest[:8]} does not start with {prefix}")
        docs[role] = entry
    links = []
    for role, field, target in spec.get("links", []):
        expected = dotted(loaded[role], field)
        actual = docs[target].get("sha256")
        ok = expected == actual
        links.append({"from": role, "field": field, "to": target, "equal": ok})
        if not ok:
            problems.append(f"link {role}.{field} != sha256({target})")
    for role, field, relative in spec.get("file_links", []):
        expected = dotted(loaded[role], field)
        actual = sha(part_dir / relative)
        ok = expected == actual
        links.append({"from": role, "field": field, "to_file": relative, "equal": ok})
        if not ok:
            problems.append(f"file link {role}.{field} != sha256({relative})")
    trees: dict[str, dict] = {}
    pinned_in_tree: dict[str, set[str]] = {}
    pin_specs = list(spec["source_pins"]) + [
        ("@file:" + r, k, t) for r, k, t in spec.get("tree_pins_also", [])
    ]
    for role, key, tree_rel in pin_specs:
        if role.startswith("@file:"):
            anchor = role[6:]
            anchored = [
                doc_role for doc_role, document in loaded.items()
                if any(rel == anchor and digest == sha(part_dir / anchor)
                       for _, rel, digest in walk_pins(document))
            ]
            if not anchored:
                problems.append(f"{anchor} is not pinned by any closure document")
            pins = pins_of(dotted(load(part_dir / anchor), key))
            label = f"{anchor}:{key} (file pinned by {anchored})"
        elif key.startswith("@"):
            ref = dotted(loaded[role], key[1:])
            assert isinstance(ref, dict)
            ref_path = part_dir / ref["path"]
            if sha(ref_path) != ref["sha256"]:
                problems.append(f"{role}.{key[1:]} pins file sha mismatch")
            pins = pins_of(load(ref_path))
            label = f"{role}.{key[1:]} -> {ref['path']}"
        else:
            pins = pins_of(dotted(loaded[role], key))
            label = f"{role}.{key}"
        tree = part_dir / tree_rel
        actual = tree_files(tree)
        mismatched = sorted(p for p, h in pins.items() if actual.get(p) != h)
        trees.setdefault(tree_rel, {"files": len(actual), "pin_sets": []})
        trees[tree_rel]["pin_sets"].append(
            {"pins": label, "count": len(pins), "equal": len(pins) - len(mismatched),
             "mismatched_or_missing": mismatched}
        )
        pinned_in_tree.setdefault(tree_rel, set()).update(p for p in pins if p not in mismatched)
        problems.extend(f"{label}: {p} differs or is missing in {tree_rel}" for p in mismatched)
    for tree_rel, info in trees.items():
        actual = tree_files(part_dir / tree_rel)
        unpinned = sorted(set(actual) - pinned_in_tree[tree_rel])
        info["unpinned_files"] = unpinned
        info["tree_sha256"] = actual
        if unpinned:
            problems.append(f"{tree_rel}: files outside every closure pin set: {unpinned}")
    # D: every other pin of every closure document, plus one level of nested flat pins files.
    # Pins are grouped by the JSON object that holds them; each group is resolved against the one
    # base folder under which most of its pins exist (the first of the plain bases when all do).
    equal = 0
    different: list[dict] = []
    missing: list[dict] = []
    preimages: list[dict] = []
    closure_paths = [part_dir / r for _, r, _ in spec["docs"] if (part_dir / r).is_file()]
    role_paths = {role: part_dir / r for role, r, _ in spec["docs"]}
    source_groups = {
        (role_paths[role], "/" + key.replace(".", "/"))
        for role, key, _ in spec["source_pins"] if not key.startswith("@")
    }
    queue = list(closure_paths)
    followed: list[Path] = []
    bases_cache: list[Path] | None = None
    while queue:
        doc_path = queue.pop(0)
        groups: dict[str, list[tuple[str, str, str]]] = {}
        for json_path, relative, digest in walk_pins(load(doc_path)):
            if HEX.match(digest) and looks_like_path(relative):
                group = json_path if json_path.endswith("#") else json_path.rsplit("/", 1)[0]
                groups.setdefault(group, []).append((json_path.rstrip("#"), relative, digest))
        for group, items in groups.items():
            if (doc_path, group) in source_groups:
                continue
            plain = [doc_path.parent, part_dir, BASE, CRYPTO]

            def score(base: Path, sample: list[tuple[str, str, str]]) -> tuple[int, int]:
                found = [(candidate(base, r), h) for _, r, h in sample]
                return (sum(1 for f, h in found if f is not None and sha(f) == h),
                        sum(1 for f, _ in found if f is not None))

            best = None
            for base in plain:
                if score(base, items)[0] == len(items):
                    best = base
                    break
            if best is None:
                if bases_cache is None:
                    bases_cache = search_bases(part_dir, part_dir) + ALL_PART_BASES
                sample = items[:25]
                ranked = sorted(
                    ((score(b, sample), -i, b) for i, b in enumerate(plain + bases_cache)),
                    reverse=True,
                )
                best = ranked[0][2] if ranked and ranked[0][0][1] > 0 else None
            for json_path, relative, digest in items:
                where = {"doc": doc_path.relative_to(BASE).as_posix(), "json": json_path,
                         "path": relative,
                         "base": None if best is None else best.relative_to(CRYPTO).as_posix()}
                target = None if best is None else candidate(best, relative)
                if target is None:
                    if relative.startswith(TRACKED_ROOTS):
                        preimages.append({**where, "sha256": digest})
                    else:
                        missing.append({**where, "sha256": digest})
                    continue
                if sha(target) != digest:
                    different.append({**where, "pinned": digest, "actual": sha(target)})
                    continue
                equal += 1
                if (target.suffix == ".json" and target not in followed
                        and doc_path in closure_paths):
                    try:
                        nested = load(target)
                    except ValueError:
                        nested = None
                    if isinstance(nested, dict) and nested and all(
                        isinstance(v, str) and HEX.match(v) for v in nested.values()
                    ):
                        followed.append(target)
                        queue.append(target)
    for item in different:
        problems.append(f"evidence pin differs: {item['doc']} {item['json']}")
    return {
        "part": spec["name"],
        "dir": part_dir.relative_to(CRYPTO).as_posix(),
        "closure_documents": docs,
        "links": links,
        "trees": trees,
        "evidence_pins": {
            "equal": equal,
            "different": different,
            "missing_in_cache": missing,
            "tracked_preimages_count": len(preimages),
            "tracked_preimages": preimages,
            "nested_pins_files_followed": sorted(p.relative_to(CRYPTO).as_posix() for p in followed),
        },
        "problems": problems,
        "verdict": "ALL_CLOSURE_AND_SOURCE_PINS_MATCH" if not problems else "MISMATCH",
    }


ALL_PART_BASES = all_part_bases()


def main() -> int:
    if OUT.exists():
        print(f"refusing to overwrite {OUT}", file=sys.stderr)
        return 2
    results = [check_part(spec) for spec in PARTS]
    summary = [
        {"part": r["part"], "verdict": r["verdict"],
         "closure_docs": len(r["closure_documents"]),
         "links_equal": f"{sum(1 for x in r['links'] if x['equal'])}/{len(r['links'])}",
         "source_pin_sets": sum(len(t["pin_sets"]) for t in r["trees"].values()),
         "source_pins_equal": sum(s["equal"] for t in r["trees"].values() for s in t["pin_sets"]),
         "source_pins_total": sum(s["count"] for t in r["trees"].values() for s in t["pin_sets"]),
         "evidence_equal": r["evidence_pins"]["equal"],
         "evidence_different": len(r["evidence_pins"]["different"]),
         "evidence_missing_in_cache": len(r["evidence_pins"]["missing_in_cache"]),
         "tracked_preimages": r["evidence_pins"]["tracked_preimages_count"],
         "problems": len(r["problems"])}
        for r in results
    ]
    record = {
        "task": "SB-SI3-CONS step 1",
        "base": BASE.relative_to(CRYPTO).as_posix(),
        "handoff": {"path": "C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md", "sha256": sha(HANDOFF)},
        "verifier_sha256": sha(Path(__file__)),
        "summary": summary,
        "verdict": "EVERY_PART_PIN_MATCHES"
        if all(r["verdict"] == "ALL_CLOSURE_AND_SOURCE_PINS_MATCH" for r in results)
        else "MISMATCH",
        "parts": results,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes((json.dumps(record, indent=1) + "\n").encode())
    print(json.dumps({"out": str(OUT), "sha256": sha(OUT), "verdict": record["verdict"],
                      "summary": summary}, indent=1))
    return 0 if record["verdict"] == "EVERY_PART_PIN_MATCHES" else 1


if __name__ == "__main__":
    raise SystemExit(main())
