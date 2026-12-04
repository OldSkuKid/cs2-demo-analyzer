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
