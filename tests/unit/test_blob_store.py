"""Pruebas de core/storage/blob_store.py (cifrado en reposo de imágenes)."""
import base64
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from core.storage.blob_store import (BlobStoreError, EncryptedFileBlobStore, MAGIC, PlainFileBlobStore,
                                     generate_key, parse_key)

K1, K2 = bytes(range(32)), bytes(range(32, 64))
N1, N2 = "a" * 32 + ".jpg", "b" * 32 + ".png"
DATA = b"\xff\xd8\xff\xe0 DATOS SECRETOS DE LA CEDULA " * 20


@pytest.fixture
def bs(tmp_path):
    return EncryptedFileBlobStore(str(tmp_path / "b"), K1)


class TestKeys:
    def test_generate_and_parse_roundtrip(self):
        k = generate_key()
        assert len(parse_key(k)) == 32 and generate_key() != k

    @pytest.mark.parametrize("bad", ["", "no-es-base64!!", base64.urlsafe_b64encode(b"corta").decode(), None, "   "])
    def test_bad_keys(self, bad):
        with pytest.raises(BlobStoreError):
            parse_key(bad)

    def test_store_rejects_wrong_size_keys(self, tmp_path):
        for k in (b"", b"x" * 31, None, "x" * 32):
            with pytest.raises(BlobStoreError):
                EncryptedFileBlobStore(str(tmp_path / "b"), k)
        with pytest.raises(BlobStoreError):
            EncryptedFileBlobStore(str(tmp_path / "b"), K1, [b"corta"])


class TestEncryption:
    def test_roundtrip_and_ciphertext_hides_content(self, bs, tmp_path):
        bs.put(N1, DATA)
        raw = (tmp_path / "b" / N1).read_bytes()
        assert raw[:4] == MAGIC and b"SECRETOS" not in raw and b"\xff\xd8\xff" not in raw[:20]
        assert bs.get(N1) == DATA and bs.encrypted is True

    def test_same_data_encrypts_differently_each_time(self, bs, tmp_path):
        bs.put(N1, DATA)
        a = (tmp_path / "b" / N1).read_bytes()
        bs.put(N1, DATA)
        assert (tmp_path / "b" / N1).read_bytes() != a

    def test_empty_and_big_payloads(self, bs):
        bs.put(N1, b"")
        assert bs.get(N1) == b""
        big = os.urandom(3 * 1024 * 1024)
        bs.put(N2, big)
        assert bs.get(N2) == big

    def test_wrong_key_fails(self, bs, tmp_path):
        bs.put(N1, DATA)
        other = EncryptedFileBlobStore(str(tmp_path / "b"), K2)
        with pytest.raises(BlobStoreError, match="No hay clave"):
            other.get(N1)

    def test_tampering_is_detected(self, bs, tmp_path):
        bs.put(N1, DATA)
        p = tmp_path / "b" / N1
        raw = bytearray(p.read_bytes())
        raw[-1] ^= 1
        p.write_bytes(bytes(raw))
        with pytest.raises(BlobStoreError, match="alterado"):
            bs.get(N1)

    def test_content_is_bound_to_its_filename(self, bs, tmp_path):
        bs.put(N1, DATA)
        (tmp_path / "b" / N2).write_bytes((tmp_path / "b" / N1).read_bytes())     # copiar a otro nombre
        with pytest.raises(BlobStoreError):
            bs.get(N2)

    @pytest.mark.parametrize("junk", [b"", b"OMB1", b"x" * 100, MAGIC + b"\x00" * 10])
    def test_garbage_files_are_rejected(self, bs, tmp_path, junk):
        (tmp_path / "b" / N1).write_bytes(junk)
        with pytest.raises(BlobStoreError):
            bs.get(N1)

    def test_missing_file(self, bs):
        with pytest.raises(BlobStoreError, match="no encontrado"):
            bs.get(N1)


class TestNamesAndFiles:
    @pytest.mark.parametrize("bad", ["../x.jpg", "a.jpg", "A" * 32 + ".jpg", "a" * 32 + ".gif", "a" * 32, "", None,
                                     "a" * 32 + ".jpg/..", "a" * 31 + "/.jpg"])
    def test_invalid_names(self, bs, bad):
        for fn in (lambda: bs.put(bad, b"x"), lambda: bs.get(bad), lambda: bs.delete(bad), lambda: bs.exists(bad)):
            with pytest.raises(BlobStoreError):
                fn()

    def test_delete_and_exists(self, bs):
        bs.put(N1, DATA)
        assert bs.exists(N1) and bs.delete(N1) is True and not bs.exists(N1) and bs.delete(N1) is False

    def test_no_tmp_files_left_and_private_permissions(self, bs, tmp_path):
        bs.put(N1, DATA)
        assert os.listdir(tmp_path / "b") == [N1]
        assert oct(os.stat(tmp_path / "b" / N1).st_mode & 0o777) == "0o600"

    def test_failed_write_leaves_no_partial_file(self, bs, tmp_path, monkeypatch):
        def boom(*a, **k):
            raise OSError("disco lleno")
        monkeypatch.setattr(os, "replace", boom)
        with pytest.raises(OSError):
            bs.put(N1, DATA)
        assert os.listdir(tmp_path / "b") == []

    def test_names_lists_only_blobs(self, bs, tmp_path):
        bs.put(N1, b"1")
        (tmp_path / "b" / "notas.txt").write_text("x")
        assert bs.names() == [N1]


class TestMigrationAndRotation:
    def test_migrate_plaintext(self, bs, tmp_path):
        (tmp_path / "b" / N1).write_bytes(DATA)               # quedó sin cifrar de una versión anterior
        bs.put(N2, b"ya cifrado")
        assert bs.migrate_plaintext() == 1 and bs.migrate_plaintext() == 0
        assert (tmp_path / "b" / N1).read_bytes()[:4] == MAGIC and bs.get(N1) == DATA and bs.get(N2) == b"ya cifrado"

    def test_rotation_old_key_still_decrypts_then_reencrypt(self, tmp_path):
        old = EncryptedFileBlobStore(str(tmp_path / "b"), K1)
        old.put(N1, DATA)
        new = EncryptedFileBlobStore(str(tmp_path / "b"), K2, [K1])
        assert new.get(N1) == DATA                            # la clave anterior solo descifra
        new.put(N2, b"nuevo")
        assert new.reencrypt() == 1 and new.reencrypt() == 0
        only_new = EncryptedFileBlobStore(str(tmp_path / "b"), K2)
        assert only_new.get(N1) == DATA and only_new.get(N2) == b"nuevo"


def test_plain_store_is_flagged_unencrypted(tmp_path):
    p = PlainFileBlobStore(str(tmp_path / "p"))
    p.put(N1, DATA)
    assert p.get(N1) == DATA and p.encrypted is False and (tmp_path / "p" / N1).read_bytes() == DATA
