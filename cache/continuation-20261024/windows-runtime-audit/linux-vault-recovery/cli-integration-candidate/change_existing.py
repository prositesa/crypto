"""Narrow cache-only edits of preserved CLI/context/terminal contracts."""
import ast
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE = BASE / "source"


def change(name, before, after):
    p = SOURCE / name
    text = p.read_text(encoding="utf-8")
    assert text.count(before) == 1, (name, before)
    p.write_bytes(text.replace(before, after).encode())


name = "src/trader/admin/vault/commands.py"
change(name, 'cls, vault: Vault, clock: Clock, console: Console, stdout: TextIO, stderr: TextIO\n', 'cls, vault: Vault, clock: Clock, console: Console, stdout: TextIO, stderr: TextIO,\n        *, masker: Masker | None = None\n')
change(name, '        masker = Masker()\n', '        masker = Masker() if masker is None else masker\n')
change(name, '    commands = (\n', '    from trader.admin.vault.vault_commands import vault_commands  # noqa: PLC0415\n\n    commands = (\n')
change(name, '    return MappingProxyType({(command.group, command.name): command for command in commands})\n', '    return MappingProxyType(\n        {(command.group, command.name): command for command in (*commands, *vault_commands())}\n    )\n')
change(name, '    "Copy the public key from this window, or pipe it with \'| clip\'. Do not save it with \'>\' in",\n    "Windows PowerShell: that adds a byte-order mark or writes UTF-16, so the file no longer",\n    "starts with \'-----BEGIN\' and the exchange may refuse it (SAFE-09).",', '    "Copy this PUBLIC key from the container terminal to the exchange. Keep its PEM lines",\n    "unchanged, including BEGIN and END. If redirected, use plain UTF-8/ASCII without a BOM;",\n    "never copy or export the private half (SAFE-09).",')
change(name, '``clip`` or a redirect carries nothing else).', 'a clipboard client or redirect carries nothing else).')

name = "src/trader/admin/vault/console.py"
p = SOURCE / name
text = p.read_text(encoding="utf-8")
start = text.index('"""')
end = text.index('"""', start + 3) + 3
text = text[:start] + '''"""Native Linux no-echo console for exchange keys and secrets.

Owner: SECURITY SC-D03/SC-T17, Linux plan L6, Q-SI3-1/A3. Exchange
secret values still come only from the hidden interactive terminal prompt.
The separately typed master-key FIFO intake belongs to vaultkey, not Console.
stdin+stdout must be actual terminals for destructive/signed operations;
this prevents accidental pipes and is not an isolation/security boundary.
getpass's echoing fallback remains an error. Python cannot wipe its returned str.
"""''' + text[end:]
text = text.replace('import ctypes\n', '').replace('from ctypes import wintypes\n', '').replace('if sys.platform == "win32":\n    import msvcrt\n\n', '')
tree = ast.parse(text)
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_fd_is_console')
lines = text.splitlines(keepends=True)
lines[fn.lineno - 1:fn.end_lineno] = ['def _fd_is_console(fd: int) -> bool:\n', '    """Ask the native OS, not only a stream wrapper, whether fd is a terminal."""\n', '    return os.isatty(fd)\n']
text = ''.join(lines).replace('Open a PowerShell window and run it yourself', 'run it in a terminal: RouterOS /container/shell or ssh -t')
p.write_bytes(text.encode())
change('src/trader/admin/vault/vault.py', 'DEFAULT_NAMESPACE: Final = "trader-desktop"', 'DEFAULT_NAMESPACE: Final = "trader"')
print('cache-only context, registry and console changes prepared')
