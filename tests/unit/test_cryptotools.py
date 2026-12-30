"""Unit tests for npp.core.cryptotools (KB261227 phase 2)."""
from __future__ import annotations

import pytest

from npp.core import cryptotools as ct


def test_rot13_self_inverse() -> None:
    assert ct.rot13("Hello") == "Uryyb"
    assert ct.rot13(ct.rot13("Hello, World! 123")) == "Hello, World! 123"


def test_xor_roundtrip_ascii() -> None:
    enc = ct.xor_cipher("hello world", "pw")
    assert enc != "hello world"
    assert ct.xor_cipher(enc, "pw") == "hello world"


def test_xor_roundtrip_multibyte() -> None:
    enc = ct.xor_cipher("中文secret数据", "p@ss")
    assert ct.xor_cipher(enc, "p@ss") == "中文secret数据"


def test_xor_random_salt_produces_different_ciphertexts() -> None:
    assert ct.xor_cipher("same", "pw") != ct.xor_cipher("same", "pw")


def test_xor_wrong_passphrase_does_not_crash() -> None:
    enc = ct.xor_cipher("hello", "right")
    # Wrong passphrase must either raise ValueError or return garbage --
    # it must never escape as an unhandled exception type.
    try:
        result = ct.xor_cipher(enc, "wrong")
        assert isinstance(result, str)
    except (ValueError, UnicodeDecodeError):
        pass


def test_xor_empty_passphrase_rejected() -> None:
    with pytest.raises(ValueError):
        ct.xor_cipher("data", "")


def test_hex_roundtrip() -> None:
    assert ct.hex_decode(ct.hex_encode("abc 123")) == "abc 123"
    assert ct.hex_decode(ct.hex_encode("中文")) == "中文"


def test_hex_decode_tolerates_spaces() -> None:
    assert ct.hex_decode("68 65 6c 6c 6f") == "hello"


def test_hex_decode_invalid_raises() -> None:
    with pytest.raises(ValueError):
        ct.hex_decode("zz- not hex")


@pytest.mark.skipif(not ct.aes_available(), reason="cryptography not installed")
def test_aes_roundtrip() -> None:
    enc = ct.aes_encrypt("top secret 机密", "k3y")
    assert enc.startswith("Salted__")
    assert ct.aes_decrypt(enc, "k3y") == "top secret 机密"


@pytest.mark.skipif(not ct.aes_available(), reason="cryptography not installed")
def test_aes_wrong_passphrase_raises_valueerror() -> None:
    enc = ct.aes_encrypt("data", "right")
    with pytest.raises(ValueError):
        ct.aes_decrypt(enc, "wrong")


@pytest.mark.skipif(not ct.aes_available(), reason="cryptography not installed")
def test_aes_random_iv_differs() -> None:
    assert ct.aes_encrypt("same", "pw") != ct.aes_encrypt("same", "pw")


@pytest.mark.skipif(not ct.aes_available(), reason="cryptography not installed")
def test_aes_rejects_non_payload() -> None:
    with pytest.raises(ValueError):
        ct.aes_decrypt("!!! definitely not base64 aes !!!", "pw")
