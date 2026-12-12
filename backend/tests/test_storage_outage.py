"""A full or unreachable file store is a clear 503, not a crash (L-08).

Tested live 2026-12-12 against a 6 MB MinIO filled to 100%: picture, logo and
QR uploads were a bare 500 "Internal server error." with a traceback, and the
teacher library said "File storage failed." (also 500). Nothing was half-saved
then or now; this is about what the user is told.
"""

import asyncio
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from minio.error import S3Error

from app.services import storage_service


def _s3(code):
    # conftest stubs minio's S3Error with a bare Exception; set .code as minio does.
    try:
        e = S3Error(MagicMock(), code, "msg", "/b/k", "rid", "hid")
    except TypeError:
        e = S3Error()
    if getattr(e, "code", None) != code:
        e.code = code
    return e


def _upload_with(exc):
    client = MagicMock()
    client.put_object.side_effect = exc
    with patch.object(storage_service, "_get_client", return_value=client):
        with pytest.raises(HTTPException) as info:
            asyncio.run(storage_service.upload_file("b", "k.png", b"x"))
    return info.value


def test_full_store_says_full():
    e = _upload_with(_s3("XMinioStorageFull"))
    assert e.status_code == 503
    assert e.detail == storage_service.STORAGE_FULL_DETAIL


@pytest.mark.parametrize("exc", [_s3("InternalError"), ConnectionError("refused"), TimeoutError()])
def test_other_failures_say_unreachable(exc):
    e = _upload_with(exc)
    assert e.status_code == 503
    assert e.detail == storage_service.STORAGE_DOWN_DETAIL


def test_success_returns_path():
    with patch.object(storage_service, "_get_client", return_value=MagicMock()):
        assert asyncio.run(storage_service.upload_file("b", "k.png", b"x")) == "b/k.png"
