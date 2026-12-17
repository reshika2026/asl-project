from src.models.cache_dynamic_dataset import resample_indices, resolve_dynamic_root


def test_resample_indices_uniform():
    assert resample_indices(60, 30)[0] == 0
    assert resample_indices(60, 30)[-1] == 59
    assert len(resample_indices(10, 30)) == 30
    assert resample_indices(0, 30) == []


def test_resolve_dynamic_root_handles_nested_folder(tmp_path):
    nested = tmp_path / "ASL_dynamic" / "Hello"
    nested.mkdir(parents=True)
    assert resolve_dynamic_root(tmp_path) == tmp_path / "ASL_dynamic"
