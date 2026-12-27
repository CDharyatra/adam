"""Manifest-driven downloads that are verified before they are activated."""

from __future__ import annotations

import hashlib
import os
import shutil
import tarfile
import tomllib
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

_CHUNK = 1 << 20


class AssetError(Exception):
    pass


@dataclass(frozen=True)
class Asset:
    name: str
    url: str
    size: int
    sha256: str | None  # None: the publisher offers no digest (size check only)
    dest: str  # file path, or a folder when unpack is true
    unpack: bool = False


def load_manifest(path: Path) -> list[Asset]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return [
        Asset(**{**entry, "sha256": None if entry["sha256"] == "unverified" else entry["sha256"]})
        for entry in data["asset"]
    ]


def _open_url(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": "generic-client"})
    return urllib.request.urlopen(request, timeout=60)


def _matches(path: Path, asset: Asset) -> bool:
    if path.stat().st_size != asset.size:
        return False
    if asset.sha256 is None:
        return True
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == asset.sha256


def _download(asset: Asset, partial: Path, open_url) -> None:
    partial.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open_url(asset.url) as response, partial.open("wb") as out:
            shutil.copyfileobj(response, out, _CHUNK)
        if not _matches(partial, asset):
            raise AssetError(f"{asset.name}: size or checksum does not match the manifest")
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def ensure(asset: Asset, root: Path, open_url=_open_url) -> Path:
    """Return the verified asset under root, downloading it only if needed."""
    dest = Path(root) / asset.dest
    if not asset.unpack:
        if dest.is_file() and _matches(dest, asset):
            return dest
        partial = dest.with_name(dest.name + ".partial")
        _download(asset, partial, open_url)
        os.replace(partial, dest)
        return dest

    marker = dest / f".{asset.name}.ok"
    stamp = asset.sha256 or str(asset.size)
    if marker.is_file() and marker.read_text() == stamp:
        return dest
    archive = dest.parent / f"{asset.name}.archive.partial"
    _download(asset, archive, open_url)
    try:
        marker.unlink(missing_ok=True)
        _unpack(asset, archive, dest)
        marker.write_text(stamp)
    finally:
        archive.unlink(missing_ok=True)
    return dest


def _unpack(asset: Asset, archive: Path, dest: Path) -> None:
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            base = dest.resolve()
            for member in z.namelist():
                if not (base / member).resolve().is_relative_to(base):
                    raise AssetError(f"{asset.name}: unsafe path in archive: {member}")
            z.extractall(dest)
        return
    try:
        with tarfile.open(archive) as t:
            t.extractall(dest, filter="data")  # rejects paths and links that escape dest
    except tarfile.TarError as e:
        raise AssetError(f"{asset.name}: cannot unpack: {e}") from e
