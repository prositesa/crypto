"""Prepare the claimed final factory/server hooks, without imports or execution."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-hooks-v1"
assert not E.exists()
claim = json.loads((E.parent / "CLAIM.json").read_bytes())
sha = lambda raw: hashlib.sha256(raw).hexdigest()
server_name = "src/trader/sys/service/server.py"
brain_name = "src/trader/sys/service/brain.py"
old = {name: (W / name).read_bytes() for name in (server_name, brain_name)}
assert sha(old[server_name]) == "8281cd990f350e08105e23fa6e879de133d087b7910c5901b37eb1a175984084"
assert sha(old[brain_name]) == "25cca358210ceaae8faae651dc76a54116a1a87676562d81aa861ad7d30ee364"
assert all(name in claim["ownership"]["Root_serialized_final"]["production"] for name in old)
changes = {name: [] for name in old}
texts = {name: raw.decode("utf-8") for name, raw in old.items()}

def change(name: str, before: str, after: str) -> None:
    assert texts[name].count(before) == 1, (name, before)
    texts[name] = texts[name].replace(before, after, 1)
    changes[name].append((before, after))

change(server_name,
    "from trader.sys.service.brain_admin import BrainAdmin\n",
    "from trader.sys.service.brain_admin import BrainAdmin\n"
    "from trader.sys.service.brain_current_status import CurrentStatusOwner\n")
change(server_name,
    "        self._cleanups: set[asyncio.Task[None]] = set()\n\n    def bind_installation",
    "        self._cleanups: set[asyncio.Task[None]] = set()\n"
    "        self._current_status_owner: CurrentStatusOwner | None = None\n\n"
    "    def bind_current_status(self, owner: CurrentStatusOwner) -> None:\n"
    "        if (\n"
    "            type(owner) is not CurrentStatusOwner\n"
    "            or owner.runtime is not self.runtime\n"
    "            or self._current_status_owner is not None\n"
    "            or self._server is not None\n"
    "            or self._tasks\n"
    "            or self._writers\n"
    "            or self._closing\n"
    "        ):\n"
    "            raise RuntimeRefusedError(\"CORE_CURRENT_STATUS_OWNER_REQUIRED\")\n"
    "        CurrentStatusOwner.check_binding(owner)\n"
    "        self._current_status_owner = owner\n\n"
    "    def bind_installation")
change(server_name,
    "        elif type(body) is bw.AccountStatusReportV1:\n"
    "            self.runtime.account_status(session, body)\n",
    "        elif type(body) is bw.AccountStatusReportV1:\n"
    "            self.runtime.account_status(session, body)\n"
    "        elif type(body) is bw.AccountStatusReportV2:\n"
    "            self.runtime.account_current_status(session, body)\n")
change(server_name,
    "            session = await self._admit_hello(uid, hello.body, channel)\n"
    "            await channel.write(first)\n",
    "            session = await self._admit_hello(uid, hello.body, channel)\n"
    "            await channel.write(first)\n"
    "            if self._current_status_owner is not None:\n"
    "                CurrentStatusOwner.notify_startup(self._current_status_owner, session)\n")
change(brain_name,
    "from trader.sys.service.brain_cycle import production_cycle\n",
    "from trader.sys.service.brain_current_status import CurrentStatusOwner\n"
    "from trader.sys.service.brain_cycle import production_cycle\n")
change(brain_name,
    "        canary_schedule: AutomaticCanaryOwner | None = None,\n",
    "        canary_schedule: AutomaticCanaryOwner | None = None,\n"
    "        current_status_owner: CurrentStatusOwner | None = None,\n")
change(brain_name,
    "        self._canary_schedule = canary_schedule\n",
    "        self._canary_schedule = canary_schedule\n"
    "        if current_status_owner is not None:\n"
    "            if (\n"
    "                type(current_status_owner) is not CurrentStatusOwner\n"
    "                or type(server) is not BrainServer\n"
    "                or status_listener is None\n"
    "                or current_status_owner.runtime is not runtime\n"
    "                or current_status_owner.files is not settings_file\n"
    "                or current_status_owner.contexts is not status_listener.publisher\n"
    "                or current_status_owner.producer is not status_listener.producer\n"
    "                or server._current_status_owner is not current_status_owner  # noqa: SLF001 -- Same defining factory/server owner.\n"
    "            ):\n"
    "                raise RuntimeRefusedError(\"CORE_CURRENT_STATUS_OWNER_REQUIRED\")\n"
    "            CurrentStatusOwner.check_binding(current_status_owner)\n"
    "        self._current_status_owner = current_status_owner\n")
change(brain_name,
    "            await self.runtime.start()\n"
    "            if self._canary is not None:\n",
    "            await self.runtime.start()\n"
    "            if self._current_status_owner is not None:\n"
    "                CurrentStatusOwner.start(self._current_status_owner)\n"
    "            if self._canary is not None:\n")
change(brain_name,
    "        except BaseException:\n"
    "            await self.close()\n"
    "            raise\n",
    "        except BaseException as primary:\n"
    "            try:\n"
    "                await self.close()\n"
    "            except BaseException as cleanup:\n"
    "                raise primary from cleanup\n"
    "            raise\n")
change(brain_name,
    "        self._closed = True\n"
    "        if self._canary_schedule is not None:\n",
    "        self._closed = True\n"
    "        if self._current_status_owner is not None:\n"
    "            CurrentStatusOwner.begin_close(self._current_status_owner)\n"
    "        if self._canary_schedule is not None:\n")
change(brain_name,
    "        finally:\n"
    "            try:\n"
    "                if self._installation is not None:\n"
    "                    await self._installation.close()\n"
    "            finally:\n"
    "                await self._close_components()\n",
    "        finally:\n"
    "            try:\n"
    "                if self._current_status_owner is not None:\n"
    "                    await CurrentStatusOwner.close(self._current_status_owner)\n"
    "            finally:\n"
    "                try:\n"
    "                    if self._installation is not None:\n"
    "                        await self._installation.close()\n"
    "                finally:\n"
    "                    await self._close_components()\n")
change(brain_name,
    "        status_listener = BrainStatusListener(\n"
    "            runtime, contexts, timeout_ms=REQUEST_TIMEOUT_S * 1000\n"
    "        )\n"
    "        service = BrainService(\n",
    "        status_listener = BrainStatusListener(\n"
    "            runtime, contexts, timeout_ms=REQUEST_TIMEOUT_S * 1000\n"
    "        )\n"
    "        current_status = CurrentStatusOwner(runtime, settings_file, contexts, status_listener.producer)\n"
    "        server.bind_current_status(current_status)\n"
    "        service = BrainService(\n")
change(brain_name,
    "            canary_schedule=canary_schedule,\n",
    "            canary_schedule=canary_schedule,\n"
    "            current_status_owner=current_status,\n")

for name, text in texts.items():
    ast.parse(text, filename=name)
    inverse = text
    for before, after in reversed(changes[name]):
        assert inverse.count(after) == 1
        inverse = inverse.replace(after, before, 1)
    assert inverse.encode("utf-8") == old[name]
E.mkdir()
for name, text in texts.items():
    (E / (Path(name).stem + ".before.py")).write_bytes(old[name])
    (W / name).write_text(text, encoding="utf-8", newline="\n")
(E / "SOURCE_PROOF.json").write_text(json.dumps({
    "scope": "SOURCE_ONLY_UNQUALIFIED_UNHOOKED_UNTIL_FULL_PAIRED_SOURCE_AND_ACCEPTANCE",
    "paths": {name: {"before_sha256": sha(old[name]), "after_sha256": sha((W / name).read_bytes()),
                     "whole_byte_inverse": True} for name in old},
    "same_original_listener_producer": True,
    "sole_runtime_binding": "CurrentStatusOwner constructor; not rebound by Root",
    "notification": "Only after successful awaited exact original HELLO echo, same native channel postdrain check",
    "no_deploy_or_execution": True,
    "next": "Freeze complete paired20, inspect lifecycle/primary errors, source review/static and genuine healthy controls",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("ROOT_HOOKS_SOURCE_ONLY_PREPARED")
