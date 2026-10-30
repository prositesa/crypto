from pathlib import Path
import hashlib
import json

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/account-custody-v1"
result=json.loads((base/"production-native-first-a61/P6-PRODUCTION-NEW-a61-result.json").read_text(encoding="utf-8"))
assert result["exit"]==1 and not result["qualified"] and not result["after"]
assert result["log_sha256"]=="2f829cb7d194bbdf95691136cd5d2b07ebd43c937a026f7b0b218baf49805459"
name="tests/unit/service/test_brain_account_production.py"
assert hashlib.sha256((repo/name).read_bytes()).hexdigest()=="b6625f372d36c55990fd18248ce63803e09ee828e7b71c8c392c6f749f11e9f0"
claim={"owner":"ROOT01a187fc / coreworker / win-naji","test_only":name,
       "only_function":"test_actual_admin_fsync_context_then_relay_and_durable_reopen",
       "scope":"Actual firstnew productionB41PASS2FAIL2f829c preserved. FsyncWitness hooked os.fsync but real BrainJournal owns captured module _sync=os.fsync alias; hook the actual journal _sync too, preserving real original fsync call and ALLcurrent assertions/payloads/parametrization/production source. Onlynew import plus one monkeypatch binding within named test; no global fake successful fsync.",
       "before_sha256":"b6625f372d36c55990fd18248ce63803e09ee828e7b71c8c392c6f749f11e9f0"}
(base/"production-core-tests/fixture-sync-ownership.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8",newline="\n")
path=repo/"docs/HANDOFF.md"
original=path.read_bytes()
lines=original.decode("utf-8").splitlines()
assert not any(line.startswith("<<<<<<<") for line in lines)
i=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i]+=" ACTUALpremergea61productionNEW B41PASS2FAIL2f829cb7/qualifiedfalse retained; bothdurable-reopenwitnesses hookedos.fsyncbutjournalcaptured_syncaliasunobserved. CoreworkerTESTONLYlease onefunctionactualjournal._sync hook+import, realfsync/assertions/payloads preserved; no productionrewrite. UnrunCLOCK/context/affectedscopesremainUNRUN."
i=next(i for i,line in enumerate(lines) if line.startswith("| P6 Core actual account production wiring |"))
lines[i]="| P6 Core actual account production wiring | ROOT01a187fc source2; coreworker fixture-only test1 / win-naji | SOURCE9840brain97cf+admin2c46/testb662. Actualfirstproduction41PASS2FAIL2f829cb7 (wholebatchRED/qualifiedfalse); bothjournal-fsyncwitnessIndexError becausecapturedjournal._syncaliasnotobserved byos.fsynchook. Claimfixture-sync-ownership.json import+oneactualaliasbinding only, allpayload/assertions+productionheld. Failed2onlynext; 41passing sourcequalifiedseparately, no replay/whole6claim. |"
i=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i]+=" الفحص الأول للمصانع سجل ٤١ ناجحة وإخفاقين في رصد مزامنة السجل داخل الشاهد؛ يُربط الشاهد بمرجع المزامنة الفعلي مع حفظ تأكيداته والمصدر."
assert path.read_bytes()==original
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
