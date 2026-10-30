from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/published-dependency-integration"
conflicted=subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=repo,encoding="utf-8").splitlines()
assert set(conflicted)=={"docs/HANDOFF.md","docs/spec/readme-answers.md","tests/architecture/test_tripwires.py","tests/architecture/test_venue_static.py"}
pattern=re.compile(r"^<<<<<<< HEAD\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n",re.M|re.S)
old_bytes={}
resolved={}
for name in conflicted:
    path=repo/name
    original=path.read_bytes()
    old_bytes[name]=original
    for stage in (1,2,3):
        data=subprocess.check_output(["git","show",f":{stage}:{name}"],cwd=repo)
        (base/(name.replace("/","_")+f".stage{stage}")).write_bytes(data)
    (base/(name.replace("/","_")+".conflicted")).write_bytes(original)
    text=original.decode("utf-8")
    blocks=list(pattern.finditer(text))
    assert blocks,name
    if name=="docs/HANDOFF.md":
        def resolve(match):
            ours,theirs=match[1],match[2]
            ours_lines=ours.splitlines()
            # Root's current scope/results are newer in this task branch; other
            # owners' canonical current entries are preserved verbatim.
            def key(line):
                if line.startswith("| "):
                    return line.split("|",2)[1].strip()
                if line.startswith("- **"):
                    return line.split(":**",1)[0]
                if line.startswith("- 2026-10-30 (ROOT الحالي):"):
                    return "ROOT_CURRENT_ARABIC"
                return line
            keys={key(line) for line in ours_lines if line.strip()}
            extras=[line for line in theirs.splitlines() if line.strip() and key(line) not in keys]
            return ours.rstrip()+"\n" + ("\n".join(extras)+"\n" if extras else "")
        text=pattern.sub(resolve,text)
        lines=text.splitlines()
        # Preserve original retained checkpoint explicitly as historical, so
        # it does not contradict the single current full-closure owner.
        for i,line in enumerate(lines):
            if line.startswith("- **Phase 6 CURRENT FULL CLOSURE"):
                lines[i]=line.replace("- **Phase 6 CURRENT FULL CLOSURE","- **Phase 6 HISTORICAL dependency checkpoint",1)
        i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
        lines[i]=lines[i].replace("FIRSTnative architecture/newfactories/newCLOCK/affectedcontext andoldinputs UNRUN", "FIRSTpremergea61/1963/ZIP3f5e752d architectureB9PASS99e9de9b; newfactories/newCLOCK/affectedcontext andoldinputs running").replace("PR48dependencyintegrationnotyetdone","PR48ordinarydependencymergeNOWresolved")
        lines[i]+=" Ordinarypublishedmainbf754merge retainsallincoming129paths/P6sources; conflicts4preservedwithstagebytes. TripwireskeepsoriginalSI4+SI5+SI7guards(singleSI4copy), venueallowedpairs exactunionSI5LISTEN_ROWS+Paper_RTT_HOSTS; scope.py autounion/mainE8timeoutshrink retained. Newinputs architecturequalificationUNRUN; firsta61resultsarepremergeonly."
        i=next(i for i,line in enumerate(lines) if line.startswith("| P6 published Phase5 dependency integration |"))
        lines[i]="| P6 published Phase5 dependency integration | ROOT01a187fc / win-naji | Ordinarypublishedmainbf754merge resolved4conflicts/stagebytesheld: owncurrentHANDOFF+canonicalotherowners/readmeuserdecisions union; retainedSI4/5/7guards andSI5+PaperVENpair exactunion. Scope.py incoming58P5rows/E8onlyasyncio.timeout retained, no broadgrant. Premergea61arch9PASS99e9; mergedinputsaffectedarchitectureFIRSTUNRUN. Sourceidentity/RootP6preservation checked; no wholephaseacceptance. |"
        i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
        lines[i]+=" وصل تحديثا الخامسة المنشوران لفرع السادسة بدمج عادي؛ حُفظت ضوابط الجانبين، وفحص مدخلات الربط المتغيرة تالٍ."
        text="\n".join(lines)+"\n"
    elif name in {"docs/spec/readme-answers.md","tests/architecture/test_tripwires.py"}:
        # Readme only ours contains the user's later dependency map. Tripwire
        # block1 ours retains SI4+SI5, block2 ours retains SI7; the incoming SI4
        # duplicate is byte-equivalent to the original retained definitions.
        if name.endswith("test_tripwires.py"):
            assert len(blocks)==2
            incoming_si4=ast.parse(blocks[1][2])
            ours_si4=ast.parse(blocks[0][1])
            ours_defs={n.name:ast.dump(n) for n in ours_si4.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
            for n in incoming_si4.body:
                if isinstance(n,(ast.FunctionDef,ast.ClassDef)):
                    assert ours_defs[n.name]==ast.dump(n),n.name
        text=pattern.sub(lambda m:m[1],text)
    else:
        assert len(blocks)==1
        text=pattern.sub(lambda m:m[1]+m[2],text)
    assert not re.search(r"^(<<<<<<<|=======|>>>>>>>)",text,re.M)
    if name.endswith(".py"):
        ast.parse(text)
        names=[n.name for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
        assert len(names)==len(set(names)),name
    resolved[name]=text
for name,text in resolved.items():
    path=repo/name
    assert path.read_bytes()==old_bytes[name],name
    path.write_text(text,encoding="utf-8",newline="\n")
# Every tracked P6 source/test path absent from incoming modifications stays exact.
before=subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,encoding="utf-8").strip()
incoming=set(subprocess.check_output(["git","diff","--name-only","HEAD...MERGE_HEAD"],cwd=repo,encoding="utf-8").splitlines())
preserved=[]
for name in subprocess.check_output(["git","ls-tree","-r","--name-only",before],cwd=repo,encoding="utf-8").splitlines():
    if name.startswith(("src/","deploy/","scripts/","tests/")) and name not in incoming:
        assert (repo/name).read_bytes()==subprocess.check_output(["git","show",before+":"+name],cwd=repo),name
        preserved.append(name)
receipt={"state":"ORDINARY_MERGE_CONFLICTS_RESOLVED_ACCEPTANCE_UNRUN","source_parent":before,
         "incoming_parent":subprocess.check_output(["git","rev-parse","MERGE_HEAD"],cwd=repo,encoding="utf-8").strip(),
         "conflicts":{name:hashlib.sha256(text.encode("utf-8")).hexdigest() for name,text in resolved.items()},
         "unaffected_source_paths_byteexact":preserved,"all_original_stages_preserved":True,
         "new_merged_input_qualification":"UNRUN, premerge9 architecture99e9 does not cover these changed package/grant inputs"}
(base/"merge-resolution.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
for command in (["git","add",*conflicted],["git","diff","--cached","--check"],["git","commit","-m","Merge published Phase 5 dependencies while preserving Phase 6 ownership and guards"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(command,cwd=repo,check=True)
