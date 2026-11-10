#!/usr/bin/env python3
"""Scratch renderer: SI9 Route B USER RouterOS kit from design v2 routeros_kit (token substitution + macro
expansion), with the Root/Recon cleanup corrections B2-CLEAN1/2/3 and the Q13 one-at-a-time guard.
Writes ONLY into the unique current image-data-rebind cache kit directory. No RouterOS, ssh, Docker or git."""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from pathlib import Path

EV = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109")
RB = EV / "route-b"
KIT = Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\claude-si9-operating-inventory-20261109\\route-b\\current-coherent-6a24\\postserve-repair\\r2\\image-data-rebind\\root-kit-u0safe-1d1d08a8')
FROZEN = Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\claude-si9-operating-inventory-20261109\\route-b\\current-coherent-6a24\\postserve-repair\\r2\\image-data-rebind\\source-1d1d08a8')
SOURCE_HEAD = '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea'
LOG_MIN_LINES = 4096
SOURCE_PINS = {'tests/unit/deploy/test_si9_route_b_controls.py': 'c788d88fc75de6063faf17bfefb5c4235469102e90af7b4389f37647f1d49e7b', 'scripts/linux_si9_root_control.py': '704ecd32e8e6448d74562569ef85637acbfdd445392ed04e1a6bd26a9722d114'}
SCRATCH = Path(__file__).resolve().parent

PINS = {
    "design": (EV / "CLAUDE_SI9_ROUTE_B_DESIGN_V2.json", "3c4372301d85c697b1ba679916eecf4c4557d27b058fef6510df2c1b9766f821"),
    "root_q1_q15": (EV / "ROOT_ROUTE_B_Q1_Q15_DISPOSITION.json", "948ffcbc81986ce78829b8478f55a7b29cd8d28c1a27599a7ee5b3d790cfae52"),
    "recon_cleanup": (EV / "RECON_ROUTE_B_CLEANUP_REVIEW.json", "3d7f90db7394374099f8c56d2458dedb14f5f3d889d7510b445ec55ea964b2b2"),
    "build_record": (Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\claude-si9-operating-inventory-20261109\\route-b\\current-coherent-6a24\\postserve-repair\\r2\\image-build\\IMAGE_BUILD_RECORD.json'), "e78fb4cacf235403b55eb6645b020740431cc687e5e744bae7bcbaf58b05d22c"),
    "static_census": (Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\claude-si9-operating-inventory-20261109\\route-b\\current-coherent-6a24\\postserve-repair\\r2\\image-build\\IMAGE_STATIC_CENSUS.json'), "56e6faf9e41356fd0e4d7d7ec73e80b8bc2e15c327dc0375149f82a3b99545ff"),
    "kat_fixture": (FROZEN / "tests/fixtures/vault/linux_vault_v1.json", "e96062b023ee2f976f43f5dd4fd906833ed610d29945b494761d192d5f4b8447"),
    "uid_source_packet": (Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\claude-si9-operating-inventory-20261109\\route-b\\current-coherent-6a24\\postserve-repair\\r2\\image-data-rebind\\UID_IMAGE_DATA_FROZEN.json'), "10d78de5ee2e1597d8d400eb4349e08e3e74965ba40fef6a48d77b954d35af3f"),
    "uid_source_successor": (Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\claude-si9-operating-inventory-20261109\\route-b\\current-coherent-6a24\\postserve-repair\\r2\\image-data-rebind\\UID_IMAGE_DATA_SOURCE_PROOF.json'), "0d64e69d31abc5ddeb42751fbf81bda66aa4fb997b8eb255193eb15ff175b760"),
    "native_table_values": (FROZEN / "NATIVE_TABLES.json", "50319d8aa86dafdda44ed8608a8bdddd2b947d4c5f5d71c2acab346c0f79949b"),
    "driver": (RB / "si9b_judge.py", "910ae811780b0d8a1f2e5229e111abe198493d5f33a8a2dc260fcd53d097ce30"),
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


RAW = {}
for key, (path, digest) in PINS.items():
    RAW[key] = path.read_bytes()
    if sha(RAW[key]) != digest:
        sys.exit(f"PIN MISMATCH {key} {path}")

design = json.loads(RAW["design"])
record = json.loads(RAW["build_record"])
census = json.loads(RAW["static_census"])
export = record["steps"]["7_export"]
R8, BYTES, TAR_SHA = str(export["R8"]), int(export["bytes"]), str(export["sha256"])
assert TAR_SHA[:8] == R8 and census["verdict"] == "CENSUS_GREEN" and census["counts"]["FAIL"] == 0
assert census["inputs"]["record"]["sha256"] == PINS["build_record"][1]
KAT = json.loads(RAW["kat_fixture"])["tvk1"]["text"]
assert re.fullmatch(r"[A-Za-z0-9.]{55}", KAT)  # F12: no RouterOS quoting hazard

# Frozen route B source: the native tables (kit names, step-4 pins) and the root-control pins.
TESTS = FROZEN / "tests/unit/deploy/test_si9_route_b_controls.py"
CONTROL = FROZEN / "scripts/linux_si9_root_control.py"
for source, relative in ((TESTS, "tests/unit/deploy/test_si9_route_b_controls.py"), (CONTROL, "scripts/linux_si9_root_control.py")):
    assert sha(source.read_bytes()) == SOURCE_PINS[relative], ("SOURCE_PIN_MISMATCH", source)
tree = ast.parse(TESTS.read_bytes())
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_si9b_tables")
ret = next(n for n in ast.walk(fn) if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict))
TABLES = {}
for k, v in zip(ret.value.keys, ret.value.values, strict=True):
    name = ast.literal_eval(k) if k is not None else None
    if name in ("kit", "kit_stage1", "w_bound", "import_line", "tar", "sockets"):
        TABLES[name] = ast.literal_eval(v)
W_BOUND = TABLES["w_bound"]
assert W_BOUND == "KEY_MISSING" and TABLES["import_line"] == "entries: 0"
assert '"w_bound": "KEY_MISSING"' in CONTROL.read_text(encoding="utf-8")
NATIVE_KIT = list(TABLES["kit"])
NATIVE_TABLE_VALUES = json.loads(RAW["native_table_values"])
assert NATIVE_TABLE_VALUES["kit"] == NATIVE_KIT
assert NATIVE_TABLE_VALUES["kit_stage1"] == list(TABLES["kit_stage1"]) == ["01-setup.rsc"]
assert NATIVE_TABLE_VALUES["tool_sha256"]["probe.sh"] == "0d9974cdb6d02127161a631f887f86fab353895fea27ad21787538372fbf462a"
assert all(sha(text.encode("ascii")) == NATIVE_TABLE_VALUES["tool_sha256"][name] for name, text in NATIVE_TABLE_VALUES["tools"].items())

K = design["routeros_kit"]
T = {key.split(" ")[0]: lines for key, lines in K["files"].items()}
LOGPRINT = K["LOGPRINT"].split("   (")[0].strip()
assert LOGPRINT == '/log/print where message~"SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-"'
XFER = "nvme1/test/data/si9b-xfer/kit/"
RUN_DIR = f"nvme1/test/data/si9b-{R8}"
OLD_RUN_DIR = f"nvme1/test/si9b-{R8}"
TAR_RO = f"nvme1/trader-vps-si9b-{R8}-arm64.tar"


def V(name: str, arg: str | None = None) -> str:
    return f"<<VERIFY:{name}:{arg}>>" if arg else f"<<VERIFY:{name}>>"


def tok(line: str, var: str = "c") -> str:
    out = line.replace("{R8}", R8).replace("{BYTES}", str(BYTES)).replace("{KAT}", KAT).replace("{W_BOUND}", W_BOUND)
    out = out.replace("nvme1/test/si9b-", "nvme1/test/data/si9b-")
    out = out.replace("{V_STOPPED for $s}", V("V_STOPPED", "$s")).replace("{V_STOPPED}", V("V_STOPPED", "$" + var))
    out = out.replace("{V_HC_PROPS}", V("V_HC_PROPS")).replace("{V_HC_SHOW}", V("V_HC_SHOW", "$" + var))
    for token in ("{R8}", "{BYTES}", "{KAT}", "{W_BOUND}", "{V_"):
        assert token not in out, (token, line)
    return out


def waitstop(ind: str, c: str, tag: str, n: str) -> list[str]:
    return [
        ind + "{",
        ind + "  :local st false",
        ind + f"  :for i from=1 to={n} do={{ :if ($st = false) do={{ :delay 5s; :if ({V('V_STOPPED', '$' + c)}) do={{ :set st true }} }} }}",
        ind + f'  :if ($st = false) do={{ :error "SI9B_STOP_TIMEOUT {tag}" }}',
        ind + "}",
    ]


def expand(line: str) -> list[str]:
    m = re.fullmatch(r"(\s*)(POLL|WAITSTOP|STOP|FIND)\((.*)\)\s*", line)
    if not m:
        return [line]
    ind, macro, args = m.group(1), m.group(2), [a.strip() for a in m.group(3).split(",")]
    if macro == "POLL":
        c, w, tag = args
        return [
            ind + "{",
            ind + f'  :log info "SI9B-MARK {R8} {tag}"',
            ind + f"  /container/start ${c}",
            ind + "  :local ok false",
            ind + f'  :for i from=1 to=24 do={{ :if ($ok = false) do={{ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK {R8} {tag}"]] != 1) do={{ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE {tag}" }}; :local seen false; :foreach entry in=[/log/find] do={{ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "{w}")) do={{ :set ok true }}; :if ($msg = "SI9B-MARK {R8} {tag}") do={{ :set seen true }} }} }} }}',
            ind + f'  :if ($ok = false) do={{ :error "SI9B_READY_TIMEOUT {tag}" }}',
            ind + "}",
        ]
    if macro == "WAITSTOP":
        c, tag, n = args
        return waitstop(ind, c, tag, n)
    if macro == "STOP":
        c, tag = args
        return [
            ind + "{",
            ind + f'  :log info "SI9B-MARK {R8} stop {tag}"',
            ind + f"  /container/stop ${c}",
            *waitstop(ind + "  ", c, tag, "12"),
            ind + "}",
        ]
    c, name = args  # FIND
    return [
        ind + f':local {c} [/container/find where name="{name}"]',
        ind + f':if ([:len ${c}] != 1) do={{ :error "SI9B_NOT_UNIQUE {name}" }}',
        ind + f':if (!({V("V_STOPPED", "$" + c)})) do={{ :error "SI9B_NOT_STOPPED {name}" }}',
    ]


ONE = [
    "# Q13: at most one trader-si9b container runs at a time; all four must be stopped before this file starts one.",
    ':foreach n in={"trader-si9b-ws";"trader-si9b-wsx";"trader-si9b-sbox";"trader-si9b-probe"} do={ :local o '
    '[/container/find where name=$n]; :if ([:len $o] != 1) do={ :error ("SI9B_NOT_UNIQUE " . $n) }; :if (!('
    + V("V_STOPPED", "$o")
    + ')) do={ :error ("SI9B_ONE_AT_A_TIME_REFUSED " . $n) } }',
]

ONE[1] = ONE[1].replace(
    ':if (!(',
    "; ".join(
        f':if ($n = "trader-si9b-{role}") do={{ :if ([:tostr $o] != {V("OWN_CONTAINER_ID", "trader-si9b-" + role)}) do={{ :error "SI9B_ORIGINAL_U1_ID_REQUIRED container trader-si9b-{role}" }} }}'
        for role in ("ws", "wsx", "sbox", "probe")
    ) + '; :if (!(', 1,
)


def header(step: str, verbose: bool) -> list[str]:
    how = "verbose=yes" if verbose else "WITHOUT verbose=yes"
    return [f"# SI9 ROUTE B TEST ONLY, run {R8}, {step}. HUMAN execution only after the Root ACK of the final rendered kit; import {how}."]


def render(name: str, step: str, *, one: bool, verbose: bool = True) -> list[str]:
    lines = T[name]
    assert lines[0] == "{" and lines[-1] == "}", name
    out = ["{", *header(step, verbose)]
    if one:
        out += ONE
    for line in lines[1:-1]:
        var = "s" if "FIND(s" in line or "(s," in line else "c"
        for piece in expand(line):
            out.append(tok(piece, var))
    return [*out, "}"]


files: dict[str, list[str]] = {}

# 01-setup.rsc: design text, tokens only (holds the public test env values: import without verbose).
setup = ["{"]
for line in T["01-setup.rsc"][1:-1]:
    if line.startswith("/file/add") or "SI9B_FRESH_EXISTS_PRESERVE_IT" in line:
        continue
    if "SI9B_RUN_DIR_EXISTS_PRESERVE_IT" in line:
        setup.append(f':if ([:len [/file/find where (name="{OLD_RUN_DIR}" or name="/{OLD_RUN_DIR}")]] != 0) do={{ :error "SI9B_RUN_DIR_EXISTS_PRESERVE_IT" }}')
        setup.append(f':local prepared [/file/find where (name="{RUN_DIR}" or name="/{RUN_DIR}")]')
        setup.append(':if ([:len $prepared] != 1) do={ :error "SI9B_PREPARED_RUN_DIR_REQUIRED" }')
        setup.append(f':if ([/file/get $prepared type] != {V("DIR_TYPE")}) do={{ :error "SI9B_PREPARED_RUN_DIR_REQUIRED" }}')
        continue
    setup.append(tok(line))
    if line.startswith("# SI9 ROUTE B TEST ONLY"):
        setup.append("# Import WITHOUT verbose=yes: this file holds the public test env values (never echoed). Run only after the exact-size image copy (U1).")
mount_sources = sorted(set(re.findall(r"^/container/mounts/add list=\S+ src=(\S+)", "\n".join(setup), re.M)))
fresh_sources = {f"nvme1/test/data/si9b/fresh/{n}" for n in ("si", "out")}
existing_sources = sorted(set(mount_sources) | {"nvme1/test/data/si9b/fresh", RUN_DIR, *[RUN_DIR + "/" + n for n in ("ws", "wsx", "sbox", "probe", "layers")]})
native_prepared_sources = {"nvme1/test/data/si9b/" + row[0] for row in NATIVE_TABLE_VALUES["rows"] if row[1] == "dir"}
native_prepared_sources |= {RUN_DIR + ("/" + name if name else "") for name in NATIVE_TABLE_VALUES["opaque_rows"]}
assert set(existing_sources) == native_prepared_sources
source_guards = [
    f':if ([:len [/file/find where (name="{src}" or name="/{src}")]] != 1) do={{ :error "SI9B_LAYOUT_ABSENT {src}" }}'
    for src in existing_sources
]
first_effect = next(i for i, line in enumerate(setup) if line.startswith("/interface/veth/add"))
setup[first_effect:first_effect] = source_guards
first_mount = next(i for i, line in enumerate(setup) if line.startswith("/container/mounts/add"))
setup[first_mount:first_mount] = [
    f':if ([:len [/file/find where (name="{src}" or name="/{src}")]] != 1) do={{ :error "SI9B_LAYOUT_ABSENT {src}" }}'
    for src in mount_sources
]
files["01-setup.rsc"] = [*setup, "}"]
files["02-probe.rsc"] = render("02-probe.rsc", "U2", one=True)
files["02-probe.rsc"] = [V("V_HC_SHOW", "$c") if "SI9B-HCSHOW" in line else line for line in files["02-probe.rsc"]]
assert files["02-probe.rsc"][-3] == "}"
files["02-probe.rsc"][-3:-3] = [
    '  /container/print detail where name="trader-si9b-probe"',
    f'  :local marker ("SI9B-MARK {R8} U2 " . $L)',
    '  :if ([:len [/log/find where message=$marker]] != 1) do={ :error "SI9B_LOG_WINDOW_INCOMPLETE" }',
    '  :local seen false',
    '  :local count 0',
    '  :local results 0',
    '  :local resultZero false',
    f'  :put ("SI9B-LOG-WINDOW-BEGIN {R8} U2 " . $L)',
    '  :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($msg = $marker) do={ :set seen true }; :if ($seen && ($msg ~ "SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-")) do={ :put $msg; :set count ($count + 1); :if ($msg ~ "SI9B-PROBE-RESULT child ") do={ :set results ($results + 1); :if ($msg ~ "SI9B-PROBE-RESULT child 0\\$") do={ :set resultZero true } } } }',
    f'  :put ("SI9B-LOG-WINDOW-END {R8} U2 " . $L . " lines " . $count)',
    '  :if (($results != 1) || ($resultZero = false)) do={ :error "SI9B_PROBE_CHILD_WAIT_REQUIRED" }',
]
files["02-probe.rsc"][-2] = ':put "SI9B_U2_DONE: all per-probe windows printed; save whole transcript, no duplicate LOGPRINT"'
files["03-ws-first.rsc"] = render("03-ws-first.rsc", "U3", one=True)
files["04-ws-restart-ws3.rsc"] = render("04-ws-restart-ws3.rsc", "U4", one=True)
files["05-wsx-fresh-sbun.rsc"] = render("05-wsx-fresh-sbun.rsc", "U5", one=True)
files["06-sbox-neg.rsc"] = render("06-sbox-neg.rsc", "U6", one=True)
files["07-sbox-pos.rsc"] = render("07-sbox-pos.rsc", "U7", one=True)
files["08-sbox-restart.rsc"] = render("08-sbox-restart.rsc", "U8", one=True)
files["05-wsx-fresh-sbun.rsc"] = [line.replace("(" + V("V_STOPPED", "$s") + ") do={ :error \"SI9B_SBUN_NOT_RUNNING\"", "(!(" + V("V_RUNNING", "$s") + ")) do={ :error \"SI9B_SBUN_NOT_RUNNING\"") for line in files["05-wsx-fresh-sbun.rsc"]]
for n in ("ws", "wsx", "sbox", "probe"):
    stop = [line.replace("<n>", n) for line in T["S-ws.rsc"]]
    out = ["{", *header(f"stop helper S-{n}", True)]
    for line in stop[1:-1]:
        out += [tok(piece) for piece in expand(line)]
    files[f"S-{n}.rsc"] = [*out, "}"]

# --- 09-rollback.rsc: design text with B2-CLEAN3 (mode in every mount block) and B2-CLEAN2 (value per env) ---
created_mounts = re.findall(r"^/container/mounts/add list=(\S+) src=(\S+) dst=(\S+) mode=(rw|ro)$", "\n".join(files["01-setup.rsc"]), re.M)
created_envs = re.findall(r'^/container/envs/add list=(\S+) key=(\S+) value=(?:"([^"]*)"|(\S+))$', "\n".join(files["01-setup.rsc"]), re.M)
assert len(created_mounts) == 41 and len(created_envs) == 5
mode_of = {(lst, dst): (src, mode) for lst, src, dst, mode in created_mounts}
assert len(mode_of) == 41
d09 = [tok(line) for line in T["09-rollback.rsc"]]
assert d09[0] == "{" and d09[-1] == "}" and len(d09) == 52
block = re.compile(
    r'\{ :local m \[/container/mounts/find where list="(?P<l>[^"]+)" and dst="(?P<d>[^"]+)"\]; '
    r':if \(\[:len \$m\] > 1\) do=\{ :error "SI9B_MOUNT_NOT_UNIQUE (?P=l) (?P=d)" \}; :if \(\[:len \$m\] = 1\) do=\{ '
    r':local s \[/container/mounts/get \$m src\]; :if \(\(\$s != "(?P<s>[^"]+)"\) && \(\$s != "/(?P=s)"\)\) do=\{ '
    r':error "SI9B_FOREIGN_MOUNT (?P=l) (?P=d)" \}; /container/mounts/remove \$m \} \}'
)
mount_blocks = []
seen = set()
for line in d09[6:47]:
    m = block.fullmatch(line)
    assert m, line
    key = (m["l"], m["d"])
    src, mode = mode_of[key]
    assert m["s"] == src and key not in seen
    seen.add(key)
    old = f'"SI9B_FOREIGN_MOUNT {key[0]} {key[1]}" }}; /container/mounts/remove $m }} }}'
    new = (f'"SI9B_FOREIGN_MOUNT {key[0]} {key[1]}" }}; :if ([/container/mounts/get $m mode] != "{mode}") do={{ '
           f':error "SI9B_FOREIGN_MOUNT_MODE {key[0]} {key[1]}" }}; /container/mounts/remove $m }} }}')
    assert line.count(old) == 1
    mount_blocks.append(line.replace(old, new))
assert seen == set(mode_of)
line49 = d09[48]
packed = re.findall(r'"(si9b-[a-z]+),([A-Z_]+)"', line49)
assert [(lst, key) for lst, key, *_ in created_envs] == packed, (packed, created_envs)
env_blocks = []
for lst, key, quoted, bare in created_envs:
    value = quoted or bare
    assert re.fullmatch(r"[A-Za-z0-9.\-]+", value)
    env_blocks.append(
        f'{{ :local e [/container/envs/find where list="{lst}" and key="{key}"]; :if ([:len $e] > 1) do={{ :error '
        f'"SI9B_ENV_NOT_UNIQUE {lst} {key}" }}; :if ([:len $e] = 1) do={{ :if ([/container/envs/get $e value] != '
        f'"{value}") do={{ :error "SI9B_FOREIGN_ENV {lst} {key}" }}; /container/envs/remove $e }} }}'
    )
files["09-rollback.rsc"] = [
    "{",
    *header("U9 first file; conditional rollback only with original U1 IDs/fields and saved failure evidence", False),
    "# It holds the public test env values it compares, so it is imported WITHOUT verbose=yes; no line prints a value.",
    d09[1],
    "# B2-CLEAN3: each of the 41 mount rows is removed only when list, dst, src (either slash form) AND the created mode match;",
    "# a changed row is retained and refused (SI9B_FOREIGN_MOUNT or SI9B_FOREIGN_MOUNT_MODE with list and dst only).",
    "# B2-CLEAN2: each of the 5 env rows is removed only when list, key AND the created value match; a changed row is",
    "# retained and refused (SI9B_FOREIGN_ENV with list and key only, never the value).",
    *d09[2:6],
    *mount_blocks,
    d09[47],
    ':if ([:len [/container/find where envlists~"si9b-"]] != 0) do={ :error "SI9B_ENV_STILL_REFERENCED" }',
    *env_blocks,
    *d09[49:52],
]
assert files["09-rollback.rsc"][-2] == f':put "SI9B_OWN_CONFIG_REMOVED run {R8}"'

# U1 identity DATA: final-only literals, never populated from a later same-shape candidate.
D = chr(36)


def owned_id(menu: str, variable: str, token: str, arg: str, selection: str,
             label: str, duplicate: str, *, absent: bool) -> str:
    want = V(token, arg)
    present = f':if ([:tostr {D}{variable}] != {want}) do={{ :error "SI9B_ORIGINAL_U1_ID_REQUIRED {label}" }}'
    if absent:
        missing = (f':foreach oldId in=[{menu}/find] do={{ :if ([:tostr $oldId] = {want}) do={{ '
                   f':error "SI9B_ORIGINAL_U1_ID_REQUIRED {label}" }} }}')
        check = (f':if ([:len {D}{variable}] > 1) do={{ :error "{duplicate}" }}; '
                 f':if ([:len {D}{variable}] = 1) do={{ {present} }} else={{ {missing} }}')
    else:
        check = f':if ([:len {D}{variable}] != 1) do={{ :error "{duplicate}" }}; {present}'
    return f'{{ :local {variable} [{menu}/find where {selection}]; {check} }}'


def role_id(name: str, target: str | None = None) -> str:
    guard = owned_id("/container", "issuedRole", "OWN_CONTAINER_ID", name,
                     f'name="{name}"', "container " + name, "SI9B_NOT_UNIQUE " + name, absent=False)
    if target is not None:
        assert target in ("c", "s")
        guard += f'; :if ([:tostr {D}{target}] != {V("OWN_CONTAINER_ID", name)}) do={{ :error "SI9B_ORIGINAL_U1_ID_REQUIRED target {name}" }}'
    # Existing role fields and the original config are immutable during the bounded script transitions.
    guard += f'; {{ :local issuedRole [/container/find where name="{name}"]; :if (([:len $issuedRole] != 1) || ([:tostr $issuedRole] != {V("OWN_CONTAINER_ID", name)})) do={{ :error "SI9B_ORIGINAL_U1_ID_REQUIRED container {name}" }}; '
    for field, token in (("root-dir", "OWN_ROOT"), ("layer-dir", "OWN_LAYER"), ("interface", "OWN_INTERFACE")):
        guard += f':if ([/container/get $issuedRole {field}] != {V(token, name)}) do={{ :error "SI9B_ORIGINAL_U1_FIELDS_REQUIRED {name} {field}" }}; '
    guard += f':if ([{V("OWN_IMAGE_GET", "$issuedRole")}] != {V("OWN_IMAGE", name)}) do={{ :error "SI9B_ORIGINAL_U1_FIELDS_REQUIRED {name} image" }}; '
    guard += f':if (([/container/config/get layer-dir] != {V("OWN_CONFIG_LAYER")}) || ([/container/config/get tmpdir] != {V("OWN_CONFIG_TMP")})) do={{ :error "SI9B_ORIGINAL_U1_FIELDS_REQUIRED config" }} }}'
    return guard


ID_OBJECTS = []
for role in ("ws", "wsx", "sbox", "probe"):
    name = "trader-si9b-" + role
    ID_OBJECTS.append(("/container", "c", "OWN_CONTAINER_ID", name, f'name="{name}"',
                       "container " + name, "SI9B_NOT_UNIQUE " + role))
for lst, src, dst, mode in created_mounts:
    ID_OBJECTS.append(("/container/mounts", "m", "OWN_MOUNT_ID", lst + "," + dst,
                       f'list="{lst}" and dst="{dst}"', "mount " + lst + " " + dst,
                       "SI9B_MOUNT_NOT_UNIQUE " + lst + " " + dst))
for lst, key, quoted, bare in created_envs:
    ID_OBJECTS.append(("/container/envs", "e", "OWN_ENV_ID", lst + "," + key,
                       f'list="{lst}" and key="{key}"', "env " + lst + " " + key,
                       "SI9B_ENV_NOT_UNIQUE " + lst + " " + key))
for role in ("ws", "wsx", "sbox", "probe"):
    name = "veth-si9b-" + role
    ID_OBJECTS.append(("/interface/veth", "v", "OWN_VETH_ID", name, f'name="{name}"',
                       "veth " + name, "SI9B_IFACE_NOT_UNIQUE " + role))
assert len(ID_OBJECTS) == 54
first_remove = next(i for i, line in enumerate(files["09-rollback.rsc"]) if "/container/remove" in line)
files["09-rollback.rsc"][first_remove:first_remove] = [owned_id(*obj, absent=True) for obj in ID_OBJECTS]
# Property validation remains behind the complete identity preflight and before any removal.
first_remove = next(i for i, line in enumerate(files["09-rollback.rsc"]) if "/container/remove" in line)
files["09-rollback.rsc"][first_remove:first_remove] = [
    f'{{ :local optionalRole [/container/find where name="trader-si9b-{role}"]; :if ([:len $optionalRole] = 1) do={{ {role_id("trader-si9b-" + role)} }} }}'
    for role in ("ws", "wsx", "sbox", "probe")
]
for index, line in enumerate(files["09-rollback.rsc"]):
    if line.startswith(":foreach n in=") and "/container/remove" in line:
        needle = ":local r [/container/get $c root-dir]"
        cases = "; ".join(
            f':if ($n = "{role}") do={{ {role_id("trader-si9b-" + role, "c")} }}'
            for role in ("ws", "wsx", "sbox", "probe"))
        assert line.count(needle) == 1
        files["09-rollback.rsc"][index] = line.replace(needle, cases + "; " + needle)
    elif line.startswith(":foreach n in=") and "/interface/veth/remove" in line:
        needle = ':if ([/interface/veth/get $v comment]'
        cases = "; ".join(
            f':if ($n = "{role}") do={{ :if ([:tostr $v] != {V("OWN_VETH_ID", "veth-si9b-" + role)}) do={{ :error "SI9B_ORIGINAL_U1_ID_REQUIRED veth veth-si9b-{role}" }} }}'
            for role in ("ws", "wsx", "sbox", "probe"))
        assert line.count(needle) == 1
        files["09-rollback.rsc"][index] = line.replace(needle, cases + "; " + needle)
    elif line.startswith("{ :local m ") and "/container/mounts/remove" in line:
        match = re.search(r'list="([^"]+)" and dst="([^"]+)"', line)
        assert match
        guard = f':if ([:tostr $m] != {V("OWN_MOUNT_ID", match[1] + "," + match[2])}) do={{ :error "SI9B_ORIGINAL_U1_ID_REQUIRED mount {match[1]} {match[2]}" }}; '
        files["09-rollback.rsc"][index] = line.replace(":local s [/container/mounts/get", guard + ":local s [/container/mounts/get")
    elif line.startswith("{ :local e ") and "/container/envs/remove" in line:
        match = re.search(r'list="([^"]+)" and key="([^"]+)"', line)
        assert match
        guard = f':if ([:tostr $e] != {V("OWN_ENV_ID", match[1] + "," + match[2])}) do={{ :error "SI9B_ORIGINAL_U1_ID_REQUIRED env {match[1]} {match[2]}" }}; '
        files["09-rollback.rsc"][index] = line.replace(":if ([/container/envs/get", guard + ":if ([/container/envs/get")

ROLE_TARGETS = {"02-probe.rsc": {"c": "probe"}, "03-ws-first.rsc": {"c": "ws"},
                "04-ws-restart-ws3.rsc": {"c": "ws"}, "05-wsx-fresh-sbun.rsc": {"c": "wsx", "s": "sbox"},
                "06-sbox-neg.rsc": {"c": "sbox"}, "07-sbox-pos.rsc": {"c": "sbox"},
                "08-sbox-restart.rsc": {"c": "sbox"},
                **{f"S-{role}.rsc": {"c": role} for role in ("ws", "wsx", "sbox", "probe")}}
for name, targets in ROLE_TARGETS.items():
    output = []
    initial = [role_id("trader-si9b-" + role) for role in
               (("ws", "wsx", "sbox", "probe") if name[:2].isdigit() else tuple(targets.values()))]
    inserted = False
    for line in files[name]:
        if not inserted and not line.startswith(("{", "#")):
            output.extend(initial)
            inserted = True
        if "/container/" in line and any(verb in line for verb in ("/container/set ", "/container/start ", "/container/stop ")):
            found = re.findall(r"/container/(?:set|start|stop) \$(c|s)", line)
            assert found, (name, line)
            for var in sorted(set(found)):
                output.append(role_id("trader-si9b-" + targets[var], var))
        output.append(line)
        found_target = re.match(r'\s*:local (c|s) \[/container/find where name="([^"]+)"\]', line)
        if found_target:
            output.append(role_id(found_target[2], found_target[1]))
    assert inserted
    files[name] = output

SCRIPT_ENTRY = {
    "02-probe.rsc": {"probe": ("si9b-ws", "")},
    "03-ws-first.rsc": {"ws": ("si9b-ws", "si9b-ws")},
    "04-ws-restart-ws3.rsc": {"ws": ("si9b-ws", "si9b-ws")},
    "05-wsx-fresh-sbun.rsc": {"wsx": ("si9b-wsxpos", "si9b-ws"), "sbox": ("si9b-sbun", "si9b-sbox")},
    "06-sbox-neg.rsc": {"sbox": ("si9b-sbun", "si9b-sbox")},
    "07-sbox-pos.rsc": {"sbox": ("si9b-sbrw", "si9b-sbox")},
    "08-sbox-restart.rsc": {"sbox": ("si9b-sb", "si9b-sbox")},
}
for name, initial in SCRIPT_ENTRY.items():
    state = {role: tuple(json.dumps(value) for value in values) for role, values in initial.items()}
    output = []
    if name == "02-probe.rsc":
        # This local DATA follows the actual prior L assignment, not an accepted-state union.
        state["probe"] = ("$previousProbeMount", V("OWN_INITIAL_ENVLIST", "trader-si9b-probe"))
    for line in files[name]:
        if name == "02-probe.rsc" and line.startswith(":foreach L in="):
            output.append(':local previousProbeMount "si9b-ws"')
        call = re.search(r"/container/(set|start) \$(c|s)", line)
        if call:
            verb, var = call.groups()
            role = ROLE_TARGETS[name][var]
            mount, env = state[role]
            output.append(f':if (([/container/get {D}{var} mountlists] != {mount}) || ([/container/get {D}{var} envlists] != {env})) do={{ :error "SI9B_SCRIPTED_TRANSITION_REQUIRED trader-si9b-{role}" }}')
        output.append(line)
        if call and call[1] == "set":
            role = ROLE_TARGETS[name][call[2]]
            mount, env = state[role]
            for field, value in re.findall(r"(mountlists|envlists)=(\$L|[A-Za-z0-9-]+)", line):
                if field == "mountlists":
                    if value == "$L":
                        output.append(":set previousProbeMount $L")
                        mount = "$previousProbeMount"
                    else:
                        mount = json.dumps(value)
                else:
                    env = json.dumps(value)
            state[role] = (mount, env)
    files[name] = output

capture = ["{", "# Read-only original U1 object IDs; keep the complete transcript before final rendering."]
for menu, var, token, arg, selection, label, duplicate in ID_OBJECTS:
    capture.append(f'{{ :local {var} [{menu}/find where {selection}]; :if ([:len {D}{var}] != 1) do={{ :error "{duplicate}" }}; :put ("SI9B-U1-ID {label} " . [:tostr {D}{var}]) }}')
for role in ("ws", "wsx", "sbox", "probe"):
    name = "trader-si9b-" + role
    capture.append(f'{{ :local issuedRole [/container/find where name="{name}"]; :if ([:len $issuedRole] != 1) do={{ :error "SI9B_NOT_UNIQUE {name}" }}; :put ("SI9B-U1-FIELDS {name} root " . [/container/get $issuedRole root-dir] . " layer " . [/container/get $issuedRole layer-dir] . " interface " . [/container/get $issuedRole interface] . " mountlists " . [/container/get $issuedRole mountlists] . " envlists " . [/container/get $issuedRole envlists] . " image " . [{V("OWN_IMAGE_GET", "$issuedRole")}]) }}')
capture.append(':put ("SI9B-U1-CONFIG layer " . [/container/config/get layer-dir] . " tmp " . [/container/config/get tmpdir])')
capture.append("}")
files["U1-identities.txt"] = capture

# --- 10-files.rsc: B2-CLEAN1 ---
def census(getter: str, label: str) -> str:
    return (
        f"{{ :local p [:tostr {getter}]; :if ([:pick $p 0 1] = \"/\") do={{ :set p [:pick $p 1 [:len $p]] }}; "
        f':local q ("/" . $p . "/"); :if (([:typeof [:find $q "//" -1]] != "nil") || ([:typeof [:find $q "/./" -1]] != "nil") '
        f'|| ([:typeof [:find $q "/../" -1]] != "nil") || ([:pick $q 0 [:len $Rq]] = $Rq) || ([:pick $Rq 0 [:len $q]] = $q)) '
        f"do={{ :set refs ($refs + 1); :put ({label}) }} }}"
    )


def carrier_checks(ind: str = "") -> list[str]:
    # Finite U0/U1/native accepted binding, not a generic ancestor exception.
    return [ind + line for line in [
        ':local carrier [/container/find where name="trader-test"]',
        f':if (([:len $carrier] != 1) || ([:tostr $carrier] != {V("CARRIER_CONTAINER_ID")})) do={{ :error "SI9B_CARRIER_CHANGED_HELD" }}',
        f':if (([/container/get $carrier root-dir] != {V("CARRIER_ROOT")}) || ([/container/get $carrier mountlists] != {V("CARRIER_LISTS")}) || ([{V("CARRIER_IMAGE_GET", "$carrier")}] != {V("CARRIER_IMAGE")})) do={{ :error "SI9B_CARRIER_CHANGED_HELD" }}',
        f':local carrierMount [/container/mounts/find where list={V("CARRIER_LIST")} and dst="/data"]',
        f':if (([:len $carrierMount] != 1) || ([:tostr $carrierMount] != {V("CARRIER_MOUNT_ID")})) do={{ :error "SI9B_CARRIER_CHANGED_HELD" }}',
        f':if (([/container/mounts/get $carrierMount src] != {V("CARRIER_SRC")}) || ([/container/mounts/get $carrierMount mode] != {V("CARRIER_MODE")})) do={{ :error "SI9B_CARRIER_CHANGED_HELD" }}',
        ':local carrierSrc [:tostr [/container/mounts/get $carrierMount src]]',
        ':if ([:pick $carrierSrc 0 1] = "/") do={ :set carrierSrc [:pick $carrierSrc 1 [:len $carrierSrc]] }',
        ':if ($carrierSrc != "nvme1/test/data") do={ :error "SI9B_CARRIER_CHANGED_HELD" }',
        f':local issuedRun [/file/find where (name="{RUN_DIR}" or name="/{RUN_DIR}")]',
        ':if ([:len $issuedRun] > 1) do={ :error "SI9B_RUN_DIR_NOT_UNIQUE_HELD" }',
        f':if (([:len $issuedRun] = 1) && ([:tostr $issuedRun] != {V("RUN_DIR_ID")})) do={{ :error "SI9B_RUN_DIR_CHANGED_HELD" }}',
    ]]


files["10-files.rsc"] = [
    "{",
    *header("U9 second file", True),
    f"# Only after 09-rollback.rsc printed SI9B_OWN_CONFIG_REMOVED run {R8} AND after the written Root disposition (Q15).",
    "# B2-CLEAN1: the run directory (root-dirs and the shared layer-dir) is removed only when TWO complete censuses agree:",
    "# no container of ANY name has a root-dir or layer-dir, and no mount row except the EXACT original test carrier has a src, that is equal to,",
    "# under or above the run directory by whole path components (one leading slash is the only other accepted form; an",
    "# empty or non-canonical path counts as a reference), the run directory is exactly one directory entry whose direct",
    "# entries are only ws, wsx, sbox, probe and layers (made by its own four containers), and the entry is unchanged",
    "# between the passes. Otherwise it is KEPT as explicit cleanup debt (an error word ending in _HELD); nothing is forced.",
    ':if ([:len [/container/find where name~"^trader-si9b-"]] != 0) do={ :error "SI9B_CONTAINERS_STILL_PRESENT" }',
    *carrier_checks(),
    f':local t [/file/find where (name="{TAR_RO}" or name="/{TAR_RO}")]',
    ':if ([:len $t] > 1) do={ :error "SI9B_TAR_NOT_UNIQUE" }',
    f':if ([:len $t] = 1) do={{ :if ([/file/get $t size] != {BYTES}) do={{ :error "SI9B_FOREIGN_TAR" }}; /file/remove $t }}',
    f':for wait from=1 to=12 do={{ :if ([:len [/file/find where (name="{TAR_RO}" or name="/{TAR_RO}")]] != 0) do={{ :delay 5s }} }}',
    f':if ([:len [/file/find where (name="{TAR_RO}" or name="/{TAR_RO}")]] != 0) do={{ :error "SI9B_TAR_STILL_PRESENT_HELD" }}',
    f':put "SI9B_TAR_ABSENT run {R8}"',
    f':local R "{RUN_DIR}"',
    ':local Rq ("/" . $R . "/")',
    ':local first "none"',
    ":for pass from=1 to=2 do={",
    "  :local refs 0",
    *carrier_checks("  "),
    "  :local carrierRefs 0",
    "  :foreach c in=[/container/find] do={",
    "    " + census("[/container/get $c root-dir]", '"SI9B-RUNDIR-REF root-dir " . [/container/get $c name]'),
    "    " + census("[/container/get $c layer-dir]", '"SI9B-RUNDIR-REF layer-dir " . [/container/get $c name]'),
    "  }",
    "  :foreach m in=[/container/mounts/find] do={",
    '    :if ([:tostr $m] = [:tostr $carrierMount]) do={ :set carrierRefs ($carrierRefs + 1); :put "SI9B-RUNDIR-CARRIER original trader-test /data" } else={',
    "      " + census("[/container/mounts/get $m src]", '"SI9B-RUNDIR-REF mount " . [/container/mounts/get $m list] . " " . [/container/mounts/get $m dst]'),
    "    }",
    "  }",
    "  " + census("[/container/config/get layer-dir]", '"SI9B-RUNDIR-REF config layer-dir"'),
    "  " + census("[/container/config/get tmpdir]", '"SI9B-RUNDIR-REF config tmpdir"'),
    '  :local own ""',
    "  :local foreign 0",
    f'  :foreach f in=[/file/find where name~"^/?nvme1/test/data/si9b-{R8}/[^/]+\\$"] do={{',
    "    :local n [:tostr [/file/get $f name]]",
    '    :if ([:pick $n 0 1] = "/") do={ :set n [:pick $n 1 [:len $n]] }',
    "    :local k [:pick $n ([:len $R] + 1) [:len $n]]",
    "    :local hit false",
    '    :if ([:pick $n 0 ([:len $R] + 1)] = ($R . "/")) do={ :foreach o in={"ws";"wsx";"sbox";"probe";"layers"} do={ :if ($k = $o) do={ :set hit true } } }',
    '    :if ($hit) do={ :set own ($own . " " . $k) } else={ :set foreign ($foreign + 1); :put ("SI9B-RUNDIR-FOREIGN " . $n) }',
    "  }",
    '  :local d [/file/find where (name=$R or name=("/" . $R))]',
    '  :if ([:len $d] > 1) do={ :error "SI9B_RUN_DIR_NOT_UNIQUE_HELD" }',
    '  :local sig "absent"',
    f'  :if ([:len $d] = 1) do={{ :if ([/file/get $d type] != {V("DIR_TYPE")}) do={{ :error "SI9B_RUN_DIR_NOT_DIRECTORY_HELD" }}; :set sig ([:tostr $d] . $own) }}',
    '  :put ("SI9B-RUNDIR-CENSUS pass " . $pass . " containers " . [:len [/container/find]] . " mounts " . [:len [/container/mounts/find]] . " refs " . $refs . " foreign " . $foreign . " entries" . $own)',
    '  :if ($carrierRefs != 1) do={ :error "SI9B_CARRIER_CHANGED_HELD" }',
    '  :if ($refs != 0) do={ :error "SI9B_RUN_DIR_REFERENCED_HELD" }',
    '  :if ($foreign != 0) do={ :error "SI9B_RUN_DIR_FOREIGN_ENTRY_HELD" }',
    "  :if ($pass = 1) do={ :set first $sig } else={",
    '    :if ($sig != $first) do={ :error "SI9B_RUN_DIR_CHANGED_HELD" }',
    "    :if ([:len $d] = 1) do={ /file/remove $d }",
    "  }",
    "}",
    ':for wait from=1 to=12 do={ :if ([:len [/file/find where (name=$R or name=("/" . $R))]] != 0) do={ :delay 5s } }',
    ':if ([:len [/file/find where (name=$R or name=("/" . $R))]] != 0) do={ :error "SI9B_RUN_DIR_STILL_PRESENT_HELD" }',
    f':put "SI9B_FILES_REMOVED run {R8}: the RouterOS tar copy and the run directory are absent; the data-side layout is removed only by Root native si9b-retire"',
    "}",
]

# --- U0 and the shell-line files (raw lines only, in typing order) ---
u0 = []
for line in K["U0_read_only"]:
    cmd = line.split("   (")[0].rstrip()
    if cmd == '/container/envs/print where list~"si9b"':
        cmd = '/container/envs/print count-only where list~"si9b"'  # never prints an env value
    if cmd == "/container/config/print":
        u0.extend([":put [/container/config/get layer-dir]", ":put [/container/config/get tmpdir]"])
        continue
    if cmd == "/container/print detail where name=trader-test":
        cmd = ':foreach c in=[/container/find where name="trader-test"] do={:put ("id=" . [:tostr $c] . " name=" . [/container/get $c name] . " image-id=" . [/container/get $c image-id] . " root=" . [/container/get $c root-dir] . " layers=" . [/container/get $c layer-dir] . " mounts=" . [:tostr [/container/get $c mountlists]] . " interface=" . [/container/get $c interface] . " start-on-boot=" . [:tostr [/container/get $c start-on-boot]] . " privileged=" . [:tostr [/container/get $c privileged]] . " memory-max=" . [:tostr [/container/get $c memory-max]])}'
    u0.append(cmd)
U0_ADDED = [
    "/system/logging/action/print detail where target=memory",
    "/system/logging/print",
    ":put [:len [/log/find]]",
    '/console/inspect request=completion input="/container/mounts/add mode="',
    "/console/inspect request=syntax path=container,stop",
    "/console/inspect request=syntax path=file,remove",
    "/console/inspect request=syntax path=container,envs,remove",
    "/console/inspect request=syntax path=container,mounts,get",
    ':foreach c in=[/container/find] do={:put ("id=" . [:tostr $c] . " name=" . [/container/get $c name] . " root=" . [/container/get $c root-dir] . " layers=" . [/container/get $c layer-dir] . " mounts=" . [:tostr [/container/get $c mountlists]])}',
    "/container/mounts/print detail",
    '/file/print detail where (name="nvme1/test" or name="/nvme1/test")',
    ':put [/file/find where (name="nvme1/test" or name="/nvme1/test")]',
    ':put [/file/find where (name="nvme1/test" or name="/nvme1/test")]',
    ':put [:typeof [:find "/a//b/" "//" -1]]',
    ':put [:typeof [:find "/a/b/" "//" -1]]',
    ':put [:find "//a/" "//" -1]',
    ':put [:pick "/nvme1/test/" 0 6]',
    ':put [:pick "ab" 0 9]',
    ":put [:len [:tostr [:nothing]]]",
]
U0_EXPECT = ["num", "nil", "0", "/nvme1", "ab", "0"]
files["U0-read-only.txt"] = [*u0, *U0_ADDED]


def shell(key_prefix: str) -> tuple[list[str], list[str]]:
    lines = next(v for k, v in K["shell_lines"].items() if k.startswith(key_prefix))
    cmds, gates = [], []
    for raw in lines:
        if raw.startswith("then:"):
            for part in (p.strip() for p in raw[len("then:"):].split(";")):
                part = part.removeprefix("then ").strip()
                cmds.append(LOGPRINT if part == "LOGPRINT" else part + " verbose=yes")
            continue
        m = re.fullmatch(r"(.*?)\s{2,}\((continue ONLY after .*)\)", raw.replace("the pinned import line", "the line " + TABLES["import_line"]))
        cmd = m.group(1) if m else raw
        if m:
            gates.append((len(cmds) + 1, m.group(2)))
        cmd = cmd.replace("{W_BOUND}", W_BOUND)
        cmd = re.sub(r"\{V_SHELL\} (\S+)", lambda mm: V("V_SHELL", mm.group(1)), cmd)
        cmds.append(cmd)
    return cmds, gates


SHELL = {}
for u, prefix in (("U3", "U3 "), ("U6", "U6 "), ("U7", "U7 "), ("U8", "U8 ")):
    cmds, gates = shell(prefix)
    SHELL[u] = (cmds, gates)
    files[f"{u}-shell.txt"] = cmds
u6 = SHELL["U6"][0]
init = '/usr/local/sbin/trader-safebox init; echo "SI9B-EXIT init $?"'
assert u6.count(init) == 1
u6[u6.index(init)] = ('if [ -e /tmp/si9b-u6-init.stdout ] || [ -L /tmp/si9b-u6-init.stdout ] || [ -e /tmp/si9b-u6-init.stderr ] || [ -L /tmp/si9b-u6-init.stderr ]; then printf "SI9B-U6-CAPTURE-EXISTS STOP\\n"; else (set -C; /usr/local/sbin/trader-safebox init >/tmp/si9b-u6-init.stdout 2>/tmp/si9b-u6-init.stderr); rc=$?; printf "SI9B-U6-STDOUT-BEGIN\\n"; cat /tmp/si9b-u6-init.stdout; printf "SI9B-U6-STDOUT-END\\nSI9B-U6-STDERR-BEGIN\\n"; cat /tmp/si9b-u6-init.stderr; printf "SI9B-U6-STDERR-END\\nSI9B-EXIT init %s\\n" "$rc"; fi')
for u, (cmds, _g) in SHELL.items():
    for c in cmds:
        assert not c.endswith("verbose=yes verbose=yes"), c
        assert "{" not in c or "$?" in c, c

# Sanity on every rendered RouterOS file and line.
JUDGE_TOKENS = ("SI9B-MARK ", "SI9B-ID ", "SI9B-READY", "SI9B-SHA ", "SI9B-NS ", "SI9B-EXIT", "SI9B-ST ", "SI9B-MI ",
                "SI9B-UIDMAP ")
ROLE = re.compile(r"\b(?:WORKSHOP|SBOX|SELFTEST|CONSENT)_[A-Z0-9_]+|IMAGE operation refused")
for name, lines in files.items():
    for line in lines:
        assert line.isascii(), (name, line)
        if line.lstrip().startswith("#"):
            assert not any(t in line for t in JUDGE_TOKENS) and not ROLE.search(line), (name, line)
            assert not any(ch in line for ch in "${}[]'"), (name, line)
    if name.endswith(".rsc"):
        body = "\n".join(lines)
        assert body.count("{") == body.count("}"), name
        assert name in ("01-setup.rsc", "09-rollback.rsc") or (KAT not in body and "PUBLIC-SI9-ROUTE-B-NOT-A-KEY" not in body)
assert sorted(n for n in files if n.endswith(".rsc")) == sorted(NATIVE_KIT), (sorted(files), NATIVE_KIT)
assert list(TABLES["kit_stage1"]) == ["01-setup.rsc"]

# --- VERIFY list ---
VERIFY_MEANING = {
    "V_STOPPED": (
        "Boolean RouterOS expression that is true only for a STOPPED container, rendered against the variable named after "
        'the colon ($c, $s or $o), with its own parentheses. Actual U0 status getter is UNSUPPORTED on this router; '
        'actual U0 running=true and inactive stopped=nil are not a STOPPED observation. The positive stopped value MUST come '
        "from U1 newly created si9b rows after extraction. U2+ hashes must be rebound under an explicit Root protocol. P-ROS8."
    ),
    "V_RUNNING": (
        "Positive running-state expression for $s, from the actual U0 running trader-test row and inspected field. "
        "Not merely not-stopped: error/extracting states must refuse."
    ),
    "V_HC_PROPS": (
        "The healthcheck properties on the probe's /container/add: healthcheck-cmd=\"/mnt/si9b-tool/hc.sh\", interval 10s, "
        "timeout 5s, retries 3, start-period 0s, stop-on-unhealthy=no, in the exact 7.25 property names from U0 "
        "'/console/inspect request=syntax path=container,add'. Design token {V_HC_PROPS}; P-ROS2."
    ),
    "V_HC_SHOW": (
        "Complete RouterOS :put statement printing SI9B-HCSHOW followed by $L and the measured probe health field. "
        "If no field exists the EXACT fallback is :put (\"SI9B-HCSHOW \" . $L . \" NO_FIELD\"). This leaves U26 "
        "healthcheck OPEN and is not a healthcheck success. No nonexistent getter is called. P-ROS8."
    ),
    "V_SHELL": (
        "The exact 7.25 command that opens a shell in the container named after the colon, from U0 "
        "'/console/inspect request=syntax path=container,shell'. Design token {V_SHELL}; P-ROS2."
    ),
    "CARRIER_CONTAINER_ID": ("Quoted exact original trader-test RouterOS .id from U0, bound by Root to original root/image and accepted native prepared-root transition."),
    "CARRIER_ROOT": ("Quoted exact original trader-test root-dir from U0; no current-row adoption."),
    "CARRIER_LISTS": ("Quoted exact original trader-test mountlists from U0."),
    "CARRIER_IMAGE_GET": ("Actual inspected original image-identity getter for $carrier; property metadata alone is not an unmeasured digest. Root must qualify U0 image identity or HOLD."),
    "CARRIER_IMAGE": ("Quoted original U0 image identity value for the measured getter, bound to actual original carrier by Root."),
    "CARRIER_LIST": ("Quoted exact original mount list carrying trader-test /data, from U0."),
    "CARRIER_MOUNT_ID": ("Quoted exact original /data mount-row .id from U0."),
    "CARRIER_SRC": ("Quoted exact original mount src value, one leading slash allowed only in the original recorded value; normalized path MUST equal nvme1/test/data."),
    "CARRIER_MODE": ("Quoted exact original /data carrier mode from U0; any change refuses."),
    "RUN_DIR_ID": ("Quoted actual original prepared run-dir RouterOS /file .id from U1, associated by Root with native original dev/ino/owner/mode and accepted PRE_U2_KIT/O6 continuity. No name-only ownership."),
    "OWN_CONTAINER_ID": ("Quoted exact original U1-created role-container RouterOS .id from U1-identities.txt, bound to U1 raw SHA and finalKIT Root review; never recapture from a later row."),
    "OWN_MOUNT_ID": ("Quoted exact original U1 mount-row .id for the literal list,dst pair; all41 captured without printing values."),
    "OWN_ENV_ID": ("Quoted exact original U1 env-row .id for the literal list,key pair; values are never printed."),
    "OWN_VETH_ID": ("Quoted exact original U1 veth-row .id for the literal name; no same-shape replacement adoption."),
    "OWN_ROOT": ("Quoted exact original U1 root-dir for the literal role name; changed/unreadable value holds before effects."),
    "OWN_LAYER": ("Quoted actual supported U1 layer-dir for the literal role name; unsupported/unreadable holds, no fallback."),
    "OWN_INTERFACE": ("Quoted exact original U1 interface for the literal role name."),
    "OWN_IMAGE_GET": ("Actual genuine image-identity getter syntax for $issuedRole inspected before U1 capture, never guessed; missing support holds."),
    "OWN_IMAGE": ("Quoted genuine original U1 image identity for the literal role, bound by Root to the actual imported image; no name-only image assumption."),
    "OWN_CONFIG_LAYER": ("Quoted actual original config layer-dir under the recorded U1 Root window; changed or unsupported holds."),
    "OWN_CONFIG_TMP": ("Quoted actual original config tmpdir under the recorded U1 Root window; changed or unsupported holds."),
    "OWN_INITIAL_ENVLIST": ("Quoted actual original U1 envlists value for the literal role; an unset probe value is measured, never invented."),
    "DIR_TYPE": (
        "The quoted /file 'type' word RouterOS 7.25 reports for a directory (e.g. \"directory\"), from U0 "
        "'/file/print detail where (name=\"nvme1/test\" or name=\"/nvme1/test\")'. New for B2-CLEAN1; P-ROS11."
    ),
}
verify_rows = []
for vname, meaning in VERIFY_MEANING.items():
    occ = {}
    for fname, lines in files.items():
        hits = re.findall(rf"<<VERIFY:{vname}(?::([^>]+))?>>", "\n".join(lines))
        if hits:
            occ[fname] = len(hits)
    args = sorted({a for fname, lines in files.items() for a in re.findall(rf"<<VERIFY:{vname}:([^>]+)>>", "\n".join(lines))})
    verify_rows.append({"name": vname, "placeholder": f"<<VERIFY:{vname}>>" if not args else [f"<<VERIFY:{vname}:{a}>>" for a in args],
                        "meaning": meaning, "occurrences": occ,
                        "source": "U0 capability + U1 actual created-stopped/mount rows; no silent hash rebind"})
all_found = sorted({m for lines in files.values() for m in re.findall(r"<<VERIFY:([A-Z_]+)", "\n".join(lines))})
assert all_found == sorted(VERIFY_MEANING), all_found

# --- operator text ---
ACTS = {
    "U3": {"U3 ws-first": ["WORKSHOP_BENCH_EXPORTED"]},
    "U4": {"U4 ws-restart": ["WORKSHOP_BENCH_EXPORTED"], "U4 ws3": ["WORKSHOP_BENCH_FROZEN_KEY_MISSING"]},
    "U5": {"U5 wsx-baseline": ["WORKSHOP_BENCH_EXPORTED"], "U5 wsx-placeholder": ["WORKSHOP_VAULT_KEY_REFUSED"],
           "U5 v2a": ["WORKSHOP_UNRESTORED_MOUNT"], "U5 v2b": ["WORKSHOP_UNRESTORED_MOUNT"],
           "U5 v2c": ["WORKSHOP_UNRESTORED_MOUNT"], "U5 v2d": ["WORKSHOP_UNRESTORED_MOUNT"],
           "U5 fresh": ["WORKSHOP_BENCH_HELD_EXPORT_TRANSPORT_REFUSED"], "U5 sbun": ["SBOX_UNRESTORED_MOUNT"]},
}
SHELL_EXPECT = {
    "U6": ["SI9B-READY UNRESTORED <n>", "SI9B-EXIT ready 0", "SBOX_INIT_PINS_HELD_BENCH_TRANSPORT_REFUSED",
           "IMAGE operation refused", "SI9B-EXIT init 78"],
    "U7": ["SI9B-READY UNRESTORED <n>", "SI9B-EXIT ready 0", TABLES["import_line"], "SI9B-EXIT import 0", "BOUND",
           "SI9B-EXIT init 0", "FINALIZED", "SI9B-EXIT init2 78"],
    "U8": [f"SI9B-READY {W_BOUND} <n>", "SI9B-EXIT ready 0"],
}


def numbered(cmds: list[str], gates: list[tuple[int, str]], where: dict[int, str]) -> list[str]:
    out = []
    gate_at = dict(gates)
    for i, c in enumerate(cmds, 1):
        out.append(f"{i}. ({where.get(i, 'RouterOS prompt')}) `{c}`")
        if i in gate_at:
            out.append(f"   - GATE: {gate_at[i]}. If not, type `exit` now, skip to the stop line and follow the failure rule.")
    return out


def shell_where(cmds: list[str]) -> dict[int, str]:
    where, inside = {}, False
    for i, c in enumerate(cmds, 1):
        if c.startswith("<<VERIFY:V_SHELL"):
            where[i] = "RouterOS prompt, opens the container shell"
            inside = True
        elif inside:
            where[i] = "container shell" if c != "exit" else "container shell, leaves it"
            inside = c != "exit"
    return where


md: list[str] = []
A = md.append
A(f"# SI9 Route B: USER RouterOS kit, run {R8}")
A("")
A("Status: RENDERED FOR ROOT REVIEW. NOT RUNNABLE YET. Nothing in this kit has been run, transported or given to the user.")
A(f"Built image source `{record['head']}` is distinct from control source `{SOURCE_HEAD}`; selected payload inputs remain unchanged. No same-HEAD fiction, rebuild, operator ACK or actual role acceptance.")
A("")
A("- VERIFY is staged: U0 CLI capability first. Root ACKs the fully rendered STAGE1 manifest before initial tar/01 transport and U1. U1 supplies actual created-stopped/mount/file-ID facts; Root then reviews the FINAL render and its stage1 raw-SHA binding before only NEW final files are transferred. Original01/tar identities stay unchanged. No U2 role act before accepted PRE_U2_KIT and its original read-only capture. A file holding a placeholder cannot run.")
A("- Claude has no RouterOS access. Every RouterOS line is the user's act; Root and Claude only judge transcripts and "
  "run the governed native cases on trader-test.")
A("")
A("## Bindings")
A("")
A(f"- Image: `{record['tag']}`, tar sha256 `{TAR_SHA}`, {BYTES} bytes, R8 `{R8}` "
  f"(IMAGE_BUILD_RECORD.json `{PINS['build_record'][1][:8]}`, IMAGE_STATIC_CENSUS.json `{PINS['static_census'][1][:8]}`: "
  "23 PASS, static only, no acceptance).")
A(f"- Design: CLAUDE_SI9_ROUTE_B_DESIGN_V2.json `{PINS['design'][1][:8]}` (routeros_kit templates, token substitution "
  "and macro expansion only, plus the corrections named below).")
A(f"- Root Q1-Q15: ROOT_ROUTE_B_Q1_Q15_DISPOSITION.json `{PINS['root_q1_q15'][1][:8]}`; Recon cleanup review "
  f"RECON_ROUTE_B_CLEANUP_REVIEW.json `{PINS['recon_cleanup'][1][:8]}` with Root's HANDOFF answer 2026-11-09 22:32 UTC "
  "(B2-CLEAN1/2/3).")
A(f"- Frozen route B source `{SOURCE_HEAD}` / immutable current source archive (renderer byte pins only; actual driver needs Root-owned detached Git source) (`tests/unit/deploy/test_si9_route_b_controls.py` "
  f"`{sha(TESTS.read_bytes())[:8]}`): the native-declared kit file names prepare and the judge accept, W_BOUND `{W_BOUND}`, "
  f"import line `{TABLES['import_line']}`.")
A(f"- Public KAT: tvk1 text of `tests/fixtures/vault/linux_vault_v1.json` (`{PINS['kat_fixture'][1][:8]}`, "
  "PUBLIC_SYNTHETIC_TEST_VECTORS_ONLY, Root Q8). It appears only in 01-setup.rsc (env value) and 09-rollback.rsc "
  "(the B2-CLEAN2 comparison); this text never quotes it.")
A("")
A("## Rules for every step")
A("")
A("1. TEST ONLY. Only the containers trader-si9b-ws, trader-si9b-wsx, trader-si9b-sbox and trader-si9b-probe, the veths "
  "veth-si9b-* on 172.31.8.0/24 (not bridged, no router-side address, no firewall change), the mount lists si9b-*, the "
  f"env lists si9b-*, the RouterOS tar copy `{TAR_RO}` and the run directory `{RUN_DIR}`. Every container has "
  "restart-policy=no, start-on-boot=no, privileged=no.")
A("2. Never touch trader-vps (its container, image, files or /data), the trader-test, trader-test2 and trader-test3 "
  "containers, br-vps, the firewall, the scheduler or the scripts. Only read-only prints look at them.")
A("3. At most ONE trader-si9b container runs at any time (Q13). Every start file 02-08 refuses with "
  "SI9B_ONE_AT_A_TIME_REFUSED unless all four are stopped.")
A("4. Imports: 01-setup.rsc and 09-rollback.rsc WITHOUT `verbose=yes` (they hold the public test env values and an "
  "echo would print them); every other .rsc WITH `verbose=yes`. No step prints an env value; U0 counts env rows only.")
A("5. Type shell lines ONE AT A TIME and respect every GATE. Send the WHOLE terminal output of each step. Claude or "
  "Root saves it verbatim (UTF-8, LF) as `route-b/ros/U<n>.txt` and records its sha256 in `route-b/ros/INDEX.json` "
  "before judging (Q9).")
A("6. Window (Q3, Q13, Recon condition 3): the HANDOFF line `TRADER-TEST .3 HELD BY ROUTE B` opens before the transport "
  "and stays open through O6; it is held again (or a fresh ownership/reference census is taken) for U9 and si9b-retire. "
  "Between the observe before a user act and the observe after it, no other native job of any uid runs on .3, and no "
  ".4/.5 native job runs during role runs or protected windows.")
A("7. Failure rule: any unexpected word, state, identity, exit or `:error`: stop typing; only a role whose genuine original U1 CID/fields are fully captured may use its rendered S-*.rsc. Otherwise HOLD without guessed stop/remove effects. Send every transcript; Root runs the governed original observation; the RED "
  "or INFRA stays recorded and its cause is measured before any change or rerun. No retry, no budget change, no "
  "relaxed guard. Route B stays OPEN and keeps blocking full phases 5/6.")
A("8. Rollback is conditional: rendered09 requires the genuine original U1 IDs/fields and Root-reviewed binding, not merely a same-shape current row. A partial01 failure before those facts exist is HOLD/cleanup debt, not universally runnable rollback. Preserve actual failure/full console/run/window and every actually recorded original ID; Root later gives a bounded disposition from ORIGINAL evidence. No invented OID/absence, fresh adoption or broad namespace delete. 10-files.rsc only after Root's written disposition (Q15). "
  "The data side (/data/si9b, /data/si9b-xfer) is removed only by Root's native si9b-retire.")
A("")
A("## VERIFY placeholders (U0 capability and U1 actual created-stopped/mount rows)")
A("")
A("| Name | Occurrences | What fills it |")
A("|---|---|---|")
for row in verify_rows:
    occ = ", ".join(f"{f} x{n}" for f, n in row["occurrences"].items())
    A(f"| `{row['name']}` | {occ} | {row['meaning']} |")
A("")
A("## Preconditions measured at U0/U1 (any miss or HOLD: STOP)")
A("")
for p in K["preconditions_from_U0"]:
    if p.startswith("P-ROS8"):
        A("- P-ROS8: U0 authenticates the actual state-field syntax and the running value; U1 newly created si9b stopped rows supply the stopped value. If no health-output field exists, render the exact NO_FIELD fallback and keep U26 healthcheck OPEN, without calling a guessed getter or treating NO_FIELD as success.")
    else:
        A(f"- {p}")
A(f"- P-ROS9 (new, B2-CLEAN1) the six read-only expression prints at the end of U0 answer exactly, in order: "
  f"{', '.join('`' + e + '`' for e in U0_EXPECT)}. They measure the :find/:pick/:typeof/:tostr behaviour 10-files.rsc relies on.")
A(f"- P-ROS10 (new, B2-CLEAN1) in the allowlisted identity getters and `/container/mounts/print detail` every container shows "
  f"a non-empty root-dir and layer-dir and every mount row a src, and none equals, lies under or lies above `{RUN_DIR}` "
  "by whole components (one leading slash allowed). A miss is reported to Root before U1: 10-files.rsc would keep the "
  "run directory as cleanup debt.")
A("- P-ROS11: U0 mount-add mode capability inspection must expose both rw and ro; otherwise STOP before U1. U1 prints all 41 stored list/src/dst/mode rows, each compared to 01 before U2 or cleanup. U0 /file supplies DIR_TYPE. No assumed mode words.")
A(f"- P-ROS12: memory logging must route script/info and container output without prefix/regex loss to the inspected buffer; memory-lines >= {LOG_MIN_LINES}, memory-stop-on-full=no, and current log count recorded. Otherwise STOP. 4096 is a DESIGN floor; the prior review estimated roughly 750 lines for all 11 probes, NOT a measured maximum. Full mountinfo output has no proven static line maximum. Each probe now flushes immediately; absent/duplicate marker, missing END/count/result or truncation means UNKNOWN/STOP. No log setting is changed.")
A("- P-ROS13: U0 records nvme1/test metadata plus its /file .id twice. U1 records original run-dir detail and .id after extraction. Immediately before 10 Root compares a fresh row/.id and all available creation metadata. Changed/missing/unqualified identity => retain directory as debt, do not run 10.")
A("- P-ROS14: governed native prepare precreates every exact root/layer/mount source under the data-visible test paths, preserving original ID/mode records. 01 contains NO /file add/create and refuses absent prepared paths or the old outside-data root. Container extraction is NOT presumed mode-safe: post-U1/pre-role read-only observe must join original IDs and /data uid1000 mode0750. Drift/missing witness => HOLD and only Root governed restore; no role start.")
A("")
A("## Steps")
A("")
A("### U0: read-only prints (user)")
A("- Use ONLY the listed allowlisted container getters. Broad container detail emits env-current values and is not part of this U0 successor. Actual U0 state flags and image getter are recorded in ACTUAL_U0_PROJECTION; do not replay completed reads. STOPPED still requires actual U1 roles; empty health status is not success. Log1000 below4096 remains HOLD; no logging setting is changed by this kit.")
A("")
A("- Precondition: Root releases U0. Nothing else; U0 changes nothing.")
A("- Type each line of `U0-read-only.txt` at the RouterOS prompt, in order:")
A("")
for i, c in enumerate(files["U0-read-only.txt"], 1):
    A(f"  {i}. `{c}`")
A("")
A("- Paste back: the whole output, saved as `route-b/ros/U0.txt`.")
A("- Then Claude/Root: check P-ROS1..P-ROS14 (any miss/HOLD: STOP). U0 cannot fill STOPPED. Initial U1-only and final U2+ hashes require explicit staged Root acceptance.")
A("- Rollback: none needed.")
A("")
A("### Transport and O0 (Claude/Root, not the user)")
A("")
A("- After Root's initial STAGE1 ACK: P0 transport puts the immutable tar into /data/si9b-xfer and ONLY fully rendered01 into its kit directory. Governed prepare captures TRANSFER_STAGE1 and creates the exact source-pinned data/root directories. After U1, final transfer adds only the other13 RSC files: no recopy/rename of original01/tar. Root reviews the actual final read-only capture and issues accepted PRE_U2_KIT before the pre-U2 native observe; no silent hash/identity rebind. No md/txt/json/py is transported as a kit script. The exclusive window covers both stages.")
A("- Root runs native si9b-prepare; its final gather is O0. Required: PREPARED, the tar sha256/size equal the build "
  "record, every kit sha256 equal KIT.json, all layout rows as designed. An unreadable or different tar is a STOP.")
A("")
A("### U1: copy the image, then create (user)")
A("")
A("- Precondition: O0 PREPARED and judged GREEN; window held.")
A("- Lines:")
A(f"  1. `{K['u1_copy_line'].split('   (')[0].replace('{R8}', R8)}`")
A(f"  2. `:put [/file/get [/file/find where (name=\"{TAR_RO}\" or name=\"/{TAR_RO}\")] size]` and repeat it until it "
  f"prints exactly {BYTES} (read only).")
A(f"  3. `/import file-name={XFER}01-setup.rsc` (no verbose).")
A("  4. `/container/print detail where name~\"^trader-si9b-\"` and repeat read-only until all four show stopped (image extracted).")
A("  5. `/container/mounts/print detail where list~\"^si9b-\"`: save every stored mount row and compare all 41 tuples/modes to 01 before any U2 start.")
A(f"  6. `/file/print detail where (name=\"{RUN_DIR}\" or name=\"/{RUN_DIR}\")` plus `:put [/file/find where (name=\"{RUN_DIR}\" or name=\"/{RUN_DIR}\")]`: preserve original run-dir row/identity for U9.")
A("- STOP after U1: V_STOPPED comes only from these actual newly created stopped containers. Root must approve exact staged hash binding before U2; O0 hashes cannot silently change.")
A("- Also execute the read-only U1-identities.txt block and archive all54 original object IDs in U1.txt. Final13 scripts bind those exact literals before mutable/start/stop/remove effects;09 preflights every original row before its first removal. A changed ID is not an absent original; no fresh adoption.")
A("- Bind each original role CID to its actual U1 root-dir, supported layer-dir, interface and genuinely inspected image getter/value, plus original config layer-dir/tmpdir. Missing/unreadable/unsupported/changed fields HOLD before a set/start/stop/remove. Actual scripted mount/env changes must match the exact prior assignment before each set/start; stop helpers and rollback only quiesce/remove exact original identities and do not grant arbitrary mount/env changes.")
A("- The original role identity and fields are rechecked immediately before EACH role effect, including every09 container removal. If one legitimate removal has already occurred, a later changed original remains present with the remaining cleanup debt; the valid prefix is preserved rather than represented as no effects.")
A(f"- Expect: `SI9B_CREATED_NOT_STARTED run {R8}: ...`; no `:error`.")
A("- Paste back: the whole output as `route-b/ros/U1.txt`.")
A("- Refusals: SI9B_NAME_COLLISION, SI9B_IFACE_COLLISION, SI9B_SUBNET_COLLISION, SI9B_MOUNT_COLLISION, "
  "SI9B_ENV_COLLISION, SI9B_RUN_DIR_EXISTS_PRESERVE_IT, SI9B_FRESH_EXISTS_PRESERVE_IT, SI9B_COPY_EXACT_IMAGE_FIRST, "
  "SI9B_IMAGE_SIZE_REFUSED: nothing after the error ran; save the transcript; failure rule.")
A("- If RouterOS refuses the tar: STOP; the to_docker_archive fallback (image procedure 8) is Root's decision.")
A("- Rollback:09 without verbose only after genuine original U1 identity binding exists. Partial01 before that is HOLD/debt: preserve original failure/evidence and await bounded Root disposition, never fabricate missing IDs.")
A("")
A("### U2: probe every mount list (user, about 25-35 min)")
A("")
A("- Precondition: U1 judged; all four stopped.")
A("- The source-pinned probe parent waits for its ONE actual child containing the entire original probe body including sleep60, prints SI9B-PROBE-RESULT child <actual wait status> and exits with it. Require exactly one child result0 plus complete original census. This is CHILD_WAIT_RESULT, NOT whole-container exit0; whole-container exit remains UNMEASURED. Await natural completion in the existing wait budget; a premature S-probe stop consumes the attempt as HOLD.")
A(f"- Lines: `/import file-name={XFER}02-probe.rsc verbose=yes`. Each probe immediately prints its complete marker-relative window after natural stopped state and actual source-owned CHILD_WAIT_RESULT. This is not a whole-container exit check. Do NOT append duplicate LOGPRINT for U2.")
A("- Expect: 11 `SI9B-HCSHOW <list> ...` lines, `SI9B_U2_DONE: ...`; the log shows for each of the 11 lists a "
  f"`SI9B-MARK {R8} U2 <list>` line followed by SI9B-PROBE-BEGIN ... SI9B-PROBE-END.")
A("- Paste back: the whole output as `route-b/ros/U2.txt`. Claude/Root run the U2 table judge (U2_TABLES.json); it "
  "must be GREEN before any role container starts (design step 13).")
A("- Rollback: 09-rollback.rsc.")
A("")


def act_section(u: str, fname: str, title: str, pre: str, obs: str) -> None:
    A(f"### {u}: {title} (user)")
    A("")
    A(f"- Precondition: {pre}")
    if u in SHELL:
        cmds, gates = SHELL[u]
        A(f"- Lines: `/import file-name={XFER}{fname} verbose=yes`, then the lines of `{u}-shell.txt`:")
        A("")
        for line in numbered(cmds, gates, shell_where(cmds)):
            A("  " + line)
        A("")
    else:
        A(f"- Lines: `/import file-name={XFER}{fname} verbose=yes`, then `{LOGPRINT}`.")
    if u in ACTS:
        A("- Expect in the log, per marker window (`SI9B-MARK " + R8 + " <tag>` up to the next marker), exactly these role words:")
        for tag, words in ACTS[u].items():
            A(f"  - `{tag}`: {', '.join(words)}")
    if u in SHELL_EXPECT:
        A("- Expect in the shell, in this order (full lines): " + "; ".join(f"`{w}`" for w in SHELL_EXPECT[u]) + ".")
    A(f"- Paste back: the whole output as `route-b/ros/{u}.txt`. Then Root: native si9b-observe {obs}; its transition "
      "judge must be GREEN before the next user act.")
    A("- Rollback: stop a running container with its S-*.rsc, then 09-rollback.rsc once the evidence is saved.")
    A("")


act_section("U3", "03-ws-first.rsc", "first workshop start and census", "U2_TABLES GREEN; all four stopped; window held.", "O1")
act_section("U4", "04-ws-restart-ws3.rsc", "workshop restart and ws3", "O1 judged GREEN; all four stopped.", "O2")
act_section("U5", "05-wsx-fresh-sbun.rsc", "wsx baseline, placeholder, v2a-v2d, fresh, unmounted sbox", "O2 judged GREEN; all four stopped.", "O3")
act_section("U6", "06-sbox-neg.rsc", "sbox on si9b-sbrw (negative init)", "O3 judged GREEN; all four stopped.", "O4")
act_section("U7", "07-sbox-pos.rsc", "sbox on si9b-sb (import and init)", "O4 judged GREEN; all four stopped.", "O5")
act_section("U8", "08-sbox-restart.rsc", "sbox restart on si9b-sb", "O5 judged GREEN; all four stopped.", "O6 (then the main window closes)")

A("### U9: remove the kit's own RouterOS config, then its RouterOS files (user)")
A("")
A("- Precondition: Root's native acceptance disposition of ROUTE_B_RESULT (ROOT_ROUTE_B_NATIVE_ACCEPTANCE.json), or a "
  "written Root failure disposition that names U9 (Q15); all four trader-si9b stopped; the .3 window held again or a "
  f"fresh ownership/reference census taken (Recon condition 3); U1.txt shows `SI9B_CREATED_NOT_STARTED run {R8}` "
  "and its actual file-ID row is bound by Root to the original native-prepared DATA root identities and accepted transitions. 01 requires that prepared new root and refuses the old outside-DATA root; no RouterOS directory creation is inferred.")
A("- Lines:")
A(f"  1. `/import file-name={XFER}09-rollback.rsc` (no verbose). Expect `SI9B_OWN_CONFIG_REMOVED run {R8}`.")
A(f"- Before 10: read-only /file detail and find of {RUN_DIR}; Root compares the ORIGINAL U1 row/.id and all available creation metadata. Missing/changed/unqualified identity => KEEP as debt, no 10.")
A(f"  2. Only after line 1 printed that: `/import file-name={XFER}10-files.rsc verbose=yes`. Expect "
  f"`SI9B_TAR_ABSENT run {R8}`, two `SI9B-RUNDIR-CENSUS pass 1|2 ... refs 0 foreign 0 entries ...` lines and "
  f"`SI9B_FILES_REMOVED run {R8}: ...`.")
A("- Refusals of 09 (the object stays exactly as it is): SI9B_NOT_UNIQUE, SI9B_FOREIGN_ROOT, SI9B_NOT_STOPPED, "
  "SI9B_WAIT_FOR_OWN_CONTAINER_REMOVAL_THEN_REPEAT, SI9B_MOUNT_STILL_REFERENCED, SI9B_IFACE_NOT_UNIQUE, "
  "SI9B_FOREIGN_INTERFACE, SI9B_MOUNT_NOT_UNIQUE, SI9B_FOREIGN_MOUNT, SI9B_FOREIGN_MOUNT_MODE (B2-CLEAN3), "
  "SI9B_UNEXPECTED_MOUNT_LEFT_PRESERVED, SI9B_ENV_NOT_UNIQUE, SI9B_FOREIGN_ENV (B2-CLEAN2), "
  "SI9B_UNEXPECTED_ENV_LEFT_PRESERVED. 09 is idempotent: rows it already removed are skipped on a repeat.")
A("- Refusals of 10 (B2-CLEAN1; everything named stays, recorded as explicit cleanup debt): "
  "SI9B_CONTAINERS_STILL_PRESENT, SI9B_TAR_NOT_UNIQUE, SI9B_FOREIGN_TAR, SI9B_TAR_STILL_PRESENT_HELD, "
  "SI9B_RUN_DIR_NOT_UNIQUE_HELD, SI9B_RUN_DIR_NOT_DIRECTORY_HELD, SI9B_RUN_DIR_REFERENCED_HELD (with the "
  "SI9B-RUNDIR-REF lines naming each reference), SI9B_RUN_DIR_FOREIGN_ENTRY_HELD (with SI9B-RUNDIR-FOREIGN lines), "
  "SI9B_RUN_DIR_CHANGED_HELD, SI9B_RUN_DIR_STILL_PRESENT_HELD. No forced, regex or repeated removal follows a refusal.")
A("- Paste back: the whole output as `route-b/ros/U9.txt`. Then Root: native si9b-retire (data side).")
A("")
A("U6 capture files /tmp/si9b-u6-init.stdout and .stderr are fixed no-clobber test rootfs artifacts. Stdout must be empty; stderr exactly two original lines with LF, one marker pair and status78. They remain explicit ephemeral rootfs debt until original container/run-dir retirement; no arbitrary file cleanup follows failure.")
A("## LOGPRINT")
A("")
A(f"`{LOGPRINT}` (role words, tool lines and run markers only; no other container's lines).")
A("")
A("## The three cleanup corrections (Recon B2-CLEAN1/2/3, Root 22:32)")
A("- Exact test-executor carrier cofactor: only the original U0 trader-test container identity/root/image/mountlists and its one original mount-row ID/list/src/dst/mode may carry the strict-descendant prepared run tree. All fields are rechecked before any 10 effect and in BOTH complete censuses. The carrier is never modified/removed; every other ancestor or in-target reference still holds. Root must bind U0/U1 raw identity to original native prepared dev/ino/owner/mode and accepted transitions before filling these literals; missing proof => no 10.")
A("")
A("- B2-CLEAN3 (09-rollback.rsc): each of the 41 mount blocks keeps the design's list+dst find, uniqueness test and "
  "src test (either slash form) and adds `[/container/mounts/get $m mode] != \"rw|ro\"` with the mode 01-setup.rsc "
  "created; a flip is retained and refused with SI9B_FOREIGN_MOUNT_MODE <list> <dst>.")
A("- B2-CLEAN2 (09-rollback.rsc): the packed five-row loop is replaced by five explicit blocks, each selecting list+key, "
  "refusing a duplicate and comparing `[/container/envs/get $e value]` with the created value before the remove; a "
  "changed or missing value is retained and refused with SI9B_FOREIGN_ENV <list> <key>; no line prints a value and the "
  "file is imported without verbose.")
A("- B2-CLEAN1 (10-files.rsc): the tar copy is removed only at its exact name and size. The run directory is removed only "
  "after two complete census passes over EVERY container's root-dir and layer-dir and EVERY mount row's src: a path that "
  "equals, lies under or lies above the run directory by whole components (after removing at most one leading slash) is "
  "a reference, and an empty or non-canonical path (double slash, `.` or `..` component, trailing slash) counts as one; "
  "the entry must be one directory (DIR_TYPE), its direct entries only ws, wsx, sbox, probe and layers, and the same "
  "entry with the same entries in both passes; the removal happens inside pass 2 right after its recheck. Anything "
  "else keeps the directory with a *_HELD word. RouterOS creation identity is not assumed: actual U0/U1 metadata and .id continuity must be qualified; the "
   "owned identity requires the actual original native prepared dev/ino/owner/mode, the U1 RouterOS file-ID association, "
   "Root-accepted transition continuity and the unchanged exact entry/child set in both censuses. 01 requires the native-precreated new DATA root and refuses only the old outside-DATA root. Missing identity proof keeps the directory as debt.")
A("")
A("## Controls")
A("")
A("`kit_controls.py` (run `C:/Python314/python.exe -I kit_controls.py` in this folder) runs the rendered 09-rollback.rsc "
  "and 10-files.rsc through a closed RouterOS-subset interpreter over RouterOS-print-shaped DATA built from "
  "01-setup.rsc's own add lines plus synthetic trader-vps/trader-test/2/3 rows, and checks the actual error word, put "
  "lines and removals; mutants of each subject (the design-v2 text and single-guard deletions) must turn the controls "
  "RED. It measures nothing on RouterOS.")
md_text = md

# --- write ---
KIT.mkdir(parents=True, exist_ok=False) if not KIT.exists() else None
existing = sorted(p.name for p in KIT.iterdir()) if KIT.exists() else []
assert set(existing) <= set(files) | {"KIT-SI9-ROUTE-B.md", "KIT.json", "KIT-STAGE1.json", "kit_controls.py", "render_kit.py", "KIT_RENDER_AND_REVIEW.json", "__pycache__"}, existing


def write(name: str, text: str) -> None:
    assert "\r" not in text
    (KIT / name).write_bytes(text.encode("utf-8"))


for name, lines in files.items():
    write(name, "\n".join(lines) + "\n")
write("KIT-SI9-ROUTE-B.md", "\n".join(md_text) + "\n")
controls_src = (KIT / "kit_controls.py").read_bytes().decode("utf-8")
assert KAT not in controls_src
write("kit_controls.py", controls_src)

listing = {}
for p in sorted(KIT.iterdir(), key=lambda q: q.name):
    if p.name not in ("KIT.json", "KIT-STAGE1.json", "KIT_RENDER_AND_REVIEW.json", "render_kit.py") and p.is_file():
        raw = p.read_bytes()
        assert b"\r" not in raw
        listing[p.name] = sha(raw)
for name in listing:
    if name not in ("01-setup.rsc", "09-rollback.rsc"):
        assert KAT.encode() not in (KIT / name).read_bytes(), name

kit_json = {
    "format": "claude.si9-route-b-kit.v1",
    "status": "RENDERED_FOR_ROOT_REVIEW_NOT_RUNNABLE_UNTIL_U0_VERIFY_FILLED_AND_ROOT_ACK",
    "run": R8,
    "image_sha256": TAR_SHA,
    "image_bytes": BYTES,
    "image_tag": record["tag"],
    "image_tar": export["tar"],
    "image_upload_copy": export["upload_copy"],
    "files": listing,
    "transported_rsc": sorted(n for n in listing if n.endswith(".rsc")),
    "verify": verify_rows,
    "inputs": {
        "source_head": SOURCE_HEAD,
        "uid_source_packet": {"path": str(PINS["uid_source_packet"][0]), "sha256": PINS["uid_source_packet"][1]},
        "native_table_values": {"path": str(FROZEN / "NATIVE_TABLES.json"), "sha256": "50319d8aa86dafdda44ed8608a8bdddd2b947d4c5f5d71c2acab346c0f79949b"},
        "native_oracle": {"ast_sha256": "70b99d093c8a77e5de3b569a56967779d326575c9141ac0cc14b69b676c64257", "assertions": 135},
        "probe_tool_sha256": "0d9974cdb6d02127161a631f887f86fab353895fea27ad21787538372fbf462a",
        "driver": {"path": str(RB / "si9b_judge.py"), "sha256": "910ae811780b0d8a1f2e5229e111abe198493d5f33a8a2dc260fcd53d097ce30"},
        "renderer_sha256": sha((KIT / "render_kit.py").read_bytes()),
        **{key: {"path": str(path), "sha256": digest} for key, (path, digest) in PINS.items()},
        "root_answer_handoff": "origin/main docs/HANDOFF.md 'ANSWER 2026-11-09 22:32 UTC TO CLAUDE: ALL15 designanswers' (B2-CLEAN1/2/3)",
        "native_tables": {"path": str(TESTS), "sha256": SOURCE_PINS["tests/unit/deploy/test_si9_route_b_controls.py"], "kit": NATIVE_KIT,
                          "w_bound": W_BOUND, "import_line": TABLES["import_line"]},
        "root_control": {"path": str(CONTROL), "sha256": sha(CONTROL.read_bytes())},
    },
    "steps": {
        "U0": ["U0-read-only.txt"], "U1": ["01-setup.rsc"], "U2": ["02-probe.rsc"],
        "U3": ["03-ws-first.rsc", "U3-shell.txt", "S-ws.rsc"], "U4": ["04-ws-restart-ws3.rsc"],
        "U5": ["05-wsx-fresh-sbun.rsc"], "U6": ["06-sbox-neg.rsc", "U6-shell.txt", "S-sbox.rsc"],
        "U7": ["07-sbox-pos.rsc", "U7-shell.txt", "S-sbox.rsc"], "U8": ["08-sbox-restart.rsc", "U8-shell.txt", "S-sbox.rsc"],
        "U9": ["09-rollback.rsc", "10-files.rsc"],
    },
    "imports_without_verbose": ["01-setup.rsc", "09-rollback.rsc"],
    "corrections": ["B2-CLEAN1 10-files.rsc", "B2-CLEAN2 09-rollback.rsc", "B2-CLEAN3 09-rollback.rsc",
                    "Q13 one-at-a-time guard in 02-08"],
    "execution_authority": "HUMAN-only RouterOS acts after Root's ACK of the final rendered kit",
    "pending_source_protocol": ["actual U0/U1 STOPPED/mount/logging/carrier measurements", "Root accepted staged transfer and native original-ID continuity", "post-extraction parent/mode qualification and governed restore on drift", "Root integrated review/official gates/final KIT ACK"],
    "log_min_lines": LOG_MIN_LINES,
    "prepared_paths": [{"routeros": path, "native": path.removeprefix("nvme1/test")} for path in existing_sources],
    "cleanup_context_required": ["original U0 carrier container/mount/image identity", "U1 actual run-dir file ID", "original native prepared root dev/ino/owner/mode", "accepted PRE_U2_KIT and O6 continuity", "Root current U9 disposition and exclusive window"],
    "phase_closed": False,
}
stage1 = {**kit_json, "stage": "STAGE1", "files": {"01-setup.rsc": listing["01-setup.rsc"]}, "transported_rsc": ["01-setup.rsc"],
          "steps": {"U0": ["U0-read-only.txt"], "U1": ["01-setup.rsc"]},
          "verify": [row for row in verify_rows if "01-setup.rsc" in row["occurrences"]]}
stage1_raw = (json.dumps(stage1, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")
(KIT / "KIT-STAGE1.json").write_bytes(stage1_raw)
kit_json.update(stage="FINAL", stage1_sha256=sha(stage1_raw))
(KIT / "KIT.json").write_bytes((json.dumps(kit_json, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii"))
print("written", len(listing) + 1, "files; KIT.json", sha((KIT / "KIT.json").read_bytes()))
