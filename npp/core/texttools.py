"""T15: text toolset (pure functions, no Qt imports).

Each tool is a small pure function over ``str`` so it is unit-testable without
a GUI.  The Tools menu wires them to the active editor; transforms write the
result back through the undo stack (see ``main_window``).
"""
from __future__ import annotations

import base64
import binascii
import datetime as _datetime
import hashlib
import re
import uuid
from urllib.parse import quote, unquote

#: EOL markers accepted by :func:`eol_convert`.
EOL_LF = "\n"
EOL_CRLF = "\r\n"
EOL_CR = "\r"

#: a short random token (8 hex chars) / a full UUID4.
TOKEN_SHORT_LEN = 8


def md5_hex(text: str) -> str:
    """Lowercase hex MD5 of ``text`` (UTF-8 encoded)."""
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _digest_hex(name: str, text: str) -> str:
    return hashlib.new(name, text.encode("utf-8")).hexdigest()


def sha1_hex(text: str) -> str:
    """Lowercase hex SHA-1 of ``text`` (UTF-8 encoded)."""
    return _digest_hex("sha1", text)


def sha256_hex(text: str) -> str:
    """Lowercase hex SHA-256 of ``text`` (UTF-8 encoded)."""
    return _digest_hex("sha256", text)


def sha512_hex(text: str) -> str:
    """Lowercase hex SHA-512 of ``text`` (UTF-8 encoded)."""
    return _digest_hex("sha512", text)


#: supported file-hash algorithms.
HASH_ALGORITHMS: tuple[str, ...] = ("md5", "sha1", "sha256", "sha512")


def file_digest(path: str, algorithm: str = "md5") -> str:
    """Lowercase hex digest of a file's raw bytes, streamed in chunks."""
    algo = algorithm.lower()
    if algo not in HASH_ALGORITHMS:
        raise ValueError(f"unsupported hash algorithm: {algorithm}")
    digest = hashlib.new(algo)
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


#: default strftime patterns for the Insert Date/Time actions.
DATETIME_FORMATS: dict[str, str] = {
    "short": "%Y-%m-%d %H:%M",
    "long": "%Y-%m-%d %H:%M:%S",
}


def format_datetime(
    mode: str = "short",
    now: _datetime.datetime | None = None,
    pattern: str | None = None,
) -> str:
    """Format a date/time string for the Insert Date/Time actions.

    ``now`` is injectable for deterministic tests; ``pattern`` (mode
    ``"custom"``) overrides the built-in short/long formats.
    """
    moment = now or _datetime.datetime.now()
    if mode == "custom" and pattern:
        fmt = pattern
    else:
        fmt = DATETIME_FORMATS.get(mode, DATETIME_FORMATS["short"])
    return moment.strftime(fmt)


def random_token(short: bool = False) -> str:
    """A UUID4-based token: 8 hex chars when ``short``, else a full UUID4 str."""
    token = uuid.uuid4()
    return token.hex[:TOKEN_SHORT_LEN] if short else str(token)


def url_encode(text: str, safe: str = "/") -> str:
    """Percent-encode ``text``; ``safe`` lists characters left untouched.

    ``safe="/"`` keeps path separators (reserved); ``safe=""`` fully encodes.
    """
    return quote(text, safe=safe)


def url_decode(text: str) -> str:
    """Percent-decode ``text`` (a stray ``%`` is left as-is, never raises)."""
    return unquote(text)


def base64_encode(text: str) -> str:
    """Base64 (standard alphabet, no line wraps) of the UTF-8 bytes."""
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def base64_decode(text: str) -> str:
    """Decode base64 to UTF-8 text; raises :class:`ValueError` on bad input.

    Whitespace is tolerated; any character outside the base64 alphabet
    (``A-Za-z0-9+/=``) or malformed padding raises ``ValueError`` so the caller
    can surface a "cannot decode" message instead of producing garbage.
    """
    compact = "".join(text.split())
    if not compact:
        return ""
    if re.search(r"[^A-Za-z0-9+/=]", compact):
        raise ValueError("invalid base64 input")
    try:
        data = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("invalid base64 input") from exc
    return data.decode("utf-8", errors="replace")


def eol_convert(text: str, eol: str = EOL_LF) -> str:
    """Normalise every line ending to ``eol`` (LF / CRLF / CR)."""
    if eol not in (EOL_LF, EOL_CRLF, EOL_CR):
        raise ValueError(f"unsupported EOL: {eol!r}")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if eol == EOL_LF:
        return normalized
    if eol == EOL_CRLF:
        return normalized.replace("\n", "\r\n")
    return normalized.replace("\n", "\r")


def _split_eol_lines(text: str) -> list[tuple[str, str]]:
    """Split ``text`` into ``(content, eol)`` pairs preserving per-line EOL."""
    result: list[tuple[str, str]] = []
    i, n = 0, len(text)
    while i < n:
        j = i
        while j < n and text[j] not in "\r\n":
            j += 1
        content = text[i:j]
        eol = ""
        if j < n:
            if text[j] == "\r" and j + 1 < n and text[j + 1] == "\n":
                eol, j = EOL_CRLF, j + 2
            elif text[j] == "\r":
                eol, j = EOL_CR, j + 1
            else:
                eol, j = EOL_LF, j + 1
        result.append((content, eol))
        i = j
    return result


def _join_eol_lines(lines: list[tuple[str, str]]) -> str:
    return "".join(content + eol for content, eol in lines)


def space_to_tab(text: str, tab_width: int = 4, leading_only: bool = False) -> str:
    """Replace runs of ``tab_width`` spaces with a single tab.

    ``leading_only`` restricts the conversion to the leading indentation of
    each line (tab-aligned from column 0); otherwise every ``tab_width``-space
    group anywhere in the line is converted.
    """
    width = max(1, int(tab_width))
    lines = _split_eol_lines(text)
    for idx, (content, eol) in enumerate(lines):
        if leading_only:
            run = re.match(r"^ +", content)
            if run:
                group = run.group(0)
                tabs = "\t" * (len(group) // width)
                spaces = " " * (len(group) % width)
                content = tabs + spaces + content[len(group):]
        else:
            content = re.sub(r" {" + str(width) + r"}", "\t", content)
        lines[idx] = (content, eol)
    return _join_eol_lines(lines)


def tab_to_space(text: str, tab_width: int = 4, leading_only: bool = False) -> str:
    """Replace each tab with ``tab_width`` spaces.

    ``leading_only`` restricts the conversion to the leading indentation.
    """
    width = max(1, int(tab_width))
    lines = _split_eol_lines(text)
    for idx, (content, eol) in enumerate(lines):
        if leading_only:
            run = re.match(r"^\t*", content)
            if run:
                group = run.group(0)
                content = (" " * (len(group) * width)) + content[len(group):]
        else:
            content = content.replace("\t", " " * width)
        lines[idx] = (content, eol)
    return _join_eol_lines(lines)


def trim_leading(text: str) -> str:
    """Remove leading whitespace from every line."""
    lines = _split_eol_lines(text)
    return _join_eol_lines([(content.lstrip(" \t"), eol) for content, eol in lines])


def trim_trailing(text: str) -> str:
    """Remove trailing whitespace from every line."""
    lines = _split_eol_lines(text)
    return _join_eol_lines([(content.rstrip(" \t"), eol) for content, eol in lines])