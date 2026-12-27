import hashlib
import io
import tarfile
import zipfile

import pytest

from adam_voice.assets import Asset, AssetError, ensure

GOOD = b"model-bytes" * 100


def asset(data=GOOD, sha=True, **kw):
    fields = dict(name="m", url="https://example.invalid/m.bin", size=len(data),
                  sha256=hashlib.sha256(data).hexdigest() if sha else None, dest="m.bin")
    return Asset(**{**fields, **kw})


def opener(data, calls=None):
    def open_url(url):
        if calls is not None:
            calls.append(url)
        return io.BytesIO(data)
    return open_url


def test_verified_download_is_activated(tmp_path):
    path = ensure(asset(), tmp_path, opener(GOOD))
    assert path.read_bytes() == GOOD
    assert not (tmp_path / "m.bin.partial").exists()


def test_wrong_hash_is_not_activated(tmp_path):
    with pytest.raises(AssetError):
        ensure(asset(), tmp_path, opener(b"x" * len(GOOD)))
    assert list(tmp_path.iterdir()) == []


def test_short_download_is_not_activated(tmp_path):
    with pytest.raises(AssetError):
        ensure(asset(sha=False), tmp_path, opener(GOOD[:-1]))
    assert list(tmp_path.iterdir()) == []


def test_existing_good_file_is_not_downloaded_again(tmp_path):
    (tmp_path / "m.bin").write_bytes(GOOD)
    calls = []
    ensure(asset(), tmp_path, opener(GOOD, calls))
    assert calls == []


def test_corrupt_existing_file_is_replaced(tmp_path):
    (tmp_path / "m.bin").write_bytes(b"x" * len(GOOD))
    assert ensure(asset(), tmp_path, opener(GOOD)).read_bytes() == GOOD


def test_zip_is_unpacked_into_dest(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("tool.exe", "x")
    data = buf.getvalue()
    out = ensure(asset(data, dest="bin", unpack=True), tmp_path, opener(data))
    assert (out / "tool.exe").read_text() == "x"


def test_zip_path_traversal_rejected(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil.txt", "x")
    data = buf.getvalue()
    with pytest.raises(AssetError):
        ensure(asset(data, dest="bin", unpack=True), tmp_path / "root", opener(data))
    assert not (tmp_path / "evil.txt").exists()
    assert not (tmp_path / "root" / "evil.txt").exists()


def tarball(name, content=b"x"):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:bz2") as t:
        info = tarfile.TarInfo(name)
        info.size = len(content)
        t.addfile(info, io.BytesIO(content))
    return buf.getvalue()


def test_tar_is_unpacked_into_dest(tmp_path):
    data = tarball("model/tokens.txt")
    out = ensure(asset(data, dest="kws", unpack=True), tmp_path, opener(data))
    assert (out / "model" / "tokens.txt").read_bytes() == b"x"


def test_tar_path_traversal_rejected(tmp_path):
    data = tarball("../evil.txt")
    with pytest.raises(AssetError):
        ensure(asset(data, dest="kws", unpack=True), tmp_path / "root", opener(data))
    assert not (tmp_path / "root" / "evil.txt").exists()
