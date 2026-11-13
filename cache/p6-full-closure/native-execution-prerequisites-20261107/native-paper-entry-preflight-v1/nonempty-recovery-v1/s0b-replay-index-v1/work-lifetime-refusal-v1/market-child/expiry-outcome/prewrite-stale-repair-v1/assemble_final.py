from pathlib import Path
E=Path(__file__).parent

def read(name): return (E/f"candidate_{name}.py").read_text(encoding="utf-8")
def save(name,value): (E/f"candidate_{name}.py").write_bytes(value.encode("utf-8"))
s=read("native_paper")
anchor="class NativePaperWork:\n"
assert s.count(anchor)==1
signal='class _NativePaperMetadataStale(InvalidCommit):\n    """The original pre-write guard refused only a metadata successor; no write grant."""\n\n    __slots__ = ("capture", "current", "work")\n\n    def __init__(self, work: NativePaperWork, current: _Root) -> None:\n        super().__init__("native PAPER original decision metadata changed before write")\n        self.work, self.capture, self.current = work, work._capture, current\n\n\n'
s=s.replace(anchor,signal+anchor)
s=s.replace("for kind in (NativePaperWork, _WorkCapture)","for kind in (NativePaperWork, _WorkCapture, _NativePaperMetadataStale, PaperDecisionCalculation, Stale)")
a=s.index("    def check(self, *, caller: bool) -> None:\n",s.index("class NativePaperWork:"))
b=s.index("\n\nclass NativePaperRiskRepository:",a)
old=s[a:b]
root_start=old.index("            or (\n                (current := owner._capture_root())")
root_end=old.index("            or (caller and asyncio.current_task()",root_start)
root=old[root_start:root_end]
body=old[:root_start]+old[root_end:]
body=body.replace("    def check(self, *, caller: bool) -> None:\n        self._issued()", "    def _check_lifetime(self, *, caller: bool) -> _Root:\n        _system_execution_originals()\n        self._issued()")
body += "\n        return owner._capture_root()  # noqa: SLF001 -- Read the current Root only after full lifetime/horizon checks.\n"
methods='\n    def _metadata_stale(self, current: _Root) -> bool:\n        before = self._capture.before\n        return (\n            self._capture.kind is NativePaperWorkKind.DECISION\n            and self._capture.deadline_ns is not None\n            and self._accounted_root is None\n            and self._physical_commit is None\n            and type(current) is _Root\n            and type(before) is _Root\n            and current is not before\n            and type(current.head) is str\n            and type(before.head) is str\n            and current.head == before.head\n            and current.books is before.books\n            and current.receipts is before.receipts\n            and current.contexts is before.contexts\n            and current.records is before.records\n            and current.clock is before.clock\n        )\n\n    def check(self, *, caller: bool) -> None:\n        current = self._check_lifetime(caller=caller)\n        if current is not (\n            self._before if self._accounted_root is None else self._accounted_root\n        ) and (\n            self._kind is not NativePaperWorkKind.READ\n            or type(current) is not _Root\n            or type(self._before) is not _Root\n            or type(current.head) is not str\n            or type(self._before.head) is not str\n            or current.head != self._before.head\n            or current.books is not self._before.books\n            or current.receipts is not self._before.receipts\n            or current.contexts is not self._before.contexts\n            or current.records is not self._before.records\n        ):\n            if self._metadata_stale(current):\n                raise _NativePaperMetadataStale(self, current)\n            raise InvalidCommit("native PAPER operation lifetime/root/task changed")\n\n    def check_prewrite(self) -> bool:\n        """Select only a no-effect Writer return after an actual strict guard refusal."""\n        _system_execution_originals()\n        try:\n            self.check(caller=False)\n        except _NativePaperMetadataStale as refusal:\n            if (\n                type(refusal) is not _NativePaperMetadataStale\n                or refusal.work is not self\n                or refusal.capture is not self._capture\n                or not self._metadata_stale(refusal.current)\n                or not self._metadata_stale(self._check_lifetime(caller=False))\n                or self._physical_result is not None\n                or self._publication is not None\n                or self._cut is not None\n            ):\n                raise InvalidCommit("native PAPER original pre-write metadata refusal required") from refusal\n            return True\n        return False\n\n    def stale_decision(self) -> PaperDecisionCalculation:\n        """Construct DATA only inside the original owned Writer\'s no-effect branch."""\n        _system_execution_originals()\n        current = self._check_lifetime(caller=False)\n        if not self._metadata_stale(current) or self._physical_result is not None:\n            raise InvalidCommit("native PAPER unchanged pre-write metadata refusal required")\n        return PaperDecisionCalculation(\n            self._capture.before,\n            None,\n            Stale(self._owner._current(current, RiskBook.PAPER)),\n            None,\n        )\n\n    def check_returned(self, result: NativePaperPublicationResult | NativePaperSourceV2, *, caller: bool) -> None:\n        """Authenticate an actual Store return; never grants permission to write."""\n        _system_execution_originals()\n        self._issued()\n        self._backend.check_metadata()\n        self._backend._returned(self, result)\n        try:\n            self.check(caller=caller)\n        except _NativePaperMetadataStale:\n            if (\n                self._capture.kind is not NativePaperWorkKind.DECISION\n                or type(result) is not PaperDecisionCalculation\n                or self._physical_result is not result\n                or result.before is not self._capture.before\n                or result.after is not None\n                or result.step is not None\n                or type(result.result) is not Stale\n                or self._physical_commit is not None\n                or self._accounted_root is not None\n                or not self._metadata_stale(self._check_lifetime(caller=caller))\n            ):\n                raise InvalidCommit("native PAPER actual no-effect Stale return required") from None\n'
s=s[:a]+body+methods+s[b:]
# Original Backend can only select Store's no-write branch; Work.check is unchanged strict permission.
old='        work.check(caller=False)\n        self.check_metadata()\n        self._verify()\n        result = self._publish(work)\n'
new='        self.check_metadata()\n        if type(work) is NativePaperWork:\n            work.check_prewrite()\n        else:\n            work.check(caller=False)\n        self._verify()\n        result = self._publish(work)\n'
assert s.count(old)==1;s=s.replace(old,new)
old="            backend._returned(work, result)  # noqa: SLF001 -- Original registered work/physical Store proof.\n            work.check(caller=True)"
assert s.count(old)==2;s=s.replace(old,"            backend._returned(work, result)  # noqa: SLF001 -- Original registered work/physical Store proof.\n            work.check_returned(result, caller=True)",1)
save("native_paper",s)
s=read("paper")
a=s.index("    def _publish_native_decision(")
b=s.index("    def _capture_native_work",a)
part=s[a:b]
part=part.replace("        work.check(caller=False)\n        self._verify_native_owner()","        prewrite_stale = work.check_prewrite()\n        self._verify_native_owner()",1)
part=part.replace("        if executable:\n", "        if executable and not prewrite_stale:\n",1)
anchor="            if work._kind is NativePaperWorkKind.EXPIRY:"
idx=part.index(anchor)
branch='            if prewrite_stale or work.check_prewrite():\n                calculated = work.stale_decision()\n                if self._fingerprint(writer) != before:\n                    raise RepositoryConflictError("PAPER_NATIVE_NO_EFFECT_STALE_WRITER_CHANGED")\n                work._publication, work._cut = current, cut  # noqa: SLF001 -- Same actual Writer return, with no transaction/FULL/receipt.\n                return calculated\n'
part=part[:idx]+branch+part[idx:]
# Receipt registered only AFTER genuine owner.call has returned; post-call uses returned-only boundary.
part=part.replace("            work.check(caller=False)\n        return result", "            work.check_returned(result, caller=False)\n        return result")
s=s[:a]+part+s[b:]
# Current is a return-only callback, not the write guard.
a=s.index("    def _current_native_work(");b=s.index("    def _verify_native_commit(",a)
part=s[a:b];assert part.count("        work.check(caller=False)")==2
pos=part.rfind("        work.check(caller=False)");part=part[:pos]+"        result = self._native_returns.get(work)\n        if result is None:\n            raise RepositoryConflictError(\"PAPER_NATIVE_ACTUAL_WRITER_RETURN_REQUIRED\")\n        work.check_returned(result, caller=False)"+part[pos+len("        work.check(caller=False)"):]
s=s[:a]+part+s[b:];save("paper",s)
s=read("paper_runtime");a=s.index("    async def _publish(self,");b=s.index("    async def _publish_configuration",a)
part=s[a:b];assert part.count("            work.check(caller=True)")==2
pos=part.rfind("            work.check(caller=True)");part=part[:pos]+"            work.check_returned(result, caller=True)"+part[pos+len("            work.check(caller=True)"):]
s=s[:a]+part+s[b:];save("paper_runtime",s)
