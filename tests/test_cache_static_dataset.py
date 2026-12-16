from src.models.cache_static_dataset import resolve_class_root


def test_resolve_class_root_handles_nested_folder(tmp_path):
    nested = tmp_path / "SignAlphaSet" / "A"
    nested.mkdir(parents=True)
    assert resolve_class_root(tmp_path) == tmp_path / "SignAlphaSet"


def test_resolve_class_root_handles_flat_folder(tmp_path):
    (tmp_path / "A").mkdir()
    (tmp_path / "B").mkdir()
    assert resolve_class_root(tmp_path) == tmp_path
