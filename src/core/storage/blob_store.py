"""
* UBICACIÓN: OmniaMentis/src/core/storage/blob_store.py
* PROPÓSITO: Almacén de archivos binarios (imágenes de verificación y fotos de progreso) con cifrado en reposo.
*            Es una INTERFAZ pequeña (put / get / delete / exists) para que más adelante se pueda cambiar el destino
*            (por ejemplo una base de datos o un servicio en la nube) sin tocar la lógica de Corporal.
* DEPENDENCIAS: cryptography (AES-256-GCM), stdlib
* CREADO: 2026-11-16
* ESTADO: Producción
*
* CIFRADO: AES-256-GCM. Cada archivo lleva: magia «OMB1» + id de clave (4 bytes) + nonce aleatorio (12) + texto cifrado
*   con etiqueta de autenticación. El NOMBRE del archivo va como dato autenticado: copiar el contenido de un archivo
*   a otro nombre (o alterar un byte) hace que falle el descifrado. Sin la clave (OMNIA_IMAGE_KEY) una copia de la
*   carpeta data/ no sirve.
* ROTACIÓN: la clave nueva cifra lo nuevo; las anteriores (OMNIA_IMAGE_KEY_OLD, separadas por coma) solo descifran.
* MIGRACIÓN: migrate_plaintext() cifra los archivos que quedaron sin cifrar de versiones anteriores.
*
* PARA EL FUTURO (fotos de progreso en base de datos con acceso del dueño y del administrador): bastará otra clase
*   con esta misma interfaz. Quién puede ver qué NO se decide aquí sino en main_flask.py (rutas con sesión) y en el
*   consentimiento versionado de verification.py.
"""

import base64
import hashlib
import os
import re
import secrets
from typing import Dict, Iterable, List, Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"OMB1"
_NAME_RX = re.compile(r"^[0-9a-f]{32}\.(?:jpg|png|webp)$")


class BlobStoreError(Exception):
    """Fallo de almacenamiento o de descifrado (nunca contiene datos de la imagen)."""


def generate_key() -> str:
    """Clave nueva en base64 url-safe (32 bytes) lista para ponerla en .env."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")


def parse_key(text: str) -> bytes:
    try:
        raw = base64.urlsafe_b64decode((text or "").strip().encode("ascii"))
    except Exception:
        raise BlobStoreError("La clave de imágenes no es válida.")
    if len(raw) != 32:
        raise BlobStoreError("La clave de imágenes debe ser de 32 bytes (usa scripts/generar_clave_imagenes.py).")
    return raw


def _key_id(key: bytes) -> bytes:
    return hashlib.sha256(b"omb-keyid" + key).digest()[:4]


def _check_name(name: str) -> str:
    if not isinstance(name, str) or not _NAME_RX.match(name):
        raise BlobStoreError("Nombre de archivo inválido.")
    return name


class _FileBlobBase:
    def __init__(self, directory: str):
        self._dir = directory
        os.makedirs(directory, mode=0o700, exist_ok=True)

    def _path(self, name: str) -> str:
        return os.path.join(self._dir, _check_name(name))

    def _write(self, name: str, payload: bytes) -> None:
        path = self._path(name)
        tmp = path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(payload)
            os.replace(tmp, path)            # atómico: nunca queda un archivo a medias con el nombre final
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    def _read_raw(self, name: str) -> bytes:
        try:
            with open(self._path(name), "rb") as f:
                return f.read()
        except FileNotFoundError:
            raise BlobStoreError("Archivo no encontrado.")

    def exists(self, name: str) -> bool:
        return os.path.isfile(self._path(name))

    def delete(self, name: str) -> bool:
        try:
            os.remove(self._path(name))
            return True
        except FileNotFoundError:
            return False

    def names(self) -> List[str]:
        return sorted(n for n in os.listdir(self._dir) if _NAME_RX.match(n))


class PlainFileBlobStore(_FileBlobBase):
    """SIN cifrar. Solo para pruebas y desarrollo; la aplicación real exige EncryptedFileBlobStore."""
    encrypted = False

    def put(self, name: str, data: bytes) -> None:
        self._write(name, bytes(data))

    def get(self, name: str) -> bytes:
        return self._read_raw(name)


class EncryptedFileBlobStore(_FileBlobBase):
    encrypted = True

    def __init__(self, directory: str, key: bytes, old_keys: Iterable[bytes] = ()):
        super().__init__(directory)
        if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
            raise BlobStoreError("La clave de imágenes debe ser de 32 bytes.")
        self._key = bytes(key)
        self._keys: Dict[bytes, bytes] = {_key_id(self._key): self._key}
        for k in old_keys:
            if len(k) != 32:
                raise BlobStoreError("Una clave anterior no es válida.")
            self._keys[_key_id(k)] = bytes(k)

    def put(self, name: str, data: bytes) -> None:
        _check_name(name)
        nonce = secrets.token_bytes(12)
        ct = AESGCM(self._key).encrypt(nonce, bytes(data), name.encode("ascii"))
        self._write(name, MAGIC + _key_id(self._key) + nonce + ct)

    def get(self, name: str) -> bytes:
        raw = self._read_raw(name)
        if len(raw) < 4 + 4 + 12 + 16 or raw[:4] != MAGIC:
            raise BlobStoreError("El archivo no está cifrado o está dañado.")
        key = self._keys.get(raw[4:8])
        if key is None:
            raise BlobStoreError("No hay clave para descifrar este archivo.")
        try:
            return AESGCM(key).decrypt(raw[8:20], raw[20:], name.encode("ascii"))
        except InvalidTag:
            raise BlobStoreError("No se pudo descifrar: clave incorrecta o archivo alterado.")

    def migrate_plaintext(self) -> int:
        """Cifra los archivos sin cifrar que haya en la carpeta. Devuelve cuántos cifró."""
        done = 0
        for name in self.names():
            raw = self._read_raw(name)
            if raw[:4] == MAGIC:
                continue
            self.put(name, raw)
            done += 1
        return done

    def reencrypt(self) -> int:
        """Tras rotar la clave: vuelve a cifrar con la clave actual lo que esté con una anterior."""
        done = 0
        cur = _key_id(self._key)
        for name in self.names():
            raw = self._read_raw(name)
            if raw[:4] == MAGIC and raw[4:8] != cur:
                self.put(name, self.get(name))
                done += 1
        return done
