"""User Defined Language (UDL) definitions + tokenizer (P1-2, core).

A UDL is described declaratively (keywords, line comment, string quotes,
three colours) and tokenized by a pure scanner.  The UI layer wraps it in a
``QsciLexerCustom`` (``npp/ui/udl_lexer.py``).  Style ids:

* ``STYLE_DEFAULT`` = 0
* ``STYLE_KEYWORD`` = 1
* ``STYLE_COMMENT`` = 2
* ``STYLE_STRING``  = 3
* ``STYLE_FIELD``   = 4  (``key =`` identifiers when ``field_style``)
* ``STYLE_SECTION`` = 5  (``[section]`` headers when ``section_style``)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

STYLE_DEFAULT = 0
STYLE_KEYWORD = 1
STYLE_COMMENT = 2
STYLE_STRING = 3
STYLE_FIELD = 4
STYLE_SECTION = 5

DEFAULT_KEYWORD_COLOR = 0x005FB8
DEFAULT_COMMENT_COLOR = 0x6A9955
DEFAULT_STRING_COLOR = 0xB34100
DEFAULT_FIELD_COLOR = 0x267F99
DEFAULT_SECTION_COLOR = 0x005FB8

_QUOTES = ("'", '"')

#: characters that separate a key from its value in a field-bearing language.
_DEFAULT_FIELD_SEPARATORS = "="


def _followed_by_separator(text: str, pos: int, separators: str) -> bool:
    """True if the char after *pos* (skipping spaces/tabs) is a separator."""
    i = pos
    n = len(text)
    while i < n and text[i] in " \t":
        i += 1
    return i < n and text[i] in separators


def _slug(name: str) -> str:
    text = re.sub(r"[^a-z0-9]+", ".", (name or "").strip().lower()).strip(".")
    return text or "language"


def make_udl_id(name: str) -> str:
    """Derive a stable UDL id (``udl.<slug>``) from a display name."""
    slug = _slug(name)
    if slug.startswith("udl."):
        slug = slug[len("udl."):] or "language"
    return "udl." + slug


def _normalize_extensions(value: object) -> list[str]:
    if isinstance(value, str):
        items: list = re.split(r"[\s,;]+", value)
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        items = []
    out: list[str] = []
    for item in items:
        if not isinstance(item, str):
            continue
        ext = item.strip().lower().lstrip(".").strip(".")
        if ext and ext not in out:
            out.append(ext)
    return out


def _normalize_keywords(value: object) -> list[str]:
    if isinstance(value, str):
        items: list = re.split(r"[\s,;]+", value)
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        items = []
    out: list[str] = []
    for item in items:
        if not isinstance(item, str):
            continue
        kw = item.strip()
        if kw and kw not in out:
            out.append(kw)
    return out


def _valid_color(value: object, default: int) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 0xFFFFFF:
        return value
    return default


@dataclass
class UdlDefinition:
    id: str = ""
    name: str = ""
    extensions: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    line_comment: str = "#"
    #: optional ``/* ... */`` style block comment (start / end markers).
    #: Empty strings disable block comments.  Block comments reuse
    #: :data:`STYLE_COMMENT`.
    block_comment_start: str = ""
    block_comment_end: str = ""
    case_sensitive: bool = True
    #: highlight ``key =`` / ``key:`` identifiers as :data:`STYLE_FIELD`.
    #: Used by key/value formats (TOML) that ship no stock lexer.
    field_style: bool = False
    #: characters that terminate a field key (``=`` for TOML, ``=:`` for INI).
    field_separators: str = _DEFAULT_FIELD_SEPARATORS
    #: highlight ``[section]`` / ``[[array]]`` headers as :data:`STYLE_SECTION`.
    section_style: bool = False
    #: built-in languages follow the active theme (role-mapped by the UI layer)
    #: instead of their fixed definition colours; user-defined languages keep
    #: the colours the user picked (``False``).
    theme_aware: bool = False
    keyword_color: int = DEFAULT_KEYWORD_COLOR
    comment_color: int = DEFAULT_COMMENT_COLOR
    string_color: int = DEFAULT_STRING_COLOR
    field_color: int = DEFAULT_FIELD_COLOR
    section_color: int = DEFAULT_SECTION_COLOR

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "extensions": list(self.extensions),
            "keywords": list(self.keywords),
            "line_comment": self.line_comment,
            "block_comment_start": self.block_comment_start,
            "block_comment_end": self.block_comment_end,
            "case_sensitive": bool(self.case_sensitive),
            "field_style": bool(self.field_style),
            "field_separators": str(self.field_separators),
            "section_style": bool(self.section_style),
            "theme_aware": bool(self.theme_aware),
            "keyword_color": int(self.keyword_color),
            "comment_color": int(self.comment_color),
            "string_color": int(self.string_color),
            "field_color": int(self.field_color),
            "section_color": int(self.section_color),
        }

    @classmethod
    def from_dict(cls, data: object) -> "UdlDefinition":
        if not isinstance(data, dict):
            return cls(name="")
        name = str(data.get("name") or "").strip()
        raw_id = data.get("id")
        ident = raw_id.strip() if isinstance(raw_id, str) else ""
        line_comment = data.get("line_comment", "#")
        if not isinstance(line_comment, str):
            line_comment = "#"
        block_start = data.get("block_comment_start", "")
        if not isinstance(block_start, str):
            block_start = ""
        block_end = data.get("block_comment_end", "")
        if not isinstance(block_end, str):
            block_end = ""
        case_sensitive = data.get("case_sensitive", True)
        if not isinstance(case_sensitive, bool):
            case_sensitive = True
        field_style = data.get("field_style", False)
        if not isinstance(field_style, bool):
            field_style = False
        section_style = data.get("section_style", False)
        if not isinstance(section_style, bool):
            section_style = False
        theme_aware = data.get("theme_aware", False)
        if not isinstance(theme_aware, bool):
            theme_aware = False
        separators = data.get("field_separators", _DEFAULT_FIELD_SEPARATORS)
        if not isinstance(separators, str):
            separators = _DEFAULT_FIELD_SEPARATORS
        return cls(
            id=ident,
            name=name,
            extensions=_normalize_extensions(data.get("extensions")),
            keywords=_normalize_keywords(data.get("keywords")),
            line_comment=line_comment,
            block_comment_start=block_start,
            block_comment_end=block_end,
            case_sensitive=case_sensitive,
            field_style=field_style,
            field_separators=separators,
            section_style=section_style,
            theme_aware=theme_aware,
            keyword_color=_valid_color(data.get("keyword_color"), DEFAULT_KEYWORD_COLOR),
            comment_color=_valid_color(data.get("comment_color"), DEFAULT_COMMENT_COLOR),
            string_color=_valid_color(data.get("string_color"), DEFAULT_STRING_COLOR),
            field_color=_valid_color(data.get("field_color"), DEFAULT_FIELD_COLOR),
            section_color=_valid_color(data.get("section_color"), DEFAULT_SECTION_COLOR),
        )


def clean_udl_defs(value: object) -> list[dict]:
    """Sanitize persisted UDL definitions: drop nameless / malformed items and
    ensure unique non-empty ids."""
    result: list[dict] = []
    seen: set[str] = set()
    if not isinstance(value, list):
        return result
    for item in value:
        if not isinstance(item, dict):
            continue
        defn = UdlDefinition.from_dict(item)
        if not defn.name:
            continue
        if not defn.id:
            defn.id = make_udl_id(defn.name)
        base = defn.id
        suffix = 2
        while defn.id in seen:
            defn.id = f"{base}.{suffix}"
            suffix += 1
        seen.add(defn.id)
        result.append(defn.to_dict())
    return result


def tokenize(text: str, definition: UdlDefinition) -> list[tuple[int, int, int]]:
    """Tokenize ``text`` into contiguous ``(start, length, style)`` spans.

    Adjacent spans of the same style are merged.  The spans always cover the
    whole string (sum of lengths == ``len(text)``).
    """
    spans: list[tuple[int, int, int]] = []
    keywords = set(definition.keywords)
    if not definition.case_sensitive:
        keywords = {kw.lower() for kw in keywords}
    comment = definition.line_comment or ""
    block_start = definition.block_comment_start or ""
    block_end = definition.block_comment_end or ""
    field_style = definition.field_style
    separators = definition.field_separators or _DEFAULT_FIELD_SEPARATORS
    section_style = definition.section_style
    n = len(text)

    def push(start: int, length: int, style: int) -> None:
        if length <= 0:
            return
        if spans and spans[-1][2] == style and spans[-1][0] + spans[-1][1] == start:
            s0, l0, st = spans[-1]
            spans[-1] = (s0, l0 + length, st)
        else:
            spans.append((start, length, style))

    i = 0
    # ``at_line_start`` is True only while the characters since the previous
    # newline are all spaces/tabs -- so ``[section]``/``[[array]]`` headers are
    # recognised (TOML table headers) without confusing an array literal
    # ``a = [1, 2]`` for a section.
    at_line_start = True
    while i < n:
        if block_start and text.startswith(block_start, i):
            # Unterminated block comments run to the end of the text.
            end = text.find(block_end, i + len(block_start))
            end = n if end < 0 else end + len(block_end)
            push(i, end - i, STYLE_COMMENT)
            i = end
            at_line_start = False
            continue
        if comment and text.startswith(comment, i):
            end = text.find("\n", i)
            if end < 0:
                end = n
            push(i, end - i, STYLE_COMMENT)
            i = end
            at_line_start = False
            continue
        ch = text[i]
        if ch == "\n":
            push(i, 1, STYLE_DEFAULT)
            i += 1
            at_line_start = True
            continue
        if ch in " \t":
            push(i, 1, STYLE_DEFAULT)
            i += 1
            continue
        is_line_start = at_line_start
        at_line_start = False
        if section_style and ch == "[" and is_line_start:
            # ``[section]`` or ``[[array]]`` header (line-start only).
            if text.startswith("[[", i):
                end = text.find("]]", i + 2)
                j = n if end < 0 else end + 2
            else:
                end = text.find("]", i + 1)
                j = n if end < 0 else end + 1
            push(i, j - i, STYLE_SECTION)
            i = j
            continue
        if ch in _QUOTES:
            j = i + 1
            while j < n:
                c = text[j]
                if c == "\\" and j + 1 < n:
                    j += 2
                    continue
                if c == ch:
                    j += 1
                    break
                if c == "\n":
                    break
                j += 1
            j = min(j, n)
            push(i, j - i, STYLE_STRING)
            i = j
            continue
        if ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word = text[i:j]
            key = word if definition.case_sensitive else word.lower()
            if key in keywords:
                push(i, j - i, STYLE_KEYWORD)
            elif field_style and _followed_by_separator(text, j, separators):
                push(i, j - i, STYLE_FIELD)
            else:
                push(i, j - i, STYLE_DEFAULT)
            i = j
            continue
        push(i, 1, STYLE_DEFAULT)
        i += 1
    return spans
