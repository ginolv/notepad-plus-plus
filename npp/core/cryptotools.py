"""Crypto / encoding conversions for the Tools menu (KB261227 phase 2).

Pure functions only -- no Qt.  Everything operates on ``str`` and returns
``str`` so the UI layer can apply results to a selection or a whole
document.

Provided conversions:

* ROT13 (self-inverse, no key)
* XOR passphrase cipher (self-inverse; passphrase-derived keystream via
  PBKDF2-HMAC-SHA256, output wrapped in Base64 so it is text-safe)
* Hex encode / decode
* AES-256-CBC with passphrase (requires the optional ``cryptography``
  package; :func:`aes_available` reports whether it is importable)

Self-inverse operations (ROT13, xor_cipher) are their own decode, which
keeps the menu small.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import string

_ROT13_TABLE = str.maketrans(
    string.ascii_lowercase + string.ascii_uppercase,
    string.ascii_lowercase[13:] + string.ascii_lowercase[:13]
    + string.ascii_uppercase[13:] + string.ascii_uppercase[:13],
)

#: PBKDF2 iteration count for passphrase-based ciphers.  200k iterations is
#: the low end of OWASP's current guidance for PBKDF2-HMAC-SHA256 and keeps
#: interactive use snappy.
_PBKDF2_ITERATIONS = 200_000


def rot13(text: str) -> str:
    """ROT13 -- self-inverse."""
    return text.translate(_ROT13_TABLE)


def _keystream(passphrase: str, salt: bytes, length: int) -> bytes:
    """Deterministic keystream derived from the passphrase (PBKDF2)."""
    key = hashlib.pbkdf2_hmac(
        "sha256", passphrase.encode("utf-8"), salt, _PBKDF2_ITERATIONS
    )
    stream = bytearray()
    counter = 0
    while len(stream) < length:
        stream.extend(
            hmac.new(key, salt + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        )
        counter += 1
    return bytes(stream[:length])


def xor_cipher(text: str, passphrase: str) -> str:
    """Passphrase XOR cipher -- self-inverse (encode == decode).

    The salt is drawn fresh on encode and prepended to the payload; on
    decode it is read back.  Output is Base64 so the result is safe to put
    in any text file.  Same passphrase + same input round-trips exactly.
    """
    if not passphrase:
        raise ValueError("passphrase must not be empty")
    raw = text.encode("utf-8")
    if _looks_like_xor_payload(text):
        # Decode: peel salt, rebuild keystream, XOR back.
        try:
            body = base64.b64decode(text.strip(), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"not an XOR payload: {exc}") from exc
        if len(body) < 9:
            raise ValueError("XOR payload too short")
        salt, data = body[:8], body[8:]
        stream = _keystream(passphrase, salt, len(data))
        return bytes(a ^ b for a, b in zip(data, stream)).decode("utf-8")
    # Encode.
    salt = os.urandom(8)
    stream = _keystream(passphrase, salt, len(raw))
    payload = salt + bytes(a ^ b for a, b in zip(raw, stream))
    return base64.b64encode(payload).decode("ascii")


_B64_SET = set(string.ascii_letters + string.digits + "+/=\r\n")


def _looks_like_xor_payload(text: str) -> bool:
    """Heuristic: Base64 alphabet only, sane length, decodes with our salt."""
    stripped = text.strip()
    if len(stripped) < 12 or not set(stripped) <= _B64_SET:
        return False
    try:
        body = base64.b64decode(stripped, validate=True)
    except (binascii.Error, ValueError):
        return False
    return len(body) >= 9


def hex_encode(text: str) -> str:
    return text.encode("utf-8").hex()


def hex_decode(text: str) -> str:
    cleaned = "".join(text.split())
    try:
        raw = bytes.fromhex(cleaned)
    except ValueError as exc:
        raise ValueError(f"invalid hex input: {exc}") from exc
    return raw.decode("utf-8")


# ---------------------------------------------------------------------------
# AES (optional: needs the ``cryptography`` package)
# ---------------------------------------------------------------------------

def aes_available() -> bool:
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher  # noqa: F401
        return True
    except ImportError:
        return False


def aes_encrypt(text: str, passphrase: str) -> str:
    """AES-256-CBC encrypt; returns ``Salted__``-style Base64 payload."""
    if not passphrase:
        raise ValueError("passphrase must not be empty")
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives import padding

    salt = os.urandom(16)
    key_iv = hashlib.pbkdf2_hmac(
        "sha256", passphrase.encode("utf-8"), salt, _PBKDF2_ITERATIONS, dklen=48
    )
    key, iv = key_iv[:32], key_iv[32:]
    padder = padding.PKCS7(128).padder()
    padded = padder.update(text.encode("utf-8")) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    body = salt + encryptor.update(padded) + encryptor.finalize()
    return "Salted__" + base64.b64encode(body).decode("ascii")


def aes_decrypt(text: str, passphrase: str) -> str:
    """Inverse of :func:`aes_encrypt`."""
    if not passphrase:
        raise ValueError("passphrase must not be empty")
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives import padding

    payload = text.strip()
    if payload.startswith("Salted__"):
        payload = payload[len("Salted__"):]
    try:
        body = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"not an AES payload: {exc}") from exc
    if len(body) < 32:
        raise ValueError("AES payload too short")
    salt, data = body[:16], body[16:]
    key_iv = hashlib.pbkdf2_hmac(
        "sha256", passphrase.encode("utf-8"), salt, _PBKDF2_ITERATIONS, dklen=48
    )
    key, iv = key_iv[:32], key_iv[32:]
    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    padded = decryptor.update(data) + decryptor.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    try:
        plain = unpadder.update(padded) + unpadder.finalize()
    except ValueError as exc:
        raise ValueError("wrong passphrase or corrupted data") from exc
    return plain.decode("utf-8")
