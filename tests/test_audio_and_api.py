import json
import os
from types import SimpleNamespace

from audio_utilities import AudioUtilities
from api import MetadataUpdaterAPI
from metadata_updater_webview import ProcessingPool


class FakeView:
    def __init__(self):
        self.calls = []

    def evaluate_js(self, cmd: str):
        self.calls.append(cmd)


def test_audio_sanitize_and_reserved_names():
    utils = AudioUtilities()
    assert utils._sanitize_for_rename('Artist: "Song"?\x00') == "Artist Song"
    assert utils._sanitize_for_rename("CON") == "_CON"
    assert utils._sanitize_for_rename("nul") == "_nul"
    assert len(utils._sanitize_for_rename("a" * 300, max_length=50)) == 50


def test_audio_case_only_rename(tmp_path):
    utils = AudioUtilities()
    orig = tmp_path / "drake - hotline bling.mp3"
    orig.write_bytes(b"fake")

    new_path = utils.rename_file(str(orig), "Drake", "Hotline Bling")
    assert new_path is not None
    assert os.path.basename(new_path) == "Drake - Hotline Bling.mp3"
    assert os.path.exists(new_path)


def test_api_eval_safely_serializes_windows_paths_and_quotes():
    api = MetadataUpdaterAPI.__new__(MetadataUpdaterAPI)
    api._view = FakeView()
    api._request_user_attention = lambda: None

    win_path = r"C:\Users\new\track's\test.mp3"
    api._on_current_file(win_path)
    api._on_review_needed(win_path, [{"title": "T"}], {"title": "T"})

    assert len(api._view.calls) == 2
    # Must contain valid JSON-escaped string literal
    assert json.dumps(win_path) in api._view.calls[0]
    assert json.dumps(win_path) in api._view.calls[1]


def test_api_save_edited_metadata_validation(tmp_path):
    api = MetadataUpdaterAPI.__new__(MetadataUpdaterAPI)
    api.processed_files_metadata = []
    api.metadata_updater = SimpleNamespace(
        selected_files=[str(tmp_path / "allowed.mp3")],
        utility_tools=SimpleNamespace(load_audio_file=lambda p: None),
    )

    bad_field = api.save_edited_metadata(str(tmp_path / "allowed.mp3"), "evil_field", "x")
    assert not bad_field["success"]

    bad_path = api.save_edited_metadata(str(tmp_path / "other.mp3"), "artist", "Drake")
    assert not bad_path["success"]


def test_api_add_files_append_vs_replace(tmp_path):
    f1 = tmp_path / "one.mp3"
    f2 = tmp_path / "two.mp3"
    f1.write_bytes(b"1")
    f2.write_bytes(b"2")

    api = MetadataUpdaterAPI.__new__(MetadataUpdaterAPI)
    api.serato_library_path = None
    api.serato_library_paths = []
    api.metadata_updater = SimpleNamespace(selected_files=[])

    r1 = api.add_files([str(f1)])
    assert r1["success"] and r1["total"] == 1

    r2 = api.add_files([str(f2)], append=True)
    assert r2["success"] and r2["total"] == 2

    # Duplicate append should not duplicate entries
    r3 = api.add_files([str(f2)], append=True)
    assert r3["success"] and r3["total"] == 2


def test_processing_pool_skip_reports_failure():
    fake_updater = SimpleNamespace(selected_files=["song.mp3"], unfound_files=[])
    pool = ProcessingPool(fake_updater)
    pool.review_queue["song.mp3"] = ([], {})

    completed_args = []
    pool.on_file_completed = lambda *args: completed_args.append(args)

    pool.requeue_reviewed_file("song.mp3", None)

    assert len(completed_args) == 1
    # 6th arg (current_success) must be False
    assert completed_args[0][5] is False
    assert pool.error_files == 1
    assert "song.mp3" not in pool.review_queue
