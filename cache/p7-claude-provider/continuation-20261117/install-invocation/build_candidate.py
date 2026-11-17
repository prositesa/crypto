"""Static source assembly only. Writes cache candidate, never canonical/P6-owned sources."""
from pathlib import Path
import ast
import difflib
import hashlib
import json

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "base/deploy/router"
DEST = ROOT / "candidate/deploy/router"


def replace_once(source: str, before: str, after: str) -> str:
    if source.count(before) != 1:
        raise ValueError(f"Expected one source seam: {before[:80]!r}")
    return source.replace(before, after)


kernel = (BASE / "supervisor.py").read_text(encoding="utf-8")
kernel = replace_once(kernel, "class InstallationOwner(Protocol):", (ROOT / "kernel_types.py.fragment").read_text(encoding="utf-8") + "class InstallationOwner(Protocol):")
kernel = replace_once(kernel, "    descendants: dict[int, int] = field(default_factory=dict)\n\n\nSBOX_SOURCE_CONTROL", "    descendants: dict[int, int] = field(default_factory=dict)\n    intent: CliInstallIntent | None = None\n\n\nSBOX_SOURCE_CONTROL")
kernel = replace_once(kernel, "        self._installation_held = False\n", "        self._installation_held = False\n        self._cli_install_owner: CliInstallOwner | None = None\n")
kernel = replace_once(kernel, "    helper_group: _HelperGroup | None = None,\n) -> Child:", "    helper_group: _HelperGroup | None = None,\n    on_child: Callable[[Child], None] | None = None,\n) -> Child:")
kernel = replace_once(kernel, "        return Child(pid, reader, ready_reader, pid_fd)\n", "        child = Child(pid, reader, ready_reader, pid_fd)\n        if on_child is not None:\n            on_child(child)\n        return child\n")
kernel = replace_once(kernel, "    def bind_sbox_source(self, directory: SafeDirectory, preparation: ServiceSpec | None) -> None:", (ROOT / "kernel_methods.py.fragment").read_text(encoding="utf-8") + "    def bind_sbox_source(self, directory: SafeDirectory, preparation: ServiceSpec | None) -> None:")
kernel = replace_once(kernel, "        run.cancelled_at = now\n", "        run.cancelled_at = now\n        if run.intent is not None and self._cli_install_owner is not None:\n            self._installation_held = True\n            self._cli_install_owner.unknown_install(run.intent)\n")
kernel = replace_once(kernel, "    def _installation_finish(self, run: _InstallationRun, now: int) -> None:\n        owner = self._installation_owner", "    def _installation_finish(self, run: _InstallationRun, now: int) -> None:\n        if run.intent is not None:\n            self._cli_install_finish(run, now)\n            return\n        owner = self._installation_owner")
kernel = replace_once(kernel, "                elif fields == {\"verb\": \"status\"}:", "                elif fields in ({\"verb\": \"cli-install\"}, {\"verb\": \"cli-install-status\"}):\n                    response = self._cli_install_request(connection, fields[\"verb\"], now)\n                elif fields == {\"verb\": \"status\"}:")
# Every shutdown/cancellation enters the same unknown marker before generic cleanup.
kernel = replace_once(kernel, "            if operation.wait_status is None or operation.descendants:\n", "            if operation.intent is not None and self._cli_install_owner is not None:\n                self._cli_install_owner.unknown_install(operation.intent)\n            if operation.wait_status is None or operation.descendants:\n")

installer = (BASE / "brain_cli_install.py").read_text(encoding="utf-8")
installer = replace_once(installer, "from typing import TYPE_CHECKING, Final, NoReturn", "from typing import TYPE_CHECKING, Final")
installer = replace_once(installer, '        "INSTALL_INPUT",', '        "HANDOFF_CONTEXT",\n        "INSTALL_INPUT",')
installer = replace_once(installer, "def install_from_intake(provider: str, version: str) -> dict[str, object]:", "def install_from_intake(provider: str, version: str, *, expected_bundle: tuple[str, int] | None = None) -> dict[str, object]:")
installer = replace_once(installer, "    data = _read_intake(provider, version, row)\n    return install_tree", "    data = _read_intake(provider, version, row)\n    if expected_bundle is not None and (hashlib.sha256(data).hexdigest(), len(data)) != expected_bundle:\n        raise CliInstallError(\"HANDOFF_CONTEXT\")\n    return install_tree")
start = installer.index("def install_from_handoff() -> NoReturn:")
end = installer.index("def _emit(", start)
installer = installer[:start] + (ROOT / "installer_handoff.py.fragment").read_text(encoding="utf-8") + installer[end:]
installer = replace_once(installer, 'description="IMAGE CLI bundle tree (B10); install is HELD."', 'description="IMAGE CLI bundle tree (B10); install requires original Root sealed handoff."')
installer = replace_once(installer, "The root invocation point is HELD, a Root decision: install_from_handoff() and the\n``install`` command refuse with CLI_INSTALL_HANDOFF_HELD, and nothing here calls\ninstall_from_intake. Activation, the current link, any ai-uid ownership and execution of\nthe CLI are out of scope and never performed here.", "The install command consumes only the original Root's sealed FD3 and immutable\nexplicit intent. It selects the one protected IMAGE row and binds the intake to that\nintent before reusing install_from_intake. Activation, the current link, any ai-uid\nownership and execution of the CLI are out of scope and never performed here.")

image = (BASE / "supervisor_image.py").read_text(encoding="utf-8")
image = replace_once(image, "        track_pidfd: bool = False,\n    ) -> kernel_types.Child: ...", "        track_pidfd: bool = False,\n        on_child: Callable[[kernel_types.Child], None] | None = None,\n    ) -> kernel_types.Child: ...")
image = replace_once(image, "@dataclass(frozen=True)\nclass _BrainConfiguration:", (ROOT / "image_owner.py.fragment").read_text(encoding="utf-8") + "@dataclass(frozen=True)\nclass _BrainConfiguration:")
image = replace_once(image, "            owner = BrainInstallationOwner(k, specs)", "            owner = BrainCliInstallRequestOwner(k, specs)")
image = replace_once(image, "            installation_owner=configuration.installation_owner,\n        )\n        instance.listen(SUPCTL_GID)", "            installation_owner=configuration.installation_owner,\n        )\n        if isinstance(configuration.installation_owner, BrainCliInstallRequestOwner):\n            configuration.installation_owner.bind_install_state(state)\n            instance.bind_cli_install(configuration.installation_owner)\n        instance.listen(SUPCTL_GID)")
image = replace_once(image, 'KERNEL_SHA: Final = "5727fcb398bc2b2468648e438e9388edfb4368c30aa136043b8538fb7de62bb0"', f'KERNEL_SHA: Final = "{hashlib.sha256(kernel.encode()).hexdigest()}"')

outputs = {"supervisor.py": kernel, "brain_cli_install.py": installer, "supervisor_image.py": image}
manifest = {"format": "p7.install-invocation-cache-candidate.v1", "source_head": "6fd22da8fc0b7d6e6a4cd0240ea88546e48f7486", "status": "SOURCE_ONLY_UNQUALIFIED", "files": {}}
patches = []
for name, value in outputs.items():
    ast.parse(value, filename=name)
    target = DEST / name
    target.write_text(value, encoding="utf-8", newline="\n")
    original = (BASE / name).read_text(encoding="utf-8")
    patches.extend(difflib.unified_diff(original.splitlines(keepends=True), value.splitlines(keepends=True), fromfile="a/deploy/router/" + name, tofile="b/deploy/router/" + name))
    manifest["files"]["deploy/router/" + name] = {"base_sha256": hashlib.sha256(original.encode()).hexdigest(), "candidate_sha256": hashlib.sha256(value.encode()).hexdigest()}
(ROOT / "install-invocation.patch").write_text("".join(patches), encoding="utf-8", newline="\n")
(ROOT / "CANDIDATE.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"status": "AST_PARSE_ONLY", "files": len(outputs), "patch_lines": len(patches)}))
