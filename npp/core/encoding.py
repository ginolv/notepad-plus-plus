"""Encoding and EOL handling (core, platform-agnostic).

Port of the C++ `TextEncoding` semantics used by `MainWindow`:
UTF-8, UTF-8 with BOM, UTF-16 LE, UTF-16 BE, and local 8-bit fallback.
"""
from __future__ import annotations

import codecs
import enum


class TextEncoding(enum.IntEnum):
    UTF8 = 0
    UTF8_BOM = 1
    UTF16_LE = 2
    UTF16_BE = 3
    LOCAL_8BIT = 4


# EOL modes as Scintilla expects them (SC_EOL_CRLF=0, SC_EOL_LF=1, SC_EOL_CR=2).
class EolMode(enum.IntEnum):
    CRLF = 0
    LF = 1
    CR = 2


class EncodingError(ValueError):
    pass


def _decode_utf16(bytes_: bytes, byteorder: str) -> tuple[str, str]:
    """Decode UTF-16 with the given byte order; return (text, detected_bom)."""
    if byteorder == "little":
        enc = "utf-16-le"
        bom = b"\xff\xfe"
    else:
        enc = "utf-16-be"
        bom = b"\xfe\xff"
    # Strip a matching BOM before decoding.
    payload = bytes_[2:] if bytes_.startswith(bom) else bytes_
    text = payload.decode(enc, errors="replace")
    return text, bom


def detect_and_decode(raw: bytes) -> tuple[str, TextEncoding, str]:
    """Decode raw bytes into text, detecting encoding from BOM / heuristics.

    Returns ``(text, encoding, bom)``. ``bom`` is the BOM bytes to re-emit on
    save (empty for UTF-8 without BOM / local 8-bit).
    """
    if raw.startswith(codecs.BOM_UTF8):
        return raw[len(codecs.BOM_UTF8) :].decode("utf-8", errors="replace"), TextEncoding.UTF8_BOM, codecs.BOM_UTF8
    if raw.startswith(codecs.BOM_UTF16_LE):
        text, bom = _decode_utf16(raw, "little")
        return text, TextEncoding.UTF16_LE, bom
    if raw.startswith(codecs.BOM_UTF16_BE):
        text, bom = _decode_utf16(raw, "big")
        return text, TextEncoding.UTF16_BE, bom
    try:
        return raw.decode("utf-8"), TextEncoding.UTF8, b""
    except UnicodeDecodeError:
        # Not valid UTF-8: treat as local 8-bit (latin-1 round-trips any byte).
        return raw.decode("latin-1"), TextEncoding.LOCAL_8BIT, b""


def encode_for_write(text: str, encoding: TextEncoding, bom: bytes = b"") -> bytes:
    """Encode text for saving under the given encoding, re-emitting its BOM."""
    if encoding in (TextEncoding.UTF16_LE, TextEncoding.UTF16_BE):
        enc = "utf-16-le" if encoding == TextEncoding.UTF16_LE else "utf-16-be"
        return bom + text.encode(enc)
    if encoding == TextEncoding.UTF8_BOM:
        return bom + text.encode("utf-8")
    if encoding == TextEncoding.LOCAL_8BIT:
        return text.encode("latin-1")
    return text.encode("utf-8")


def normalize_eol(text: str, eol_mode: EolMode) -> str:
    """Normalize all line endings to the requested EOL mode."""
    if eol_mode == EolMode.LF:
        return text.replace("\r\n", "\n").replace("\r", "\n")
    if eol_mode == EolMode.CR:
        return text.replace("\r\n", "\r").replace("\n", "\r")
    # CRLF
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")


def detect_dominant_eol(text: str) -> EolMode:
    """Pick the most common EOL style in the text (default CRLF).

    Counts *bare* line endings so CRLF is not double-counted.
    """
    crlf = text.count("\r\n")
    lf_only = text.count("\n") - crlf
    cr_only = text.count("\r") - crlf
    if crlf >= lf_only and crlf >= cr_only:
        return EolMode.CRLF
    if cr_only >= lf_only:
        return EolMode.CR
    return EolMode.LF


def eol_str(eol_mode: EolMode) -> str:
    return {EolMode.CRLF: "Windows (CRLF)", EolMode.LF: "Unix (LF)", EolMode.CR: "Mac (CR)"}[eol_mode]


def encoding_label(encoding: TextEncoding) -> str:
    return {
        TextEncoding.UTF8: "UTF-8",
        TextEncoding.UTF8_BOM: "UTF-8 BOM",
        TextEncoding.UTF16_LE: "UTF-16 LE",
        TextEncoding.UTF16_BE: "UTF-16 BE",
        TextEncoding.LOCAL_8BIT: "ANSI",
    }[encoding]


#: BOM bytes to emit for each encoding when a document is (re)encoded.
_ENCODING_BOM: dict[TextEncoding, bytes] = {
    TextEncoding.UTF8: b"",
    TextEncoding.UTF8_BOM: codecs.BOM_UTF8,
    TextEncoding.UTF16_LE: codecs.BOM_UTF16_LE,
    TextEncoding.UTF16_BE: codecs.BOM_UTF16_BE,
    TextEncoding.LOCAL_8BIT: b"",
}

#: menu order for the Encoding conversion submenu: (encoding, label).
ENCODING_CHOICES: tuple[tuple[TextEncoding, str], ...] = (
    (TextEncoding.UTF8, "UTF-8"),
    (TextEncoding.UTF8_BOM, "UTF-8 with BOM"),
    (TextEncoding.UTF16_LE, "UTF-16 LE"),
    (TextEncoding.UTF16_BE, "UTF-16 BE"),
    (TextEncoding.LOCAL_8BIT, "ANSI (local 8-bit)"),
)


def encoding_bom(encoding: TextEncoding) -> bytes:
    """The BOM bytes for ``encoding`` (empty for UTF-8 and ANSI)."""
    return _ENCODING_BOM[encoding]
