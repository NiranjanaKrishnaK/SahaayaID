"""Password hashing and authenticated encryption for local biometric records."""
import hashlib
import hmac
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ITERATIONS = 600_000


def hash_password(password: str, salt: bytes | None = None) -> tuple[bytes, bytes]:
    if len(password) < 10:
        raise ValueError("Use a password with at least 10 characters.")
    salt = salt or os.urandom(16)
    return salt, hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)


def verify_password(password: str, salt: bytes, expected: bytes) -> bool:
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return hmac.compare_digest(actual, expected)


def load_or_create_key(path: Path) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        key = path.read_bytes()
        if len(key) != 32:
            raise ValueError("Biometric encryption key is corrupt; enrolled biometrics cannot be read.")
        return key
    key = AESGCM.generate_key(bit_length=256)
    # Restrict access to the current Windows account when possible.
    path.write_bytes(key)
    if os.name == "nt":
        try:
            import subprocess
            subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME', '')}:(R,W)"],
                           check=False, capture_output=True)
        except OSError:
            pass
    else:
        path.chmod(0o600)
    return key


def encrypt_embedding(data: bytes, key: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, b"SAHAAYA-ID-v1")


def decrypt_embedding(data: bytes, key: bytes) -> bytes:
    if len(data) < 29:
        raise ValueError("Encrypted biometric record is incomplete.")
    return AESGCM(key).decrypt(data[:12], data[12:], b"SAHAAYA-ID-v1")

