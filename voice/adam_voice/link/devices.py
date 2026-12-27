"""Paired phones and one-time pairing codes, shared between the server and the commands."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
from datetime import date
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

CODE_LASTS_S = 600


def signed(public_key: str, nonce: str, signature: str) -> bool:
    """Did the holder of this key sign this challenge?"""
    try:
        key = serialization.load_der_public_key(base64.b64decode(public_key))
        key.verify(base64.b64decode(signature), nonce.encode(), ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError, TypeError, AttributeError):
        return False
    return True


class Devices:
    def __init__(self, path: Path):
        self._path = Path(path)
        self._lock = threading.Lock()

    def _read(self) -> dict:
        if not self._path.exists():
            return {"codes": {}, "devices": {}}
        return json.loads(self._path.read_text(encoding="utf-8"))

    def _write(self, data: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        part = self._path.with_suffix(".part")
        part.write_text(json.dumps(data, indent=1), encoding="utf-8")
        part.replace(self._path)

    def new_code(self, lasts: float = CODE_LASTS_S) -> str:
        code = secrets.token_urlsafe(12)
        with self._lock:
            data = self._read()
            data["codes"] = {k: v for k, v in data["codes"].items() if v > time.time()}
            data["codes"][hashlib.sha256(code.encode()).hexdigest()] = time.time() + lasts
            self._write(data)
        return code

    def pair(self, code: str, name: str, public_key: str) -> str | None:
        """Use up a code and remember the phone. None if the code is no good."""
        with self._lock:
            data = self._read()
            expiry = data["codes"].pop(hashlib.sha256(code.encode()).hexdigest(), 0)
            if expiry <= time.time():
                return None
            device = secrets.token_hex(8)
            data["devices"][device] = {"name": name[:60], "key": public_key,
                                       "paired": date.today().isoformat()}
            self._write(data)
        return device

    def key_of(self, device: str) -> str | None:
        with self._lock:
            return self._read()["devices"].get(device, {}).get("key")

    def all(self) -> list[tuple[str, str, str]]:
        with self._lock:
            return [(i, d["name"], d["paired"]) for i, d in self._read()["devices"].items()]

    def revoke(self, name_or_id: str) -> bool:
        with self._lock:
            data = self._read()
            gone = [i for i, d in data["devices"].items() if name_or_id in (i, d["name"])]
            for i in gone:
                del data["devices"][i]
            self._write(data)
        return bool(gone)
