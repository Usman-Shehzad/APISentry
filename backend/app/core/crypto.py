"""Symmetric encryption for secrets at rest (test-account tokens).

The key is derived from `settings.secret_key` with HKDF, so no separate key file is needed and
rotating SECRET_KEY rotates the encryption key (old ciphertexts then fail to decrypt, by design).
Ciphertext is a Fernet token: versioned, timestamped and authenticated (AES-128-CBC + HMAC).
"""

import base64
import functools

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings

_INFO = b"apisentry.secret-encryption.v1"


class DecryptionError(Exception):
    """Ciphertext could not be decrypted (wrong key, corrupted, or tampered)."""


@functools.lru_cache(maxsize=1)
def _fernet() -> Fernet:
    raw = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=_INFO).derive(
        settings.secret_key.encode()
    )
    return Fernet(base64.urlsafe_b64encode(raw))


def encrypt(plaintext: str) -> str:
    """Encrypt a short secret (a token/password). Returns a URL-safe Fernet token string."""
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError) as exc:
        raise DecryptionError("Could not decrypt the stored secret") from exc
