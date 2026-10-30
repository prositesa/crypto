from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/published-dependency-integration"
before=subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,encoding="utf-8").strip()
assert before.startswith("06347b2cc")
parent=subprocess.check_output(["git","rev-parse","MERGE_HEAD"],cwd=repo,encoding="utf-8").strip()
assert parent=="bf754b4de72264c18278ed587951036301fd6823"
conflicts=["docs/HANDOFF.md","docs/spec/readme-answers.md","tests/architecture/test_tripwires.py","tests/architecture/test_venue_static.py"]
for name in conflicts:
    data=(repo/name).read_bytes()
    assert all(mark not in data for mark in (b"<<<<<<<",b">>>>>>>"))
    if name.endswith(".py"):
        ast.parse(data.decode("utf-8"))
incoming=set(subprocess.check_output(["git","diff","--name-only","HEAD...MERGE_HEAD"],cwd=repo,encoding="utf-8").splitlines())
entries=subprocess.check_output(["git","ls-tree","-rz",before],cwd=repo).split(b"\0")
preserved=[]
for entry in entries:
    if not entry:
        continue
    fields,name=entry.split(b"\t",1)
    mode,kind,oid=fields.decode("ascii").split()
    name=name.decode("utf-8")
    assert kind=="blob" and mode in ("100644","100755")
    if name.startswith(("src/","deploy/","scripts/","tests/")) and name not in incoming:
        data=(repo/name).read_bytes()
        assert hashlib.sha1(b"blob "+str(len(data)).encode("ascii")+b"\0"+data).hexdigest()==oid,name
        preserved.append(name)
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" Premergea61 NEWCLOCK B30PASSc0ac0c79 andaffectedimagecontext B52PASS873f3ff6/sourceZIPimageheld; no actual25artifactbuild/targetclaim. Owninitialpreservationloop interruptedslowperfilegitreads beforecommit, bulkGitblobhashproofreplacesit(allunaffectedpathsheld), no product/sourcechange."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 actual Root module image context |"))
lines[i]="| P6 actual Root module image context | ROOT01a187fc / helperworker / win-naji | SOURCE9840Dockerbab574/ignore5db703/build389fdb/testsd9bb+49de; ACTUALpremergea61 B52PASS873f3ff6/sourceZIPimageheld(4new+48affected). Closedrouter19/full25DATA/HomeProbe0555/coor0644,4ARMlockedwheelsheld; actual25artifactrefresh/imagebuild/target/release/deploy remainsOPEN. |"
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 native peer CLOCK and Frozen boundary |"))
lines[i]+=" Actualpremergea61SBOXnewCLOCK B30PASSc0ac0c79; cached/newnative-viewcontrols only, actualRoot1120/P0 unproven."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
receipt={"state":"ORDINARY_MERGE_RESOLVED_INPUT_ACCEPTANCE_UNRUN","source_parent":before,"incoming_parent":parent,
         "all_original_stages_preserved":True,"unaffected_source_paths_byteexact_gitblob_proof":preserved,
         "conflicts":{name:hashlib.sha256((repo/name).read_bytes()).hexdigest() for name in conflicts},
         "initial_verifier":"Own read-only perfilegit preservation loop interrupted beforecommit for excessive process startup; no result accepted from that incomplete loop. This bulkGitblobhash proof complete.",
         "new_source_architecture":"UNRUN; premergea61B9validonlyformerinputbasis",
         "premerge_native":{"new_factories":"41PASS2FAIL2f829c RED, fixturealiasclaimrecorded","CLOCK":"30PASSc0ac0c79","context":"52PASS873f3ff6"}}
(base/"merge-resolution.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add",*conflicts],["git","diff","--cached","--check"],["git","commit","-m","Merge published Phase 5 dependencies while preserving Phase 6 ownership and guards"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
