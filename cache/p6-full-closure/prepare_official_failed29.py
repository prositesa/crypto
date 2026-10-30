from pathlib import Path
base=Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")
text=(base/"run_official_target_976.py").read_text(encoding="utf-8")
start=text.index('frozen=base/')
end=text.index('selected=list(dict.fromkeys(selected))')
text=text[:start]+'''frozen=base/"target-validation-976/native-short-fixture-28f"
manifest=json.loads((frozen/"manifest.json").read_text(encoding="utf-8"))
assert manifest["head"].startswith("28f966360")
ready=json.loads((base/"target-validation-976/short-fixture-repair/ready-static.json").read_text(encoding="utf-8"))
selected=ready["selectors"]
assert len(selected)==15 and ready["selected_cases"]==29
'''+text[end:]
text=text.replace('label="P6-NATIVE-COMPOSITION-976"','label="P6-NATIVE-FAILED29-28f"').replace('evidence=target/"official-first"','evidence=target/"official-failed29-28f"')
text=text.replace('Clean detached managedreviewcopy976; canonical cache/memory only. ActiveIR14workerWIP excluded and preserved.','Clean detached managedreviewcopy fastforward976->28f; canonical cache/memory only. Exactshortfixture7 source, activeIR14/15workerWIP excluded andpreserved.')
text=text.replace('FIRSTtarget originalclock/livecomposition (earlier82ee BUSYno tests), actualguard/nativekernel, newRoot/SBoxCLOCK anddefaultfactories, changedcontext andcleanup; no priorpassedtargetcohortreplayed.','ONLY29failedtargetpreconditions fromoriginal395PASS29FAIL2aa61; nativeownedshortfixture correction, oldtest247defs/548asserts held. No395passedtargetreplay.')
text=text.replace('reports[0]["outcomes"]["passed"]>0','reports[0]["outcomes"]["passed"]==29')
(base/"run_official_failed29_28f.py").write_text(text,encoding="utf-8",newline="\n")
