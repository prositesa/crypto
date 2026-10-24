"""Read-only AST/receipt analysis. No project imports or mutation execution."""
import ast
import difflib
import hashlib
import json
import textwrap
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
R9 = ROOT / ".cache/p4-impl/R9"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P4-RESIDUAL-CLOSURE"
SOURCE = ARCHIVE / "source"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scopes(tree, prefix=""):
    result = {}
    for node in getattr(tree, "body", []):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + node.name
            if not isinstance(node, ast.ClassDef):
                result[name] = node
            result.update(scopes(node, name + "."))
    return result


def analyze():
    original = json.loads((R9 / "mutation-catalogue-linux.json").read_bytes())["mutants"]
    accepted = json.loads((R9 / "linux-mutations/run-0002/results.json").read_bytes())
    results = {x["id"]: x for x in accepted["results"]}
    equiv = set(json.loads((R9 / "acceptance-review.json").read_bytes())["equivalent_ids"])
    cache = {}

    def parsed(relative):
        if relative not in cache:
            text = (SOURCE / relative).read_text()
            cache[relative] = text, scopes(ast.parse(text))
        return cache[relative]

    rows = []
    for index, row in enumerate(original):
        old, new = row["old"], row["new"]
        source, current_scopes = parsed(row["path"])
        lines = source.splitlines(keepends=True)
        hints = []
        try:
            old_tree = ast.parse(textwrap.dedent(old))
            hints = [x.name for x in old_tree.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))]
        except SyntaxError:
            pass
        old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
        changes = [
            {"old": "".join(old_lines[i:j]), "new": "".join(new_lines[k:l]), "old_range": [i, j]}
            for tag, i, j, k, l in difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False).get_opcodes()
            if tag != "equal"
        ]
        options = []
        for scope, node in current_scopes.items():
            if hints and scope.rsplit(".", 1)[-1] not in hints:
                continue
            body = "".join(lines[node.lineno - 1:node.end_lineno])
            if body.count(old) == 1:
                options.append({"scope": scope, "old": old, "new": new, "method": "original_exact_scope", "scope_first_line": node.lineno})
                continue
            if len(changes) == 1 and changes[0]["old"] and body.count(changes[0]["old"]) == 1:
                options.append({"scope": scope, "old": changes[0]["old"], "new": changes[0]["new"], "method": "minimal_original_delta", "scope_first_line": node.lineno})
        # A nested scope may appear in its parent's source: select the smallest enclosing function.
        positions = {
            sum(len(line) for line in lines[:current_scopes[x["scope"]].lineno - 1])
            + "".join(lines[current_scopes[x["scope"]].lineno - 1:current_scopes[x["scope"]].end_lineno]).index(x["old"])
            for x in options
        }
        if len(options) > 1 and len(positions) == 1:
            sizes = {x["scope"]: current_scopes[x["scope"]].end_lineno - current_scopes[x["scope"]].lineno for x in options}
            minimum = min(sizes.values())
            smallest = [x for x in options if sizes[x["scope"]] == minimum]
            if len(smallest) == 1:
                options = smallest
        witnesses = []
        for failure in results[row["id"]]["failure_details"]:
            if not failure["assertion_failure"]:
                continue
            module, name = failure["case"]
            relative = module.replace(".", "/") + ".py"
            path = SOURCE / relative
            base_name = name.split("[", 1)[0]
            if not path.is_file():
                continue
            _, test_scopes = parsed(relative)
            node = test_scopes.get(base_name)
            if node is None:
                continue
            assertions = [{"line": n.lineno, "source": ast.unparse(n)} for n in ast.walk(node) if isinstance(n, ast.Assert)]
            raises = [{"line": n.lineno, "source": ast.unparse(n)} for n in ast.walk(node) if isinstance(n, ast.With) and any(isinstance(i.context_expr, ast.Call) and isinstance(i.context_expr.func, ast.Attribute) and i.context_expr.func.attr == "raises" for i in n.items)]
            if not assertions and not raises:
                continue
            witnesses.append({"historical_selector": relative + "::" + name, "current_function_selector": relative + "::" + base_name, "current_test_sha256": sha(path), "function_lines": [node.lineno, node.end_lineno], "current_assertions": assertions, "current_raises": raises, "historical_message": failure["message"], "historical_failure_details_index": results[row["id"]]["failure_details"].index(failure)})
        rows.append({"id": row["id"], "row_index": index, "path": row["path"], "description": row["description"], "historical_equivalent": row["id"] in equiv, "historical_result_status": results[row["id"]]["status"], "old_scope_hints": hints, "delta_hunks": changes, "anchor_options": options, "witness_candidates": witnesses})
    return rows


if __name__ == "__main__":
    rows = analyze()
    (HERE / "initial-analysis.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf8")
    print(json.dumps({"rows": len(rows), "one_anchor": sum(len(x["anchor_options"]) == 1 for x in rows), "no_anchor": [x["id"] for x in rows if not x["anchor_options"]], "ambiguous_anchor": [x["id"] for x in rows if len(x["anchor_options"]) > 1], "without_current_witness": [x["id"] for x in rows if not x["witness_candidates"] and not x["historical_equivalent"]]}, indent=2))
