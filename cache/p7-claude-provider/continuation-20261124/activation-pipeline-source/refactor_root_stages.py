"""Keep one Root controller while giving its concrete ownership stages named methods."""

from pathlib import Path
import textwrap

path = Path(__file__).parent / "source/deploy/router/sbox_release.py"
s = path.read_text()
a = s.index("    def prepare(self) -> None:", s.index("class Activation:"))
b = s.index("    def tick(", a)
body = s[a:b]
p0 = body.index('        for owner_name in ("STARTUP_OWNER", "JOB_OWNER"):')
p1 = body.index('        runtime = Path("/run/sbox-local")')
p2 = body.index("        # The only traversal change:")
p3 = body.index('        try:\n            self.state = _state(')
p4 = body.index('        pending = self.state["pending"]')
pre = body[:p0]
owners = body[p0:p1].rstrip() + "\n"
runtime = body[p1:p2].rstrip() + "\n"
traverse = body[p2:p3]
initial = body[p3:p4].rstrip() + "\n"
choose = body[p4:].rstrip() + "\n"
new = pre + "        self._check_prior_owners()\n        self._runtime_directory()\n" + traverse + "        self._initial_state()\n        self._select_slot()\n\n"
for name, data in [("_check_prior_owners", owners), ("_runtime_directory", runtime), ("_initial_state", initial), ("_select_slot", choose)]:
    new += f"    def {name}(self) -> None:\n" + data + "\n"
s = s[:a] + new + s[b:]

a = s.index("    def tick(", s.index("class Activation:"))
b = s.index("    def close(", a)
body = s[a:b]
p0 = body.index("        if not self.web_prepared:\n")
p1 = body.index("        if self.web is None:\n", p0)
p2 = body.index("        health = None\n", p1)
p3 = body.index("        if self.exported:\n", p2)
pre = body[:p0]
web_access = textwrap.dedent(body[p0 + len("        if not self.web_prepared:\n"):p1])
web_access = "\n".join("        " + line if line else "" for line in web_access.splitlines())
web_access = web_access.replace("            return\n", "            return False\n")
web_access = web_access.rstrip() + "\n        return True\n"
web_start = body[p1:p2]
confirm = body[p2:p3]
assert confirm.startswith("        health = None\n        if not self.confirmed:\n")
confirm = textwrap.dedent(confirm.removeprefix("        health = None\n        if not self.confirmed:\n"))
confirm = "\n".join("        " + line if line else "" for line in confirm.splitlines()).rstrip() + "\n        return health\n"
confirm = confirm.replace("self.began <=", 'cast("int", self.began) <=')
export = body[p3:].rstrip() + "\n"
new = pre + "        if not self.web_prepared and not self._provision_web_access(pid, start, deadline):\n            return\n" + web_start
new += "        health = None if self.confirmed else self._confirm_local(observation, pid, start, pidfd, deadline)\n        self._export_current(pid, health)\n\n"
new += "    def _provision_web_access(self, pid: int, start: int, deadline: int) -> bool:\n" + web_access + "\n"
new += "    def _confirm_local(self, observation: WebObservation, pid: int, start: int, pidfd: int, deadline: int) -> dict[str, object]:\n" + confirm + "\n"
new += "    def _export_current(self, pid: int, health: dict[str, object] | None) -> None:\n" + export + "\n"
s = s[:a] + new + s[b:]
path.write_text(s, encoding="utf-8", newline="\n")
print("Named actual Root stages within the single original owner")
