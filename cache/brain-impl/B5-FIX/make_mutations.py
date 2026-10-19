"""Build mutations.json for the B5 review fixes: the reviewers' survivors plus the new init check."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parents[2]
REVIEW = TREE / ".cache" / "review-brain"
TESTS = ["tests/unit/brain", "tests/integration/brain"]
CLI = "src/trader_domain/brain_cli.py"

wanted = ["P1", "P2", "C1", "C12", "P6", "P4", "P9", "A7", "S1", "T1", "P3", "P16", "P13", "R9"]
b5 = {m["id"]: m for m in json.loads((REVIEW / "mutation-b5/tools/b5.json").read_text())["mutants"]}
earlier = {m["id"]: m for m in json.loads((REVIEW / "mutation/tools/all.json").read_text())["mutants"]}
mutations = []
for key in wanted:
    m = b5[key]
    mutations.append(
        {"id": key, "edit": m["desc"], "file": m["file"], "old": m["old"], "new": m["new"],
         "tests": TESTS}
    )
o20 = earlier["O20"]
mutations.append(
    {"id": "O20", "edit": o20["desc"], "file": o20["file"], "old": o20["old"], "new": o20["new"],
     "tests": TESTS}
)
mutations += [
    {
        "id": "N1",
        "edit": "lockdown_fault ignores an init event that does not report tools/mcp_servers as lists",
        "file": CLI,
        "old": "    if parse.init_unreported:\n        return code_of(\"init_unreported\", parse.init_unreported[0])\n",
        "new": "",
    },
    {
        "id": "N2",
        "edit": "an unreported mcp_servers field is not recorded (tools only)",
        "file": CLI,
        "old": "    fields = ((\"tools\", tools), (\"mcp_servers\", servers))",
        "new": "    fields = ((\"tools\", tools),)",
    },
    {
        "id": "N3",
        "edit": "an unreported tools field is not recorded (mcp_servers only)",
        "file": CLI,
        "old": "    fields = ((\"tools\", tools), (\"mcp_servers\", servers))",
        "new": "    fields = ((\"mcp_servers\", servers),)",
    },
    {
        "id": "N4",
        "edit": "a later clean init event erases an earlier unreported field",
        "file": CLI,
        "old": "    reading.init_unreported.extend(key for key, items in fields if items is None)",
        "new": "    reading.init_unreported[:] = [key for key, items in fields if items is None]",
    },
    {
        "id": "N5",
        "edit": "the breach names the last unreported field, not the first",
        "file": CLI,
        "old": "        return code_of(\"init_unreported\", parse.init_unreported[0])",
        "new": "        return code_of(\"init_unreported\", parse.init_unreported[-1])",
    },
    {
        "id": "N6",
        "edit": "a non-list tools value is read as an empty list again (_items or [] semantics)",
        "file": CLI,
        "old": "    tools = _items(event, \"tools\")\n",
        "new": "    tools = _items(event, \"tools\") or []\n",
    },
    {
        "id": "N7",
        "edit": "a missing mcp_servers field is read as an empty list again",
        "file": CLI,
        "old": "    servers = _items(event, \"mcp_servers\")\n",
        "new": "    servers = _items(event, \"mcp_servers\") or []\n",
    },
]
for m in mutations[-7:]:
    m["tests"] = TESTS
(HERE / "mutations.json").write_text(json.dumps(mutations, indent=1) + "\n", encoding="utf-8")
print(len(mutations), "mutations")
