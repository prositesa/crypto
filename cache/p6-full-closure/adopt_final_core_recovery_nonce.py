from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/core-startup-recovery"
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(["git", *args], cwd=repo, text=True, encoding="utf-8").strip()

assert git("rev-parse", "HEAD").startswith("d4196dd81")
assert set(git("diff", "--name-only").splitlines()) == {
    "src/trader/sys/service/brain.py",
    "src/trader/sys/service/brain_account_context.py",
}
ready = base / "temporary-collision/nonce-source-repair/ready-static.json"
assert digest(ready) == "1140e15ba7256cd83800cb19a5c133936178b8e0c368e5e05a885ce2c7869879"
packet = json.loads(ready.read_text(encoding="utf-8"))
assert digest(base / "source-repair/ready-static.json") == "cc0b13c2e0ba79c6bead76d03564a7e7b72a94d5d2bc0fb96847f5540ccf5b91"
pins = {packet["source"]: packet["sha256"],
        packet["brain_factory_unchanged"]["path"]: packet["brain_factory_unchanged"]["sha256"]}
pins.update({row["path"]: row["sha256"] for row in packet["tests_byteheld"]})
for name, pin in pins.items():
    assert digest(repo / name) == pin, name
assert packet["selectors"]["total_cases"] == 30
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
current = (
    "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** "
    "Whole6 OPEN then7then8; PR48draft/unready/noauto-merge/no maincode acceptance. "
    "SOURCE2 adopted thiscommit: brain e5512412 +context68907dc1, staticREADY1140e15b "
    "with recovery intermediatecc0b/e1db preserved. Actual verified Journal/Admin+AccountAdd+mintSID lineage "
    "revokes only proved owned durableLOGIN before runtime binding/Admin/server; strictnativefixedmount/CoreUID1001/"
    "0444/nlink1/nofollow/CAS+dirfsync/allcandidateproofbeforeeffects. Unknownprivatefiles neverread/deleted/adopted. "
    "Fresh128bit temporarysuffix only; unchangedO_EXCL/nativeNOREPLACE/ownedcleanup/typedHELD onrandomfailure. "
    "No automaticlogin/sessionrestore/START/CANCEL/oldCLIcleanup, no nativeRoot/P0 acceptance. "
    "IR15actualbaseline4e0/2016/ZIP92690dec 7FAILb08f56dc preserved; newtest3a7 byteheld. "
    "PrivateTEMPdd7/2017/ZIP2c5bfdd9 actual1FAIL1PASS35f0cc3f preserved; passednativeNOREPLACE1 reused/no replay, "
    "collisionDATA notactualPIDreuse. Test5bc byteheld. NEXT committedfreeze+affectedCorearchitecture then failedTEMP1/"
    "IR15seven/affectedoldfactory22 only; literalASTselectors required, no sourceWIP tests. "
    "IR14e282/2015/ZIPcc6c B16PASSa126(new4+affected12)/SAMEreview95177 CLOSEDIR01-14; "
    "original83f1FAIL3PASS86f held. OldSBoxfixtures56ee/2015/ZIP05653 B25PASS9920537e; "
    "originalinterrupt84c08+2FAIL7355 held. ARM28f failed29ONLY raw35dc/cleanuptrue/externalbridge417a QUALIFIEDB29; "
    "originalwrapper553f UNQUAL/headunknownmetadata unchanged; retained395+fresh29 separatebasisunion, notfresh424. "
    "RootCLOCK3e282 positiveHELD+negative2PASSb557 familyRED/defaultcapsheld/exactcauseunproven. "
    "Actual25imagecontextDATA976 twoidenticaloutputs/4lockedARMwheels held; originalextra-logexit2/diagnostic21bd retained. "
    "PublishedmainPR41/52 ordinaryintegrated39d/exactgrant+VENunion, affectedarchitecture45PASS249a retained. "
    "Remaining full6: finalIR15qualifiedproof/review, IMAGEHUMANselectioncaller/helperbarrier, "
    "approvedbaseline/SI9confirmedpublisher+DBseq, actualRoot/Core1001/1120/crosscontainerRO/P0/target, "
    "currentwheel/offlinepayload/image/release/fullauthoritativegates/mutations/finalintegratedreview/"
    "verifiedmainmerge/deploy. Claude85437152 owns5 andscripts/linux_gate.py; Kimiusage-stopped/no messages. "
    "Latest sync46944 exit0/up4042/down0/conflicts0/wip10/backup204/routerreachable drift5; "
    "refused18443deletions respected/nooverride/no deploy. Qualifiedpassed scopes remain retained, notreplayed."
)
replacements = {
    "- **P6 integrated startup CURRENT CLAIM": current,
    "| P6 IR15 actual Core startup orphan recovery |":
        "| P6 IR15 actual Core startup orphan recovery | ROOT01a187fc / coreworker source2 / win-naji | "
        "SOURCE2 e551+68907 adopted thiscommit/staticREADY1140 with recoverycc0b preserved. Actualverified "
        "Journal/Admin+Add+mintSID durableownedrevocation BEFORE runtime binding/Admin/server; allcandidateproof/CAS/fsync "
        "and closednativecustody; no mkdir/fakeabsence/restore/autoHUMAN/CLIcleanup. Test3a7 byteheld. "
        "Baseline4e0/2016/ZIP92690dec actual7FAILb08f56 preserved. NEXT firstrepairedIR15seven+genuinelyaffectedfactory22; "
        "sourcearchitecture first, literalASTselectors. IR15MAJOROPEN pendingqualifiednative+SAMEbatchreview. |",
    "| P6 Core private temporary collision |":
        "| P6 Core private temporary collision | ROOT01a187fc / coreworker nonce-only / win-naji | "
        "SOURCE68907 adopted thiscommit/staticREADY1140/AST859f: ONLY fresh128bit os.urandom16suffix+constant "
        "against recoverye1db; all O_EXCL/nofollow/NOREPLACE/ownedcleanup/recoveryAST/testsbyteheld. "
        "Unknownlegacytemp neverread/deleted/adopted; randomfailure/collision typedHELD/no fallback. "
        "Actualdd7/2017/ZIP2c5bfdd9 baseline1FAIL1PASS35f0 held, DATA/notactualPIDreuse. "
        "NEXT failedTEMP1 only; successfuldirectnativeNOREPLACE1 reused/no replay. |",
    "- 2026-10-30 (ROOT الحالي):":
        "- 2026-10-30 (ROOT الحالي): حُفظ إصلاح استعادة تصاريح الحساب بعد الانقطاع قبل فتح الإدارة، "
        "وإصلاح تعارض الملف المؤقت دون لمس البقايا المجهولة. فحوص المصدر ناجحة، ويأتي فحص الإصلاح والحالات المتأثرة. "
        "إخفاقات الشواهد الأصلية محفوظة؛ نجاح عدم الاستبدال السابق محفوظ دون إعادة. "
        "تأهلت٢٩حالة الراوتر بدليل بصمة مستقل، وإصلاح النشر الذري١٦حالة وشواهد الحساب٢٥حالة؛ "
        "القبول الكامل وصلاحياتRoot المطلوبة والنشر لم تكتمل.",
}
for prefix, value in replacements.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, (prefix, indexes)
    lines[indexes[0]] = value
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (
    ["git", "add", "src/trader/sys/service/brain.py", "src/trader/sys/service/brain_account_context.py", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "fix(p6): revoke proved durable login contexts before Core admission"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(command, cwd=repo, check=True)
receipt = {"format": "p6.core-recovery-adopted.v1", "head": git("rev-parse", "HEAD"),
           "source_and_tests": pins, "ready_sha256": digest(ready),
           "native": "UNRUN on adopted source; original RED preserved; target scope30",
           "phase6": "OPEN"}
(base / "adopted-source2.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(receipt))
