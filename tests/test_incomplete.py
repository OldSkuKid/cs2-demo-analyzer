import os
import time
import zipfile

import pytest

from cs2analyzer import importer
from cs2analyzer.loader import IncompleteDemo, demo_file


def _zip(tmp_path, payload: bytes):
    z = tmp_path / "demo.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("match.dem", payload)
    return z


def test_full_zip_is_not_marked_incomplete(tmp_path):
    payload = os.urandom(3 << 20)
    info = {}
    with demo_file(_zip(tmp_path, payload), info) as dem:
        assert dem.read_bytes() == payload
    assert not info


def test_cut_off_zip_is_recovered(tmp_path):
    payload = os.urandom(4 << 20)
    z = _zip(tmp_path, payload)
    z.write_bytes(z.read_bytes()[: int(z.stat().st_size * 0.7)])   # download stopped at 70%
    with pytest.raises(zipfile.BadZipFile):
        zipfile.ZipFile(z)
    info = {}
    with demo_file(z, info) as dem:
        got = dem.read_bytes()
    assert info.get("incomplete")
    assert len(got) > 2 << 20 and payload.startswith(got)


def test_barely_started_download_fails_clearly(tmp_path):
    z = _zip(tmp_path, os.urandom(4 << 20))
    z.write_bytes(z.read_bytes()[:50_000])
    with pytest.raises(IncompleteDemo):
        with demo_file(z):
            pass
    assert importer.friendly_error(IncompleteDemo("x is incomplete")).startswith("incomplete:")


def test_files_still_downloading_wait(tmp_path, monkeypatch):
    old = tmp_path / "old.dem"
    new = tmp_path / "new.dem"
    old.write_bytes(b"x")
    new.write_bytes(b"x")
    os.utime(old, (time.time() - 600, time.time() - 600))
    monkeypatch.setattr(importer.history, "known_match_ids", lambda db: {importer.history.match_id_for(str(old))})
    retried = []
    imp = importer.Importer(db=None)
    monkeypatch.setattr(imp, "_retry_later", lambda folder: retried.append(folder))
    assert imp.start(str(tmp_path)) is False
    assert imp.state["waiting"] == ["new.dem"] and imp.state["total"] == 0
    assert retried == [str(tmp_path)]


def test_finished_download_replaces_partial_match(tmp_path, monkeypatch):
    from cs2analyzer import history
    from synthetic import Builder

    db = history.connect(tmp_path / "h.duckdb")
    z = tmp_path / "9990001_0.zip"
    z.write_bytes(b"small-partial")
    old_ts = time.time() - 300
    os.utime(z, (old_ts, old_ts))

    # First import saves partial match with fewer rounds and initial file_size
    d_part = Builder(n_rounds=2).build()
    mid1 = history.save_match(db, str(z), d_part)
    assert mid1 == "9990001_0"
    assert db.q("SELECT rounds, file_size FROM matches WHERE match_id = ?", [mid1]).iloc[0].to_dict() == {
        "rounds": 2, "file_size": len(b"small-partial"),
    }

    # Same file_size -> Importer sees nothing todo
    imp = importer.Importer(db)
    assert imp.start(str(tmp_path)) is False
    assert imp.state["total"] == 0

    # Once finished download changes size, Importer schedules it for replacement
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("9990001_0.dem", b"x" * 2048)
    os.utime(z, (old_ts, old_ts))
    queued = []
    monkeypatch.setattr(imp, "_run", lambda todo, workers: queued.extend(todo))
    assert imp.start(str(tmp_path), workers=1) is True
    assert queued == [str(z)]

    d_full = Builder(n_rounds=4).build()
    mid2 = history.save_match(db, str(z), d_full)
    assert mid2 == mid1
    assert int(db.q("SELECT COUNT(*) n FROM matches WHERE match_id = ?", [mid1])["n"][0]) == 1
    assert int(db.q("SELECT rounds FROM matches WHERE match_id = ?", [mid1])["rounds"][0]) == 4
    assert int(db.q("SELECT COUNT(*) n FROM player_matches WHERE match_id = ?", [mid1])["n"][0]) == 10
    assert int(db.q("SELECT file_size FROM matches WHERE match_id = ?", [mid1])["file_size"][0]) == z.stat().st_size


def test_reasons_for_broken_files():
    fe = importer.friendly_error
    assert fe(RuntimeError("Exception: UnknownDemoCmd(6563)")).startswith("notdemo:")
    assert fe(RuntimeError("PanicException: range end index 16")).startswith("notdemo:")
    assert fe(ValueError("x.zip does not contain a .dem file")).startswith("notdemo:")
    assert fe(importer.NoRounds("x has no complete rounds")).startswith("norounds:")


def test_parse_worker_errors_can_cross_processes():
    import pickle
    with pytest.raises(RuntimeError) as e:
        importer._parse_worker("/nonexistent/file.dem")
    pickle.loads(pickle.dumps(e.value))
