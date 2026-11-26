from pathlib import Path
import ast

OUT=Path(__file__).resolve().parent
p=OUT/'admin_source_only_proposal.py'
s=p.read_text(encoding='utf-8')
tree=ast.parse(s)
n=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='NATIVE' for t in n.targets))
code=ast.literal_eval(n.value)
def replace_def(text,name,replacement):
    lines=text.splitlines(keepends=True)
    node=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name==name)
    return ''.join(lines[:node.lineno-1])+replacement+'\n'+''.join(lines[node.end_lineno:])
code=replace_def(code,'load_original','')
code=code.replace('__SOURCE_PINS__','__ORIGINAL_HELPERS__')
code=code.replace('import fcntl, hashlib, importlib.util, json, os, select, stat, sys, time','import fcntl, hashlib, importlib.util, json, os, select, stat, sys, time, re\nfrom typing import Any, Self, cast')
code=code.replace('phase, acked, program = sys.argv[1:]','phase, acked, program, view = sys.argv[1:]')
code=code.replace('def require(value, word):','def require(value, word="ORIGINAL_NATIVE_READ_REFUSED"):')
code=code.replace('require(\n    phase in {"census", "remaining-delete"}', 'require(view in {"full", "remaining"}, "VIEW")\nrequire(\n    phase in {"census", "remaining-delete"}',1)
for old,new in [('g._RootRoleFence.stat_identity','identity'),('g._root_role_capture_namespace','capture_namespace'),('g._root_role_boot_id','_root_role_boot_id'),('g._root_role_native_namespaces','_native_namespace_view'),('g._role_canonical','canonical'),('g._role_host_artifact','host_artifact'),('g._RootRoleScope','_RootRoleScope'),('c._role_active','_role_active'),('c._role_close','_role_close'),('c._role_uid_preabsence','_role_uid_preabsence'),('c._role_file_bytes','_role_file_bytes')]:code=code.replace(old,new)
code=code.replace('    g, c = load_original()\n','')
code=code.replace('    require(not g.group_members(PID), "OWNER_GROUP_LIVE")','    group_preabsence()')
helper='''def group_preabsence():
    # Same fixed-owner proc group/session rejection as original administrative retirement.
    for path in Path("/proc").iterdir():
        active()
        if not path.name.isdecimal():
            continue
        try:
            raw=(path/"stat").read_bytes()
        except (FileNotFoundError,ProcessLookupError):
            continue
        require(len(raw)<=4096,"PROC_STAT_SIZE")
        fields=raw.rpartition(b") ")[2].split()
        require(len(fields)>=4 and fields[2].isdigit() and fields[3].isdigit(),"PROC_GROUP_DATA")
        require(PID not in (int(fields[2]),int(fields[3])),"OWNER_GROUP_LIVE")
'''
where=code.index('def owner_dead():')
code=code[:where]+helper+'\n\n'+code[where:]
code=replace_def(code,'capture','''def capture():
    active();scope.verify();lock_custody();owner_dead()
    require((os.fstat(scope.directory).st_dev,os.fstat(scope.directory).st_ino)==(DEV,INO),"CREATION")
    names=set(os.listdir(scope.directory))
    top={"binding.json","bootstrap-owner.json","owner.json","payload","payload.tar.gz","role-payload.json","snapshot.tar.gz","source","staging.json","uncertainty.json"}
    require(names==top if view=="full" else names<=top,"SOURCE_ONLY_TOPLEVEL")
    anchors={
        "staging.json":{"format":"linux-gate.role-staging.v1","run":RUN,"dev":DEV,"ino":INO},
        "bootstrap-owner.json":{"format":"linux-gate.role-bootstrap-owner.v1","run":RUN,"dev":DEV,"ino":INO,"pid":PID,"pgid":PID,"session":PID,"start_ticks":BIRTH,"boot_id":BOOT,"namespaces":NS},
        "owner.json":{"run":RUN,"pid":PID,"pgid":PID,"leader_start":BIRTH},
        "uncertainty.json":{"format":"linux-gate.role-uncertainty.v1","run":RUN},
    }
    for name,expected in anchors.items():
        if name in names:require(decode(read(name,4096))==expected,"PRESENT_ORIGINAL_ANCHOR")
    documents={name:host_artifact(BASE/name,4*1024*1024) for name in PINS if name in names}
    require(all(hashlib.sha256(raw).hexdigest()==PINS[name] for name,raw in documents.items()),"PRESENT_BINDING_MANIFEST_BYTES")
    binding=decode(documents["binding.json"]) if "binding.json" in documents else None
    expected_files=top-{"source","payload"};expected_directories={"source","payload"};sizes={}
    if binding is not None:
        require(binding["pack_sha256"]==PACK and binding["payload_sha256"]==PAYLOAD and binding["role_manifest_sha256"]==PINS["role-payload.json"],"BINDING")
        for prefix,table in (("source",binding["source"]),("payload",binding["payload"])):
            for name,row in table.items():
                require(type(name) is str and not name.startswith("/") and "\\\\" not in name and all(part not in {"",".",".."} for part in name.split("/")),"BOUND_PATH")
                relative=prefix+"/"+name;expected_files.add(relative);sizes[relative]=row["size"]
                above=relative.rpartition("/")[0]
                while above:
                    expected_directories.add(above);above=above.rpartition("/")[0]
    entries=capture_namespace(scope.directory)
    require(len(entries)<=20000,"ENTRY_BOUND")
    if view=="full":require(set(entries)==expected_files|expected_directories,"FULL_BOUND_TREE")
    else:
        require(all(name in top or name.startswith(("source/","payload/")) for name in entries),"REMAINING_LEXICAL_SCOPE")
        # Missing anchors are allowed only in this explicit remaining view. Host
        # must check every row against the immutable real initial census BEFORE
        # Root can ACK this exact new list; the native delete rechecks that digest.
    for name,row in entries.items():
        values=row["stat"]
        require(row["link"] is None and tuple(values[3:5])==(0,0),"FOREIGN_SOURCE_ENTRY")
        if stat.S_ISDIR(values[2]):require(not values[2]&0o022,"SOURCE_DIRECTORY")
        else:
            require(stat.S_ISREG(values[2]) and values[5]==1,"SOURCE_FILE")
            if name in sizes:require(values[6]==sizes[name] and stat.S_IMODE(values[2])==0o444,"BOUND_SOURCE_SIZE_MODE")
    if "uncertainty.json" not in names:require(view=="remaining" and not entries,"MARKER_LAST_RESIDUE")
    active();scope.verify();lock_custody()
    return {"format":"p5.a390-source-only-admin-census.v1","view":view,"run":RUN,"target":"test3","dev":DEV,"ino":INO,"boot":BOOT,"namespaces":NS,"pid":PID,"birth":BIRTH,"root_groups":sorted(set(os.getgroups())),"binding_sha256":PINS["binding.json"],"pack_sha256":PACK,"kernel_flock":"EXCLUSIVE_ACTUALLY_ACQUIRED","lease_stat":list(lock_identity),"lease_sha256":lock_hash,"program_sha256":program,"entries":entries,"original_case_failed":True,"native_case_accepted":False,"phase_accepted":False}
''')
code=code.replace('    sequence.append("uncertainty.json")','    if "uncertainty.json" in entries:\n        sequence.append("uncertainty.json")',1)
# All non-marker inputs remain until ordinary dependent payload/source rows have
# retired. Native code itself is embedded and never needs these files to resume.
code=code.replace('''        key=lambda name: (-name.count("/"), name),''','''        key=lambda name: (name in {"binding.json", "bootstrap-owner.json", "owner.json", "staging.json", "role-payload.json"}, -name.count("/"), name),''',1)
lines=s.splitlines(keepends=True)
s=''.join(lines[:n.lineno-1])+"NATIVE = r'''\n"+code+"'''\n"+''.join(lines[n.end_lineno:])
# Build only original native custody/read primitives from the preserved local
# frozen tool input, independent of every remote file being disposed.
program='''def program() -> str:
    """Embed the original read/custody primitives; no deleted-file dependency."""
    gate = load_gate()
    root_raw = (FROZEN / "scripts/linux_gate.py").read_text(encoding="utf-8")
    ctl_raw = (FROZEN / "scripts/linux_si9_root_control.py").read_text(encoding="utf-8")
    def segment(raw: str, name: str, parent: str | None = None) -> str:
        tree = ast.parse(raw)
        body = tree.body if parent is None else next(n.body for n in tree.body if isinstance(n, ast.ClassDef) and n.name == parent)
        node = next(n for n in body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name)
        lines = raw.splitlines(keepends=True)
        text = "".join(lines[node.lineno - 1:node.end_lineno])
        return textwrap.dedent(text)
    helpers = [gate._ROOT_NATIVE_NAMESPACE_SOURCE, "class InfraError(Exception): pass", "class UsageError(Exception): pass", "class ControlError(Exception): pass", f"ROOT_ROLE_RUNS={gate.ROOT_ROLE_RUNS!r}\\nROOT_ROLE_MODE={gate.ROOT_ROLE_MODE!r}\\nROLE_UID=1010\\nPROC_UID_FIELDS=4\\nROLE_FILE_MODE=0o444\\n_ROOT_ROLE_RUN_RE=re.compile({gate._ROOT_ROLE_RUN_RE.pattern!r})"]
    helpers += [segment(root_raw, "validate_root_role_run"), segment(root_raw, "_RootRoleScope"), segment(root_raw, "_root_role_boot_id")]
    helpers.append(segment(root_raw,"stat_identity","_RootRoleFence").replace("def stat_identity(","def identity(",1))
    helpers.append(segment(root_raw,"_root_role_capture_namespace").replace("_root_role_capture_namespace", "capture_namespace").replace("_RootRoleFence.stat_identity", "identity"))
    helpers.append(segment(root_raw,"_role_host_artifact").replace("def _role_host_artifact(","def host_artifact(",1))
    for name in ["_role_file_bytes", "_role_close", "_role_active", "_role_uid_preabsence"]:
        helpers.append(segment(ctl_raw,name).replace("_OwnedPrefix.identity_of", "identity"))
    return NATIVE.replace("__ORIGINAL_HELPERS__", "\\n\\n".join(helpers))
'''
s=replace_def(s,'program',program)
s=s.replace('import argparse\n','import argparse\nimport ast\nimport base64\n',1).replace('import sys\n','import sys\nimport textwrap\nimport zlib\n',1)
# Existing fixed-program compressed command transport pattern: no upload, install
# or new remote file is required to make a remaining-only continuation possible.
s=s.replace('def command(phase: str, census_sha256: str | None = None) -> str:','def command(phase: str, census_sha256: str | None = None, *, remaining: bool = False) -> str:',1)
start=s.index('    return shlex.join(',s.index('def command('));end=s.index('\n\n\ndef main()',start)
s=s[:start]+'''    encoded = base64.b64encode(zlib.compress(text.encode(), 9)).decode("ascii")
    bootstrap = "import base64,zlib;exec(compile(zlib.decompress(base64.b64decode(" + repr(encoded) + ")), '<a390-admin>', 'exec'))"
    return shlex.join(("exec", "/usr/local/bin/python3.14", "-I", "-S", "-B", "-c", bootstrap, phase, census_sha256 or "-", hashlib.sha256(text.encode()).hexdigest(), "remaining" if remaining else "full"))
'''+s[end:]
# main() is replaced below; the public command() stays a pure concrete generator.
main='''def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("census", "remaining-delete"))
    parser.add_argument("--ack", type=Path)
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    if (args.phase == "census") != (args.ack is None):
        raise ValueError("ROOT_ACK_REQUIRED")
    evidence = args.evidence
    if evidence.is_symlink() or evidence.is_junction() or not evidence.resolve().is_relative_to(OUT.resolve()):
        raise ValueError("OWN_LOCAL_EVIDENCE_ONLY")
    text = program()
    program_sha = hashlib.sha256(text.encode()).hexdigest()
    source_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    baseline = None
    baseline_sha = None
    if args.baseline is not None:
        raw = args.baseline.read_bytes()
        baseline_sha = hashlib.sha256(raw).hexdigest()
        baseline = json.loads(raw)
        if canonical(baseline) != raw or baseline.get("run") != RUN or baseline.get("view") != "full" or baseline.get("program_sha256") != program_sha:
            raise ValueError("ORIGINAL_REAL_FULL_BASELINE_REQUIRED")
    digest = None
    remaining = baseline is not None
    if args.phase == "census":
        evidence.mkdir(exist_ok=False)
    else:
        raw = (evidence / "administrative-census.json").read_bytes()
        state = json.loads(raw)
        if canonical(state) != raw or state.get("program_sha256") != program_sha or state.get("run") != RUN:
            raise ValueError("ACTUAL_ADMIN_CENSUS_REQUIRED")
        remaining = state.get("view") == "remaining"
        if remaining != (baseline is not None):
            raise ValueError("REMAINING_REQUIRES_ORIGINAL_BASELINE")
        if baseline is not None:
            validate_remaining(state, baseline)
        digest = hashlib.sha256(raw).hexdigest()
        expected = {"format":"p5.a390-source-only-admin-ack.v1", "run":RUN, "census_sha256":digest, "program_sha256":program_sha, "source_sha256":source_sha, "baseline_sha256":baseline_sha, "action":"remaining-owned-namespace-only", "native_case_accepted":False, "phase_accepted":False}
        if args.ack.is_symlink() or args.ack.is_junction() or args.ack.read_bytes() != canonical(expected):
            raise ValueError("EXACT_ROOT_ADMIN_ACK_REFUSED")
    gate = load_gate()
    link = gate.RouterLink.default("test3")
    gate.check_target(link, evidence)
    code, output = link.remote(command(args.phase, digest, remaining=remaining), cwd=evidence, log=evidence / (args.phase + ".log"))
    if code != 0:
        raise RuntimeError("ADMIN_REFUSED_OR_PARTIAL_RETAIN_ACTUAL_PROGRESS")
    if args.phase == "census":
        lines = [line.removeprefix("A390-ADMIN-CENSUS ") for line in output.splitlines() if line.startswith("A390-ADMIN-CENSUS ")]
        if len(lines) != 1:
            raise RuntimeError("ONE_ACTUAL_ADMIN_CENSUS_REQUIRED")
        raw = lines[0].encode("ascii")
        body = json.loads(raw)
        if canonical(body) != raw or body.get("run") != RUN or body.get("program_sha256") != program_sha or body.get("native_case_accepted") is not False or body.get("view") != ("remaining" if remaining else "full"):
            raise RuntimeError("ADMIN_CENSUS_GRAMMAR")
        if baseline is not None:
            validate_remaining(body, baseline)
        with (evidence / "administrative-census.json").open("xb") as file:
            file.write(raw)
    else:
        lines = [line.removeprefix("A390-ADMIN-DISPOSED ") for line in output.splitlines() if line.startswith("A390-ADMIN-DISPOSED ")]
        expected = {"run":RUN,"dev":21,"ino":27792726,"namespace_removed":True,"census_sha256":digest,"original_case_failed":True,"native_case_accepted":False,"phase_accepted":False}
        if len(lines) != 1 or lines[0].encode("ascii") != canonical(expected):
            raise RuntimeError("ACTUAL_DISPOSITION_REPORT_REQUIRED")
    record = {"phase":args.phase,"exit":code,"program_sha256":program_sha,"source_sha256":source_sha,"baseline_sha256":baseline_sha,"original_case_failed":True,"native_case_accepted":False,"phase_accepted":False}
    with (evidence / (args.phase + "-report.json")).open("x", encoding="utf-8") as file:
        json.dump(record, file, indent=2)
    print(json.dumps(record, indent=2))
'''
s=replace_def(s,'main',main)
validation='''def validate_remaining(state: dict[str, Any], baseline: dict[str, Any]) -> None:
    """Only a real surviving subset of the original acknowledged full census."""
    stable = ("format","run","target","dev","ino","boot","namespaces","pid","birth","binding_sha256","pack_sha256","program_sha256","original_case_failed","native_case_accepted","phase_accepted")
    if any(state.get(key) != baseline.get(key) for key in stable):
        raise ValueError("ORIGINAL_INCIDENT_CHANGED")
    original = baseline["entries"]
    current = state["entries"]
    if type(current) is not dict or not set(current) <= set(original):
        raise ValueError("NEW_OR_FOREIGN_REMAINING_ENTRY")
    for name,row in current.items():
        old = original[name]
        if row.get("link") != old.get("link"):
            raise ValueError("REMAINING_LINK_CHANGED")
        values, before = row["stat"], old["stat"]
        if stat.S_ISDIR(before[2]):
            if values[:5] != before[:5]:
                raise ValueError("REMAINING_DIRECTORY_REPLACED")
        elif values != before:
            raise ValueError("REMAINING_FILE_REPLACED")
'''
at=s.index('def main()')
s=s[:at]+validation+'\n\n'+s[at:]
s=s.replace('import shlex\n','import shlex\nimport stat\n',1).replace('from types import ModuleType\n','from types import ModuleType\nfrom typing import Any\n',1)
p.write_text(s,encoding='utf-8',newline='\n')
print('Source-only partial continuation adapted; no target execution.')
