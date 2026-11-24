"""Style-only preparation of owned CACHE code; no runtime imports/tests."""

import ast
import re
from pathlib import Path

SRC = Path(__file__).parent / "source"
p = SRC / "deploy/router/sbox_release.py"
s = p.read_text()
s = s.replace('from collections.abc import Callable\n', '').replace('from types import ModuleType\n', '')
s = s.replace('    from collections.abc import Mapping, Sequence\n', '    from collections.abc import Callable, Mapping, Sequence\n    from types import ModuleType\n')
s = s.replace('from dataclasses import dataclass\n', 'from dataclasses import dataclass\nfrom contextlib import suppress\n')
s = s.replace('#!/usr/local/bin/python3\n', '#!/usr/local/bin/python3\n# ruff: noqa: SLF001 -- One IMAGE owner deliberately reuses the original private native child/build mechanics.\n')
s = s.replace('    exec(compile(raw, str(path), "exec"), module.__dict__)\n', '    exec(compile(raw, str(path), "exec"), module.__dict__)  # noqa: S102 -- Only held fixed Root-owned IMAGE bytes.\n')
s = s.replace('                try:\n                    os.read(child.log_fd, 65536)\n                except BlockingIOError:\n                    pass\n', '                with suppress(BlockingIOError):\n                    os.read(child.log_fd, 65536)\n')
s = re.sub(r'\b1010\b', 'SBOX_UID', s)
s = re.sub(r'\b1012\b', 'WEB_UID', s)
s = s.replace('0o660', 'WEB_SOCKET_MODE').replace('len(fields) > 6', 'len(fields) > _MOUNT_PREFIX')
s = s.replace('len(words) == 2', 'len(words) == _HELPER_WORDS')
s = s.replace('NS: Final = 1_000_000\n', 'NS: Final = 1_000_000\nSBOX_UID: Final = 1010\nWEB_UID: Final = 1012\nWEB_SOCKET_MODE: Final = 0o660\n_MOUNT_PREFIX: Final = 6\n_HELPER_WORDS: Final = 2\n')
s = s.replace('    except Exception:\n        return 78\n', '    except Exception:  # noqa: BLE001 -- Fixed data-free privileged CLI refusal.\n        return 78\n')
lines = s.splitlines()
tree = ast.parse(s)
for n in tree.body:
    if isinstance(n, ast.FunctionDef) and n.name in {'_owned_job', '_request'}:
        annotation = 'C901, PLR0912, PLR0913, TRY301' if n.name == '_owned_job' else 'C901'
        lines[n.lineno - 1] += '  # noqa: ' + annotation + ' -- One actual bounded native owner/framing transaction retains its cleanup paths.'
s = '\n'.join(lines) + '\n'
p.write_text(s, encoding='utf-8', newline='\n')

p = SRC / 'src/trader_safebox/attestd/confirmed_slot.py'
s = p.read_text().replace('_SMALL: Final = 65536\n', '_SMALL: Final = 65536\n_MOUNT_PREFIX: Final = 6\n_HELD_FILES: Final = 3\n')
s = s.replace('len(fields) > 6', 'len(fields) > _MOUNT_PREFIX').replace('len(descriptors) != 3', 'len(descriptors) != _HELD_FILES')
p.write_text(s, encoding='utf-8', newline='\n')

p = SRC / 'src/trader_safebox/attestd/root_publish.py'
s = p.read_text().replace('_MAX_REPLY: Final = 65536\n', '_MAX_REPLY: Final = 65536\n_MOUNT_PREFIX: Final = 6\n_CLI_WORDS: Final = 5\n')
s = s.replace('len(fields) > 6', 'len(fields) > _MOUNT_PREFIX').replace('len(words) != 5', 'len(words) != _CLI_WORDS')
s = s.replace('    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey\n', '    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey  # noqa: PLC0415 -- Crypto loads only at the public signature operation boundary.\n')
s = s.replace('    except Exception:\n        return 78\n', '    except Exception:  # noqa: BLE001 -- Never echo native/crypto/input bytes from this Root CLI.\n        return 78\n')
p.write_text(s, encoding='utf-8', newline='\n')

p = SRC / 'src/trader_safebox/gate/server.py'
s = p.read_text().replace('path_info = os.stat(self._address, follow_symlinks=False)', 'path_info = Path(self._address).stat(follow_symlinks=False)')
p.write_text(s, encoding='utf-8', newline='\n')

p = SRC / 'src/trader_safebox/gate/rootsock.py'
s = p.read_text(); lines = s.splitlines(); tree = ast.parse(s)
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name == 'serve_root_owned':
        lines[node.lineno - 1] += '  # noqa: C901 -- Keep the old Root acts and the finite native-FD routes in one admission table.'
        for child in node.body:
            if isinstance(child, ast.FunctionDef) and child.name == 'handle':
                lines[child.lineno - 1] += '  # noqa: PLR0912 -- Each branch preserves one actual received-FD owner/cleanup boundary.'
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')

p = SRC / 'src/trader_safebox/sbx.py'
s = p.read_text(); lines = s.splitlines(); tree = ast.parse(s)
for node in ast.walk(tree):
    if isinstance(node, ast.ImportFrom) and node.module in {'trader_safebox.attestd.confirmed_slot', 'trader_safebox.attestd.export_owner', 'trader_safebox.attestd.start_health', 'trader_safebox.gate.rootsock'} and node.col_offset > 0:
        lines[node.lineno - 1] += '  # noqa: PLC0415 -- Compose only the actual normal bound runtime.'
    if isinstance(node, ast.FunctionDef) and node.name == '_run':
        lines[node.lineno - 1] += '  # noqa: PLR0913 -- Existing owners plus the same run actual start-selftest result.'
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
print('Prepared narrow style annotations and named ABI constants')
