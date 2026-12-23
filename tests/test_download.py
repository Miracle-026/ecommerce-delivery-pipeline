import pytest

from delay_ews.ingest import download as dl


def create_files(folder, names):
    for name in names:
        (folder / name).touch()


def test_skips_download_when_all_files_exist(tmp_path, monkeypatch):
    create_files(tmp_path, dl.EXPECTED_FILES)

    def fail(*args, **kwargs):
        raise AssertionError("should not contact Kaggle")

    monkeypatch.setattr(dl.kagglehub, "dataset_download", fail)
    assert dl.download(tmp_path) == tmp_path


def test_downloads_when_a_file_is_missing(tmp_path, monkeypatch):
    create_files(tmp_path, dl.EXPECTED_FILES[1:])

    def fake_download(handle, output_dir, force_download):
        create_files(tmp_path, dl.EXPECTED_FILES)

    monkeypatch.setattr(dl.kagglehub, "dataset_download", fake_download)
    dl.download(tmp_path)
    assert dl.missing_files(tmp_path) == []


def test_raises_when_download_is_incomplete(tmp_path, monkeypatch):
    monkeypatch.setattr(dl.kagglehub, "dataset_download", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError, match="missing"):
        dl.download(tmp_path)
