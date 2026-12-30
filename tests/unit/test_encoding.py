"""Unit tests for the encoding / EOL core."""
from __future__ import annotations

from npp.core.encoding import (
    TextEncoding,
    EolMode,
    detect_and_decode,
    detect_dominant_eol,
    encode_for_write,
    encoding_label,
    eol_str,
    normalize_eol,
)


def test_detect_plain_utf8() -> None:
    text, enc, bom = detect_and_decode("hello\nworld".encode("utf-8"))
    assert text == "hello\nworld"
    assert enc == TextEncoding.UTF8
    assert bom == b""


def test_detect_utf8_with_bom() -> None:
    raw = "\ufeffhello".encode("utf-8")
    text, enc, bom = detect_and_decode(raw)
    assert text == "hello"
    assert enc == TextEncoding.UTF8_BOM
    assert bom == b"\xef\xbb\xbf"


def test_detect_utf16_le() -> None:
    raw = b"\xff\xfe" + "hello".encode("utf-16-le")
    text, enc, bom = detect_and_decode(raw)
    assert text == "hello"
    assert enc == TextEncoding.UTF16_LE
    assert bom == b"\xff\xfe"


def test_detect_utf16_be() -> None:
    raw = b"\xfe\xff" + "hello".encode("utf-16-be")
    text, enc, bom = detect_and_decode(raw)
    assert text == "hello"
    assert enc == TextEncoding.UTF16_BE
    assert bom == b"\xfe\xff"


def test_detect_local_8bit_fallback() -> None:
    raw = bytes([0xE9, 0x0A])  # "é\n" in latin-1 (0x0A is LF), invalid UTF-8
    text, enc, bom = detect_and_decode(raw)
    assert enc == TextEncoding.LOCAL_8BIT
    assert bom == b""
    assert text == "\u00e9\n"


def test_normalize_eol_to_lf() -> None:
    assert normalize_eol("a\r\nb\rc", EolMode.LF) == "a\nb\nc"


def test_normalize_eol_to_crlf() -> None:
    assert normalize_eol("a\nb\rc", EolMode.CRLF) == "a\r\nb\r\nc"


def test_normalize_eol_to_cr() -> None:
    assert normalize_eol("a\nb\r\nc", EolMode.CR) == "a\rb\rc"


def test_detect_dominant_eol_prefers_crlf() -> None:
    assert detect_dominant_eol("a\r\nb\nc\r\nd") == EolMode.CRLF


def test_detect_dominant_eol_prefers_lf() -> None:
    assert detect_dominant_eol("a\nb\nc") == EolMode.LF


def test_detect_dominant_eol_defaults_crlf_when_empty() -> None:
    assert detect_dominant_eol("") == EolMode.CRLF


def test_encode_roundtrip_utf8_bom() -> None:
    bom = b"\xef\xbb\xbf"
    out = encode_for_write("hello", TextEncoding.UTF8_BOM, bom)
    assert out == bom + b"hello"


def test_encode_roundtrip_utf16_le() -> None:
    bom = b"\xff\xfe"
    out = encode_for_write("hi", TextEncoding.UTF16_LE, bom)
    assert out == bom + "hi".encode("utf-16-le")


def test_encoding_label_and_eol_str() -> None:
    assert encoding_label(TextEncoding.UTF8_BOM) == "UTF-8 BOM"
    assert eol_str(EolMode.LF) == "Unix (LF)"
