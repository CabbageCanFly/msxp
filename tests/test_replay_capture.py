import json

from PIL import Image
import pytest

from exp_tracker.ocr.models import Recognition
from tools import replay_capture_crops as replay


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_capture_record_encodings(tmp_path, encoding):
    path = tmp_path / "records.jsonl"
    path.write_text('{"type":"observation","index":0}\n{"type":"summary"}\n', encoding=encoding)
    assert replay.read_records(path) == [{"type": "observation", "index": 0}]


def test_early_level_failure_does_not_require_unsaved_exp(tmp_path, monkeypatch):
    directory = tmp_path / "0000"
    directory.mkdir()
    Image.new("RGB", (10, 10), "red").save(directory / "level-crop.png")
    record = dict(index=0, frame_size=[20, 10], recognition=dict(
        regions={"level": dict(x0=0, y0=0, x1=.5, y1=1), "exp": dict(x0=.5, y0=0, x1=1, y1=1)},
        raw={"level": []}))
    def recognize(image, **_kwargs):
        assert image.getpixel((2, 2)) == (255, 0, 0)
        assert image.getpixel((12, 2)) == (0, 0, 0)
        return Recognition("unreadable", reasons=["cannot_parse_level"])
    monkeypatch.setattr(replay, "recognize", recognize)
    assert replay.recognize_saved(record, tmp_path).reasons == ["cannot_parse_level"]


def test_capture_failure_without_crops_is_diagnostic(tmp_path):
    result = replay.recognize_saved(dict(status="capture_failed", reason="offline_or_unavailable"), tmp_path)
    assert result.status == "capture_failed"


def test_database_replay_requires_explicit_profile_and_channel():
    with pytest.raises(SystemExit):
        replay.main(["unused.jsonl", "unused-crops", "--database", "unused.sqlite3"])


def test_missing_profile_is_clear_error(tmp_path, capsys):
    assert replay.main(["unused.jsonl", "unused-crops", "--glyph-profile", str(tmp_path / "missing.json")]) == 1
    assert json.loads(capsys.readouterr().err)["status"] == "error"


