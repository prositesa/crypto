from pathlib import Path
import ast
B=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-runtime-reconciliation/reinitialize-owner-candidate')
p=B/'source/tests/unit/vault/test_file_vault_io.py'
s=p.read_text(encoding='utf-8')
s+=r'''


def test_reinitialize_can_archive_retained_generations_when_the_primary_is_absent(world: World) -> None:
    (world.directory / "vault.tv1").unlink()
    before = _managed_ciphertexts(world.directory)
    assert before
    assert _reinitialize(world).generation() == 1
    _assert_old_ciphertexts_retained(world.directory, before)


def test_reinitialize_of_no_retained_state_refuses_and_keeps_normal_init_explicit(world: World) -> None:
    (world.directory / "vault.tv1").unlink()
    for path in (world.directory / "backup").iterdir():
        path.unlink()
    with pytest.raises(VaultFileAbsentError):
        _reinitialize(world)
    assert not (world.directory / "vault.tv1").exists()
    assert not (world.directory / "lost").exists()
'''
ast.parse(s)
p.write_text(s,encoding='utf-8',newline='\n')
