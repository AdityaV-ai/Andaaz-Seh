"""Blob storage on the local disk, with signed upload URLs served by the local API."""

from __future__ import annotations

import hashlib
import hmac
import time
from pathlib import Path
from urllib.parse import quote

from andaaz.ports import UploadTarget

UPLOAD_TTL_SECONDS = 15 * 60


class LocalBlobStorage:
    def __init__(self, root: Path, public_base_url: str, secret: bytes):
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._base = public_base_url.rstrip("/")
        self._secret = secret

    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if self._root not in path.parents:
            raise ValueError("Key escapes the storage root")
        return path

    def _signature(self, key: str, content_type: str, size_bytes: int, expires: int) -> str:
        msg = f"{key}\n{content_type}\n{size_bytes}\n{expires}".encode()
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()

    def upload_target(self, key: str, content_type: str, size_bytes: int) -> UploadTarget:
        expires = int(time.time()) + UPLOAD_TTL_SECONDS
        sig = self._signature(key, content_type, size_bytes, expires)
        url = f"{self._base}/api/local-uploads/{quote(key)}?expires={expires}&size={size_bytes}&sig={sig}"
        return UploadTarget(url=url, method="PUT", headers={"Content-Type": content_type}, expires_in=UPLOAD_TTL_SECONDS)

    def verify_upload(self, key: str, content_type: str, size_bytes: int, expires: int, sig: str) -> bool:
        if expires < time.time():
            return False
        expected = self._signature(key, content_type, size_bytes, expires)
        return hmac.compare_digest(expected, sig)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def read_bytes(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def write_bytes(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(path)

    def size(self, key: str) -> int:
        return self._path(key).stat().st_size

    def uri(self, key: str) -> str:
        return str(self._path(key))
